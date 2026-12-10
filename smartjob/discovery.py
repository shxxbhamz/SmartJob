"""SmartJob V17.3.2: discovery (extracted from V17.3)."""
from pathlib import Path
from contextlib import closing
from datetime import date
import json
import logging
import subprocess
import sys
import tempfile
import time
from .boards import (employer_matches, fetch_boards, import_row, public_json, unique_import_rows)
from .common import (now_local, valid_url)
from .config import (HEALTH_FILENAME, IMPORT_COLUMNS, PRESETS, ROOT, SEARCH_LOCK, SOURCES)
from .database import (load_jobs)
from .diagnostics import (blank_missing, classify_source, record_source)
from .matching import (description_complete, normalized)
from .presets import (exclusive_search, preset_config, preset_db)
from .regional import fetch_regional


def _collect_search(terms, location, days, limit, progress=lambda message: None,
               scrape=None, root=ROOT, pause=10, sources=('indeed',), preview=False):
    """Collect permitted listings, then rank and import only this search's rows."""
    import pandas as pd
    if scrape is None:
        from jobspy import scrape_jobs as scrape
    required_scripts = ('rank_jobs.py', 'job_database.py', 'match_jobs.py')
    for name in (() if preview else required_scripts):
        if not (root / name).is_file():
            raise FileNotFoundError(f'Missing {name} in the project folder.')
    sources = tuple(dict.fromkeys(sources))
    if not sources or any(site not in SOURCES for site in sources):
        raise ValueError('Choose supported sources.')
    if len(terms) * len(sources) > 16:
        raise ValueError('Use at most 16 keyword/source combinations per search.')
    frames, report = [], []
    class Capture(logging.Handler):
        def __init__(self):
            super().__init__(logging.WARNING)
            self.messages = []
        def emit(self, record):
            self.messages.append(record.getMessage())
    capture = Capture()
    logger = logging.getLogger('jobspy')
    logger.addHandler(capture)
    try:
        count = 0
        total = len(terms) * len(sources)
        for site in sources:
            for term in terms:
                if count:
                    time.sleep(pause)
                count += 1
                progress(f'Search {count}/{total}: {SOURCES[site]} — {term}')
                capture.messages.clear()
                failed = False
                returned = 0
                try:
                    frame = scrape(site_name=[site], search_term=term,
                        location=location, results_wanted=limit, hours_old=days*24,
                        country_indeed='Canada')
                    if frame is not None:
                        returned = len(frame)
                        attrs = frame.attrs
                        errors = attrs.get('errors') or {}
                        warnings = attrs.get('warnings') or {}
                        if errors:
                            capture.messages.append(str(errors))
                            failed = True
                        if warnings:
                            capture.messages.append(str(warnings))
                        if not frame.empty:
                            frames.append(frame.assign(search_keyword=term, site=site))
                    report.append(f'{SOURCES[site]} | {term}: {0 if frame is None else len(frame)} returned' + (' (provider error; partial)' if failed else ''))
                except Exception as exc:
                    capture.messages.append(str(exc))
                    failed = True
                    report.append(f'{SOURCES[site]} | {term}: search failed')
                for message in dict.fromkeys(capture.messages):
                    report.append(f'{SOURCES[site]} warning: {message}')
                status, detail = classify_source(returned, capture.messages, failed)
                if not record_source(site, SOURCES[site], 'Job platform', returned, status, detail, root / HEALTH_FILENAME):
                    report.append('Source health history could not be saved; search results unaffected.')
                if status in ('Rate limited','Access restricted','Redirect','Provider error'):
                    report.append(f'{SOURCES[site]}: remaining queries skipped for this source; do not immediately retry. Other selected sources may continue.')
                    break
    finally:
        logger.removeHandler(capture)
    if not frames and preview:
        return [], report
    if not frames:
        return False, '\n'.join(report + ['No rows returned; database and previous CSVs unchanged.'])
    combined = pd.concat(frames, ignore_index=True)
    if 'job_url' not in combined or 'title' not in combined:
        if preview: return [], report+['Missing URL or title columns.']
        raise ValueError('Search output is missing required job URL or title columns.')
    combined = combined[combined['job_url'].map(lambda v: valid_url(v) if isinstance(v,str) else False)].copy()
    combined = combined.drop_duplicates(subset=['job_url'])
    if combined.empty and preview:
        return [], report+['No usable job URLs.']
    if combined.empty:
        return False, '\n'.join(report + ['No usable job URLs; database unchanged.'])
    for column in ('job_url_direct', 'description', 'date_posted', 'company', 'location',
                   'job_type', 'min_amount', 'max_amount', 'interval', 'currency'):
        if column not in combined:
            combined[column] = ''
    if preview:
        rows=[]
        for item in blank_missing(combined).to_dict('records'):
            row=import_row(**{k:item.get(k) for k in IMPORT_COLUMNS})
            if row: rows.append(row)
        return unique_import_rows(rows), report
    return import_frame(combined, report, progress, root)


