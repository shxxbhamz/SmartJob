"""SmartJob V17.3.2: diary (extracted from V17.3)."""
from contextlib import closing
from datetime import date
from datetime import datetime
import json
import sqlite3
from .common import (now_local)
from .config import (DB, STATUSES)


def move_application(job_id, expected, target, db=DB):
    """Update the stage only; SQLite's existing trigger records the timeline event."""
    if expected not in STATUSES or target not in STATUSES:
        raise ValueError('Unknown application stage.')
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT status FROM jobs WHERE id=?',(job_id,)).fetchone()
        if row is None: raise ValueError('Job no longer exists.')
        if row[0]!=expected: raise ValueError('The stage changed elsewhere. Refresh and try again.')
        if expected==target: return False
        c.execute('UPDATE jobs SET status=? WHERE id=?',(target,job_id))
        return True


DIARY_TASKS = ('Review requirements', 'Prepare tailored resume', 'Prepare cover letter (or mark not needed)', 'Submit application', 'Record confirmation details')


DIARY_FIELDS = ('applied_on','follow_up_on','interview_on','confirmation','contact')


def init_diary(db=DB):
    if not db.is_file(): raise FileNotFoundError('Database missing. Import jobs first.')
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS diary_details (
            job_id INTEGER PRIMARY KEY REFERENCES jobs(id), applied_on TEXT NOT NULL DEFAULT '',
            follow_up_on TEXT NOT NULL DEFAULT '', interview_on TEXT NOT NULL DEFAULT '',
            confirmation TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '',
            checklist TEXT NOT NULL DEFAULT '[]', updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS diary_events (
            id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id),
            happened_at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS diary_events_job ON diary_events(job_id,id);
        CREATE TRIGGER IF NOT EXISTS diary_status_change AFTER UPDATE OF status ON jobs
        WHEN OLD.status IS NOT NEW.status BEGIN
            INSERT INTO diary_events(job_id,happened_at,kind,detail)
            VALUES(NEW.id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),'Status changed',OLD.status || ' → ' || NEW.status);
        END;
        CREATE TRIGGER IF NOT EXISTS diary_note_change AFTER UPDATE OF notes ON jobs
        WHEN OLD.notes IS NOT NEW.notes BEGIN
            INSERT INTO diary_events(job_id,happened_at,kind,detail)
            VALUES(NEW.id,strftime('%Y-%m-%dT%H:%M:%SZ','now'),'Application note updated',
                CASE WHEN trim(coalesce(NEW.notes,''))='' THEN '(Note cleared)' ELSE NEW.notes END);
        END;
        ''')


def diary_read(job_id, db=DB):
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c:
        c.row_factory=sqlite3.Row
        row=c.execute('SELECT * FROM diary_details WHERE job_id=?',(job_id,)).fetchone()
        events=[dict(r) for r in c.execute('SELECT * FROM diary_events WHERE job_id=? ORDER BY id DESC',(job_id,))]
    details={k:'' for k in DIARY_FIELDS}
    details['checklist']=[]
    if row:
        details.update(dict(row)); details['checklist']=json.loads(details['checklist'])
    return details,events


def _diary_event(c, job_id, kind, detail):
    c.execute('INSERT INTO diary_events(job_id,happened_at,kind,detail) VALUES (?,?,?,?)',(job_id,now_local(),kind,detail))


def diary_save(job_id,status,notes,details,checked,db=DB):
    if status not in STATUSES: raise ValueError('Invalid status.')
    if not isinstance(notes,str) or len(notes)>20000: raise ValueError('Notes must be 20,000 characters or fewer.')
    vals={k:str(details.get(k) or '').strip() for k in DIARY_FIELDS}
    for k in DIARY_FIELDS[:3]:
        if vals[k]: vals[k]=date.fromisoformat(vals[k]).isoformat()
    if vals['applied_on'] and date.fromisoformat(vals['applied_on'])>date.today():
        raise ValueError('Application date cannot be in the future.')
    if any(len(vals[k])>1000 for k in DIARY_FIELDS[3:]): raise ValueError('Reference and contact fields must be 1,000 characters or fewer.')
    if not set(checked).issubset(DIARY_TASKS): raise ValueError('Unknown checklist item.')
    checked=[t for t in DIARY_TASKS if t in checked]
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.row_factory=sqlite3.Row
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT status,notes FROM jobs WHERE id=?',(job_id,)).fetchone()
        if old is None: raise ValueError('Job not found.')
        prev=c.execute('SELECT * FROM diary_details WHERE job_id=?',(job_id,)).fetchone()
        prev_vals={k:prev[k] if prev else '' for k in DIARY_FIELDS}
        prev_checked=json.loads(prev['checklist']) if prev else []
        c.execute('UPDATE jobs SET status=?,notes=? WHERE id=?',(status,notes,job_id))
        changed=[k.replace('_',' ') for k in DIARY_FIELDS if prev_vals[k]!=vals[k]]
        if changed or checked!=prev_checked:
            c.execute('''INSERT INTO diary_details(job_id,applied_on,follow_up_on,interview_on,confirmation,contact,checklist,updated_at)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET applied_on=excluded.applied_on,
                follow_up_on=excluded.follow_up_on,interview_on=excluded.interview_on,confirmation=excluded.confirmation,
                contact=excluded.contact,checklist=excluded.checklist,updated_at=excluded.updated_at''',
                (job_id,*(vals[k] for k in DIARY_FIELDS),json.dumps(checked),now_local()))
            if changed: _diary_event(c,job_id,'Diary details updated',', '.join(changed))
            for k in DIARY_FIELDS[:3]:
                if prev_vals[k] and not vals[k]:
                    _diary_event(c,job_id,'Diary date removed',f'{k.replace("_"," ")}: {prev_vals[k]}')
            if checked!=prev_checked:
                done=[x for x in checked if x not in prev_checked]; undone=[x for x in prev_checked if x not in checked]
                _diary_event(c,job_id,'Checklist updated','; '.join(['Completed: '+', '.join(done)]*bool(done)+['Reopened: '+', '.join(undone)]*bool(undone)))
        return bool(changed or checked!=prev_checked or old['status']!=status or old['notes']!=notes)


def diary_add_note(job_id, text, db=DB):
    text=text.strip()
    if not 1<=len(text)<=10000: raise ValueError('Enter a diary note of 1–10,000 characters.')
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM jobs WHERE id=?',(job_id,)).fetchone(): raise ValueError('Job not found.')
        _diary_event(c,job_id,'Journal entry',text)


def diary_index(db=DB):
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c:
        c.row_factory=sqlite3.Row
        return {r['id']:dict(r) for r in c.execute('''SELECT j.id,d.applied_on,d.follow_up_on,d.interview_on,
        CASE WHEN d.job_id IS NOT NULL OR EXISTS(SELECT 1 FROM diary_events e WHERE e.job_id=j.id) THEN 1 ELSE 0 END AS has_diary
        FROM jobs j LEFT JOIN diary_details d ON j.id=d.job_id''')}


def display_event_time(value):
    try: return datetime.fromisoformat(value.replace('Z','+00:00')).astimezone().strftime('%b %d, %Y · %I:%M %p')
    except (ValueError,TypeError): return str(value)


DIARY_DATE_WIDGETS = {'applied_on':'d_applied', 'follow_up_on':'d_follow', 'interview_on':'d_interview'}


DIARY_DATE_LABELS = {'applied_on':'application submission date', 'follow_up_on':'follow-up date', 'interview_on':'interview date'}


def remove_diary_date(job_id,field,expected,db=DB):
    """Clear only the selected saved date; preserve all other fields and audit history."""
    if field not in DIARY_DATE_WIDGETS: raise ValueError('Only personal diary dates can be removed here.')
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute(f'SELECT {field} FROM diary_details WHERE job_id=?',(job_id,)).fetchone()
        if not row or not row[0]: return False
        if row[0]!=expected: raise ValueError('This date changed since you opened the calendar. Review the current date and try again.')
        c.execute(f"UPDATE diary_details SET {field}='', updated_at=? WHERE job_id=?",(now_local(),job_id))
        _diary_event(c,job_id,'Diary date removed',f'{DIARY_DATE_LABELS[field]}: {row[0]}')
        return True
