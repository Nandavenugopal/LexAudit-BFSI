import pandas as pd
import pytest

from ml.features import prepare_features, prepare_target
from ml.preprocessing import build_preprocessor


def sample_data():
    return pd.DataFrame({
        "date_received": ["2023-01-10", "2023-02-15", "2024-03-20"],
        "product": ["Credit card", None, "Mortgage"],
        "sub_product": ["General", "General", None],
        "issue": ["Billing", "Payment", "Loan"],
        "sub_issue": [None, "Late fee", "Other"],
        "company": ["Company A", "Company B", "Company C"],
        "state": ["CA", "NY", "TX"],
        "submitted_via": ["Web", "Phone", "Web"],
        "timely_response": ["Yes", "No", "Yes"],
        "complaint_id": [101, 102, 103],
        "zip_code": ["12345", "23456", "34567"],
        "tags": [None, None, None],
        "date_sent_to_company": ["2023-01-11", "2023-02-16", "2024-03-21"],
        "company_response_to_consumer": ["Closed", "Closed", "Closed"],
        "company_public_response": ["Response", "Response", "Response"],
    })


def test_target_mapping():
    target = prepare_target(sample_data())
    assert target.tolist() == [0, 1, 0]


def test_invalid_target_is_rejected():
    df = sample_data()
    df.loc[0, "timely_response"] = "Unknown"

    with pytest.raises(ValueError):
        prepare_target(df)


def test_features_exclude_target_and_leakage_fields():
    features = prepare_features(sample_data())

    assert "timely_response" not in features.columns
    assert "date_sent_to_company" not in features.columns
    assert "company_response_to_consumer" not in features.columns
    assert "company_public_response" not in features.columns
    assert "complaint_id" not in features.columns
    assert "zip_code" not in features.columns
    assert "tags" not in features.columns


def test_features_include_expected_prediction_fields():
    features = prepare_features(sample_data())

    expected = {
        "product", "sub_product", "issue", "sub_issue",
        "company", "state", "submitted_via",
        "received_year", "received_month"
    }

    assert set(features.columns) == expected
    assert features.loc[1, "product"] == "Unknown"
    assert features.loc[2, "sub_product"] == "Unknown"
    assert features["received_year"].tolist() == [2023, 2023, 2024]


def test_preprocessor_fits_and_transforms():
    features = prepare_features(sample_data())
    preprocessor = build_preprocessor()

    transformed = preprocessor.fit_transform(features)
    new_transformed = preprocessor.transform(features.iloc[[0]])

    assert transformed.shape[0] == 3
    assert new_transformed.shape[0] == 1
    assert transformed.shape[1] == new_transformed.shape[1]
