"""
api.py — Secure Notes backend
Runs on port 8200 (internal, proxied by Nginx)

Endpoints
---------
  POST /api/note          store an encrypted note blob
  GET  /api/note/{id}     retrieve + immediately burn
  GET  /health            liveness check

Privacy model
-------------
  Server stores ONLY: note_id, ciphertext (opaque blob), expiry timestamp.
  Server NEVER sees: the decryption key (lives in URL fragment, never in HTTP).
  Server NEVER logs: IP addresses, user agents, or note content.
  On first GET: note is deleted before the response is returned.
  On startup + every hour: expired notes are purged.
"""

import asyncio
import logging
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

# ── Config ────────────────────────────────────────────────────────────────────

DB_PATH          = os.environ.get("NOTE_DB_PATH", "/opt/secure-notes/notes.db")
ALLOWED_ORIGIN   = os.environ.get("ALLOWED_ORIGIN", "https://your-domain.com")
MAX_NOTE_BYTES   = 100_000   # 100 KB max ciphertext
MAX_EXPIRY_H     = 7 * 24   # 7 days maximum
DEFAULT_EXPIRY_H = 24

# Suppress all request-level logging — do not write note IDs or paths to disk
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

# ── Database ──────────────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id         TEXT PRIMARY KEY,
    ciphertext TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expiry ON notes(expires_at);
"""

def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with _conn() as conn:
        conn.executescript(SCHEMA)

def purge_expired() -> int:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        cur = conn.execute("DELETE FROM notes WHERE expires_at < ?", (now,))
        return cur.rowcount

def store_note(ciphertext: str, expires_at: str) -> str:
    note_id = secrets.token_urlsafe(16)
    with _conn() as conn:
        conn.execute(
            "INSERT INTO notes(id, ciphertext, expires_at) VALUES(?,?,?)",
            (note_id, ciphertext, expires_at),
        )
    return note_id

def fetch_and_burn(note_id: str) -> str | None:
    """Return ciphertext and delete atomically. Returns None if not found/expired."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT ciphertext, expires_at FROM notes WHERE id=?", (note_id,)
        ).fetchone()
        if row is None:
            return None
        # Delete BEFORE returning — note is burned even if caller errors after this
        conn.execute("DELETE FROM notes WHERE id=?", (note_id,))
        expires = datetime.fromisoformat(row["expires_at"])
        if expires < datetime.now(timezone.utc):
            return None
        return row["ciphertext"]

# ── Background purge ──────────────────────────────────────────────────────────

async def _purge_loop() -> None:
    while True:
        await asyncio.sleep(3600)
        purge_expired()

# ── App lifecycle ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    purge_expired()
    task = asyncio.create_task(_purge_loop())
    yield
    task.cancel()

app = FastAPI(
    title="Secure Notes API",
    docs_url=None,   # no swagger UI in production
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[ALLOWED_ORIGIN],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# ── Models ────────────────────────────────────────────────────────────────────

class CreateNoteRequest(BaseModel):
    ciphertext: str = Field(..., min_length=1)
    expires_hours: int = Field(default=DEFAULT_EXPIRY_H, ge=1, le=MAX_EXPIRY_H)

    @field_validator("ciphertext")
    @classmethod
    def check_size(cls, v: str) -> str:
        if len(v.encode()) > MAX_NOTE_BYTES:
            raise ValueError("Note too large (max 100 KB)")
        return v

# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/api/note", status_code=201)
async def create_note(body: CreateNoteRequest, request: Request):
    # Deliberately do NOT log request.client.host — no IP stored anywhere
    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=body.expires_hours)
    ).isoformat()
    note_id = store_note(body.ciphertext, expires_at)
    return {"id": note_id}


@app.get("/api/note/{note_id}")
async def get_note(note_id: str):
    if not note_id.replace("-", "").replace("_", "").isalnum() or len(note_id) > 64:
        raise HTTPException(status_code=404, detail="not found")
    ciphertext = fetch_and_burn(note_id)
    if ciphertext is None:
        raise HTTPException(status_code=404, detail="not found")
    return {"ciphertext": ciphertext}


@app.get("/health")
async def health():
    return {"status": "ok"}
