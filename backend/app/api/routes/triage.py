import json
import logging
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import require_reviewer
from app.db.session import SessionLocal, get_db
from app.models.entities import (
    Analysis,
    AuditEvidence,
    AuditLog,
    AuditRun,
    Complaint,
)
from app.schemas.complaint import ComplaintDetailResponse
from app.schemas.prediction import RiskPredictionResponse
from app.schemas.regulatory_analysis import RegulatoryAnalysisRequest
from app.schemas.regulatory_analysis import RegulatoryAnalysisReport
from app.schemas.triage import (
    ComplaintContextSummary,
    ConsolidatedAnalysisReport,
    NarrativeFindings,
    TriageJobStatus,
    TriageModuleStatus,
    TriageModuleStatuses,
    TriageRequest,
    TriageResponse,
)
from app.services.regulatory_analysis import get_analysis_service
from app.services.narrative_intelligence import (
    NarrativeAssetsUnavailable,
    narrative_intelligence_service,
)
from ml.inference import predict_records

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/historical/triage", tags=["Historical Complaint Triage"])
HUMAN_REVIEW_RECOMMENDATION = (
    "A reviewer must verify the complaint facts, cited source text, and applicability. "
    "This analysis is not a finding of fraud, misconduct, or legal violation."
)

_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


