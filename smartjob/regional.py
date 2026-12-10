"""User-initiated official RSS snapshots; no page scraping or retries."""
from urllib.parse import urlsplit, urljoin
import re
import xml.etree.ElementTree as ET
from .boards import import_row, plain_description, unique_import_rows, employer_matches
from .diagnostics import classify_source, record_source

FEEDS = {
 'rss_saskjobs': ('SaskJobs · Saskatchewan', 'https://www.saskjobs.ca/jsp/joborder/listing-rss-2.0.xml?catsort=0&filter_by=1&page=1', ('www.saskjobs.ca','saskjobs.ca')),
 'rss_saskjobs_regina': ('SaskJobs · Regina', 'https://www.saskjobs.ca/jsp/joborder/listing-rss-2.0.xml?catsort=0&filter_by=1&location=REGINA&page=1', ('www.saskjobs.ca','saskjobs.ca')),
 'rss_manitoba': ('Manitoba Government · All positions', 'https://jobsearch.gov.mb.ca/rss/newJobPostingsFeed.rss', ('jobsearch.gov.mb.ca',)),
 'rss_manitoba_it': ('Manitoba Government · IT', 'https://jobsearch.gov.mb.ca/rss/newJobPostingsFeed.rss?categoryID=14', ('jobsearch.gov.mb.ca',)),
}
PORTALS = (
 ('Canada Job Bank','https://www.jobbank.gc.ca/jobsearch/','Manual import; automated access restricted; publisher XML feed by request.'),
 ('GC Jobs','https://www.canada.ca/en/services/jobs/opportunities/government.html','Manual import; no unrestricted live feed verified.'),
 ('Saskatchewan Public Service','https://www.saskatchewan.ca/residents/jobs-working-and-training/careers-in-the-saskatchewan-public-service/','Manual import; provincial government vacancies.'),
 ('SaskJobs','https://www.saskjobs.ca/jsp/joborder/listing.jsp','Public RSS snapshots or manual import.'),
 ('Manitoba Government','https://jobsearch.gov.mb.ca/rssFeeds.action','Public RSS snapshots or manual import.'),
)
MAX_BYTES = 3 * 1024 * 1024
MAX_ITEMS = 300

def fetch_rss(key):
    import requests
    url=FEEDS[key][1]
    with requests.get(url,headers={'Accept':'application/rss+xml, application/xml, text/xml','User-Agent':'SmartJob/17.4 (manual RSS reader)'},timeout=(8,25),stream=True,allow_redirects=False) as r:
        if r.status_code!=200: raise ValueError(f'Provider returned HTTP {r.status_code}; no automatic retry.')
        buf=bytearray()
        for chunk in r.iter_content(65536):
            buf.extend(chunk)
            if len(buf)>MAX_BYTES: raise ValueError('Feed exceeds size limit.')
        return bytes(buf)

def parse_rss(key, raw):
    label,base,hosts=FEEDS[key]
    if len(raw)>MAX_BYTES: raise ValueError('Feed exceeds size limit.')
    # Reject DTD/entity declarations including UTF-16/32 encodings before parsing.
    if b'\x00' in raw or re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',raw,re.I): raise ValueError('Unsupported XML encoding or declaration.')
    try: root=ET.fromstring(raw)
    except ET.ParseError as exc: raise ValueError('Invalid RSS response.') from exc
    if root.tag!='rss' or root.find('channel') is None: raise ValueError('Expected RSS 2.0 feed; no usable snapshot.')
    items=root.findall('./channel/item'); rows=[]; skipped=0
    def field(item,*names):
        for child in item:
            if child.tag.rsplit('}',1)[-1].lower() in names and child.text and child.text.strip(): return child.text.strip()
        return ''
    for item in items[:MAX_ITEMS]:
        title=plain_description(field(item,'title'))
        link=urljoin(base,field(item,'link')) if field(item,'link') else ''
        try:
            p=urlsplit(link)
            safe=p.scheme in ('http','https') and p.hostname in hosts and p.username is None and p.port is None and p.path not in ('','/') and link!=base
        except ValueError: safe=False
        if not title or not safe: skipped+=1; continue
        company=plain_description(field(item,'company','employer','organization','department')) or 'Employer not stated'
        location=plain_description(field(item,'location','city','joblocation'))
        # RSS dates describe publication in the feed, not necessarily the job's original posting date.
        # Keep summaries deliberately incomplete: no qualification recommendation from a feed alone.
        summary=plain_description(field(item,'description','summary'))
        snippet=' '.join(re.findall(r'\b\w+\b',summary)[:22])
        desc='RSS preview only. Verify the original posting. '+snippet
        row=import_row(title=title,company=company,location=location,job_url=link,description=desc,site=key)
        if row: rows.append(row)
        else: skipped+=1
    return unique_import_rows(rows),len(items),skipped

def fetch_regional(keys, terms=(), place='', progress=lambda m:None, fetch=fetch_rss, health_path=None):
    keys=list(dict.fromkeys(keys))
    if not 1<=len(keys)<=2 or any(k not in FEEDS for k in keys): raise ValueError('Choose one or two supported regional feeds.')
    rows=[]; report=[]
    for key in keys:
        label=FEEDS[key][0]; progress('Fetching '+label)
        try:
            found,total,skipped=parse_rss(key,fetch(key))
            matched=[r for r in found if employer_matches(r,terms,place)]
            rows.extend(matched)
            status,detail=classify_source(len(found),(),bool(total and not found))
            report.append(f'{label}: {len(matched)} matched of {len(found)} usable URLs; feed contains {total} entries; {skipped} invalid entries skipped among first {MAX_ITEMS}. Dates and full requirements not verified.')
        except Exception as exc:
            found=[]; status,detail=classify_source(0,[str(exc)],True); report.append(f'{label}: {exc}')
        if not record_source(key,label,'Regional RSS',len(found),status,detail,health_path): report.append('Source health history could not be saved.')
    return unique_import_rows(rows),report
