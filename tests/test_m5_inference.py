from ml.inference import predict_records

def test_inference_returns_valid_prediction():
    class FakePreprocessor:
        def transform(self, frame):
            return frame

    class FakeModel:
        def predict_proba(self, frame):
            return __import__("numpy").array([[0.8, 0.2] for _ in range(len(frame))], dtype=float)

    bundle = {
        "preprocessor": FakePreprocessor(),
        "model": FakeModel(),
        "calibrator": None,
        "threshold": 0.5,
    }

    record = {
        "product": "Credit card",
        "sub_product": "General-purpose credit card",
        "issue": "Billing dispute",
        "sub_issue": "Unknown",
        "company": "Example Bank",
        "state": "CA",
        "submitted_via": "Web",
        "date_received": "2025-01-15",
    }

    result = predict_records(record, bundle=bundle)

    assert len(result) == 1
    assert 0 <= result[0]["untimely_response_probability"] <= 1
    assert result[0]["predicted_outcome"] == "Likely timely response"
    assert "not a legal violation" in result[0]["interpretation"]
    assert result[0]["explanation_status"] == "unavailable"
    assert result[0]["top_factors"] == []
    assert "could not be calculated" in result[0]["explanation_message"]


def test_default_inference_uses_m5_v2_and_marks_score_uncalibrated():
    record = {
        "product": "Credit card",
        "issue": "Billing dispute",
        "company": "Example Bank",
        "state": "CA",
        "date_received": "2025-01-15",
    }

    result = predict_records(record)[0]

    assert result["model_version"] == "M5_V2"
    assert result["model_name"] == "LexAudit-BFSI M5 LightGBM V2"
    assert result["calibration_applied"] is False
    assert 0 <= result["untimely_response_probability"] <= 1
    assert result["explanation_status"] in {"available", "unavailable"}
    if result["explanation_status"] == "unavailable":
        assert result["top_factors"] == []

