"""Additional public career-board adapters. Read-only, bounded, user initiated."""
import re
from datetime import date
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

MAX_XML = 12 * 1024 * 1024


def public_xml(url):
    import requests
    with requests.get(url, headers={'Accept':'application/xml,text/xml','User-Agent':'SmartJob/17.5 (manual public board reader)'}, timeout=(8,25), stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError(f'Provider returned HTTP {response.status_code}. Verify permitted access; no automatic retry.')
        buf=bytearray()
        for chunk in response.iter_content(65536):
            buf.extend(chunk)
            if len(buf)>MAX_XML: raise ValueError('Board response exceeds 12 MiB.')
        return bytes(buf)


def text(value):
    return value.strip() if isinstance(value,str) else ''


def workable_rows(cfg,data):
    from .boards import import_row, plain_description, unique_import_rows
    if not isinstance(data,dict) or not isinstance(data.get('jobs'),list):
        raise ValueError('Unexpected Workable public board response.')
    rows=[]
    for item in data['jobs']:
        if not isinstance(item,dict) or item.get('state') in ('draft','closed','archived','internal','confidential'): continue
        loc=item.get('location')
        if isinstance(loc,dict):
            location=text(loc.get('location_str')) or ', '.join(dict.fromkeys(text(loc.get(k)) for k in ('city','region','country') if text(loc.get(k))))
        else:
            location=text(loc) or ', '.join(dict.fromkeys(text(item.get(k)) for k in ('city','state','country') if text(item.get(k))))
        workplace=item.get('workplace_type') or (loc.get('workplace_type') if isinstance(loc,dict) else None)
        if workplace=='remote' or (not workplace and item.get('telecommuting') is True):
            if 'remote' not in location.lower(): location=' · '.join(x for x in (location,'Remote') if x)
        elif workplace=='hybrid' and 'hybrid' not in location.lower(): location=' · '.join(x for x in (location,'Hybrid') if x)
        published=text(item.get('published_on'))[:10]
        try: published=date.fromisoformat(published).isoformat()
        except ValueError: published=''
        description=plain_description(text(item.get('full_description')) or text(item.get('description')))
        req=plain_description(text(item.get('requirements')))
        if req and req not in description: description='\n'.join(x for x in (description, 'Requirements\n'+req) if x)
        links=[text(item.get(k)) for k in ('shortlink','application_url','url')]
        def safe(link):
            try:
                p=urlsplit(link); host=p.hostname or ''
                return p.scheme=='https' and p.username is None and p.port is None and (host=='apply.workable.com' or host==cfg['slug'].lower()+'.workable.com') and bool(p.path.strip('/'))
            except ValueError: return False
        link=next((x for x in links if safe(x)), '')
        row=import_row(title=text(item.get('title')), company=cfg['name'], location=location, job_url=link, description=description, job_type=text(item.get('employment_type')), date_posted=published, site='ats_workable')
        if row: rows.append(row)
    return unique_import_rows(rows)


def personio_rows(cfg,raw):
    from .boards import import_row, plain_description, unique_import_rows
    if not isinstance(raw,bytes) or len(raw)>MAX_XML or b'\x00' in raw or re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',raw,re.I):
        raise ValueError('Unsupported XML response or declaration.')
    try: root=ET.fromstring(raw)
    except ET.ParseError as exc: raise ValueError('Invalid Personio XML response.') from exc
    if root.tag!='workzag-jobs': raise ValueError('Expected Personio job feed.')
    rows=[]
    for pos in root.findall('position'):
        ident=text(pos.findtext('id'))
        if not re.fullmatch(r'[0-9]{1,20}',ident): continue
        locations=[text(pos.findtext('office'))]+[text(x.text) for x in pos.findall('./additionalOffices/office')]
        desc=[]
        for section in pos.findall('./jobDescriptions/jobDescription'):
            value=plain_description(section.findtext('value'))
            if value: desc.append('\n'.join(x for x in (text(section.findtext('name')),value) if x))
        job_type=' / '.join(dict.fromkeys(x for x in (text(pos.findtext('schedule')),text(pos.findtext('employmentType'))) if x))
        # createdAt is not a publication date.
        row=import_row(title=text(pos.findtext('name')),company=cfg['name'],location='; '.join(dict.fromkeys(x for x in locations if x)),job_url=cfg['url']+'/job/'+ident,description='\n'.join(desc),job_type=job_type,site='ats_personio')
        if row: rows.append(row)
    return unique_import_rows(rows)
