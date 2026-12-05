from functools import lru_cache
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.features import prepare_features

logger = logging.getLogger(__name__)

MODEL_PATH = (
    Path(__file__).resolve().parents[1]
    / "artifacts/models/lexaudit_m5_lightgbm_v2.joblib"
)

TRIAGE_THRESHOLD = 0.03

ORIGINAL_FEATURE_NAMES = (
    "product",
    "sub_product",
    "issue",
    "sub_issue",
    "company",
    "state",
    "submitted_via",
    "received_year",
    "received_month",
)


@lru_cache(maxsize=1)
def load_model(path: Path = MODEL_PATH) -> dict[str, Any]:
    if not Path(path).exists():
        raise FileNotFoundError(f"M5 model bundle not found: {path}")
    bundle = joblib.load(path)
    if not isinstance(bundle, dict):
        raise TypeError(f"M5 model bundle has an unexpected format: {path}")
    return bundle


@lru_cache(maxsize=2)
def _get_tree_explainer(model_id: int, model: Any):
    import shap

    return shap.TreeExplainer(
        model,
        feature_perturbation="tree_path_dependent",
        model_output="raw",
    )


def _original_feature(encoded_name: str) -> str:
    for name in ORIGINAL_FEATURE_NAMES:
        if encoded_name.startswith(f"categorical__{name}_"):
            return name
        if encoded_name == f"numeric__{name}":
            return name
    return "other"


def _compute_shap_factors(
    bundle: dict[str, Any],
    features_df: pd.DataFrame,
    transformed: Any,
    top_n: int = 5,
) -> tuple[list[list[dict[str, Any]]], bool]:
    empty_factors = [[] for _ in range(len(features_df))]
    try:
        from scipy import sparse

        preprocessor = bundle["preprocessor"]
        model = bundle["model"]
        if not hasattr(preprocessor, "get_feature_names_out"):
            return empty_factors, False

        explainer = _get_tree_explainer(id(model), model)
        dense = transformed.toarray() if sparse.issparse(transformed) else np.asarray(transformed)
        raw_values = explainer.shap_values(dense, check_additivity=False)
        if isinstance(raw_values, list):
            values = np.asarray(raw_values[1])
        else:
            values = np.asarray(raw_values)
            if values.ndim == 3:
                values = values[:, :, 1]

        encoded_names = list(preprocessor.get_feature_names_out())
        if values.shape != (len(features_df), len(encoded_names)):
            raise ValueError(
                "TreeSHAP output shape does not match the transformed feature matrix."
            )

        grouped_indices: dict[str, list[int]] = {}
        for idx, enc_name in enumerate(encoded_names):
            orig = _original_feature(enc_name)
            grouped_indices.setdefault(orig, []).append(idx)

        explanations: list[list[dict[str, Any]]] = []
        for row_idx in range(len(features_df)):
            row_shap = values[row_idx]
            factors = []
            for orig_name, indices in grouped_indices.items():
                if orig_name == "other":
                    continue
                total_shap = float(np.sum(row_shap[indices]))
                raw_val = features_df.iloc[row_idx].get(orig_name, "Unknown")
                factors.append({
                    "feature": orig_name,
                    "value": str(raw_val) if pd.notna(raw_val) else "Unknown",
                    "shap_value": round(total_shap, 5),
                    "direction": "increases_risk" if total_shap >= 0 else "decreases_risk",
                })
            factors.sort(key=lambda item: abs(item["shap_value"]), reverse=True)
            explanations.append(factors[:top_n])
        if not any(explanations):
            raise ValueError("TreeSHAP returned no supported complaint-feature contributions.")
        return explanations, True
    except Exception:
        logger.exception("M5 V2 TreeSHAP explanation failed")
        return empty_factors, False


def predict_records(
    records,
    bundle=None,
    operating_mode: str = "balanced_f1",
    include_explanations: bool = True,
):
    """
    Predict historical untimely-response risk for complaint records.
    Input must contain the M4 feature fields and date_received.
    """
    if isinstance(records, dict):
        records = [records]

    frame = pd.DataFrame(records)
    bundle = load_model() if bundle is None else bundle

    features = prepare_features(frame)
    transformed = bundle["preprocessor"].transform(features)
    probabilities = bundle["model"].predict_proba(transformed)[:, 1]

    calibrator = bundle.get("calibrator")
    if calibrator is not None:
        eps = 1e-7
        logits = np.log(
            np.clip(probabilities, eps, 1 - eps)
            / (1 - np.clip(probabilities, eps, 1 - eps))
        ).reshape(-1, 1)
        probabilities = calibrator.predict_proba(logits)[:, 1]

    default_threshold = float(bundle["threshold"])
    if operating_mode == "high_recall_triage":
        threshold = TRIAGE_THRESHOLD
    else:
        threshold = default_threshold

    if include_explanations:
        shap_factors, explanation_available = _compute_shap_factors(
            bundle, features, transformed
        )
    else:
        shap_factors = [[] for _ in range(len(features))]
        explanation_available = False

    return [
        {
            "untimely_response_probability": float(probability),
            "predicted_outcome": (
                "Potentially untimely response"
                if probability >= threshold
                else "Likely timely response"
            ),
            "threshold": threshold,
            "operating_mode": operating_mode,
            "model_name": bundle.get(
                "model_name", "LexAudit-BFSI M5 LightGBM V2"
            ),
            "model_version": bundle.get("model_version", "unknown"),
            "calibration_applied": bool(
                bundle.get("calibration_applied", calibrator is not None)
            ),
            "top_factors": shap_factors[idx],
            "explanation_method": (
                "TreeSHAP (raw LightGBM output)"
                if explanation_available
                else None
            ),
            "explanation_status": (
                "available" if explanation_available else "unavailable"
            ),
            "explanation_message": (
                "Contributions are grouped by original complaint field and explain "
                "the raw model output, not probability points or causation."
                if explanation_available
                else "TreeSHAP could not be calculated; no feature contributions are available."
            ),
            "model_limitations": [
                "This is an uncalibrated estimate of historical CFPB response timeliness.",
                "The estimate is not evidence of fraud, misconduct, or a legal violation.",
            ],
            "interpretation": (
                "Historical outcome risk estimate; not a legal violation finding."
            ),
        }
        for idx, probability in enumerate(probabilities)
    ]
