"""Persistent Task & Reminder manager for SHADOW-CORE-AI v3.5.0."""

from .database import audit, db_session


def add_task(title: str, priority: str = "normal", due_note: str = "") -> dict:
    cleaned = (title or "").strip()[:240]
    if not cleaned:
        raise ValueError("Task title cannot be empty.")
    prio = priority.lower() if priority and priority.lower() in ("low", "normal", "high", "urgent") else "normal"
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO tasks(title, priority, due_note, done) VALUES(?,?,?,0)",
            (cleaned, prio, (due_note or "")[:80]),
        )
        tid = cur.lastrowid
        row = db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    audit("task_added", f"#{tid} [{prio}] {cleaned[:80]}", actor="owner")
    return dict(row)


def list_tasks(include_done: bool = False, limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit), 200))
    with db_session() as db:
        if include_done:
            rows = db.execute("SELECT * FROM tasks ORDER BY done ASC, id DESC LIMIT ?", (limit,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM tasks WHERE done=0 ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["done"] = bool(d["done"])
        out.append(d)
    return out


def complete_task(task_id: int, done: bool = True) -> bool:
    with db_session() as db:
        cur = db.execute("UPDATE tasks SET done=? WHERE id=?", (1 if done else 0, int(task_id)))
    if cur.rowcount == 1:
        audit("task_updated", f"#{task_id} done={done}", actor="owner")
    return cur.rowcount == 1


def delete_task(task_id: int) -> bool:
    with db_session() as db:
        cur = db.execute("DELETE FROM tasks WHERE id=?", (int(task_id),))
    if cur.rowcount == 1:
        audit("task_deleted", f"#{task_id}", actor="owner")
    return cur.rowcount == 1
