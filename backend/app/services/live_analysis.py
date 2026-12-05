import logging
import threading
import uuid
from datetime import date
from typing import Callable

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import (
    AuditLog,
    LiveAnalysis,
    LiveComplaint,
    LiveEvidence,
)
from app.schemas.live_complaints import LiveAnalysisJobStatus, LiveAnalysisResponse
from app.schemas.prediction import RiskPredictionResponse
from app.schemas.regulatory_analysis import RegulatoryAnalysisReport, RegulatoryAnalysisRequest
from app.schemas.triage import (
    ComplaintContextSummary,
    ConsolidatedAnalysisReport,
    NarrativeFindings,
    TriageModuleStatus,
    TriageModuleStatuses,
)
from app.services.narrative_intelligence import (
    NarrativeAssetsUnavailable,
    narrative_intelligence_service,
)
from app.services.narrative_preprocessing import sanitize_narrative
from app.services.regulatory_analysis import get_analysis_service
from ml.inference import predict_records

logger = logging.getLogger(__name__)
_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()

HUMAN_REVIEW_RECOMMENDATION = (
    "A reviewer must verify the complaint facts, cited source text, and applicability. "
    "This analysis is not a finding of fraud, misconduct, or legal violation."
)


def _fallback_regulatory_report(reason: str) -> RegulatoryAnalysisReport:
    return RegulatoryAnalysisReport(
        summary="Regulatory analysis is unavailable; no regulatory conclusion was produced.",
        analysis_status="abstained",
        relevant_regulations=[],
        observations=[],
        missing_information=["Verified complaint facts and applicable regulatory context."],
        limitations=[reason],
        human_review_required=True,
        human_review_questions=[
            "Can the reported complaint facts be independently verified?",
            "Which official regulatory provisions apply to the verified facts and dates?",
        ],
        abstention_reason=reason,
    )


def _analysis_response(analysis: LiveAnalysis) -> LiveAnalysisResponse:
    return LiveAnalysisResponse(
        id=analysis.id,
        complaint_id=analysis.complaint_id,
        status=analysis.status,
        workflow_status=analysis.workflow_status,
        provider=analysis.provider,
        created_at=analysis.created_at,
        report=ConsolidatedAnalysisReport.model_validate(analysis.report),
    )


