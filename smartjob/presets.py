"""SmartJob V17.3.2: presets (extracted from V17.3)."""
from contextlib import closing
from contextlib import contextmanager
import json
import sqlite3
from .common import (now_local)
from .config import (PRESETS, SEARCH_LOCK, SOURCES)


def preset_config(terms, location, days, limit, sources):
    if not isinstance(terms, (list, tuple)) or not all(isinstance(x, str) for x in terms):
        raise ValueError('Invalid keywords.')
    if not isinstance(sources, (list, tuple)) or not all(isinstance(x, str) for x in sources):
        raise ValueError('Invalid sources.')
    terms = list(dict.fromkeys(x.strip() for x in terms if x.strip()))
    sources = list(dict.fromkeys(sources))
    if not isinstance(location, str) or not location.strip() or not 1 <= len(terms) <= 8 or not sources or len(terms)*len(sources) > 16:
        raise ValueError('Use 1–8 keywords, a location, and at most 16 keyword/source combinations.')
    if any(x not in SOURCES for x in sources) or days not in (1,3,7,14,30) or limit not in (10,20,30):
        raise ValueError('Invalid source, date range or result limit.')
    return dict(terms=terms, location=location.strip(), days=days, limit=limit, sources=sources)


def preset_db(path=PRESETS):
    conn=sqlite3.connect(path, timeout=10)
    conn.row_factory=sqlite3.Row
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS presets(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
      config TEXT NOT NULL, created_at TEXT NOT NULL, scheduled INTEGER NOT NULL DEFAULT 0);
    CREATE UNIQUE INDEX IF NOT EXISTS one_daily_preset ON presets(scheduled) WHERE scheduled=1;
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, preset_id INTEGER, name TEXT NOT NULL,
      mode TEXT NOT NULL, day TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
      status TEXT NOT NULL, report TEXT NOT NULL DEFAULT '', config TEXT NOT NULL);
    CREATE UNIQUE INDEX IF NOT EXISTS daily_once ON runs(day) WHERE mode='scheduled';
    ''')
    return conn


def save_preset(name, config, path=PRESETS):
    name=name.strip()
    if not 1 <= len(name) <= 80: raise ValueError('Enter a search name (1–80 characters).')
    config=preset_config(**config)
    with closing(preset_db(path)) as c, c:
        return c.execute('INSERT INTO presets(name,config,created_at) VALUES (?,?,?)',
                         (name,json.dumps(config,ensure_ascii=False),now_local())).lastrowid


def list_presets(path=PRESETS):
    with closing(preset_db(path)) as c:
        return [dict(r) for r in c.execute('SELECT * FROM presets ORDER BY name COLLATE NOCASE')]


def set_daily(preset_id=None, path=PRESETS):
    with closing(preset_db(path)) as c, c:
        c.execute('UPDATE presets SET scheduled=0 WHERE scheduled=1')
        if preset_id is not None:
            row=c.execute('SELECT config FROM presets WHERE id=?',(preset_id,)).fetchone()
            if row is None: raise ValueError('Saved search not found.')
            config=preset_config(**json.loads(row['config']))
            if 'linkedin' in config['sources']:
                raise ValueError('LinkedIn is disabled for unattended searches because of the earlier access restriction.')
            c.execute('UPDATE presets SET scheduled=1 WHERE id=?',(preset_id,))


def delete_preset(preset_id, path=PRESETS):
    with closing(preset_db(path)) as c, c:
        c.execute('DELETE FROM presets WHERE id=?',(preset_id,))


def recent_runs(path=PRESETS):
    with closing(preset_db(path)) as c:
        return [dict(r) for r in c.execute('SELECT * FROM runs ORDER BY id DESC LIMIT 30')]


@contextmanager
def exclusive_search(path=SEARCH_LOCK):
    # SQLite releases the lock even if the process is terminated.
    c=sqlite3.connect(path,timeout=0)
    try:
        try: c.execute('BEGIN EXCLUSIVE')
        except sqlite3.OperationalError as exc:
            if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
                raise RuntimeError('Another SmartJob search is running. No search started.') from exc
            raise
        yield
    finally:
        c.close()
