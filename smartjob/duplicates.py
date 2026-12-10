"""SmartJob V17.3.2: duplicates (extracted from V17.3)."""
from contextlib import closing
from urllib.parse import parse_qsl
import sqlite3
from urllib.parse import urlencode
from urllib.parse import urlsplit
from .common import (valid_url)
from .config import (DB)
from .diary import (init_diary)
from .matching import (normalized)


TRACKING_KEYS = {'source','utm_source','utm_medium','utm_campaign','utm_content','utm_term','utm_id','gclid','fbclid','ref','referrer','trackingid','lever-source'}


def canonical_listing_url(value):
    if not valid_url(value): return ''
    try:
        p=urlsplit(value.strip())
        if p.username or p.password: return ''
        host=(p.hostname or '').casefold().removeprefix('www.')
        if p.port and p.port not in (80,443): host+=f':{p.port}'
        path=p.path.rstrip('/') or '/'
        params=sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if k.casefold() not in TRACKING_KEYS)
        # Preserve fragments, which some recruitment sites use for vacancy IDs.
        if path=='/' and not params and not p.fragment: return ''
        if normalized(path) in ('careers','jobs','job search','viewalljobs','search','jobsearch') and not params and not p.fragment: return ''
        return host+path+('?' + urlencode(params) if params else '')+('#'+p.fragment if p.fragment else '')
    except (ValueError,AttributeError): return ''


def location_key(value):
    words=normalized(value).split()
    return ' '.join('sk' if w=='saskatchewan' else w for w in words if w!='canada')


def duplicate_candidates(jobs):
    from collections import defaultdict
    from itertools import combinations
    by_url=defaultdict(set); by_fields=defaultdict(set)
    lookup={j['id']:j for j in jobs}; pairs={}
    def add(a,b,evidence):
        key=tuple(sorted((a,b)))
        pairs.setdefault(key,set()).add(evidence)
    for j in jobs:
        for value in (j['source_url'],j['data'].get('job_url_direct')):
            url=canonical_listing_url(value)
            if url: by_url[url].add(j['id'])
        key=(normalized(j['title']),normalized(j['company']),location_key(j['location']))
        if all(key): by_fields[key].add(j['id'])
    for ids in by_url.values():
        for a,b in combinations(sorted(ids),2): add(a,b,'Shared normalized listing/application URL')
    for ids in by_fields.values():
        for a,b in combinations(sorted(ids),2): add(a,b,'Same normalized title, employer and location')
    out=[]
    for (a,b),evidence in pairs.items():
        left,right=lookup[a],lookup[b]
        same_fields='Same normalized title, employer and location' in evidence
        shared_url='Shared normalized listing/application URL' in evidence
        level='Strong candidate' if same_fields and shared_url else 'Possible duplicate' if same_fields else 'Shared URL — verify mismatch'
        out.append(dict(a=left,b=right,evidence=sorted(evidence),level=level))
    return sorted(out,key=lambda x:({'Strong candidate':0,'Possible duplicate':1,'Shared URL — verify mismatch':2}[x['level']],x['a']['id'],x['b']['id']))


def duplicate_hide(job_id, keep_id, db=DB):
    # Explicit user decision only; protect tracked jobs and any personal notes.
    if job_id==keep_id or not db.is_file(): raise ValueError('Invalid record selection.')
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM diary_details WHERE job_id=? UNION ALL SELECT 1 FROM diary_events WHERE job_id=? LIMIT 1',(job_id,job_id)).fetchone():
            raise ValueError('This record has diary activity and is protected. Manage it in Job diary.')
        keep=conn.execute('SELECT status FROM jobs WHERE id=?',(keep_id,)).fetchone()
        if not keep or keep[0]=='Skip': raise ValueError('The record to keep is missing or skipped.')
        result=conn.execute("UPDATE jobs SET status='Skip' WHERE id=? AND status='Not applied' AND trim(coalesce(notes,''))=''",(job_id,))
        if result.rowcount!=1: raise ValueError('Only an untracked record with no notes can be hidden here. Manage tracked records in Applications.')
