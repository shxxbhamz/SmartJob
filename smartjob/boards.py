"""SmartJob V17.3.2: boards (extracted from V17.3)."""
from contextlib import closing
from datetime import date
import io
import json
import re
import time
from urllib.parse import urlsplit
from .common import (valid_url)
from .extra_boards import public_xml, workable_rows, personio_rows
from .config import (BOARD_NAMES, IMPORT_COLUMNS, PRESETS, SOURCES)
from .diagnostics import (classify_source, record_source)
from .matching import (ROLE_ALIASES, normalized, phrase_in_title)
from .presets import (preset_db)


def job_source(job):
    source = job['data'].get('site')
    if isinstance(source,str) and source.startswith('ats_') and source[4:] in BOARD_NAMES:
        return BOARD_NAMES[source[4:]]
    if source in ('rss_saskjobs','rss_saskjobs_regina','rss_manitoba','rss_manitoba_it'):
        return 'SaskJobs RSS' if source.startswith('rss_saskjobs') else 'Manitoba Government RSS'
    if source == 'csv_import':
        return 'CSV import'
    if source == 'employer_direct':
        return 'Direct / manual'
    if source in SOURCES:
        return SOURCES[source]
    host = (urlsplit(job['source_url']).hostname or '').lower()
    for key, domain in [('indeed', 'indeed.com'), ('glassdoor', 'glassdoor.com'), ('glassdoor', 'glassdoor.ca'), ('zip_recruiter', 'ziprecruiter.com'), ('linkedin', 'linkedin.com')]:
        if host == domain or host.endswith('.' + domain):
            return SOURCES[key]
    return 'Unknown'


def board_config(name, url):
    name, url = name.strip(), url.strip()
    if not 1 <= len(name) <= 100: raise ValueError('Enter an employer name (1–100 characters).')
    p = urlsplit(url)
    hosts = {'boards.greenhouse.io':'greenhouse','job-boards.greenhouse.io':'greenhouse','jobs.lever.co':'lever','jobs.eu.lever.co':'lever','jobs.ashbyhq.com':'ashby','careers.smartrecruiters.com':'smartrecruiters','jobs.smartrecruiters.com':'smartrecruiters','apply.workable.com':'workable'}
    # Personio tenants are single DNS labels; reject credentials, ports and job paths.
    personio=re.fullmatch(r'([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)\.jobs\.personio\.(de|com)',p.netloc.lower())
    if personio and p.scheme=='https' and p.path in ('','/') and not p.query and not p.fragment:
        return {'name':name,'url':f'https://{p.netloc.lower()}','provider':'personio','slug':personio[1]+'.'+personio[2]}
    parts = p.path.strip('/').split('/')
    if p.scheme != 'https' or p.netloc.lower() not in hosts or len(parts)!=1 or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}',parts[0]):
        raise ValueError('Use a public employer board URL, such as https://job-boards.greenhouse.io/company, not an individual job link.')
    host=p.netloc.lower()
    if hosts[host]=='smartrecruiters': host='careers.smartrecruiters.com'
    return {'name':name,'url':f'https://{host}/{parts[0]}','provider':hosts[host],'slug':parts[0]}


def board_registry(path=PRESETS):
    c=preset_db(path)
    c.execute('CREATE TABLE IF NOT EXISTS employer_boards(id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE)')
    return c


def save_board(name,url,path=PRESETS):
    cfg=board_config(name,url)
    with closing(board_registry(path)) as c,c:
        c.execute('INSERT INTO employer_boards(name,url) VALUES (?,?) ON CONFLICT(url) DO UPDATE SET name=excluded.name',(cfg['name'],cfg['url']))


def list_boards(path=PRESETS):
    with closing(board_registry(path)) as c:
        return [dict(r) for r in c.execute('SELECT * FROM employer_boards ORDER BY name COLLATE NOCASE')]


def delete_board(board_id,path=PRESETS):
    with closing(board_registry(path)) as c,c:
        c.execute('DELETE FROM employer_boards WHERE id=?',(board_id,))


