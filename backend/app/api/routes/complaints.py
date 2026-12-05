from datetime import date
from pathlib import Path
import csv
import json
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, text
from sqlalchemy.orm import Session, load_only
from sqlalchemy.sql.elements import ColumnElement

from app.core.security import require_analyst
from app.db.session import get_db
from app.models.entities import Complaint
from app.schemas.complaint import (
    ComplaintDetailResponse,
    ComplaintFilterOptions,
    ComplaintOverviewStats,
    ComplaintResponse,
    ComplaintSearchResponse,
    DistributionItem,
)

router = APIRouter(prefix="/historical/complaints", tags=["Historical CFPB Complaints"])

PROJECT_ROOT = Path(__file__).resolve().parents[4]
EDA_DIR = PROJECT_ROOT / "docs/eda"
logger = logging.getLogger(__name__)

SORT_COLUMNS = {
    "id": Complaint.id,
    "date_received": Complaint.date_received,
    "product": Complaint.product,
    "issue": Complaint.issue,
    "company": Complaint.company,
    "state": Complaint.state,
}


def _complaint_search_filter(term: str) -> ColumnElement[bool]:
    if term.isdigit():
        numeric_id = int(term)
        return (Complaint.id == numeric_id) | (Complaint.external_id == term)

    pattern = f"%{term}%"
    return (
        (Complaint.external_id == term)
        | Complaint.product.ilike(pattern)
        | Complaint.issue.ilike(pattern)
        | Complaint.company.ilike(pattern)
        | Complaint.state.ilike(pattern)
    )


def _approx_complaint_count(db: Session) -> int:
    row = db.execute(
        text("SELECT reltuples::bigint FROM pg_class WHERE relname = 'complaints'")
    ).scalar()
    return int(row) if row and row > 0 else 0


def _verified_dataset_count() -> int | None:
    summary_path = EDA_DIR / "eda_summary.json"
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.warning("Verified EDA summary is missing: %s", summary_path)
        return None
    except (OSError, json.JSONDecodeError):
        logger.exception("Could not read the verified EDA summary: %s", summary_path)
        return None

    dataset = summary.get("dataset")
    if not isinstance(dataset, dict):
        logger.warning("EDA summary has no dataset metadata: %s", summary_path)
        return None

    total_records = dataset.get("total_records")
    unique_ids = dataset.get("unique_complaint_ids")
    duplicate_rows = dataset.get("duplicate_id_rows")
    if (
        isinstance(total_records, int)
        and isinstance(unique_ids, int)
        and isinstance(duplicate_rows, int)
        and total_records > 0
        and total_records == unique_ids
        and duplicate_rows == 0
    ):
        return unique_ids

    logger.warning("EDA summary does not contain a verified unique complaint total.")
    return None


def _read_eda_csv(path: Path, label_col: str, count_col: str, limit: int = 8) -> list[DistributionItem]:
    if not path.is_file():
        return []
    items: list[DistributionItem] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            label = (row.get(label_col) or "").strip()
            raw_count = (row.get(count_col) or "").strip()
            if not label or not raw_count:
                continue
            try:
                items.append(DistributionItem(label=label, count=int(float(raw_count))))
            except ValueError:
                continue
            if len(items) >= limit:
                break
    return items


