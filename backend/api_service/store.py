"""Small SQLite store. Only already-sanitised workflow state enters this boundary."""
import json
from contextlib import closing
import sqlite3
from pathlib import Path


# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
class SessionStore:
    # [guard] only already-sanitised workflow state crosses this boundary: the email
    # text, PII and free-text claims never reach it (the callers strip them first).
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL)')

    def connect(self):
        # [bound] 5s lock timeout: a contended store fails fast instead of hanging a request.
        return sqlite3.connect(self.path, timeout=5)

    def create(self, session_id, state):
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO sessions VALUES (?, ?)', (session_id, json.dumps(state)))

    def get(self, session_id):
        # [integrity] the stored snapshot is returned as _stored so every update is a
        # compare-and-swap against the bytes that were actually read.
        with closing(self.connect()) as db, db:
            row = db.execute('SELECT state FROM sessions WHERE id = ?', (session_id,)).fetchone()
        if not row:
            return None
        state = json.loads(row[0])
        state['_stored'] = row[0]
        return state

    def update(self, session_id, state):
        with closing(self.connect()) as db, db:
            # [integrity] compare-and-swap: a concurrent turn gets 409, never a lost write.
            expected = state.pop('_stored')
            cursor = db.execute('UPDATE sessions SET state = ? WHERE id = ? AND state = ?', (json.dumps(state), session_id, expected))
            return cursor.rowcount == 1