def board_endpoint(cfg):
    slug=cfg['slug']; provider=cfg['provider']
    if provider=='greenhouse': return f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true'
    if provider=='lever':
        host='api.eu.lever.co' if urlsplit(cfg['url']).hostname=='jobs.eu.lever.co' else 'api.lever.co'
        return f'https://{host}/v0/postings/{slug}?mode=json'
    if provider=='ashby': return f'https://api.ashbyhq.com/posting-api/job-board/{slug}'
    if provider=='smartrecruiters': return f'https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=10&offset=0&destination=PUBLIC'
    if provider=='workable': return f'https://www.workable.com/api/accounts/{slug}?details=true'
    if provider=='personio': return cfg['url']+'/xml?language=en'
    raise ValueError('Unsupported connector.')


def public_json(url):
    import requests
    # Fixed provider endpoints only; no credentials, redirects, retries or arbitrary URL fetching.
    with requests.get(url,headers={'Accept':'application/json','User-Agent':'SmartJob/17.3 (manual public board reader)'},timeout=(8,25),stream=True,allow_redirects=False) as r:
        if r.status_code in (401,403,429): raise ValueError(f'Provider returned HTTP {r.status_code}. Stop and verify permitted access; no automatic retry.')
        if r.status_code != 200: raise ValueError(f'Provider returned HTTP {r.status_code}. Check the public board URL.')
        buf=bytearray()
        for chunk in r.iter_content(65536):
            buf.extend(chunk)
            if len(buf)>12*1024*1024: raise ValueError('Board response exceeds 12 MiB; no import performed.')
        return json.loads(buf)


def plain_description(value):
    from bs4 import BeautifulSoup
    from html import unescape
    soup=BeautifulSoup(unescape(str(value or '')), 'html.parser')
    for tag in soup(['script','style']): tag.decompose()
    return soup.get_text('\n',strip=True)


def import_row(**values):
    row={k:str(values.get(k) or '').strip() for k in IMPORT_COLUMNS}
    if not row['title'] or not row['company'] or not valid_url(row['job_url']): return None
    # Only accept normal web links (no embedded credentials).
    for key in ('job_url','job_url_direct'):
        if row[key] and (not valid_url(row[key]) or urlsplit(row[key]).username is not None):
            if key=='job_url': return None
            row[key]=''
    row['job_url_direct']=row['job_url_direct'] or row['job_url']
    return row


def board_rows(cfg,data):
    provider=cfg['provider']
    if provider=='workable': return workable_rows(cfg,data)
    if provider=='personio': return personio_rows(cfg,data)
    items=data if provider=='lever' else data.get('jobs') if isinstance(data,dict) else None
    if not isinstance(items,list): raise ValueError('Unexpected public board response; nothing imported.')
    rows=[]
    for item in items:
        if not isinstance(item,dict): continue
        if provider=='greenhouse':
            loc=item.get('location') or {}; loc=loc.get('name','') if isinstance(loc,dict) else str(loc)
            values=dict(title=item.get('title'),location=loc,job_url=item.get('absolute_url'),description=plain_description(item.get('content')))
            # updated_at is not a publication date; do not use it as date_posted.
        elif provider=='lever':
            cat=item.get('categories') or {}; cat=cat if isinstance(cat,dict) else {}
            loc=cat.get('location') or ''
            all_locs=cat.get('allLocations') or []
            if isinstance(all_locs,list): loc='; '.join(dict.fromkeys([str(x) for x in [loc,*all_locs] if x]))
            desc=[item.get('descriptionPlain') or plain_description(item.get('description'))]
            for part in item.get('lists') or []:
                if isinstance(part,dict): desc.extend([part.get('text') or '',plain_description(part.get('content'))])
            desc.append(item.get('additionalPlain') or plain_description(item.get('additional')))
            values=dict(title=item.get('text'),location=loc,job_url=item.get('hostedUrl'),job_url_direct=item.get('applyUrl'),description='\n'.join(str(x) for x in desc if x),job_type=cat.get('commitment'))
        else:
            if item.get('isListed') is False: continue
            locs=[item.get('location') or '']+[x.get('location','') for x in (item.get('secondaryLocations') or []) if isinstance(x,dict)]
            published=str(item.get('publishedAt') or '')[:10]
            try: published=date.fromisoformat(published).isoformat()
            except ValueError: published=''
            values=dict(title=item.get('title'),location='; '.join(dict.fromkeys(x for x in locs if x)),job_url=item.get('jobUrl'),job_url_direct=item.get('applyUrl'),description=item.get('descriptionPlain') or plain_description(item.get('descriptionHtml')),job_type=item.get('employmentType'),date_posted=published)
        row=import_row(**values,company=cfg['name'],site='ats_'+provider)
        if row: rows.append(row)
    return unique_import_rows(rows)