def import_frame(combined, report, progress, root):
    import pandas as pd
    # Use an isolated working folder so old CSVs cannot accidentally be imported.
    with tempfile.TemporaryDirectory(prefix='career_search_') as folder:
        temp = Path(folder)
        combined.to_csv(temp / 'all_jobs.csv', index=False, encoding='utf-8-sig')
        progress('Ranking collected jobs…')
        result = subprocess.run([sys.executable, str(root / 'rank_jobs.py')], cwd=temp,
                                capture_output=True, text=True, encoding='utf-8', errors='replace',
                                env={**__import__('os').environ, 'PYTHONUTF8':'1'}, timeout=120)
        report.append(result.stdout.strip())
        if result.returncode != 0:
            raise RuntimeError('Ranking failed; database unchanged.\n' + result.stderr)
        # The existing ranker drops the source column; restore it by listing URL.
        ranked_path = temp / 'ranked_jobs.csv'
        ranked = pd.read_csv(ranked_path, keep_default_na=False, dtype=str)
        source_map = combined.set_index('job_url')['site'].to_dict()
        ranked['site'] = ranked['job_url'].map(source_map).fillna('')
        ranked.to_csv(ranked_path, index=False, encoding='utf-8-sig')
        progress('Importing into your existing database…')
        # Existing sync preserves IDs, status and notes. Set the input in a separate process.
        bridge = ('import sys; from pathlib import Path; import job_database as d; '
                  'd.SOURCE=Path(sys.argv[1]); c=d.connect(); d.sync(c); c.close()')
        result = subprocess.run([sys.executable, '-c', bridge, str(temp / 'ranked_jobs.csv')],
                                cwd=root, capture_output=True, text=True, encoding='utf-8', errors='replace',
                                env={**__import__('os').environ, 'PYTHONUTF8':'1'}, timeout=120)
        if result.returncode != 0:
            raise RuntimeError('Database import failed. Inspect the database before retrying.\n' + result.stderr)
        report.append(result.stdout.strip())
    return True, '\n'.join(report)


EMPLOYERS = {
    'SaskTel': 'https://jobs.sasktel.com/',
    'SaskPower': 'https://www.saskpower.com/careers/join-our-team/jobs-at-saskpower',
    'SaskEnergy': 'https://www.saskenergy.com/about-us/careers',
    'Farm Credit Canada': 'https://www.fcc-fac.ca/en/about-fcc/careers',
    'eHealth Saskatchewan': 'https://www.ehealthsask.ca/about-us/careers',
    'City of Regina': 'https://jobs.regina.ca/viewalljobs/',
    'Co-operators': 'https://www.cooperators.ca/en/about-us/careers',
    'Government of Saskatchewan': 'https://www.saskatchewan.ca/Residents/Jobs-Working-and-Training',
    'SaskJobs': 'https://www.saskjobs.ca/jsp/joborder/listing.jsp?catsort=0&filter_by=1&location=REGINA&page=1',
    'Canada Job Bank': 'https://www.jobbank.gc.ca/jobsearch/?d=50&fprov=SK&mid=22462&page=1&sort=D',
}


def manual_import(title, company, location, url, description, job_type='', root=ROOT, progress=lambda m: None):
    import pandas as pd
    title, company, location, url, description = (x.strip() for x in (title, company, location, url, description))
    if not all((title, company, location, description)) or not valid_url(url):
        raise ValueError('Enter title, company, location, a valid individual posting URL and the job description.')
    if not description_complete(description):
        raise ValueError('Paste a fuller job description (at least 40 words), including qualifications. A short test entry cannot be ranked reliably.')
    if url in EMPLOYERS.values():
        raise ValueError('Paste the individual job posting URL, not the careers directory.')
    db = root / 'career_intelligence.db'
    if db.exists():
        for j in load_jobs(db):
            if j['source_url'] == url or (j['data'].get('job_url_direct') == url and normalized(j['title']) == normalized(title)):
                return False, f'Already saved as job #{j["id"]:04d}. Existing details, status and notes were not changed.'
    frame = pd.DataFrame([dict(title=title, company=company, location=location, job_url=url, job_url_direct=url,
                              description=description, job_type=job_type, site='employer_direct', date_posted='',
                              min_amount='', max_amount='', interval='', currency='')])
    return import_frame(frame, ['Manual import: ' + title], progress, root)


