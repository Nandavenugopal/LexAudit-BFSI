from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, load_only

from app.core.security import require_reviewer
from app.db.session import get_db
from app.models.entities import Complaint
from app.schemas.narrative_intelligence import NarrativeIntelligenceResponse
from app.services.narrative_intelligence import (
    NarrativeAssetsUnavailable,
    narrative_intelligence_service,
)


router = APIRouter(
    prefix="/historical/complaints",
    tags=["Historical Complaint Narrative Intelligence"],
)


@router.get(
    "/{complaint_id}/narrative-intelligence",
    response_model=NarrativeIntelligenceResponse,
)
def get_complaint_narrative_intelligence(
    complaint_id: int,
    identity=Depends(require_reviewer),
    db: Session = Depends(get_db),
) -> NarrativeIntelligenceResponse:
    complaint = (
        db.query(Complaint)
        .options(load_only(Complaint.id, Complaint.external_id))
        .filter(Complaint.id == complaint_id)
        .first()
    )
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    try:
        result = narrative_intelligence_service.analyze(
            complaint_id=complaint.id,
            source_complaint_id=complaint.external_id,
        )
    except NarrativeAssetsUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return NarrativeIntelligenceResponse.model_validate(result)