def unique_import_rows(rows):
    return list({r['job_url']:r for r in rows}.values())


def smartrecruiters_row(cfg, item):
    if not isinstance(item,dict) or item.get('active') is False: return None
    loc=item.get('location') or {}; loc=loc if isinstance(loc,dict) else {}
    location=', '.join(dict.fromkeys(str(loc[k]) for k in ('city','region','country') if loc.get(k)))
    if loc.get('remote') is True: location=(location+' · Remote').strip(' ·')
    ad=item.get('jobAd') or {}; sections=ad.get('sections') or {} if isinstance(ad,dict) else {}
    desc=[]
    for key in ('companyDescription','jobDescription','qualifications','additionalInformation'):
        section=sections.get(key) or {} if isinstance(sections,dict) else {}
        if isinstance(section,dict) and section.get('text'):
            desc.extend([str(section.get('title') or key),plain_description(section['text'])])
    employment=item.get('typeOfEmployment') or {}; employment=employment.get('label','') if isinstance(employment,dict) else ''
    posted=str(item.get('releasedDate') or '')[:10]
    try: posted=date.fromisoformat(posted).isoformat()
    except ValueError: posted=''
    return import_row(title=item.get('name'),company=cfg['name'],location=location,job_url=item.get('postingUrl'),job_url_direct=item.get('applyUrl'),description='\n'.join(desc),job_type=employment,date_posted=posted,site='ats_smartrecruiters')


def fetch_board_report(name,url,fetch=public_json,pause=1.5):
    cfg=board_config(name,url)
    loader=public_xml if cfg['provider']=='personio' and fetch is public_json else fetch
    data=loader(board_endpoint(cfg))
    if cfg['provider']!='smartrecruiters':
        rows=board_rows(cfg,data)
        return rows, f'{len(rows)} usable listings returned.'
    if not isinstance(data,dict) or not isinstance(data.get('content'),list):
        raise ValueError('Unexpected SmartRecruiters listing response.')
    items=data['content'][:10]; rows=[]; notes=[]
    total=data.get('totalFound','unknown')
    # Fetch only a bounded first page of public posting details, never follow response URLs.
    for item in items:
        if not isinstance(item,dict): continue
        ident=str(item.get('id') or item.get('uuid') or '')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',ident):
            notes.append('Skipped invalid posting identifier.'); continue
        if pause: time.sleep(pause)
        try:
            detail=fetch(f"https://api.smartrecruiters.com/v1/companies/{cfg['slug']}/postings/{ident}")
            row=smartrecruiters_row(cfg,detail)
            if row: rows.append(row)
            else: notes.append('Posting unavailable or missing original link.')
        except Exception as exc:
            notes.append(f'Detail fetch stopped: {exc}')
            break
    rows=unique_import_rows(rows)
    report=f'{len(rows)} usable listings; provider reports {total} total. First 10 postings only.'
    if notes: report+=' '+ ' '.join(notes)
    return rows,report


def fetch_board(name,url,fetch=public_json):
    return fetch_board_report(name,url,fetch)[0]