def run_search(*args, **kwargs):
    with exclusive_search():
        return _collect_search(*args, **kwargs)


def run_saved(preset_id=None, scheduled=False, progress=lambda m:None, path=PRESETS,
              lock_path=SEARCH_LOCK, collect=None, day=None):
    collect=collect or _collect_search
    with exclusive_search(lock_path):
        with closing(preset_db(path)) as c, c:
            row=c.execute('SELECT * FROM presets WHERE scheduled=1' if scheduled else 'SELECT * FROM presets WHERE id=?',
                          () if scheduled else (preset_id,)).fetchone()
            if row is None: return False, 'No daily search enabled.' if scheduled else 'Saved search not found.'
            cfg=preset_config(**json.loads(row['config']))
            if scheduled and 'linkedin' in cfg['sources']: return False, 'LinkedIn is not enabled for unattended searches.'
            day=day or date.today().isoformat()
            if scheduled and c.execute("SELECT 1 FROM runs WHERE day=? AND mode='scheduled'",(day,)).fetchone():
                return False, 'Daily search already attempted today; no automatic retry.'
            run_id=c.execute('INSERT INTO runs(preset_id,name,mode,day,started,status,config) VALUES (?,?,?,?,?,?,?)',
               (row['id'],row['name'],'scheduled' if scheduled else 'manual',day,now_local(),'Running',row['config'])).lastrowid
        try:
            ok,report=collect(**cfg,progress=progress)
            status='Imported' if ok else 'No import'
        except Exception as exc:
            ok,report,status=False,str(exc),'Error'
        with closing(preset_db(path)) as c, c:
            c.execute('UPDATE runs SET finished=?,status=?,report=? WHERE id=?',(now_local(),status,report,run_id))
        return ok,report


def import_selected_sources(rows,root=ROOT,lock_path=SEARCH_LOCK,progress=lambda m:None):
    import pandas as pd
    rows=unique_import_rows(rows)
    if not rows or len(rows)>100: raise ValueError('Select 1–100 jobs per import.')
    with exclusive_search(lock_path):
        db=root/'career_intelligence.db'
        existing={j['source_url'] for j in load_jobs(db)} if db.exists() else set()
        fresh=[r for r in rows if r['job_url'] not in existing]
        report=[f'Selected: {len(rows)}; already saved exact URLs skipped: {len(rows)-len(fresh)}.']
        if not fresh: return False, '\n'.join(report+['No new URLs; existing records unchanged.'])
        return import_frame(pd.DataFrame(fresh,columns=IMPORT_COLUMNS),report,progress,root)


def unified_fetch(terms,location,days,limit,sources,boards,board_location='',progress=lambda m:None,
                  scrape=None,fetch=public_json,pause=10,board_pause=1.5,lock_path=SEARCH_LOCK,regional_keys=(),regional_location="",regional_fetch=None):
    if not sources and not boards and not regional_keys: raise ValueError('Select at least one source.')
    if sources: preset_config(terms,location,days,limit,sources)
    if not 1<=len(terms)<=8 or len(boards)>5: raise ValueError('Use 1–8 keywords and up to five employer boards.')
    rows=[]; report=[]
    with exclusive_search(lock_path):
        if sources:
            try:
                found,lines=_collect_search(terms,location,days,limit,progress,scrape=scrape,pause=pause,sources=sources,preview=True)
                rows.extend(found); report.extend(lines)
            except Exception as exc: report.append('Job platforms: '+str(exc))
        if boards:
            found,lines=fetch_boards(boards,fetch=fetch,progress=progress,pause=board_pause)
            matched=[r for r in found if employer_matches(r,terms,board_location)]
            rows.extend(matched); report.extend(lines)
            report.append(f'Employer boards: {len(matched)} of {len(found)} rows matched title/location filters. Posting age is not applied to employer boards.')
        if regional_keys:
            kwargs={'fetch':regional_fetch} if regional_fetch is not None else {}
            found,lines=fetch_regional(regional_keys,terms,regional_location,progress,**kwargs)
            rows.extend(found); report.extend(lines)
    unique=unique_import_rows(rows)
    report.append(f'Combined preview: {len(unique)} unique URLs; nothing saved yet.')
    return unique,report
