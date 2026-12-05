from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.routes.complaints import (
    EDA_DIR,
    _read_eda_csv,
    _verified_dataset_count,
)
from app.core.security import require_analyst
from app.db.session import get_db
from app.models.entities import Complaint
from app.schemas.live_complaints import HistoricalAnalytics

router = APIRouter(prefix="/historical", tags=["Historical Analytics"])


@router.get("/analytics", response_model=HistoricalAnalytics)
def get_historical_analytics(
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> HistoricalAnalytics:
    total = _verified_dataset_count()
    if total is None:
        total = db.query(func.count(Complaint.id)).scalar() or 0
        is_exact = True
    else:
        is_exact = True

    date_range = db.query(
        func.min(Complaint.date_received),
        func.max(Complaint.date_received),
    ).first()
    return HistoricalAnalytics(
        data_label="Historical CFPB reference data — not operational complaints",
        total_records=total,
        total_is_exact=is_exact,
        min_date=str(date_range[0]) if date_range and date_range[0] else None,
        max_date=str(date_range[1]) if date_range and date_range[1] else None,
        top_products=[
            item.model_dump()
            for item in _read_eda_csv(
                EDA_DIR / "product_distribution.csv",
                "product",
                "complaints",
                limit=8,
            )
        ],
        top_issues=[
            item.model_dump()
            for item in _read_eda_csv(
                EDA_DIR / "top_issue_distribution.csv",
                "issue",
                "complaints",
                limit=8,
            )
        ],
        yearly_counts=[
            item.model_dump()
            for item in _read_eda_csv(
                EDA_DIR / "yearly_complaint_trends.csv",
                "year",
                "complaints",
                limit=20,
            )
        ],
    )