@router.get("/stats", response_model=ComplaintOverviewStats)
def get_complaint_stats(
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> ComplaintOverviewStats:
    """Return historical CFPB counts and verified dataset distributions."""
    total = _verified_dataset_count()
    if total is None:
        total = db.query(func.count(Complaint.id)).scalar() or 0
        stats_source = "Historical CFPB data · Exact PostgreSQL complaint row count"
    else:
        stats_source = "Historical CFPB data · Verified CFPB EDA dataset summary"

    min_max = db.query(
        func.min(Complaint.date_received),
        func.max(Complaint.date_received),
    ).first()
    min_date = str(min_max[0]) if min_max and min_max[0] else None
    max_date = str(min_max[1]) if min_max and min_max[1] else None

    top_products = _read_eda_csv(EDA_DIR / "product_distribution.csv", "product", "complaints", limit=8)
    top_issues = _read_eda_csv(EDA_DIR / "top_issue_distribution.csv", "issue", "complaints", limit=8)
    yearly_counts = _read_eda_csv(EDA_DIR / "yearly_complaint_trends.csv", "year", "complaints", limit=20)

    return ComplaintOverviewStats(
        total_complaints=total,
        total_is_exact=True,
        min_date=min_date,
        max_date=max_date,
        top_products=top_products,
        top_issues=top_issues,
        yearly_counts=yearly_counts,
        stats_source=stats_source,
    )


@router.get("/filters", response_model=ComplaintFilterOptions)
def get_filter_options(identity=Depends(require_analyst)) -> ComplaintFilterOptions:
    """Return available filter values from verified dataset distributions."""
    products = [item.label for item in _read_eda_csv(EDA_DIR / "product_distribution.csv", "product", "complaint_count", limit=30)]
    states = [
        "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA",
        "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
        "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY",
        "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX",
        "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR",
    ]
    return ComplaintFilterOptions(products=products, states=states)


@router.get("/search", response_model=ComplaintSearchResponse)
def search_complaints(
    q: str | None = Query(default=None, max_length=200),
    product: str | None = Query(default=None, max_length=255),
    issue: str | None = Query(default=None, max_length=500),
    company: str | None = Query(default=None, max_length=500),
    state: str | None = Query(default=None, max_length=20),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    sort_by: Literal["id", "date_received", "product", "issue", "company", "state"] = Query(default="date_received"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
) -> ComplaintSearchResponse:
    query = db.query(Complaint).options(load_only(
        Complaint.id,
        Complaint.external_id,
        Complaint.date_received,
        Complaint.product,
        Complaint.issue,
        Complaint.company,
        Complaint.state,
        Complaint.created_at,
    ))
    has_filters = False

    if product and product.strip():
        has_filters = True
        term = product.strip()
        query = query.filter(Complaint.product.ilike(f"%{term}%"))

    if state and state.strip():
        has_filters = True
        query = query.filter(Complaint.state == state.strip().upper())

    if issue and issue.strip():
        has_filters = True
        query = query.filter(Complaint.issue.ilike(f"%{issue.strip()}%"))

    if company and company.strip():
        has_filters = True
        query = query.filter(Complaint.company.ilike(f"%{company.strip()}%"))

    if date_from is not None:
        has_filters = True
        query = query.filter(Complaint.date_received >= date_from)

    if date_to is not None:
        has_filters = True
        query = query.filter(Complaint.date_received <= date_to)

    if q and q.strip():
        has_filters = True
        term = q.strip()
        query = query.filter(_complaint_search_filter(term))

    sort_col = SORT_COLUMNS[sort_by]
    order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()
    secondary = Complaint.id.desc() if sort_dir == "desc" else Complaint.id.asc()

    items = query.order_by(order_expr, secondary).offset(skip).limit(limit).all()

    if not has_filters:
        approx = _approx_complaint_count(db)
        total = approx if approx > 0 else len(items)
        total_is_exact = approx == 0
    else:
        total = query.order_by(None).with_entities(func.count(Complaint.id)).scalar() or 0
        total_is_exact = True

    return ComplaintSearchResponse(
        items=items,
        total=total,
        total_is_exact=total_is_exact,
        skip=skip,
        limit=limit,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )


@router.get("/", response_model=list[ComplaintResponse])
def list_complaints(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
):
    return (
        db.query(Complaint).options(load_only(
            Complaint.id,
            Complaint.external_id,
            Complaint.date_received,
            Complaint.product,
            Complaint.issue,
            Complaint.company,
            Complaint.state,
            Complaint.created_at,
        ))
        .order_by(Complaint.id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{complaint_id}", response_model=ComplaintDetailResponse)
def get_complaint(
    complaint_id: int,
    identity=Depends(require_analyst),
    db: Session = Depends(get_db),
):
    complaint = db.query(Complaint).filter(
        Complaint.id == complaint_id
    ).first()

    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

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