def fetch_boards(boards, fetch=public_json, progress=lambda m:None, pause=1.5, health_path=None):
    if not 1<=len(boards)<=5: raise ValueError('Choose 1–5 saved employer boards.')
    rows=[]; report=[]; stopped=set()
    for index,board in enumerate(boards):
        name=board['name']; url=board['url']; provider=board_config(name,url)['provider']
        if provider in stopped:
            report.append(f'{name}: skipped after earlier provider error.'); continue
        if index and pause: time.sleep(pause)
        progress(f'Reading {name} ({index+1}/{len(boards)})…')
        try:
            found,message=fetch_board_report(name,url,fetch,pause)
            rows.extend(found); report.append(f'{name}: {message}')
            partial = 'Detail fetch stopped:' in message
            status, detail = classify_source(len(found), [message] if partial else [], partial)
            if not record_source('board:'+provider+':'+board_config(name,url)['slug'], name, BOARD_NAMES[provider], len(found), status, detail + (' First 10 postings only.' if provider=='smartrecruiters' else ''), health_path):
                report.append('Source health history could not be saved; results unaffected.')
            if partial: stopped.add(provider)
        except Exception as exc:
            report.append(f'{name}: failed; {exc}'); stopped.add(provider)
            status, detail = classify_source(0, [str(exc)], True)
            if not record_source('board:'+provider+':'+board_config(name,url)['slug'], name, BOARD_NAMES[provider], 0, status, detail, health_path):
                report.append('Source health history could not be saved; results unaffected.')
    return unique_import_rows(rows),report


def parse_job_csv(raw):
    import csv
    if len(raw)>10*1024*1024: raise ValueError('CSV exceeds 10 MiB.')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
    required={'title','company','job_url'}
    if not required.issubset(reader.fieldnames or []): raise ValueError('CSV needs title, company and job_url columns. Download the template.')
    rows=[]; invalid=0
    for i,row in enumerate(reader):
        if i>=5000: raise ValueError('CSV exceeds 5,000 rows; split it into smaller files.')
        vals={k:row.get(k) for k in IMPORT_COLUMNS if k!='site'}
        entry=import_row(**vals,site='csv_import')
        if entry: rows.append(entry)
        else: invalid+=1
    return unique_import_rows(rows),invalid


def filter_source_rows(rows,keywords='',location=''):
    terms=[normalized(x) for x in keywords.splitlines() if normalized(x)]
    place=normalized(location)
    return [r for r in rows if (not terms or any(t in normalized(r['title']) for t in terms)) and (not place or place in normalized(r['location']))]


CATALOG = (
    ('AutoTrader.ca','Automotive technology','https://job-boards.greenhouse.io/autotradercanada'),
    ('Ubisoft','Gaming','https://careers.smartrecruiters.com/Ubisoft2'),
    ('Clutch','Automotive technology','https://job-boards.greenhouse.io/clutch'),
    ('Questrade','Financial services','https://job-boards.greenhouse.io/questrade'),
    ('PointClickCare','Health technology','https://jobs.lever.co/pointclickcare'),
    ('Waabi','AI and transportation','https://jobs.lever.co/waabi'),
    ('Fullscript','Health technology','https://jobs.lever.co/fullscript'),
    ('Cohere','Artificial intelligence','https://jobs.ashbyhq.com/cohere'),
    ('Instructure','Education technology','https://jobs.ashbyhq.com/instructure'),
    ('Aviso Wealth','Financial services','https://apply.workable.com/aviso'),
    ('SWTCH Energy','Clean technology','https://apply.workable.com/swtch-energy'),
    ('Financeit','Financial technology','https://apply.workable.com/financeit'),
    ('Personio','HR technology · international','https://personio.jobs.personio.de'),
)


def employer_matches(row, terms, place):
    # Each term matches the title, including existing role aliases; locations use explicit text only.
    matches=not terms or any(phrase_in_title(alias,row['title']) for term in terms for alias in (term,*ROLE_ALIASES.get(normalized(term),())))
    return matches and (not normalized(place) or normalized(place) in normalized(row['location']))
