import csv
from pathlib import Path

folder = Path("data/raw/cfpb_archive/august_2026")
files = list(folder.rglob("*.csv"))

if not files:
    print("NO CSV FILE FOUND. Extracted files:")
    for p in folder.rglob("*"):
        if p.is_file():
            print(p)
    raise SystemExit(1)

for file in files:
    print("\nFILE:", file)
    with file.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        print("\nACTUAL COLUMNS:")
        print(reader.fieldnames)
        print("\nFIRST 3 RECORDS:")
        for i, row in enumerate(reader):
            print(row)
            if i == 2:
                break
