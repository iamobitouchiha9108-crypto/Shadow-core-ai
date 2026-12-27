"""Long-term controlled memory store with owner approval workflow."""

from .database import audit, db_session


def propose(content: str, category: str = "general", source: str = "owner") -> bool:
    content = (content or "").strip()
    if not content:
        raise ValueError("Memory cannot be empty.")
    category = (category or "general").strip()[:40] or "general"
    with db_session() as db:
        cur = db.execute(
            "INSERT OR IGNORE INTO memory(category,content,approved,source) VALUES(?,?,0,?)",
            (category, content[:2000], source[:40]),
        )
        created = cur.rowcount > 0
    if created:
        audit("memory_proposed", content[:160], actor=source)
    return created


def approve(memory_id: int) -> bool:
    with db_session() as db:
        cur = db.execute(
            "UPDATE memory SET approved=1, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (int(memory_id),),
        )
    if cur.rowcount == 1:
        audit("memory_approved", str(memory_id), actor="owner")
    return cur.rowcount == 1


def delete_memory(memory_id: int) -> bool:
    with db_session() as db:
        cur = db.execute("DELETE FROM memory WHERE id=?", (int(memory_id),))
    if cur.rowcount == 1:
        audit("memory_deleted", str(memory_id), actor="owner")
    return cur.rowcount == 1


def search(term: str = "", limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit), 200))
    with db_session() as db:
        rows = db.execute(
            "SELECT id, category, content, source, created_at, updated_at "
            "FROM memory WHERE approved=1 AND (content LIKE ? OR category LIKE ?) "
            "ORDER BY id DESC LIMIT ?",
            (f"%{term}%", f"%{term}%", limit),
        ).fetchall()
    return [dict(r) for r in rows]


def pending() -> list[dict]:
    with db_session() as db:
        rows = db.execute(
            "SELECT id, category, content, source, created_at "
            "FROM memory WHERE approved=0 ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def relevant_memories(query: str, limit: int = 5) -> list[dict]:
    words = [w.lower() for w in (query or "").split() if len(w) >= 3][:12]
    all_rows = search("", limit=100)
    if not words:
        return all_rows[:limit]
    scored = []
    for row in all_rows:
        hay = f"{row['category']} {row['content']}".lower()
        score = sum(1 for w in words if w in hay)
        if score > 0:
            scored.append((score, row))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [r for _, r in scored[:limit]]


def export_memories() -> list[dict]:
    with db_session() as db:
        rows = db.execute("SELECT id, category, content, approved, source, created_at FROM memory ORDER BY id").fetchall()
    return [dict(r) for r in rows]
