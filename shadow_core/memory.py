from .database import connect, audit

def propose(content, category="general"):
    content = content.strip()
    if not content:
        raise ValueError("Memory cannot be empty.")
    with connect() as db:
        cur = db.execute("INSERT OR IGNORE INTO memory(category,content,approved) VALUES(?,?,0)",
                         (category.strip() or "general", content))
        created = cur.rowcount > 0
    audit("memory_proposed", content[:160])
    return created

def approve(memory_id):
    with connect() as db:
        cur = db.execute("UPDATE memory SET approved=1 WHERE id=?", (memory_id,))
    audit("memory_approved", str(memory_id))
    return cur.rowcount == 1

def search(term=""):
    with connect() as db:
        return db.execute(
            "SELECT id,category,content,created_at FROM memory WHERE approved=1 AND content LIKE ? ORDER BY id DESC LIMIT 50",
            (f"%{term}%",)
        ).fetchall()

def pending():
    with connect() as db:
        return db.execute("SELECT id,category,content FROM memory WHERE approved=0 ORDER BY id DESC").fetchall()
