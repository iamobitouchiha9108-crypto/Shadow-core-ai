"""Owner-controlled TRAIN MODE: dataset storage, document import, and data.jsonl export.

Note: Adding records provides retrieval context for SHADOW-CORE-AI and exports
training datasets (data.jsonl). It does NOT automatically retrain LLM weights.
"""

from pathlib import Path
import json
import re

from . import config
from .database import audit, db_session
from .language import detect_language
from .master_prompt import reject_modification


def _check_not_master_prompt(text: str, source_file: str = ""):
    if "master_prompt" in (source_file or "").lower().replace("-", "_"):
        reject_modification("TRAIN MODE cannot overwrite or target MASTER_PROMPT.")
    if "SHADOW-CORE-AI v3 — PROTECTED MASTER PROMPT" in (text or ""):
        reject_modification("Protected MASTER_PROMPT content cannot be modified via TRAIN MODE.")


def add_record(title: str, content: str, kind: str = "example",
               tags: str = "", source_file: str = "") -> dict:
    title = (title or "").strip()[:160]
    content = (content or "").strip()
    if not title or not content:
        raise ValueError("Both title and content are required.")
    _check_not_master_prompt(content, source_file)
    lang = detect_language(content)["code"]
    kind = kind if kind in ("document", "example", "qa", "instruction") else "example"
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO training_records(kind, title, content, language, tags, source_file) "
            "VALUES(?,?,?,?,?,?)",
            (kind, title, content[:50000], lang, (tags or "")[:200], (source_file or "")[:160]),
        )
        rid = cur.lastrowid
    audit("train_record_added", f"#{rid} [{kind}] {title}", actor="owner")
    return {
        "id": rid,
        "kind": kind,
        "title": title,
        "language": lang,
        "tags": tags,
        "source_file": source_file,
        "note": "Stored for retrieval context & data.jsonl export. Does not retrain model weights automatically.",
    }


def list_records(query: str = "", limit: int = 100) -> list[dict]:
    limit = max(1, min(int(limit), 500))
    with db_session() as db:
        if query:
            like = f"%{query}%"
            rows = db.execute(
                "SELECT id, kind, title, content, language, tags, source_file, created_at "
                "FROM training_records WHERE title LIKE ? OR content LIKE ? OR tags LIKE ? "
                "ORDER BY id DESC LIMIT ?",
                (like, like, like, limit),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT id, kind, title, content, language, tags, source_file, created_at "
                "FROM training_records ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def delete_record(record_id: int) -> bool:
    with db_session() as db:
        cur = db.execute("DELETE FROM training_records WHERE id=?", (int(record_id),))
    if cur.rowcount == 1:
        audit("train_record_deleted", f"#{record_id}", actor="owner")
    return cur.rowcount == 1


def relevant_records(query: str, limit: int = 4) -> list[dict]:
    words = [w.lower() for w in re.findall(r"[\w\u0900-\u097F\u0600-\u06FF]+", query or "") if len(w) >= 3][:12]
    if not words:
        return []
    rows = list_records("", limit=200)
    scored = []
    for r in rows:
        hay = f"{r['title']} {r['tags']} {r['content']}".lower()
        score = sum(1 for w in words if w in hay)
        if score > 0:
            scored.append((score, r))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [r for _, r in scored[:limit]]


def export_jsonl() -> dict:
    config.ensure_dirs()
    rows = list_records("", limit=5000)
    out_path = config.DATA_DIR / "data.jsonl"
    lines = []
    for r in reversed(rows):
        entry = {
            "id": r["id"],
            "kind": r["kind"],
            "title": r["title"],
            "content": r["content"],
            "language": r["language"],
            "tags": [t.strip() for t in (r["tags"] or "").split(",") if t.strip()],
            "source_file": r["source_file"],
            "created_at": r["created_at"],
        }
        lines.append(json.dumps(entry, ensure_ascii=False))
    content = "\n".join(lines) + ("\n" if lines else "")
    out_path.write_text(content, encoding="utf-8")
    audit("train_exported_jsonl", f"{len(lines)} records -> {out_path.name}", actor="owner")
    return {"path": str(out_path), "count": len(lines), "jsonl": content}


def import_jsonl(raw_jsonl: str) -> dict:
    added = 0
    errors = []
    for idx, line in enumerate((raw_jsonl or "").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            title = str(obj.get("title") or obj.get("prompt") or f"Imported #{idx}")
            content = str(obj.get("content") or obj.get("completion") or obj.get("response") or "")
            if not content:
                raise ValueError("Missing content/response field.")
            tags = obj.get("tags", "")
            if isinstance(tags, list):
                tags = ", ".join(str(t) for t in tags)
            add_record(title, content, kind=str(obj.get("kind", "example")), tags=str(tags), source_file="data.jsonl")
            added += 1
        except Exception as exc:
            errors.append(f"Line {idx}: {exc}")
    return {"added": added, "errors": errors[:20]}


def train_status() -> dict:
    rows = list_records("", limit=1000)
    by_kind = {}
    by_lang = {}
    for r in rows:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        by_lang[r["language"]] = by_lang.get(r["language"], 0) + 1
    jsonl_path = config.DATA_DIR / "data.jsonl"
    return {
        "total_records": len(rows),
        "by_kind": by_kind,
        "by_language": by_lang,
        "data_jsonl_exists": jsonl_path.exists(),
        "data_jsonl_path": str(jsonl_path),
        "master_prompt_protected": True,
        "retraining_disclaimer": "Adding records expands SHADOW's local retrieval context and data.jsonl dataset. It does not automatically fine-tune or retrain an underlying LLM.",
    }
