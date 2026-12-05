import pandas as pd

TARGET_COLUMN = "timely_response"

FEATURE_COLUMNS = [
    "product",
    "sub_product",
    "issue",
    "sub_issue",
    "company",
    "state",
    "submitted_via",
]

EXCLUDED_COLUMNS = [
    "complaint_id",
    "zip_code",
    "tags",
    "date_sent_to_company",
    "company_response_to_consumer",
    "company_public_response",
    "timely_response",
]

def prepare_features(df):
    df = df.copy()

    df["date_received"] = pd.to_datetime(
        df["date_received"], errors="coerce"
    )

    df["received_year"] = df["date_received"].dt.year
    df["received_month"] = df["date_received"].dt.month

    for col in FEATURE_COLUMNS:
        if col not in df.columns:
            df[col] = "Unknown"
        df[col] = df[col].fillna("Unknown").astype(str)

    return df[FEATURE_COLUMNS + ["received_year", "received_month"]]

def prepare_target(df):
    mapping = {"Yes": 0, "No": 1}
    target = df[TARGET_COLUMN].astype(str).str.strip().map(mapping)

    if target.isna().any():
        raise ValueError("Unexpected or missing timely_response target values.")

    return target.astype("int8")
