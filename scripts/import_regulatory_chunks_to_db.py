import json
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import settings
from app.models import RegulatoryDocument, RegulatoryChunk

SOURCE = ROOT / "data/regulatory/processed/ecfr_regulatory_chunks.jsonl"

def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Regulatory chunk file not found: {SOURCE}")

    engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, autoflush=False)
    db = Session()

    try:
        records = []
        with SOURCE.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                item = json.loads(line)
                if not item.get("chunk_id") or not item.get("content"):
                    raise ValueError(f"Invalid chunk at line {line_number}")
                records.append(item)

        documents = {}
        for item in records:
            key = (
                str(item.get("part_number") or ""),
                str(item.get("snapshot_date") or ""),
            )
            if key not in documents:
                documents[key] = db.query(RegulatoryDocument).filter_by(
                    part_number=key[0],
                    snapshot_date=key[1],
                ).first()

                if documents[key] is None:
                    document = RegulatoryDocument(
                        title_number=str(item.get("title_number") or "12"),
                        part_number=key[0],
                        regulation_name=item.get("regulation_name"),
                        snapshot_date=key[1],
                        source_url=item.get("source_url"),
                        source_sha256=item.get("source_sha256"),
                    )
                    db.add(document)
                    db.flush()
                    documents[key] = document

        inserted = 0
        updated = 0

        for item in records:
            existing = db.get(RegulatoryChunk, item["chunk_id"])
            key = (
                str(item.get("part_number") or ""),
                str(item.get("snapshot_date") or ""),
            )
            values = {
                "document_id": documents[key].id,
                "cfr_citation": item.get("cfr_citation"),
                "section_heading": item.get("section_heading"),
                "content": item["content"],
                "source_url": item.get("source_url"),
                "snapshot_date": item.get("snapshot_date"),
                "effective_date": item.get("effective_date"),
                "metadata_json": item,
            }

            if existing is None:
                db.add(RegulatoryChunk(
                    chunk_id=item["chunk_id"],
                    **values,
                ))
                inserted += 1
            else:
                for field, value in values.items():
                    setattr(existing, field, value)
                updated += 1

        db.commit()

        total = db.query(RegulatoryChunk).count()
        document_count = db.query(RegulatoryDocument).count()

        print("REGULATORY DATABASE IMPORT COMPLETE")
        print(f"Source records: {len(records)}")
        print(f"Inserted chunks: {inserted}")
        print(f"Updated chunks: {updated}")
        print(f"Database chunks: {total}")
        print(f"Regulatory documents: {document_count}")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    main()
