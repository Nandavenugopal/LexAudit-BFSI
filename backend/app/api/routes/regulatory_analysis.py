import logging
from fastapi import APIRouter, Depends, HTTPException

from app.core.security import require_analyst
from app.schemas.regulatory_analysis import (
    AnalysisProviderStatus,
    RegulatorySearchRequest,
    RegulatorySearchResponse,
)
from app.services.regulatory_analysis import (
    get_analysis_provider_status,
    get_retrieval_service,
    run_retrieval_only,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/regulatory",
    tags=["Regulatory Analysis"],
)


@router.get(
    "/provider-status",
    response_model=AnalysisProviderStatus,
)
def analysis_provider_status(
    identity=Depends(require_analyst),
):
    return get_analysis_provider_status()


@router.post(
    "/search",
    response_model=RegulatorySearchResponse,
)
def search_regulations(
    request: RegulatorySearchRequest,
    identity=Depends(require_analyst),
):
    try:
        return run_retrieval_only(
            request.query,
            get_retrieval_service(),
            top_k=request.top_k,
        )
    except (RuntimeError, FileNotFoundError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        logger.exception("Regulatory retrieval returned invalid source data")
        raise HTTPException(
            status_code=502,
            detail="Regulatory retrieval failed source validation.",
        ) from exc
    except Exception as exc:
        logger.exception("Regulatory retrieval failed")
        raise HTTPException(
            status_code=502,
            detail="Regulatory retrieval failed. Check server logs.",
        ) from exc