def _complaint_to_detail(complaint: Complaint) -> ComplaintDetailResponse:
    payload = complaint.raw_payload if isinstance(complaint.raw_payload, dict) else {}
    return ComplaintDetailResponse(
        id=complaint.id,
        external_id=complaint.external_id,
        date_received=complaint.date_received,
        product=complaint.product,
        issue=complaint.issue,
        company=complaint.company,
        state=complaint.state,
        created_at=complaint.created_at,
        sub_product=payload.get("sub_product") or payload.get("Sub-product"),
        sub_issue=payload.get("sub_issue") or payload.get("Sub-issue"),
        submitted_via=payload.get("submitted_via") or payload.get("Submitted via"),
        timely_response=payload.get("timely_response") or payload.get("Timely response?"),
        company_response=payload.get("company_response_to_consumer") or payload.get("Company response to consumer"),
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


def _complaint_context_summary(detail: ComplaintDetailResponse) -> ComplaintContextSummary:
    return ComplaintContextSummary(
        complaint_id=detail.id,
        date_received=detail.date_received,
        product=detail.product,
        sub_product=detail.sub_product,
        issue=detail.issue,
        sub_issue=detail.sub_issue,
        company=detail.company,
        state=detail.state,
        submitted_via=detail.submitted_via,
    )


def _execute_triage(
    complaint_id: int,
    request: TriageRequest,
    actor: str,
    db: Session,
    progress_cb=None,
) -> TriageResponse:
    complaint = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    detail = _complaint_to_detail(complaint)
    limitations: list[str] = [
        "The complaint record contains reported information that has not been independently verified."
    ]

    if progress_cb:
        progress_cb("Running existing M5 V2 prediction and TreeSHAP explanation...")

    prediction_resp: RiskPredictionResponse | None = None
    ml_module = TriageModuleStatus(
        status="unavailable",
        message="M5 V2 could not run for this complaint.",
    )
    if detail.date_received is None:
        ml_module.message = "M5 V2 was unavailable because date_received is missing."
        limitations.append(ml_module.message)
    else:
        ml_input = {
            "date_received": str(detail.date_received),
            "product": detail.product,
            "sub_product": detail.sub_product,
            "issue": detail.issue,
            "sub_issue": detail.sub_issue,
            "company": detail.company,
            "state": detail.state,
            "submitted_via": detail.submitted_via,
        }
        try:
            pred_raw = predict_records(
                ml_input,
                operating_mode=request.operating_mode,
                include_explanations=True,
            )[0]
            prediction_resp = RiskPredictionResponse(
                analysis_id=None,
                model_name=pred_raw["model_name"],
                model_version=pred_raw["model_version"],
                target="Historical CFPB complaint response timeliness (No = untimely)",
                score_label="Uncalibrated model score",
                untimely_response_score=pred_raw["untimely_response_probability"],
                predicted_outcome=pred_raw["predicted_outcome"],
                threshold=pred_raw["threshold"],
                operating_mode=pred_raw["operating_mode"],
                calibration_applied=pred_raw["calibration_applied"],
                explanation_method=pred_raw["explanation_method"],
                explanation_status=pred_raw["explanation_status"],
                explanation_message=pred_raw["explanation_message"],
                top_factors=pred_raw["top_factors"],
                model_limitations=pred_raw["model_limitations"],
                interpretation=pred_raw["interpretation"],
            )
            ml_module = TriageModuleStatus(
                status="completed",
                message=pred_raw["explanation_message"],
            )
        except Exception:
            logger.exception("M5 V2 prediction failed during integrated triage")
            ml_module.message = (
                "M5 V2 prediction was unavailable; other workflow modules were still attempted."
            )
            limitations.append(ml_module.message)
        else:
            analysis = Analysis(
                complaint_id=complaint.id,
                prediction_label=pred_raw["predicted_outcome"],
                risk_score=pred_raw["untimely_response_probability"],
                model_version=pred_raw["model_version"],
                explanation=json.dumps({
                    "operating_mode": pred_raw["operating_mode"],
                    "threshold": pred_raw["threshold"],
                    "explanation_method": pred_raw["explanation_method"],
                    "explanation_status": pred_raw["explanation_status"],
                    "explanation_message": pred_raw["explanation_message"],
                    "top_factors": pred_raw["top_factors"],
                }),
            )
            db.add(analysis)
            db.flush()
            prediction_resp = prediction_resp.model_copy(
                update={"analysis_id": analysis.id}
            )

    if progress_cb:
        progress_cb("Checking the existing complaint narrative sample and classifier...")

    narrative_findings: NarrativeFindings | None = None
    narrative_module = TriageModuleStatus(
        status="unavailable",
        message="Narrative intelligence could not be completed.",
    )
    try:
        narrative_result = narrative_intelligence_service.analyze(
            complaint_id=complaint.id,
            source_complaint_id=complaint.external_id,
        )
        narrative_findings = NarrativeFindings.model_validate({
            key: narrative_result[key]
            for key in (
                "narrative_availability",
                "message",
                "source_product",
                "source_issue",
                "predicted_product",
                "predicted_issue",
                "important_keywords",
                "model_name",
                "model_version",
                "model_limitations",
            )
        })
        narrative_module = TriageModuleStatus(
            status=narrative_findings.narrative_availability,
            message=narrative_findings.message,
        )
        limitations.extend(narrative_findings.model_limitations)
    except NarrativeAssetsUnavailable as exc:
        narrative_module.message = str(exc)
        limitations.append(narrative_module.message)
    except Exception:
        logger.exception("Narrative intelligence failed during integrated triage")
        narrative_module.message = (
            "Narrative intelligence was unavailable; no narrative text was included in this report."
        )
        limitations.append(narrative_module.message)

    if progress_cb:
        progress_cb("Retrieving eCFR evidence and validating the regulatory analysis...")

    provider_label = "unavailable"
    regulatory_available = False
    try:
        reg_request = RegulatoryAnalysisRequest(
            complaint_id=complaint.id,
            complaint_text=request.complaint_text.strip() if request.complaint_text else None,
            product=detail.product,
            sub_product=detail.sub_product,
            issue=detail.issue,
            sub_issue=detail.sub_issue,
            company=detail.company,
            state=detail.state,
            ml_prediction=(
                {
                    "model_version": prediction_resp.model_version,
                    "predicted_outcome": prediction_resp.predicted_outcome,
                    "score": prediction_resp.untimely_response_score,
                    "threshold": prediction_resp.threshold,
                    "interpretation": prediction_resp.interpretation,
                }
                if prediction_resp is not None
                else None
            ),
        )
        service = get_analysis_service()
        provider_label = getattr(service, "provider", "unknown")
        report = service.analyze(reg_request)
        regulatory_available = True
        regulatory_module = TriageModuleStatus(
            status=report.analysis_status,
            message=(
                "Regulatory analysis completed with source-validated evidence."
                if report.analysis_status == "completed"
                else report.abstention_reason or "Regulatory analysis abstained."
            ),
        )
    except Exception:
        logger.exception("Regulatory analysis failed during integrated triage")
        failure_message = (
            "Regulatory retrieval or analysis was unavailable; no regulatory citations were retained."
        )
        report = _fallback_regulatory_report(failure_message)
        regulatory_module = TriageModuleStatus(
            status="unavailable",
            message=failure_message,
        )
        limitations.append(failure_message)

    if report.analysis_status == "abstained" and report.relevant_regulations:
        report = report.model_copy(update={
            "relevant_regulations": [],
            "limitations": [
                *report.limitations,
                "Citations were discarded because the regulatory analysis abstained.",
            ],
        })
    if report.analysis_status == "completed" and not report.relevant_regulations:
        report = _fallback_regulatory_report(
            "The regulatory analysis returned no source-validated citations."
        )
        regulatory_module = TriageModuleStatus(
            status="abstained",
            message=report.abstention_reason or "No validated citations were returned.",
        )
        regulatory_available = True

    if not regulatory_available:
        citation_status = "unavailable"
    elif report.analysis_status == "completed" and report.relevant_regulations:
        citation_status = "validated"
    elif report.abstention_reason and "citation validation failed" in report.abstention_reason.casefold():
        citation_status = "failed"
    else:
        citation_status = "not_applicable"

    citation_module = TriageModuleStatus(
        status=citation_status,
        message=(
            "Citations were checked against retrieved chunks and official eCFR sources."
            if citation_status == "validated"
            else report.abstention_reason
            or "No citations were retained; no unsupported citation is presented as validated."
        ),
    )
    limitations.extend(report.limitations)
    if prediction_resp is not None:
        limitations.extend(prediction_resp.model_limitations)
    else:
        limitations.append(
            "No ML estimate is available; regulatory analysis must not be interpreted as an ML-supported finding."
        )
    if citation_status != "validated":
        limitations.append(citation_module.message)

    workflow_status = (
        "completed"
        if (
            prediction_resp is not None
            and regulatory_available
            and narrative_findings is not None
            and citation_status != "failed"
        )
        else "partial"
    )
    consolidated_report = ConsolidatedAnalysisReport(
        summary=report.summary,
        analysis_status=report.analysis_status,
        relevant_regulations=report.relevant_regulations,
        observations=[
            *report.observations,
            "The M5 V2 estimate concerns historical CFPB response timeliness only; it is not evidence of wrongdoing or a legal violation.",
            "Narrative text is not included in this persisted report.",
        ],
        missing_information=report.missing_information,
        limitations=list(dict.fromkeys(limitations)),
        human_review_required=True,
        human_review_questions=report.human_review_questions,
        abstention_reason=report.abstention_reason,
        workflow_status=workflow_status,
        complaint_summary=_complaint_context_summary(detail),
        prediction=prediction_resp,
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
        citation.snapshot_date
        for citation in consolidated_report.relevant_regulations
        if citation.snapshot_date
    }
    corpus_snapshot = next(iter(snapshot_dates)) if len(snapshot_dates) == 1 else None

    run = AuditRun(
        complaint_id=complaint.id,
        status=consolidated_report.analysis_status,
        corpus_snapshot=corpus_snapshot,
        provider=provider_label,
        report=consolidated_report.model_dump(mode="json"),
    )
    db.add(run)
    db.flush()

    if citation_status == "validated":
        for citation in consolidated_report.relevant_regulations:
            db.add(AuditEvidence(
                audit_run_id=run.id,
                citation_id=citation.citation_id,
                cfr_citation=citation.section,
                source_url=citation.source_url,
                evidence_quote=citation.evidence_quote,
                validation_status="validated",
                metadata_json={
                    "document": citation.document,
                    "snapshot_date": citation.snapshot_date,
                    "effective_date": citation.effective_date,
                    "amendment_date": citation.amendment_date,
                    "issue_date": citation.issue_date,
                },
            ))

    db.add(AuditLog(
        actor=actor,
        action="integrated_triage",
        entity_type="audit_run",
        entity_id=str(run.id),
        details={
            "complaint_id": complaint.id,
            "analysis_id": prediction_resp.analysis_id if prediction_resp else None,
            "analysis_status": consolidated_report.analysis_status,
            "citation_count": len(consolidated_report.relevant_regulations),
            "operating_mode": request.operating_mode,
            "workflow_status": workflow_status,
        },
    ))
    db.commit()
    db.refresh(run)

    return TriageResponse(
        complaint=detail,
        prediction=prediction_resp,
        audit_run_id=run.id,
        provider=provider_label,
        report=consolidated_report,
    )


@router.post("/{complaint_id}", response_model=TriageResponse)
def run_integrated_triage(
    complaint_id: int,
    request: TriageRequest,
    db: Session = Depends(get_db),
    identity=Depends(require_reviewer),
) -> TriageResponse:
    try:
        return _execute_triage(complaint_id, request, identity["actor"], db)
    except HTTPException:
        db.rollback()
        raise
    except (RuntimeError, FileNotFoundError) as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Integrated complaint triage failed")
        raise HTTPException(
            status_code=502,
            detail="Integrated complaint triage failed. Check server logs and local model availability.",
        ) from exc


@router.post("/{complaint_id}/jobs", response_model=TriageJobStatus)
def start_triage_job(
    complaint_id: int,
    request: TriageRequest,
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> TriageJobStatus:
    exists = db.query(Complaint.id).filter(Complaint.id == complaint_id).first()
    if exists is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    job_id = str(uuid.uuid4())
    actor = identity["actor"]

    with _JOBS_LOCK:
        if len(_JOBS) > 100:
            oldest = list(_JOBS.keys())[:50]
            for key in oldest:
                _JOBS.pop(key, None)
        _JOBS[job_id] = {
            "job_id": job_id,
            "complaint_id": complaint_id,
            "status": "queued",
            "stage": "Queued for integrated prediction and regulatory triage...",
            "error": None,
            "result": None,
        }

    def worker():
        def update_stage(msg: str):
            with _JOBS_LOCK:
                if job_id in _JOBS:
                    _JOBS[job_id]["status"] = "running"
                    _JOBS[job_id]["stage"] = msg

        session = SessionLocal()
        try:
            update_stage("Starting integrated triage...")
            result = _execute_triage(complaint_id, request, actor, session, progress_cb=update_stage)
            with _JOBS_LOCK:
                _JOBS[job_id]["status"] = "completed"
                _JOBS[job_id]["stage"] = "Completed and queued for human review."
                _JOBS[job_id]["result"] = result
        except HTTPException as exc:
            session.rollback()
            with _JOBS_LOCK:
                _JOBS[job_id]["status"] = "failed"
                _JOBS[job_id]["stage"] = "Failed"
                _JOBS[job_id]["error"] = str(exc.detail)
        except Exception:
            session.rollback()
            logger.exception("Background triage job failed")
            with _JOBS_LOCK:
                _JOBS[job_id]["status"] = "failed"
                _JOBS[job_id]["stage"] = "Failed"
                _JOBS[job_id]["error"] = (
                    "Integrated triage failed. Check server logs and provider status."
                )
        finally:
            session.close()

    threading.Thread(target=worker, daemon=True).start()
    return TriageJobStatus(**_JOBS[job_id])


@router.get("/jobs/{job_id}", response_model=TriageJobStatus)
def get_triage_job(
    job_id: str,
    identity=Depends(require_reviewer),
) -> TriageJobStatus:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Triage job not found")
    return TriageJobStatus(**job)
