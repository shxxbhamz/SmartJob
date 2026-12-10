"""SmartJob V17.3.2: diagnostics (extracted from V17.3)."""
from contextlib import closing
import re
import sqlite3
from .common import (now_local)
from .config import (HEALTH_FILENAME, ROOT)


def blank_missing(frame):
    # Explicit object conversion avoids filling float columns with incompatible strings.
    objects = frame.astype(object)
    return objects.where(objects.notna(), '')


def classify_source(count, messages=(), failed=False):
    msg = ' '.join(str(m) for m in messages).casefold()
    # Do not persist raw provider payloads, URLs, or potentially identifying details.
    def code(n):
        return bool(re.search(r'\b'+str(n)+r'\b', msg))
    if code(429) or any(x in msg for x in ('rate limit','too many requests')):
        return 'Rate limited','HTTP 429 or rate-limit signal; stop and respect provider limits.'
    if code(401) or code(403) or any(x in msg for x in ('blocked','captcha','forbidden','access denied')):
        return 'Access restricted','Provider reported an access restriction; verify authorized access.'
    if any(code(n) for n in (301,302,303,307,308)):
        return 'Redirect','Provider reported a redirect; destination not known. Check supported regional access.'
    if failed:
        return 'Provider error','Provider reported an error; results may be partial. See the search report.'
    if messages:
        return 'Warning','Provider reported a warning; see the search report for details.'
    if count:
        return 'Returned listings','Listings returned; not a verification of live vacancies.'
    return 'No results','No listings returned and no provider error observed; coverage is not guaranteed.'


def health_connection(path=None):
    c = sqlite3.connect(path if path is not None else ROOT / HEALTH_FILENAME, timeout=3)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS observations (
      id INTEGER PRIMARY KEY, source_key TEXT NOT NULL, label TEXT NOT NULL,
      kind TEXT NOT NULL, observed_at TEXT NOT NULL, returned INTEGER NOT NULL,
      status TEXT NOT NULL, detail TEXT NOT NULL)""")
    return c


def record_source(key,label,kind,count,status,detail,path=None):
    try:
        with closing(health_connection(path)) as c, c:
            c.execute('INSERT INTO observations(source_key,label,kind,observed_at,returned,status,detail) VALUES(?,?,?,?,?,?,?)',
                      (key,label,kind,now_local(),int(count),status,detail))
        return True
    except (OSError,sqlite3.Error):
        return False


def health_records(path=None):
    with closing(health_connection(path)) as c:
        latest = [dict(r) for r in c.execute('SELECT * FROM observations WHERE id IN (SELECT MAX(id) FROM observations GROUP BY source_key) ORDER BY id DESC')]
        history = [dict(r) for r in c.execute('SELECT * FROM observations ORDER BY id DESC LIMIT 100')]
    return latest,history
