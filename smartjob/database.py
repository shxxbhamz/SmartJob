"""SmartJob V17.3.2: database (extracted from V17.3)."""
from contextlib import closing
from datetime import date
import json
import sqlite3
from .config import (DB, STATUSES)


def load_jobs(db=DB):
    if not db.is_file():
        raise FileNotFoundError('Database missing. Run python job_database.py sync first.')
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute('SELECT * FROM jobs').fetchall()
        latest = conn.execute('SELECT MAX(id) FROM searches').fetchone()[0]
    jobs = []
    for row in rows:
        job = dict(row)
        job['data'] = json.loads(job['payload'])
        deadline = job['data'].get('closing_date') or ''
        try:
            expired = date.fromisoformat(deadline) < date.today()
        except ValueError:
            expired = False
        job['expired'] = expired or job['review'] == 'Deadline passed'
        job['latest'] = job['last_import_id'] == latest
        job['review'] = 'Deadline passed' if job['expired'] else job['review']
        jobs.append(job)
    return sorted(jobs, key=lambda j: (j['expired'], -j['points'], j['id']))


def save_job(job_id, status, notes, db=DB):
    if status not in STATUSES:
        raise ValueError('Invalid application status.')
    if not db.is_file():
        raise FileNotFoundError('Database missing.')
    with closing(sqlite3.connect(db, timeout=10)) as conn, conn:
        result = conn.execute('UPDATE jobs SET status=?, notes=? WHERE id=?', (status, notes, job_id))
        if result.rowcount != 1:
            raise ValueError('Job not found.')


def read_imports(db=DB):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.row_factory=sqlite3.Row
        return [dict(r) for r in conn.execute('SELECT id,imported_at,rows_read FROM searches ORDER BY id DESC')]


def initialize_workspace(db=DB):
    """Create a blank database on first run; existing records are never reset."""
    from job_database import connect
    with closing(connect(db)):
        pass
