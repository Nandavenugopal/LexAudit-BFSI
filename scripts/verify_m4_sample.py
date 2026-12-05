import pandas as pd

path = "data/processed/m4/m4_sample.parquet"
df = pd.read_parquet(path)

df["date_received"] = pd.to_datetime(df["date_received"])

splits = {
    "TRAIN": df[df["date_received"] <= "2023-12-31"],
    "VALIDATION": df[
        (df["date_received"] >= "2024-01-01") &
        (df["date_received"] <= "2024-12-31")
    ],
    "TEST": df[
        (df["date_received"] >= "2025-01-01") &
        (df["date_received"] <= "2025-12-31")
    ],
}

print("\n========== M4 SAMPLE VERIFICATION ==========")

for name, part in splits.items():
    counts = part["timely_response"].value_counts()
    total = len(part)
    untimely = int(counts.get("No", 0))
    timely = int(counts.get("Yes", 0))

    print(f"\n{name}")
    print("Records:", total)
    print("Untimely (No):", untimely)
    print("Timely (Yes):", timely)
    print("Untimely percentage:", round(100 * untimely / total, 4) if total else 0)

    if total == 0 or untimely == 0 or timely == 0:
        raise SystemExit(f"ERROR: {name} does not contain both target classes.")

print("\nSample verification passed.")
print("Training has NOT started yet.")
