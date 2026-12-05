from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import require_analyst
from app.db.session import get_db
from app.schemas.prediction import (
    RiskPredictionRequest,
    RiskPredictionResponse,
)
from app.services.live_access import get_authorized_live_complaint
from ml.inference import predict_records

router = APIRouter(prefix="/predictions", tags=["Predictions"])


@router.post("/", response_model=RiskPredictionResponse)
def predict_untimely_response(
    request: RiskPredictionRequest,
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> RiskPredictionResponse:
    if request.complaint_id is not None:
        complaint = get_authorized_live_complaint(db, identity, request.complaint_id)
        payload = {
            "date_received": complaint.submitted_at.date().isoformat(),
            "product": complaint.product,
            "issue": complaint.issue,
            "company": complaint.company,
            "state": complaint.state,
            "submitted_via": "Web",
        }
    else:
        payload = request.model_dump(mode="json", exclude={"complaint_id", "operating_mode"})
    result = predict_records(
        payload,
        operating_mode=request.operating_mode,
        include_explanations=True,
    )[0]

    return RiskPredictionResponse(
        analysis_id=None,
        model_name=result["model_name"],
        model_version=result["model_version"],
        target="Historical CFPB complaint response timeliness (No = untimely)",
        score_label="Uncalibrated model score",
        untimely_response_score=result["untimely_response_probability"],
        predicted_outcome=result["predicted_outcome"],
        threshold=result["threshold"],
        operating_mode=result["operating_mode"],
        calibration_applied=result["calibration_applied"],
        explanation_method=result["explanation_method"],
        explanation_status=result["explanation_status"],
        explanation_message=result["explanation_message"],
        top_factors=result["top_factors"],
        model_limitations=result["model_limitations"],
        interpretation=result["interpretation"],
    )
