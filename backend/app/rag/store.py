from __future__ import annotations

import threading
from typing import Any

import lancedb
import pyarrow as pa

from app.config import get_settings

TABLE = "knowledge"
EMBED_DIM = 1536  # text-embedding-3-small

SCHEMA = pa.schema(
    [
        pa.field("id", pa.string()),
        pa.field("text", pa.string()),
        pa.field("vector", pa.list_(pa.float32(), EMBED_DIM)),
        pa.field("source", pa.string()),
        pa.field("source_type", pa.string()),
        pa.field("url", pa.string()),
        pa.field("created_at", pa.string()),
    ]
)

_lock = threading.Lock()


def _db():
    return lancedb.connect(str(get_settings().lancedb_dir))


def get_table():
    db = _db()
    with _lock:
        if TABLE in db.table_names():
            return db.open_table(TABLE)
        return db.create_table(TABLE, schema=SCHEMA)


def _escape(value: str) -> str:
    return value.replace("'", "''")


def replace_source(source: str, rows: list[dict[str, Any]]) -> int:
    """Delete old chunks for `source`, then insert `rows`."""
    table = get_table()
    with _lock:
        table.delete(f"source = '{_escape(source)}'")
        if rows:
            table.add(rows)
    return len(rows)


def search(vector: list[float], k: int = 5) -> list[dict[str, Any]]:
    table = get_table()
    if table.count_rows() == 0:
        return []
    hits = table.search(vector).metric("cosine").limit(k).to_list()
    out = []
    for h in hits:
        # cosine distance -> similarity
        score = 1.0 - float(h.get("_distance", 1.0))
        out.append(
            {
                "text": h["text"],
                "source": h["source"],
                "source_type": h["source_type"],
                "url": h.get("url", ""),
                "score": round(score, 4),
            }
        )
    return out


def stats() -> dict[str, Any]:
    table = get_table()
    n = table.count_rows()
    sources: dict[str, dict[str, Any]] = {}
    if n:
        df = table.to_arrow().select(["source", "source_type"]).to_pylist()
        for r in df:
            s = sources.setdefault(r["source"], {"source": r["source"], "source_type": r["source_type"], "chunks": 0})
            s["chunks"] += 1
    return {"chunks": n, "sources": sorted(sources.values(), key=lambda x: x["source"])}