def execute_live_analysis(
    complaint_id: int,
    actor_id: int,
    actor_email: str,
    operating_mode: str,
    db: Session,
    progress: Callable[[str], None] | None = None,
) -> LiveAnalysisResponse:
    complaint = db.query(LiveComplaint).filter(LiveComplaint.id == complaint_id).first()
    if complaint is None:
        raise HTTPException(status_code=404, detail="Live complaint not found.")

    limitations = [
        "Complaint details and narrative are user-submitted and have not been independently verified."
    ]
    submitted_date = complaint.submitted_at.date() if complaint.submitted_at else date.today()
    prediction = None
    ml_module = TriageModuleStatus(
        status="unavailable",
        message="The existing M5 V2 model could not produce an estimate.",
    )

    if progress:
        progress("Running the existing M5 V2 model and local explanation...")
    try:
        prediction_raw = predict_records(
            {
                "date_received": submitted_date.isoformat(),
                "product": complaint.product,
                "issue": complaint.issue,
                "company": complaint.company,
                "state": complaint.state,
                "submitted_via": "Web",
            },
            operating_mode=operating_mode,
            include_explanations=True,
        )[0]
        prediction = RiskPredictionResponse(
            analysis_id=None,
            model_name=prediction_raw["model_name"],
            model_version=prediction_raw["model_version"],
            target="Estimated likelihood of an untimely company response for this submission",
            score_label="Uncalibrated model score",
            untimely_response_score=prediction_raw["untimely_response_probability"],
            predicted_outcome=prediction_raw["predicted_outcome"],
            threshold=prediction_raw["threshold"],
            operating_mode=prediction_raw["operating_mode"],
            calibration_applied=prediction_raw["calibration_applied"],
            explanation_method=prediction_raw["explanation_method"],
            explanation_status=prediction_raw["explanation_status"],
            explanation_message=prediction_raw["explanation_message"],
            top_factors=prediction_raw["top_factors"],
            model_limitations=[
                *prediction_raw["model_limitations"],
                "The model was trained using historical CFPB records; its score is not a calibrated individual outcome probability.",
            ],
            interpretation=prediction_raw["interpretation"],
        )
        ml_module = TriageModuleStatus(
            status="completed",
            message=prediction.explanation_message,
        )
    except Exception as exc:
        logger.exception("M5 V2 failed for live complaint %s", complaint_id)
        ml_module.message = "M5 V2 was unavailable; narrative and regulatory analysis were still attempted."
        limitations.append(f"{ml_module.message} ({type(exc).__name__}).")

    if progress:
        progress("Running the existing narrative NLP models where text is available...")
    narrative_findings = None
    if complaint.narrative and complaint.narrative.strip():
        try:
            narrative_result = narrative_intelligence_service.analyze_text(complaint.narrative)
            narrative_findings = NarrativeFindings.model_validate(narrative_result)
            narrative_module = TriageModuleStatus(
                status="available",
                message=narrative_findings.message,
            )
            limitations.extend(narrative_findings.model_limitations)
        except NarrativeAssetsUnavailable as exc:
            narrative_module = TriageModuleStatus(status="unavailable", message=str(exc))
            limitations.append(str(exc))
        except Exception as exc:
            logger.exception("Narrative NLP failed for live complaint %s", complaint_id)
            narrative_module = TriageModuleStatus(
                status="unavailable",
                message="Narrative NLP was unavailable; no narrative classification is presented.",
            )
            limitations.append(f"{narrative_module.message} ({type(exc).__name__}).")
    else:
        narrative_module = TriageModuleStatus(
            status="not_publicly_available",
            message="No complaint narrative was submitted; narrative NLP was not run.",
        )

    if progress:
        progress("Retrieving regulatory evidence and validating cited sources...")
    provider = "unavailable"
    regulatory_available = False
    try:
        if settings.REGULATORY_LLM_PROVIDER != "local":
            raise RuntimeError(
                "Live complaint text is not sent to an external analysis provider. "
                "Select the configured local Ollama provider to run regulatory analysis."
            )
        context_text = sanitize_narrative(
            " ".join(
                part for part in (complaint.details, complaint.narrative or "")
                if part
            )
        )
        regulatory_request = RegulatoryAnalysisRequest(
            complaint_text=context_text or None,
            product=complaint.product,
            issue=complaint.issue,
            company=complaint.company,
            state=complaint.state,
            ml_prediction=(
                {
                    "model_version": prediction.model_version,
                    "predicted_outcome": prediction.predicted_outcome,
                    "score": prediction.untimely_response_score,
                    "threshold": prediction.threshold,
                    "interpretation": prediction.interpretation,
                }
                if prediction is not None
                else None
            ),
        )
        service = get_analysis_service()
        provider = getattr(service, "provider", "local")
        regulatory_report = service.analyze(regulatory_request)
        regulatory_available = True
        regulatory_module = TriageModuleStatus(
            status=regulatory_report.analysis_status,
            message=(
                "Regulatory analysis completed using the existing evidence pipeline."
                if regulatory_report.analysis_status == "completed"
                else regulatory_report.abstention_reason or "Regulatory analysis abstained."
            ),
        )
    except Exception as exc:
        logger.exception("Regulatory workflow failed for live complaint %s", complaint_id)
        failure = (
            "Regulatory retrieval or analysis was unavailable; no unvalidated citations were retained."
        )
        regulatory_report = _fallback_regulatory_report(failure)
        regulatory_module = TriageModuleStatus(
            status="unavailable",
            message=failure,
        )
        limitations.append(f"{failure} ({type(exc).__name__}).")

    if regulatory_report.analysis_status == "abstained" and regulatory_report.relevant_regulations:
        regulatory_report = regulatory_report.model_copy(update={
            "relevant_regulations": [],
            "limitations": [
                *regulatory_report.limitations,
                "Citations were discarded because the regulatory analysis abstained.",
            ],
        })
    if regulatory_report.analysis_status == "completed" and not regulatory_report.relevant_regulations:
        regulatory_report = _fallback_regulatory_report(
            "The regulatory analysis returned no source-validated citations."
        )
        regulatory_module = TriageModuleStatus(
            status="abstained",
            message=regulatory_report.abstention_reason or "No validated citations were returned.",
        )
        regulatory_available = True

    if not regulatory_available:
        citation_status = "unavailable"
    elif regulatory_report.analysis_status == "completed" and regulatory_report.relevant_regulations:
        citation_status = "validated"
    elif (
        regulatory_report.abstention_reason
        and "citation validation failed" in regulatory_report.abstention_reason.casefold()
    ):
        citation_status = "failed"
    else:
        citation_status = "not_applicable"

    citation_module = TriageModuleStatus(
        status=citation_status,
        message=(
            "Citations were validated against retrieved evidence and official regulatory sources."
            if citation_status == "validated"
            else regulatory_report.abstention_reason
            or "No citations are presented as validated."
        ),
    )
    limitations.extend(regulatory_report.limitations)
    if prediction is not None:
        limitations.extend(prediction.model_limitations)
    else:
        limitations.append("No ML estimate is available; the other modules do not establish response risk.")
    if citation_status != "validated":
        limitations.append(citation_module.message)

    workflow_status = (
        "completed"
        if prediction is not None
        and regulatory_available
        and narrative_module.status != "unavailable"
        and citation_status != "failed"
        else "partial"
    )
    sanitized_details = sanitize_narrative(complaint.details)
    report = ConsolidatedAnalysisReport(
        summary=regulatory_report.summary,
        analysis_status=regulatory_report.analysis_status,
        relevant_regulations=regulatory_report.relevant_regulations,
        observations=[
            *regulatory_report.observations,
            "The ML output estimates response timeliness only. It is not proof of fraud, misconduct, or a legal violation.",
            "Submitted narrative text is not copied into the persisted analysis report.",
        ],
        missing_information=regulatory_report.missing_information,
        limitations=list(dict.fromkeys(limitations)),
        human_review_required=True,
        human_review_questions=regulatory_report.human_review_questions,
        abstention_reason=regulatory_report.abstention_reason,
        workflow_status=workflow_status,
        complaint_summary=ComplaintContextSummary(
            complaint_id=complaint.id,
            date_received=submitted_date,
            title=complaint.title,
            details=sanitized_details,
            product=complaint.product,
            sub_product=None,
            issue=complaint.issue,
            sub_issue=None,
            company=complaint.company,
            state=complaint.state,
            submitted_via="Web",
        ),
        prediction=prediction,
        narrative_findings=narrative_findings,
        module_statuses=TriageModuleStatuses(
            ml=ml_module,
            narrative=narrative_module,
            regulatory=regulatory_module,
            citations=citation_module,
        ),
        citation_validation_status=citation_status,
        human_review_recommendation=HUMAN_REVIEW_RECOMMENDATION,
    )

    snapshot_dates = {
        evidence.snapshot_date
        for evidence in report.relevant_regulations
        if evidence.snapshot_date
    }
    analysis = LiveAnalysis(
        complaint_id=complaint.id,
        created_by_id=actor_id,
        status=report.analysis_status,
        workflow_status=workflow_status,
        provider=provider,
        model_name=prediction.model_name if prediction else None,
        model_version=prediction.model_version if prediction else None,
        prediction_label=prediction.predicted_outcome if prediction else None,
        risk_score=prediction.untimely_response_score if prediction else None,
        threshold=prediction.threshold if prediction else None,
        report=report.model_dump(mode="json"),
    )
    db.add(analysis)
    db.flush()
    if citation_status == "validated":
        for evidence in report.relevant_regulations:
            db.add(LiveEvidence(
                analysis_id=analysis.id,
                citation_id=evidence.citation_id,
                cfr_citation=evidence.section,
                source_url=evidence.source_url,
                evidence_quote=evidence.evidence_quote,
                validation_status="validated",
                metadata_json={
                    "document": evidence.document,
                    "snapshot_date": evidence.snapshot_date,
                    "effective_date": evidence.effective_date,
                    "amendment_date": evidence.amendment_date,
                    "issue_date": evidence.issue_date,
                },
            ))
    db.add(AuditLog(
        actor=actor_email,
        action="live_complaint_analysis",
        entity_type="live_analysis",
        entity_id=str(analysis.id),
        details={
            "complaint_id": complaint.id,
            "analysis_status": report.analysis_status,
            "workflow_status": workflow_status,
            "citation_count": len(report.relevant_regulations),
            "corpus_snapshot": next(iter(snapshot_dates)) if len(snapshot_dates) == 1 else None,
        },
    ))
    db.commit()
    db.refresh(analysis)
    return _analysis_response(analysis)


