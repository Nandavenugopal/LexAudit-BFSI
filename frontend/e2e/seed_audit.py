import json
import sys
import uuid
from pathlib import Path

project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root / "backend"))

from app.core.passwords import hash_password
from app.db.session import SessionLocal
from app.models.entities import (
    LiveAnalysis,
    LiveComplaint,
    LiveComplaintAssignment,
    LiveEvidence,
    LiveReview,
    AuthSession,
    User,
    UserCredential,
)


def seed():
    marker = f"playwright-e2e-{uuid.uuid4()}"
    password = f"E2E-{uuid.uuid4()}-Secure!"
    db = SessionLocal()
    try:
        owner = User(
            email=f"{marker}-analyst@example.test",
            full_name="E2E Analyst",
            role="analyst",
            is_active=True,
        )
        reviewer = User(
            email=f"{marker}-reviewer@example.test",
            full_name="E2E Reviewer",
            role="reviewer",
            is_active=True,
        )
        db.add_all([owner, reviewer])
        db.flush()
        db.add(UserCredential(
            user_id=reviewer.id,
            password_hash=hash_password(password),
        ))
        complaint = LiveComplaint(
            owner_id=owner.id,
            title=f"{marker} test complaint",
            details="Synthetic complaint created only for Playwright acceptance testing.",
            narrative="Synthetic submitted narrative used only for the browser test.",
            product="Credit card",
            issue="Billing dispute",
            company="Synthetic Test Bank",
            state="CA",
        )
        db.add(complaint)
        db.flush()
        db.add(LiveComplaintAssignment(
            complaint_id=complaint.id,
            reviewer_id=reviewer.id,
            assigned_by_id=reviewer.id,
        ))
        report = {
            "summary": f"Synthetic browser-test analysis {marker}; not a production conclusion.",
            "analysis_status": "completed",
            "relevant_regulations": [],
            "observations": ["Seeded only for browser acceptance testing."],
            "missing_information": [],
            "limitations": ["Synthetic fixture; no real regulatory evidence is represented."],
            "human_review_required": True,
            "human_review_questions": ["Review the synthetic test record."],
            "abstention_reason": None,
            "workflow_status": "partial",
            "complaint_summary": {
                "complaint_id": complaint.id,
                "date_received": None,
                "title": complaint.title,
                "details": complaint.details,
                "product": complaint.product,
                "sub_product": None,
                "issue": complaint.issue,
                "sub_issue": None,
                "company": complaint.company,
                "state": complaint.state,
                "submitted_via": "Web",
            },
            "prediction": None,
            "narrative_findings": None,
            "module_statuses": {
                "ml": {"status": "unavailable", "message": "Synthetic fixture only."},
                "narrative": {"status": "not_publicly_available", "message": "Synthetic fixture only."},
                "regulatory": {"status": "unavailable", "message": "Synthetic fixture only."},
                "citations": {"status": "unavailable", "message": "Synthetic fixture only."},
            },
            "citation_validation_status": "unavailable",
            "human_review_recommendation": "Test fixture only; no legal conclusion is represented.",
        }
        analysis = LiveAnalysis(
            complaint_id=complaint.id,
            created_by_id=owner.id,
            status="completed",
            workflow_status="partial",
            provider="e2e-test",
            report=report,
        )
        db.add(analysis)
        db.commit()
        db.refresh(analysis)
        print(json.dumps({
            "id": analysis.id,
            "complaintId": complaint.id,
            "marker": marker,
            "reviewerEmail": reviewer.email,
            "reviewerPassword": password,
        }))
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def cleanup(analysis_id, marker):
    db = SessionLocal()
    try:
        analysis = db.query(LiveAnalysis).filter(LiveAnalysis.id == analysis_id).first()
        if analysis is None:
            return
        summary = (analysis.report or {}).get("summary", "")
        complaint = (
            db.query(LiveComplaint)
            .filter(LiveComplaint.id == analysis.complaint_id)
            .first()
        )
        if marker not in summary or complaint is None or marker not in complaint.title:
            raise RuntimeError("Refusing to delete an analysis without its exact E2E marker.")

        owner = db.query(User).filter(User.id == complaint.owner_id).first()
        reviewer_ids = [
            item.reviewer_id
            for item in db.query(LiveComplaintAssignment)
            .filter(LiveComplaintAssignment.complaint_id == complaint.id)
            .all()
        ]
        user_ids = {complaint.owner_id, *reviewer_ids}
        db.query(LiveReview).filter(LiveReview.analysis_id == analysis_id).delete(
            synchronize_session=False
        )
        db.query(LiveEvidence).filter(LiveEvidence.analysis_id == analysis_id).delete(
            synchronize_session=False
        )
        db.query(LiveAnalysis).filter(LiveAnalysis.id == analysis_id).delete(
            synchronize_session=False
        )
        db.query(LiveComplaintAssignment).filter(
            LiveComplaintAssignment.complaint_id == complaint.id
        ).delete(synchronize_session=False)
        db.delete(complaint)
        if owner and owner.email.startswith(f"{marker}-analyst@"):
            user_ids.add(owner.id)
        for user_id in user_ids:
            user = db.query(User).filter(User.id == user_id).first()
            if user is None or not user.email.startswith(f"{marker}-"):
                continue
            db.query(UserCredential).filter(UserCredential.user_id == user_id).delete(
                synchronize_session=False
            )
            db.delete(user)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def cleanup_signup(email):
    if not email.startswith("playwright-e2e-signup-") or not email.endswith("@example.test"):
        raise RuntimeError("Refusing to delete an account without the E2E signup namespace.")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            return
        if user.role != "analyst":
            raise RuntimeError("Refusing to clean up an E2E signup with a privileged role.")
        marker = email.removesuffix("@example.test")
        complaints = (
            db.query(LiveComplaint)
            .filter(
                LiveComplaint.owner_id == user.id,
                LiveComplaint.title == f"{marker} live complaint",
            )
            .all()
        )
        unexpected_complaints = (
            db.query(LiveComplaint.id)
            .filter(LiveComplaint.owner_id == user.id)
            .count()
        ) - len(complaints)
        if unexpected_complaints:
            raise RuntimeError("Refusing to clean up unmarked complaints for the E2E account.")
        for complaint in complaints:
            analysis_ids = [
                row[0]
                for row in db.query(LiveAnalysis.id)
                .filter(LiveAnalysis.complaint_id == complaint.id)
                .all()
            ]
            if analysis_ids:
                db.query(LiveReview).filter(
                    LiveReview.analysis_id.in_(analysis_ids)
                ).delete(synchronize_session=False)
                db.query(LiveEvidence).filter(
                    LiveEvidence.analysis_id.in_(analysis_ids)
                ).delete(synchronize_session=False)
                db.query(LiveAnalysis).filter(
                    LiveAnalysis.id.in_(analysis_ids)
                ).delete(synchronize_session=False)
            db.query(LiveComplaintAssignment).filter(
                LiveComplaintAssignment.complaint_id == complaint.id
            ).delete(synchronize_session=False)
            db.delete(complaint)
        db.query(AuthSession).filter(AuthSession.user_id == user.id).delete(
            synchronize_session=False
        )
        db.query(UserCredential).filter(UserCredential.user_id == user.id).delete(
            synchronize_session=False
        )
        db.delete(user)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "seed":
        seed()
    elif len(sys.argv) == 4 and sys.argv[1] == "cleanup":
        cleanup(int(sys.argv[2]), sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == "cleanup-signup":
        cleanup_signup(sys.argv[2])
    else:
        raise SystemExit(
            "Usage: seed_audit.py seed | cleanup <analysis_id> <marker> | cleanup-signup <email>"
        )
