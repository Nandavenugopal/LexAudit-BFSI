import os
import json
import urllib.request
import urllib.error
from pathlib import Path

from sqlalchemy import create_engine, text

root = Path.cwd()
env_file = root / ".env"

for line in env_file.read_text(encoding="utf-8-sig").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    value = value.strip().strip('"').strip("'")
    os.environ.setdefault(key.strip(), value)

database_url = os.environ.get("DATABASE_URL")
if not database_url:
    raise RuntimeError("DATABASE_URL was not found in .env")

engine = create_engine(database_url, pool_pre_ping=True)

print("=" * 65)
print("LIVE DATABASE VERIFICATION")
print("=" * 65)

with engine.connect() as connection:
    result = connection.execute(text("""
        SELECT
            COUNT(*) AS total,
            COUNT(DISTINCT external_id) AS unique_ids,
            COUNT(*) FILTER (WHERE external_id IS NULL) AS null_ids,
            MIN(date_received) AS earliest_date,
            MAX(date_received) AS latest_date
        FROM complaints
    """)).mappings().one()

    print(f"Total complaints:       {result['total']:,}")
    print(f"Unique complaint IDs:   {result['unique_ids']:,}")
    print(f"Null complaint IDs:     {result['null_ids']:,}")
    print(f"Earliest received date: {result['earliest_date']}")
    print(f"Latest received date:   {result['latest_date']}")

    print("\nTop 10 complaint products:")
    products = connection.execute(text("""
        SELECT product, COUNT(*) AS total
        FROM complaints
        GROUP BY product
        ORDER BY total DESC
        LIMIT 10
    """)).all()

    for product, count in products:
        print(f"  {product or '(missing)'}: {count:,}")

engine.dispose()

print("\n" + "=" * 65)
print("APPLICATION ENDPOINT VERIFICATION")
print("=" * 65)

def check_url(label, url):
    print(f"\n{label}: {url}")
    try:
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read().decode("utf-8", errors="replace")
            print(f"HTTP status: {response.status}")
            print(body[:1200])
    except Exception as exc:
        print(f"CHECK FAILED: {type(exc).__name__}: {exc}")

check_url("Database health", "http://127.0.0.1:8000/api/health/database")
check_url("Complaint API", "http://127.0.0.1:8000/api/complaints/?limit=3")
check_url("Frontend", "http://127.0.0.1:5173")

print("\nVERIFICATION SCRIPT FINISHED")
