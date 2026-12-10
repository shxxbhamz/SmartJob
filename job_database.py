"""Persistent local JobSpy history. No network requests or new dependencies.
Run after rank_jobs.py. Use --help for commands. Requires match_jobs.py.
"""
import argparse
import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from match_jobs import evaluate

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'career_intelligence.db'
SOURCE = ROOT / 'ranked_jobs.csv'
STATUSES = ('Not applied', 'Shortlisted', 'Applied', 'Interview', 'Offer', 'Rejected', 'Skip')


def timestamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def connect(db=None):
    conn = sqlite3.connect(DB if db is None else db)
    conn.row_factory = sqlite3.Row
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY, imported_at TEXT NOT NULL,
            rows_read INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY,
            source_url TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL, company TEXT NOT NULL, location TEXT NOT NULL,
            first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
            last_import_id INTEGER NOT NULL,
            points INTEGER NOT NULL, review TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Not applied', notes TEXT NOT NULL DEFAULT '',
            payload TEXT NOT NULL
        );
    ''')
    return conn


def sync(conn):
    if not SOURCE.is_file():
        raise SystemExit('ranked_jobs.csv not found. Run python rank_jobs.py first.')
    with SOURCE.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        required = {'job_url', 'title', 'description', 'experience_years_mentioned'}
        if not required.issubset(reader.fieldnames or []):
            raise SystemExit('Unexpected ranked_jobs.csv headers.')
        rows = list(reader)
    if not rows:
        raise SystemExit('No rows in ranked_jobs.csv; database unchanged.')
    now = timestamp()
    new = existing = skipped = 0
    seen = set()
    with conn:
        run_id = conn.execute('INSERT INTO searches(imported_at, rows_read) VALUES (?,?)', (now, len(rows))).lastrowid
        for raw in rows:
            url = (raw.get('job_url') or '').strip()
            try:
                parsed = urlsplit(url)
                valid = parsed.scheme in ('http', 'https') and bool(parsed.netloc)
            except ValueError:
                valid = False
            if not valid or url in seen:
                skipped += 1
                continue
            seen.add(url)
            row = evaluate(raw)
            old = conn.execute('SELECT id FROM jobs WHERE source_url=?', (url,)).fetchone()
            fields = (row.get('title') or '', row.get('company') or '', row.get('location') or '', now, run_id, row['match_points'], row['match_review'], json.dumps(row, ensure_ascii=False))
            if old is None:
                conn.execute('''INSERT INTO jobs(title,company,location,last_seen,last_import_id,points,review,payload,source_url,first_seen)
                                VALUES (?,?,?,?,?,?,?,?,?,?)''', (*fields, url, now))
                new += 1
            else:
                conn.execute('''UPDATE jobs SET title=?,company=?,location=?,last_seen=?,last_import_id=?,points=?,review=?,payload=? WHERE source_url=?''', (*fields, url))
                existing += 1
    total = conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]
    print(f'New jobs: {new}\nPreviously saved jobs: {existing}\nSkipped rows: {skipped}\nTotal jobs in database: {total}')
    print(f'Database: {DB.name}\nImport {run_id}: dates refer to local imports, not verified live listings.')


def list_jobs(conn, latest=False):
    where = 'WHERE last_import_id=(SELECT MAX(id) FROM searches)' if latest else ''
    query = f"SELECT id,title,company,status,points,review FROM jobs {where} ORDER BY (review='Deadline passed'), points DESC, id"
    rows = conn.execute(query).fetchall()
    for r in rows:
        print(f"{r['id']:04d} | {r['points']:3} pts | {r['status']} | {r['title']} | {r['company']}")
    print(f'{len(rows)} saved jobs shown.')


def update(conn, args):
    row = conn.execute('SELECT status,notes FROM jobs WHERE id=?', (args.id,)).fetchone()
    if row is None:
        raise SystemExit('Job ID not found. Use the list command to see permanent IDs.')
    status = args.status if args.status is not None else row['status']
    notes = args.note if args.note is not None else row['notes']
    with conn:
        conn.execute('UPDATE jobs SET status=?,notes=? WHERE id=?', (status, notes, args.id))
    print(f'Job {args.id}: {status}. Notes saved: {notes or "(none)"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command')
    sub.add_parser('sync', help='Import ranked_jobs.csv without losing statuses or notes')
    ls = sub.add_parser('list', help='List permanent job IDs and application status')
    ls.add_argument('--latest', action='store_true', help='Only jobs in the latest import')
    edit = sub.add_parser('update', help='Change a saved job status or replace its note')
    edit.add_argument('id', type=int)
    edit.add_argument('--status', choices=STATUSES)
    edit.add_argument('--note', help='Replace the existing note; use an empty string to clear it')
    show = sub.add_parser('show', help='Show status, notes and dates for a permanent job ID')
    show.add_argument('id', type=int)
    args = parser.parse_args()
    conn = connect()
    try:
        if args.command in (None, 'sync'): sync(conn)
        elif args.command == 'list': list_jobs(conn, args.latest)
        elif args.command == 'update':
            if args.status is None and args.note is None: parser.error('Provide --status or --note.')
            update(conn, args)
        elif args.command == 'show':
            row = conn.execute('SELECT * FROM jobs WHERE id=?', (args.id,)).fetchone()
            if row is None: raise SystemExit('Job ID not found.')
            for key in ('id','title','company','status','notes','first_seen','last_seen','source_url'):
                print(f'{key}: {row[key]}')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
