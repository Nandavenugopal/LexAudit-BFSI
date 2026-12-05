import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    classification_report,
    ConfusionMatrixDisplay,
)

def evaluate_model(name, model, X, y, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    probabilities = model.predict_proba(X)[:, 1]
    predictions = (probabilities >= 0.5).astype(int)

    results = {
        "model": name,
        "records": int(len(y)),
        "untimely_records": int(sum(y)),
        "untimely_rate_percent": round(float(sum(y) / len(y) * 100), 6),
        "precision": float(precision_score(y, predictions, zero_division=0)),
        "recall": float(recall_score(y, predictions, zero_division=0)),
        "f1": float(f1_score(y, predictions, zero_division=0)),
        "pr_auc": float(average_precision_score(y, probabilities)),
        "roc_auc": float(roc_auc_score(y, probabilities)),
        "brier_score": float(brier_score_loss(y, probabilities)),
        "confusion_matrix": confusion_matrix(y, predictions).tolist(),
        "classification_report": classification_report(
            y, predictions, zero_division=0, output_dict=True
        ),
    }

    safe_name = name.lower().replace(" ", "_")

    with open(output_dir / f"{safe_name}_metrics.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    display = ConfusionMatrixDisplay(
        confusion_matrix=confusion_matrix(y, predictions),
        display_labels=["Timely", "Untimely"]
    )
    display.plot(values_format="d")
    plt.title(f"{name} - Confusion Matrix")
    plt.tight_layout()
    plt.savefig(output_dir / f"{safe_name}_confusion_matrix.png", dpi=160)
    plt.close()

    return results