def start_live_analysis_job(
    complaint_id: int,
    actor_id: int,
    actor_email: str,
    operating_mode: str,
) -> LiveAnalysisJobStatus:
    job_id = str(uuid.uuid4())
    with _JOBS_LOCK:
        if len(_JOBS) > 200:
            for old_job_id in list(_JOBS)[:100]:
                _JOBS.pop(old_job_id, None)
        _JOBS[job_id] = {
            "job_id": job_id,
            "complaint_id": complaint_id,
            "actor_id": actor_id,
            "status": "queued",
            "stage": "Queued for complaint analysis...",
            "error": None,
            "result": None,
        }

    def update_stage(message: str) -> None:
        with _JOBS_LOCK:
            job = _JOBS.get(job_id)
            if job is not None:
                job["status"] = "running"
                job["stage"] = message

    def worker() -> None:
        db = SessionLocal()
        try:
            response = execute_live_analysis(
                complaint_id=complaint_id,
                actor_id=actor_id,
                actor_email=actor_email,
                operating_mode=operating_mode,
                db=db,
                progress=update_stage,
            )
            with _JOBS_LOCK:
                job = _JOBS[job_id]
                job["status"] = "completed"
                job["stage"] = "Analysis saved for authorized human review."
                job["result"] = response
        except HTTPException as exc:
            db.rollback()
            with _JOBS_LOCK:
                job = _JOBS[job_id]
                job["status"] = "failed"
                job["stage"] = "Analysis failed."
                job["error"] = str(exc.detail)
        except Exception:
            db.rollback()
            logger.exception("Live complaint analysis job %s failed", job_id)
            with _JOBS_LOCK:
                job = _JOBS[job_id]
                job["status"] = "failed"
                job["stage"] = "Analysis failed."
                job["error"] = "Analysis failed unexpectedly. Check server logs."
        finally:
            db.close()

    threading.Thread(target=worker, daemon=True).start()
    with _JOBS_LOCK:
        return LiveAnalysisJobStatus(**_JOBS[job_id])


def get_live_analysis_job(job_id: str, actor_id: int) -> LiveAnalysisJobStatus | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is None or job["actor_id"] != actor_id:
            return None
        return LiveAnalysisJobStatus(**job)
