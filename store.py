"""SQLite storage: documents, chunks, chat memory, approvals, feedback, audit."""
import json
import sqlite3
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
    id INTEGER PRIMARY KEY, title TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS chunks(
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER, text TEXT NOT NULL, embedding TEXT);
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY, conversation_id TEXT, role TEXT, content TEXT);
CREATE TABLE IF NOT EXISTS approvals(
    id INTEGER PRIMARY KEY, document_id INTEGER, title TEXT,
    status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS feedback(
    id INTEGER PRIMARY KEY, rating INTEGER, question TEXT);
CREATE TABLE IF NOT EXISTS audit(
    id INTEGER PRIMARY KEY, action TEXT, detail TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""


@contextmanager
def db():
    """Open a connection, commit on success, roll back on error, always close."""
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(SCHEMA)
        with conn:
            yield conn
    finally:
        conn.close()


def query(sql, args=()):
    with db() as conn:
        return [dict(row) for row in conn.execute(sql, args).fetchall()]


def execute(sql, args=()):
    with db() as conn:
        return conn.execute(sql, args).lastrowid


def audit(action, **detail):
    execute("INSERT INTO audit(action, detail) VALUES (?, ?)", (action, json.dumps(detail)))


def history(conversation_id):
    rows = query("SELECT role, content FROM messages WHERE conversation_id=? "
                 "ORDER BY id DESC LIMIT ?", (conversation_id, config.MEMORY_TURNS * 2))
    return rows[::-1]


def save_turn(conversation_id, question, answer):
    with db() as conn:
        conn.executemany(
            "INSERT INTO messages(conversation_id, role, content) VALUES (?, ?, ?)",
            [(conversation_id, "user", question), (conversation_id, "assistant", answer)])


def request_delete(document_id):
    """Human-in-the-loop: deleting only creates a request."""
    with db() as conn:
        doc = conn.execute("SELECT title FROM documents WHERE id=?", (document_id,)).fetchone()
        pending = conn.execute("SELECT 1 FROM approvals WHERE document_id=? AND status='pending'",
                               (document_id,)).fetchone()
        if not doc or pending:
            return False
        conn.execute("INSERT INTO approvals(document_id, title) VALUES (?, ?)",
                     (document_id, doc["title"]))
    audit("delete_requested", document_id=document_id)
    return True


def decide(approval_id, approve):
    """Apply a decision once. Approving really deletes the document and its chunks."""
    status = "approved" if approve else "rejected"
    with db() as conn:
        changed = conn.execute("UPDATE approvals SET status=? WHERE id=? AND status='pending'",
                               (status, approval_id)).rowcount
        if not changed:
            return False
        if approve:
            conn.execute("DELETE FROM documents WHERE id = "
                         "(SELECT document_id FROM approvals WHERE id=?)", (approval_id,))
    audit("delete_" + status, approval_id=approval_id)
    return True
