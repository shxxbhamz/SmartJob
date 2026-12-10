"""SmartJob 1.0 release candidate: local-first career workspace."""
from collections import Counter
from contextlib import closing
from datetime import date
from html import escape
import hashlib
import json
import sqlite3
import sys
import time
from datetime import timedelta
from smartjob.database import initialize_workspace
from smartjob.regional import FEEDS, PORTALS, fetch_regional
from smartjob.assistant import (AI_SYSTEM, AI_TASKS, build_ai_prompt)
from smartjob.boards import (CATALOG, board_config, board_endpoint, board_registry, board_rows, delete_board, employer_matches, fetch_board, fetch_board_report, fetch_boards, filter_source_rows, import_row, job_source, list_boards, parse_job_csv, plain_description, public_json, save_board, smartrecruiters_row, unique_import_rows)
from smartjob.calendar_model import (CALENDAR_CLOSED, CALENDAR_COLORS, CALENDAR_KINDS, calendar_date, calendar_events, calendar_grid, calendar_shift_month, calendar_summary)
from smartjob.common import (now_local, salary, valid_url)
from smartjob.config import (BOARD_NAMES, DB, DEFAULT_TERMS, HEALTH_FILENAME, IMPORT_COLUMNS, PRESETS, PROFILE, ROOT, SEARCH_LOCK, SOURCES, STATUSES)
from smartjob.database import (load_jobs, read_imports, save_job)
from smartjob.diagnostics import (blank_missing, classify_source, health_connection, health_records, record_source)
from smartjob.diary import (DIARY_DATE_LABELS, DIARY_DATE_WIDGETS, DIARY_FIELDS, DIARY_TASKS, _diary_event, diary_add_note, diary_index, diary_read, diary_save, display_event_time, init_diary, move_application, remove_diary_date)
from smartjob.discovery import (EMPLOYERS, _collect_search, import_frame, import_selected_sources, manual_import, run_saved, run_search, unified_fetch)
from smartjob.documents import (DOC_KINDS, DOC_LIMIT, DOC_MIMES, DOC_PURPOSES, add_document, archive_document, doc_label, document_bytes, document_list, init_documents, job_document_list, link_document, unlink_document, validate_document)
from smartjob.duplicates import (TRACKING_KEYS, canonical_listing_url, duplicate_candidates, duplicate_hide, location_key)
from smartjob.matching import (DEFAULT_PROFILE, EXCLUDED, NEEDS_REVIEW, ROLE_ALIASES, description_complete, filter_jobs, normalized, personalize, phrase_in_title, read_profile, write_profile)
from smartjob.presets import (delete_preset, exclusive_search, list_presets, preset_config, preset_db, recent_runs, save_preset, set_daily)


PAGES = {
    'Dashboard': ('dashboard', 'Your career workspace at a glance.'),
    'Discover jobs': ('search', 'Build a search across your selected job boards.'),
    'Job explorer': ('work_outline', 'Review opportunities and shortlist the right ones.'),
    'Saved searches': ('schedule', 'Reusable search configurations, run when you need them.'),
    'Calendar': ('calendar_month', 'Application deadlines, follow-ups and interviews in one place.'),
    'Documents': ('folder_open', 'Keep local document versions and link them to applications.'),
    'Job diary': ('book', 'Your personal application workspace, notes and activity history.'),
    'Applications': ('checklist', 'Manage your application pipeline and next steps.'),
    'Job sources': ('language', 'Connect public employer boards and import portable job data.'),
    'Regional portals': ('account_balance', 'Official job feeds and government career portals.'),
    'Source health': ('monitor_heart', 'Review actual source results and access errors from your searches.'),
    'Employers': ('apartment', 'Visit career portals or import a vacancy directly.'),
    'Duplicates': ('content_copy', 'Compare suspected duplicate listings before applying twice.'),
    'Analytics': ('bar_chart', 'Understand your saved listings and application activity.'),
    'AI assistant': ('auto_awesome', 'Prepare a tailored ChatGPT prompt for any saved opportunity.'),
    'My profile': ('person', 'Manage your qualifications, career goals and preferences.'),
}


CSS = """
<style>
/* Local theme: native inputs stay accessible and inherit Streamlit's theme. */
[data-testid="stMainBlockContainer"] {padding-top: 2.4rem; padding-bottom: 3rem; max-width: 1500px;}
[data-testid="stSidebar"] {background:#111722; border-right:1px solid #293447;}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {padding-top: .4rem;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:.35rem;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {color:#aab8cd;}
[data-testid="stSidebar"] [data-testid="stButton"] button {
  justify-content:flex-start; text-align:left; padding:.67rem .8rem; min-height:2.8rem;
  background:transparent; color:#c8d2e2; border:1px solid transparent; border-radius:9px;
  font-weight:500; transition:background .15s,border-color .15s; }
[data-testid="stSidebar"] [data-testid="stButton"] button p {color:inherit; font-size:.94rem;}
[data-testid="stSidebar"] [data-testid="stButton"] button:hover {background:#202c40;color:#f5f8ff;border-color:#35465e;}
[data-testid="stSidebar"] [data-testid="stButton"] button[kind="primary"] {background:#243c59;color:#e6f2ff;border-color:#375778;box-shadow:inset 3px 0 #69a9ff;}
[data-testid="stSidebar"] [data-testid="stButton"] button:focus-visible {outline:2px solid #80b7ff;outline-offset:2px;}
.sj-brand {display:flex;align-items:center;gap:11px;margin:0 0 15px;color:#f4f7ff;}
.sj-logo {display:grid;place-items:center;width:42px;height:42px;border-radius:12px;background:#3478ce;color:white;font-size:19px;font-weight:800;letter-spacing:-1px;}
.sj-brand strong {font-size:1.3rem;letter-spacing:-.6px;display:block;line-height:1.2;}
.sj-brand small {font-size:.72rem;color:#92a5bf;}
.sj-navlabel {text-transform:uppercase;letter-spacing:.11em;font-size:.65rem;font-weight:700;color:#8295b1;margin:14px 0 5px 8px;}
.sj-local {border-top:1px solid #293447;margin:20px 0 0;padding:14px 8px;color:#9aabc2;font-size:.78rem;}
.sj-dot {display:inline-block;background:#51c99a;width:8px;height:8px;border-radius:50%;margin-right:7px;}
.sj-kicker {text-transform:uppercase;letter-spacing:.13em;font-size:.72rem;font-weight:700;color:#78a7e5;margin-bottom:.4rem;}
.sj-title {font-size:2.05rem;font-weight:750;line-height:1.15;letter-spacing:-.045em;margin:0;overflow-wrap:anywhere;}
.sj-subtitle {font-size:.92rem;opacity:.76;margin:.55rem 0 1.25rem;}
.sj-job-title {font-size:1.07rem;font-weight:680;line-height:1.4;overflow-wrap:anywhere;margin-bottom:.25rem;}
.sj-company {font-size:.85rem;opacity:.8;overflow-wrap:anywhere;margin-bottom:.4rem;}
.sj-tag {display:inline-block;font-size:.73rem;font-weight:600;padding:.25rem .55rem;border-radius:6px;margin:.25rem .2rem .15rem 0; background:rgba(127,143,164,.15);}
.sj-green {background:rgba(28,155,112,.16);color:#43bc8e;}
.sj-amber {background:rgba(221,155,45,.15);color:#dca44d;}
.sj-blue {background:rgba(74,145,240,.15);color:#75adf8;}
.sj-score {font-size:1.9rem;font-weight:750;line-height:1.1;font-variant-numeric:tabular-nums;}
.sj-muted {font-size:.75rem;opacity:.7;}
.sj-track {height:5px;background:rgba(127,143,164,.25);border-radius:6px;margin-top:7px;overflow:hidden;}
.sj-fill {height:100%;background:#72a5eb;border-radius:6px;}
[data-testid="stMetric"] {padding: .9rem 1rem; border-radius: 12px;}
[data-testid="stMetricValue"] {font-weight:700;letter-spacing:-.05em;font-size:2rem;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px;}
[data-testid="stButton"] button, [data-testid="stLinkButton"] a {border-radius:9px;font-weight:550;}
@media(max-width:700px){.sj-title{font-size:1.65rem;} [data-testid="stMainBlockContainer"]{padding-top:1.8rem;}}

.sj-cal-scroll {overflow-x:auto;width:100%;}
.sj-calendar {border-collapse:separate!important;border-spacing:5px!important;table-layout:fixed;width:100%;min-width:650px;color:inherit;}
.sj-calendar th {font-size:.78rem;opacity:.75;text-align:center;padding:6px!important;border:0!important;}
.sj-calendar td {height:104px;vertical-align:top;padding:7px!important;border:1px solid rgba(127,143,164,.26)!important;border-radius:9px;background:rgba(127,143,164,.045);overflow-wrap:anywhere;}
.sj-calendar td.sj-cal-out {background:transparent;border:0!important;}
.sj-calendar td.sj-cal-today {border:2px solid #69a9ff!important;background:rgba(74,145,240,.09);}
.sj-cal-number {font-weight:700;font-size:.85rem;margin-bottom:5px;}
.sj-cal-today-label {font-size:.65rem;color:#78a7e5;}
.sj-cal-event {border-left:3px solid;padding:3px 5px;margin:4px 0;background:rgba(127,143,164,.12);border-radius:4px;font-size:.73rem;line-height:1.25;}
.sj-cal-event small {font-size:.65rem;opacity:.78;display:block;}
.sj-cal-legend {display:flex;flex-wrap:wrap;gap:12px;font-size:.78rem;opacity:.88;margin:8px 0;}
.sj-cal-legend span,.sj-cal-type {padding-left:7px;}
.sj-cal-type {font-size:.78rem;border-left:3px solid;margin-bottom:7px;}
</style>
"""


def html(st, value):
    st.markdown(value, unsafe_allow_html=True)


def go_to(st, page, job_id=None):
    st.session_state['nav_v10'] = page
    if job_id is not None:
        st.session_state['pending_job_v10'] = job_id
        st.session_state['detail_job_v10'] = job_id
    elif page == 'Job explorer':
        st.session_state.pop('detail_job_v10', None)
        st.session_state.pop('pending_job_v10', None)


NAV = {
    'Dashboard': ('Dashboard',),
    'Find jobs': ('Discover jobs','Saved searches','Employers'),
    'My jobs': ('Job explorer','Duplicates'),
    'Applications': ('Applications','Job diary'),
    'Calendar': ('Calendar',),
    'Documents': ('Documents',),
    'Career assistant': ('AI assistant',),
    'Analytics': ('Analytics',),
    'Settings': ('My profile','Source health','Job sources','Regional portals'),
}
ROUTE_LABELS = {'Discover jobs':'Search','Employers':'Add a job','Job explorer':'Saved jobs',
                'Applications':'Pipeline','Job diary':'Job diary','My profile':'Profile',
                'Job sources':'Advanced sources','Regional portals':'Regional feeds'}

def navigation_group(page):
    return next((name for name, routes in NAV.items() if page in routes), 'Dashboard')

def sidebar(st):
    page = st.session_state.setdefault('nav_v10', 'Dashboard')
    if page not in PAGES:
        page = 'Dashboard'; st.session_state['nav_v10'] = page
    group = navigation_group(page)
    with st.sidebar:
        html(st, '<div class="sj-brand"><div class="sj-logo">SJ</div><div><strong>SmartJob</strong><small>Your career workspace</small></div></div>')
        for name, routes in NAV.items():
            route=routes[0]
            st.button(name, icon=f':material/{PAGES[route][0]}:', key='nav_btn_'+name,
                      type='primary' if group==name else 'tertiary', width='stretch', on_click=go_to,args=(st,route))
        html(st, '<div class="sj-local"><span class="sj-dot"></span>Local workspace<br>1.0 RC1 · Private SQLite storage</div>')
    return page


def heading(st, page):
    group=navigation_group(page)
    title='Career overview' if page=='Dashboard' else group
    html(st, f'<div class="sj-kicker">SmartJob / {escape(group)}</div><h1 class="sj-title">{escape(title)}</h1><div class="sj-subtitle">{escape(PAGES[page][1])}</div>')
    routes=NAV[group]
    if len(routes)>1:
        for col, route in zip(st.columns(len(routes)),routes):
            col.button(ROUTE_LABELS.get(route,route),key='section_'+route,
                       type='primary' if page==route else 'secondary',width='stretch',on_click=go_to,args=(st,route))
        st.divider()


def review_class(review):
    return 'sj-green' if review=='Review first' else 'sj-amber' if review in (NEEDS_REVIEW,'Review manually','Insufficient information') else 'sj-blue' if review==EXCLUDED else ''


def tags(j):
    return f'<span class="sj-tag {review_class(j["review"])}">{escape(j["review"])}</span><span class="sj-tag">{escape(job_source(j))}</span><span class="sj-tag">{escape(j["status"])}</span>'


def active_jobs(jobs):
    return [j for j in jobs if not j['expired'] and not j['excluded'] and j['status']!='Skip']


def open_job(st, job_id):
    st.session_state['detail_job_v10']=job_id
    st.session_state['pending_job_v10']=job_id
    st.session_state['nav_v10']='Job explorer'


def clear_detail(st):
    st.session_state.pop('detail_job_v10',None)
    st.session_state.pop('pending_job_v10',None)


def shortlist(st, job_id):
    # Only promote an untracked record; never clobber a later status or note.
    try:
        with closing(sqlite3.connect(DB,timeout=10)) as conn, conn:
            cur=conn.execute("UPDATE jobs SET status='Shortlisted' WHERE id=? AND status='Not applied'",(job_id,))
        st.session_state['saved_message'] = f'Job #{job_id:04d} shortlisted.' if cur.rowcount else 'Status already changed; open the job to review.'
    except sqlite3.Error as exc:
        st.session_state['error_message']=str(exc)


def job_card(st,j,key):
    p=j['data']
    with st.container(border=True):
        left,right=st.columns([4,1])
        with left:
            html(st,f'<div class="sj-job-title">{escape(j["title"])}</div><div class="sj-company">{escape(j["company"])} · {escape(j["location"])}</div>'+tags(j))
            st.caption(f'{salary(p)} • Closing: {p.get("closing_date") or "Unknown"}')
        with right:
            points=max(0,min(100,int(j['points'])))
            html(st,f'<div class="sj-muted">Relevance</div><div class="sj-score">{points}<span class="sj-muted"> pts</span></div><div class="sj-track"><div class="sj-fill" style="width:{points}%"></div></div>')
        if j['requirement_warning']:
            st.caption(j['requirement_warning'])
        a,b,c=st.columns(3)
        a.button('Review job',key=key+'_review',icon=':material/arrow_forward:',width='stretch',on_click=open_job,args=(st,j['id']))
        if j['status']=='Not applied' and not j['expired'] and not j['excluded']:
            b.button('Shortlist',key=key+'_short',icon=':material/bookmark_add:',width='stretch',on_click=shortlist,args=(st,j['id']))
        if valid_url(j['source_url']):
            c.link_button('Original listing',j['source_url'],icon=':material/open_in_new:',width='stretch')


def count_chart(st, values, label):
    import pandas as pd
    counts=Counter(values)
    if not counts:
        st.info('No data yet.')
        return
    frame=pd.DataFrame(counts.most_common(),columns=[label,'Listings'])
    st.bar_chart(frame,x=label,y='Listings',horizontal=True,height=max(180,min(360,40*len(frame)+60)),color='#639ce4')


def dashboard(st,jobs):
    active=active_jobs(jobs)
    recommended=[j for j in active if j['review']=='Review first' and j['status'] in ('Not applied','Shortlisted')]
    metrics=[('Saved jobs',len(jobs)),('Review first',len(recommended)),('Shortlisted',sum(j['status']=='Shortlisted' for j in jobs)),('Applied',sum(j['status']=='Applied' for j in jobs)),('Interviews',sum(j['status']=='Interview' for j in jobs))]
    for col,(label,value) in zip(st.columns(5),metrics): col.metric(label,value,border=True)
    st.caption('Saved records, not verified live vacancies. Scores are relevance points, not hiring probabilities. Applied counts the current stage only.')
    a,b,c=st.columns(3)
    a.button('Discover new jobs',icon=':material/search:',type='primary',width='stretch',on_click=go_to,args=(st,'Discover jobs'))
    b.button('Browse saved jobs',icon=':material/work_outline:',width='stretch',on_click=go_to,args=(st,'Job explorer'))
    c.button('Track applications',icon=':material/checklist:',width='stretch',on_click=go_to,args=(st,'Applications'))
    st.button('Open personal job diary',icon=':material/book:',width='stretch',on_click=go_to,args=(st,'Job diary'))
    main,side=st.columns([3,2])
    with main:
        st.subheader('Recommended opportunities')
        if not recommended: st.info('No high-priority jobs to review. Try broadening your search.')
        for j in recommended[:4]: job_card(st,j,f'dashboard_{j["id"]}')
        alternatives=[j for j in active if j['review'] in (NEEDS_REVIEW,'Review manually') and j['status']=='Not applied']
        if alternatives:
            st.subheader('Worth a closer look')
            for j in alternatives[:2]: job_card(st,j,f'dashboard_check_{j["id"]}')
    with side:
        calendar_dashboard(st,jobs)
        with st.container(border=True):
            st.subheader('Top sources')
            count_chart(st,[job_source(j) for j in jobs],'Source')
            st.button('View analytics',key='dash_analytics',width='stretch',on_click=go_to,args=(st,'Analytics'))
            st.caption(f'{len(duplicate_candidates(active))} potential duplicate pairs among visible records')
            st.button('Review duplicates',key='dash_dups',width='stretch',on_click=go_to,args=(st,'Duplicates'))
        with st.container(border=True):
            st.subheader('Recent imports')
            for r in read_imports()[:4]:
                st.text(f"Import #{r['id']} · {r['rows_read']} rows")
                st.caption(r['imported_at'][:19].replace('T',' '))
            st.caption('Imports are collection events, not live vacancy verification.')
    st.caption(f"{sum(j['excluded'] for j in jobs)} preference exclusions · {sum(j['expired'] for j in jobs)} past deadlines · {sum(j['status']=='Skip' for j in jobs)} skipped (counts may overlap).")


def legacy_discover_page(st,profile):
    st.button('More job sources',icon=':material/language:',on_click=go_to,args=(st,'Job sources'))
    st.caption('Only search sources where automated access is permitted. LinkedIn has previously rate-limited this project; leave it off unless permitted. Google Jobs is not enabled.')
    a,b=st.columns([3,2])
    with a:
        with st.container(border=True):
            st.subheader('Search builder')
            raw=st.text_area('Keywords · one per line', '\n'.join(profile['career_goals'][:8]) or DEFAULT_TERMS,height=180)
            location=st.text_input('Canadian location',(profile['locations'] or [''])[0])
            sources=st.multiselect('Job platforms',list(SOURCES),default=['indeed'],format_func=lambda x:SOURCES[x])
            c,d=st.columns(2)
            days=c.selectbox('Posted within',[1,3,7,14,30],index=2,format_func=lambda n:f'{n} days')
            limit=d.selectbox('Target results per combination',[10,20,30],index=0)
    terms=list(dict.fromkeys(t.strip() for t in raw.splitlines() if t.strip()))
    combos=len(terms)*len(sources)
    allowed=bool(1<=len(terms)<=8 and sources and 0<combos<=16 and location.strip())
    with b:
        with st.container(border=True):
            st.subheader('Search plan')
            st.metric('Keyword / source combinations',f'{combos} / 16',border=True)
            st.progress(min(combos/16,1.0))
            c,d=st.columns(2)
            c.metric('Keywords',len(terms)); d.metric('Platforms',len(sources))
            st.metric('Target listing count',combos*limit)
            st.caption('Targets, not guaranteed results or HTTP request counts. Each combination can involve multiple requests. Sources have independent error handling and a delay between queries.')
            if not allowed: st.warning('Enter 1–8 keywords, a location, at least one source and no more than 16 combinations.')
            submitted=st.button('Search & import jobs',icon=':material/search:',type='primary',width='stretch',disabled=not allowed)
    with st.container(border=True):
        st.subheader('Save this search')
        name=st.text_input('Saved search name',placeholder='My weekly search')
        if st.button('Save configuration',disabled=not allowed or not name.strip(),icon=':material/bookmark_add:'):
            try:
                save_preset(name,preset_config(terms,location,days,limit,sources))
                st.success('Search configuration saved. Find it under Saved searches.')
            except (ValueError,sqlite3.Error) as exc: st.error(str(exc))
    if submitted:
        progress=st.empty()
        try:
            ok,report=run_search(terms,location.strip(),days,limit,progress.info,sources=sources)
            st.session_state['search_report']=(ok,report)
        except Exception as exc: st.session_state['search_report']=(False,str(exc))
        finally: progress.empty()
    if 'search_report' in st.session_state:
        ok,report=st.session_state['search_report']
        with st.container(border=True):
            st.subheader('Latest search report')
            (st.success if ok else st.warning)('Import completed. Check the report for partial results.' if ok else 'No successful import reported. Review the details.')
            st.code(report,language=None,wrap_lines=True)
            st.button('Explore saved jobs',key='search_explore',on_click=go_to,args=(st,'Job explorer'))


def table(st,jobs,notes=False):
    import pandas as pd
    rows=[]
    for j in jobs:
        row={'ID':j['id'],'Title':j['title'],'Company':j['company'],'Location':j['location'],'Source':job_source(j),'Points':j['points'],'Review':j['review'],'Deadline':j['data'].get('closing_date') or 'Unknown','Status':j['status']}
        if notes: row['Notes']=j['notes']
        rows.append(row)
    st.dataframe(pd.DataFrame(rows),hide_index=True,width='stretch')


def picker(st,jobs,key,label='Select a job'):
    lookup={j['id']:j for j in jobs}
    if not lookup: return None
    pending=st.session_state.pop('pending_job_v10',None)
    if pending in lookup: st.session_state[key]=pending
    elif st.session_state.get(key) not in lookup: st.session_state[key]=next(iter(lookup))
    selected=st.selectbox(label,list(lookup),key=key,format_func=lambda i:f'#{i:04d} · {lookup[i]["title"]} — {lookup[i]["company"]}')
    return lookup[selected]


def explorer(st,jobs,profile):
    detail=st.session_state.get('detail_job_v10')
    lookup={j['id']:j for j in jobs}
    if detail in lookup:
        st.button('Back to job explorer',icon=':material/arrow_back:',on_click=clear_detail,args=(st,))
        render_details(st,lookup[detail],profile)
        return
    with st.container(border=True):
        query=st.text_input('Search titles, employers or locations',placeholder='Job title or employer')
        a,b,c=st.columns(3)
        sources=a.multiselect('Sources',sorted({job_source(j) for j in jobs}))
        statuses=b.multiselect('Application status',STATUSES)
        reviews=c.multiselect('Relevance',['Review first','Review manually',NEEDS_REVIEW,'Insufficient information','Low relevance',EXCLUDED,'Deadline passed'])
        with st.expander('More filters'):
            minimum=st.slider('Minimum relevance points',0,100,0)
            a,b=st.columns(2)
            expired=a.checkbox('Include jobs with passed deadlines')
            latest=a.checkbox('Only latest import')
            excluded=b.checkbox('Show excluded jobs')
            skipped=b.checkbox('Show skipped jobs')
    visible=filter_jobs(jobs,query,statuses,reviews,minimum,expired,latest,excluded)
    visible=[j for j in visible if (skipped or 'Skip' in statuses or j['status']!='Skip') and (not sources or job_source(j) in sources)]
    a,b=st.columns([2,1])
    a.subheader(f'{len(visible)} matching listings')
    view=b.radio('Display',['Cards','Table'],horizontal=True,label_visibility='collapsed')
    if not visible: st.info('No jobs match your filters.'); return
    if view=='Cards':
        size=6; pages=(len(visible)+size-1)//size
        page=st.selectbox('Results page',list(range(1,pages+1)),format_func=lambda p:f'{p} of {pages}')
        for j in visible[(page-1)*size:page*size]: job_card(st,j,f'explorer_{j["id"]}')
    else: table(st,visible)
    selected=picker(st,visible,'explorer_picker','Open any matching job')
    if selected: st.button('Open selected job',key='open_selected',on_click=open_job,args=(st,selected['id']),type='primary')


PIPELINE_STAGES = ('Shortlisted','Applied','Interview','Offer','Rejected')


STAGE_COLORS = {'Not applied':'#8295b1','Shortlisted':'#629cf0','Applied':'#e3b264',
                'Interview':'#b5a3ed','Offer':'#51c99a','Rejected':'#e48c91','Skip':'#8295b1'}


def move_from_board(st, job_id, expected, widget_key):
    try:
        target=st.session_state.get(widget_key,expected)
        changed=move_application(job_id,expected,target)
        st.session_state['saved_message']=f'Job #{job_id:04d}: {expected} → {target}. Diary updated.' if changed else 'Stage unchanged.'
    except (sqlite3.Error,ValueError,FileNotFoundError) as exc:
        st.session_state['error_message']=str(exc)
    finally:
        st.session_state.pop(widget_key,None)


def pipeline_sort(j, details, order):
    d=details.get(j['id'],{})
    if order=='Follow-up date': return (d.get('follow_up_on') or '9999-12-31',-j['points'],j['id'])
    if order=='Interview date': return (d.get('interview_on') or '9999-12-31',-j['points'],j['id'])
    if order=='Application deadline': return (j['data'].get('closing_date') or '9999-12-31',-j['points'],j['id'])
    if order=='Employer': return (j['company'].casefold(),j['title'].casefold(),j['id'])
    return (-j['points'],j['id'])


def pipeline_card(st,j,d,prefix='board'):
    jid=j['id']; key=f'{prefix}_{jid}'
    with st.container(border=True):
        html(st,f'<div class="sj-job-title">{escape(j["title"])}</div><div class="sj-company">{escape(j["company"])} · #{jid:04d}</div>')
        st.caption(f'{j["location"]} · {j["points"]} relevance pts')
        if j['expired']: st.caption('Recorded application deadline passed.')
        if j['excluded']: st.caption('Excluded by current preferences; kept in your history.')
        if d.get('applied_on'): st.caption('Applied: '+d['applied_on'])
        if d.get('follow_up_on'):
            due=d['follow_up_on']<=date.today().isoformat() and j['status'] not in ('Rejected','Skip','Offer')
            if due: st.warning('Follow-up due: '+d['follow_up_on'])
            else: st.caption('Follow-up: '+d['follow_up_on'])
        if d.get('interview_on'): st.caption('Interview: '+d['interview_on'])
        if j['notes']:
            with st.expander('Application notes'):
                st.text(j['notes'])
        st.button('Open diary',key=key+'_diary',icon=':material/book:',width='stretch',on_click=open_diary,args=(st,jid))
        widget_key=key+'_target'
        st.selectbox('Move to stage',STATUSES,index=STATUSES.index(j['status']),key=widget_key)
        st.button('Move application',key=key+'_move',width='stretch',on_click=move_from_board,args=(st,jid,j['status'],widget_key))


def tracker(st,jobs,profile):
    details=diary_index()
    for col,stage in zip(st.columns(5),PIPELINE_STAGES):
        col.metric(stage,sum(j['status']==stage for j in jobs),border=True)
    st.caption('Current stages, not lifetime application totals. Tracked jobs remain visible after deadlines or preference changes.')
    with st.container(border=True):
        a,b=st.columns([2,1])
        query=a.text_input('Find an application',placeholder='Search job title, employer or location',key='pipeline_query')
        view=b.radio('View',['Board','Table'],horizontal=True,key='pipeline_view')
        a,b=st.columns([2,1])
        stages=a.multiselect('Visible stages',STATUSES,default=list(PIPELINE_STAGES),key='pipeline_stages')
        order=b.selectbox('Sort within each stage',['Relevance','Follow-up date','Interview date','Application deadline','Employer'],key='pipeline_order')
        st.caption('Include Not applied or Skip to manage saved or archived records. Move stages manually; SmartJob never submits an application.')
    q=query.strip().casefold()
    visible=[j for j in jobs if j['status'] in stages and (not q or q in ' '.join([j['title'],j['company'],j['location']]).casefold())]
    visible.sort(key=lambda j:pipeline_sort(j,details,order))
    if not stages:
        st.info('Choose at least one stage.'); return
    if not visible:
        st.info('No records match these stages and filters. Shortlist a vacancy to get started.')
        st.button('Browse opportunities',key='pipeline_browse',on_click=go_to,args=(st,'Job explorer'))
    if view=='Table':
        if not visible: return
        import pandas as pd
        rows=[{'ID':j['id'],'Title':j['title'],'Company':j['company'],'Stage':j['status'],
               'Applied':details.get(j['id'],{}).get('applied_on') or '',
               'Follow-up':details.get(j['id'],{}).get('follow_up_on') or '',
               'Interview':details.get(j['id'],{}).get('interview_on') or '',
               'Deadline':j['data'].get('closing_date') or 'Unknown'} for j in visible]
        st.dataframe(pd.DataFrame(rows),hide_index=True,width='stretch')
        j=picker(st,visible,'pipeline_picker','Manage a saved application')
        if j: pipeline_card(st,j,details.get(j['id'],{}),'pipeline_table')
        return
    ordered=[stage for stage in STATUSES if stage in stages]
    for offset in range(0,len(ordered),3):
        group=ordered[offset:offset+3]
        cols=st.columns(3)
        for col,stage in zip(cols,group):
            with col:
                records=[j for j in visible if j['status']==stage]
                html(st,f'<div style="border-top:4px solid {STAGE_COLORS[stage]};border-radius:8px;padding:.7rem .25rem .3rem;font-weight:650;">{escape(stage)} · {len(records)}</div>')
                if not records:
                    st.caption('No applications in this stage.'); continue
                size=5; pages=(len(records)+size-1)//size
                page=1
                if pages>1:
                    page=st.selectbox('Page',list(range(1,pages+1)),key='pipeline_page_'+stage,format_func=lambda n:f'{n} of {pages}')
                for j in records[(page-1)*size:page*size]:
                    pipeline_card(st,j,details.get(j['id'],{}))
    st.caption('Stage changes are recorded in the job diary. Enter actual submission and interview dates in the diary; moving a card does not invent dates.')


def analytics(st,jobs):
    import pandas as pd
    active=active_jobs(jobs); imports=read_imports()
    metrics=[('Saved records',len(jobs)),('Visible by default',len(active)),('Import events',len(imports)),('Distinct employers',len({j['company'].strip().casefold() for j in jobs if j['company'].strip()}))]
    for col,(label,value) in zip(st.columns(4),metrics): col.metric(label,value,border=True)
    a,b=st.columns(2)
    with a:
        with st.container(border=True):
            st.subheader('Listing sources'); count_chart(st,[job_source(j) for j in jobs],'Source')
        with st.container(border=True):
            st.subheader('Personalized relevance'); count_chart(st,[j['review'] for j in jobs],'Review')
    with b:
        with st.container(border=True):
            st.subheader('Application stages'); count_chart(st,[j['status'] for j in jobs],'Stage')
        with st.container(border=True):
            st.subheader('Top employers')
            top=Counter(j['company'] or 'Unknown' for j in jobs).most_common(8)
            if top: st.bar_chart(pd.DataFrame(top,columns=['Employer','Listings']),x='Employer',y='Listings',horizontal=True,color='#639ce4')
            else: st.info('No employers yet.')
    with st.container(border=True):
        st.subheader('Import activity')
        if imports:
            df=pd.DataFrame(imports).sort_values('id').rename(columns={'id':'Import','rows_read':'Rows','imported_at':'Imported at'})
            df['Import']=df['Import'].map(lambda i:f'#{i:04d}')
            st.bar_chart(df,x='Import',y='Rows',color='#639ce4')
            st.dataframe(df,hide_index=True,width='stretch')
        else: st.info('No imports yet.')
        st.caption('Rows are import volumes, including previously saved listings. Historical search keywords and application stage changes were not recorded by earlier versions.')


EMPLOYER_CATEGORIES={'SaskTel':'Telecommunications · technology','SaskPower':'Utilities · student opportunities','SaskEnergy':'Energy · technology','Farm Credit Canada':'Finance · data','eHealth Saskatchewan':'Healthcare IT','City of Regina':'Municipal government','Co-operators':'Insurance · business','Government of Saskatchewan':'Public sector','SaskJobs':'Regional job board','Canada Job Bank':'National job board'}


def portals_page(st,profile):
    st.caption('Career directory and manual importing. These portals are not automatically scraped.')
    st.caption('Save a vacancy from any job website using its original link and description.')
    with st.expander('Optional career portal directory'):
        search=st.text_input('Find a portal',placeholder='Search employer or industry')
        selected=[(n,u) for n,u in EMPLOYERS.items() if search.casefold() in (n+' '+EMPLOYER_CATEGORIES.get(n,'')).casefold()]
        for offset in range(0,len(selected),2):
            cols=st.columns(2)
            for col,(name,url) in zip(cols,selected[offset:offset+2]):
                with col:
                    with st.container(border=True):
                        st.markdown(f'**{name}**'); st.caption(EMPLOYER_CATEGORIES.get(name,''))
                        st.link_button('Open careers portal',url,icon=':material/open_in_new:',width='stretch')
        if not selected: st.info('No portals match this search.')
    with st.container(border=True):
        st.subheader('Add an individual vacancy')
        with st.form('manual_job_v10'):
            a,b=st.columns(2)
            title=a.text_input('Exact job title'); company=b.text_input('Employer name')
            place=a.text_input('Job location',(profile['locations'] or [''])[0])
            kind=b.selectbox('Work type (if stated)',['','fulltime','parttime','internship','contract','temporary'])
            url=st.text_input('Individual job posting URL')
            description=st.text_area('Full description, requirements and deadline',height=220)
            submitted=st.form_submit_button('Rank & save vacancy',type='primary')
        if submitted:
            try: ok,message=manual_import(title,company,place,url,description,kind)
            except Exception as exc: ok,message=False,str(exc)
            st.session_state['manual_report']=(ok,message)
        if 'manual_report' in st.session_state:
            ok,message=st.session_state['manual_report']; (st.success if ok else st.warning)(message)
        st.caption('Verify the original listing. Manual imports may not include salary or posting date.')


def profile_page(st,profile):
    st.caption('Your profile is stored locally in job_preferences.json. Preferences change the dashboard ranking; they do not delete vacancies or verify eligibility.')
    with st.form('profile_preferences_v10'):
        with st.container(border=True):
            st.subheader('Education & experience')
            education=st.text_input('Education (include completion status)',profile['education'])
            experience_summary=st.text_area('Work experience and projects (facts only)',profile['experience_summary'],height=150)
            a,b=st.columns(2)
            skills=a.text_area('Skills · one per line','\n'.join(profile['skills']),height=160)
            certs=b.text_area('Certifications · one per line','\n'.join(profile['certifications']),height=160)
        with st.container(border=True):
            st.subheader('Career goals')
            a,b=st.columns(2)
            goals=a.text_area('Target roles · one per line','\n'.join(profile['career_goals']),height=150)
            locations=b.text_area('Preferred search locations · one per line','\n'.join(profile['locations']),height=150)
            work_types=st.multiselect('Preferred work types (empty = any)',['fulltime','parttime','internship','contract','temporary'],default=[x for x in profile['work_types'] if x in ('fulltime','parttime','internship','contract','temporary')])
        with st.container(border=True):
            st.subheader('Matching preferences')
            a,b=st.columns(2)
            preferred=a.text_area('Preferred title phrases','\n'.join(profile['preferred_titles']),height=130)
            blocked=b.text_area('Exclude title phrases','\n'.join(profile['excluded_titles']),height=130)
            years=st.slider('Experience mentioned: review threshold (years)',0,10,profile['experience_limit'])
            st.caption('Title exclusions are personal preferences, not inferred identity. General employment-equity statements do not exclude a vacancy.')
        saved=st.form_submit_button('Save profile',type='primary')
    if saved:
        lines=lambda x:list(dict.fromkeys(t.strip() for t in x.splitlines() if t.strip()))
        updated={'excluded_titles':lines(blocked),'preferred_titles':lines(preferred),'experience_limit':years,'education':education,'experience_summary':experience_summary,'skills':lines(skills),'certifications':lines(certs),'career_goals':lines(goals),'locations':lines(locations),'work_types':work_types}
        try: write_profile(updated)
        except OSError as exc: st.error(f'Could not save: {exc}')
        else:
            st.session_state['saved_message']='Profile saved. Rankings will reflect the updated preferences.'
            st.rerun()


def render_assistant(st,job,profile,prefix='detail'):
    if job['expired'] or job['excluded'] or job['review']=='Insufficient information': st.warning('Verify this listing before preparing an application.')
    task=st.radio('Choose a task',list(AI_TASKS),key=f'{prefix}_task_{job["id"]}',horizontal=True)
    prompt=build_ai_prompt(job,profile,task)
    st.caption('Review the candidate facts and remove private information before copying. No prompt is sent automatically; no Ollama or API required.')
    st.code(prompt,language=None,wrap_lines=True)
    a,b=st.columns(2)
    a.download_button('Download prompt',prompt,file_name=f'job_{job["id"]}_prompt.txt',mime='text/plain',key=f'{prefix}_download_{job["id"]}',width='stretch')
    b.link_button('Open ChatGPT','https://chatgpt.com/',icon=':material/open_in_new:',width='stretch')


def assistant_page(st,jobs,profile):
    st.info('Choose a saved job, generate a prompt and paste it into ChatGPT for analysis. No AI model is running in this app.')
    j=picker(st,jobs,'assistant_picker','Choose a vacancy')
    if not j: st.info('Import a vacancy first.'); return
    with st.container(border=True):
        html(st,f'<div class="sj-job-title">{escape(j["title"])}</div><div class="sj-company">{escape(j["company"])}</div>'+tags(j))
        render_assistant(st,j,profile,'assistant')


def render_details(st,j,profile):
    job_id=j['id']; p=j['data']
    with st.container(border=True):
        html(st,f'<div class="sj-job-title">{escape(j["title"])}</div><div class="sj-company">{escape(j["company"])} · {escape(j["location"])}</div>'+tags(j))
        a,b,c=st.columns(3)
        a.metric('Relevance',f'{j["points"]} pts'); b.text(salary(p)); b.caption('Pay as listed'); c.text(p.get('closing_date') or 'Unknown'); c.caption('Detected closing date')
        if j['requirement_warning']: st.warning(j['requirement_warning'])
        if j['excluded']: st.warning(j['preference_reason'])
        if j['expired']: st.warning('Recorded deadline passed; verify before applying.')
        direct=p.get('job_url_direct') or j['source_url']
        if str(p.get('check_application_link','')).lower()=='true':
            st.warning('A different listing may share this application URL. Verify the original listing.')
            direct=j['source_url']
        if valid_url(direct): st.link_button('Open application listing',direct,icon=':material/open_in_new:',type='primary')
        if direct!=j['source_url'] and valid_url(j['source_url']): st.link_button('Original job board listing',j['source_url'])
    left,right=st.columns([3,2])
    with left:
        with st.container(border=True):
            st.subheader('Job details')
            st.caption(f"Posted: {p.get('date_posted') or 'Unknown'} · Type: {p.get('job_type') or 'Unknown'} · Experience mentioned: {p.get('experience_years_mentioned') or 'Unknown'}")
            with st.expander('Why this job was ranked here',expanded=True):
                st.text(j['preference_reason'] or 'No match reasons recorded')
                st.text('Profile skill mentions: '+(', '.join(j['matched_profile_skills']) or 'None detected'))
                for snippet in j['evidence']: st.text(snippet)
                st.caption('Eligibility and mandatory qualifications require independent review.')
            st.text_area('Full job description',str(p.get('description') or 'No description available'),height=340,disabled=True,key=f'desc_v10_{job_id}')
    with right:
        with st.container(border=True):
            st.subheader('Application record')
            st.caption(f"#{job_id:04d} · First imported {j['first_seen'][:10]} · Last imported {j['last_seen'][:10]}")
            with st.form(f'edit_v10_{job_id}'):
                status=st.selectbox('Status',STATUSES,index=STATUSES.index(j['status']) if j['status'] in STATUSES else 0)
                notes=st.text_area('Notes',j['notes'],height=170)
                submitted=st.form_submit_button('Save application record',type='primary')
            if submitted:
                try: save_job(job_id,status,notes)
                except (sqlite3.Error,ValueError,FileNotFoundError) as exc: st.error(str(exc))
                else:
                    st.session_state['saved_message']=f'Job #{job_id:04d}: application record saved.'
                    st.rerun()
            st.button('Open job diary',icon=':material/book:',key=f'diary_open_{job_id}',width='stretch',on_click=open_diary,args=(st,job_id))
            st.button('Open AI assistant',icon=':material/auto_awesome:',key=f'ai_open_{job_id}',width='stretch',on_click=go_to,args=(st,'AI assistant',job_id))
            st.caption('Stored in SQLite. Excel reports are not updated automatically.')
    with st.expander('ChatGPT career assistant'):
        render_assistant(st,j,profile)


def duplicate_page(st,jobs):
    st.caption('Compare saved records, not verified vacancies. Matching titles or shared links can also occur for separate postings. Nothing is merged or deleted automatically.')
    show_skipped=st.checkbox('Include already skipped records',key='dup_skipped')
    candidates=duplicate_candidates(jobs if show_skipped else [j for j in jobs if j['status']!='Skip'])
    for col,(label,n) in zip(st.columns(3),[('Candidate pairs',len(candidates)),('Strong candidates',sum(c['level']=='Strong candidate' for c in candidates)),('Shared-link conflicts',sum(c['level']=='Shared URL — verify mismatch' for c in candidates))]):
        col.metric(label,n,border=True)
    levels=st.multiselect('Candidate type',['Strong candidate','Possible duplicate','Shared URL — verify mismatch'],key='dup_levels')
    if levels: candidates=[c for c in candidates if c['level'] in levels]
    if not candidates:
        st.info('No duplicate candidates found with these filters. This does not guarantee all vacancies are unique.')
        return
    labels={(c['a']['id'],c['b']['id']):c for c in candidates}
    pair=st.selectbox('Choose records to compare',list(labels),format_func=lambda k:f'#{k[0]:04d} / #{k[1]:04d} · {labels[k]["a"]["title"]} · {labels[k]["level"]}')
    candidate=labels[pair]
    st.subheader(candidate['level'])
    st.caption(' • '.join(candidate['evidence']))
    for col,j in zip(st.columns(2),(candidate['a'],candidate['b'])):
        with col:
            job_card(st,j,f'dup_{pair[0]}_{pair[1]}_{j["id"]}')
            st.caption(f'ID #{j["id"]:04d} · Posted: {j["data"].get("date_posted") or "Unknown"}')
            if j['notes']: st.text('Notes: '+j['notes'])
            if valid_url(j['data'].get('job_url_direct')): st.link_button('Employer application URL',j['data']['job_url_direct'])
            with st.expander('Full job description'):
                st.text_area('Description',str(j['data'].get('description') or 'Not available'),height=240,disabled=True,key=f'dup_desc_{j["id"]}')
    st.divider()
    st.subheader('Resolve after comparing')
    st.caption('If both records refer to the same vacancy, you may hide one untracked record by setting its status to Skip. IDs and data remain in SQLite; restore it using Show skipped jobs in Job explorer. Tracked jobs and notes are protected.')
    diary_data=diary_index()
    choices=[j for j in (candidate['a'],candidate['b']) if not diary_data[j['id']]['has_diary'] and j['status']=='Not applied' and not str(j['notes']).strip() and (candidate['b'] if j['id']==pair[0] else candidate['a'])['status']!='Skip']
    if choices:
        choice_map={j['id']:j for j in choices}
        hide_id=st.selectbox('Record to hide',list(choice_map),format_func=lambda i:f'#{i:04d} · {choice_map[i]["title"]} · {job_source(choice_map[i])}',key=f'dup_hide_{pair[0]}_{pair[1]}')
        hide=choice_map[hide_id]
        keep=pair[1] if hide['id']==pair[0] else pair[0]
        confirmed=st.checkbox('I checked the original postings and want to hide this duplicate.',key=f'dup_confirm_{pair[0]}_{pair[1]}_{hide["id"]}')
        if st.button('Hide selected duplicate',disabled=not confirmed,type='primary',key=f'dup_apply_{pair[0]}_{pair[1]}'):
            try: duplicate_hide(hide['id'],keep)
            except (sqlite3.Error,ValueError) as exc: st.error(str(exc))
            else:
                st.session_state['saved_message']=f'Job #{hide["id"]:04d} skipped; #{keep:04d} retained. No records deleted.'
                st.rerun()
    else: st.info('No safe untracked record to hide in this pair. Existing applications remain unchanged.')


def main():
    import streamlit as st
    st.set_page_config(page_title='SmartJob | Career Intelligence',page_icon='💼',layout='wide',initial_sidebar_state='expanded')
    html(st,CSS)
    page=sidebar(st)
    heading(st,page)
    try: profile=read_profile()
    except (OSError,ValueError) as exc: st.error(f'Could not read preferences: {exc}'); return
    if 'saved_message' in st.session_state: st.success(st.session_state.pop('saved_message'))
    if 'error_message' in st.session_state: st.error(st.session_state.pop('error_message'))
    try:
        initialize_workspace()
        init_documents()
    except (sqlite3.Error, FileNotFoundError) as exc: st.error(f'Could not initialize job diary: {exc}'); return
    if page=='My profile': profile_page(st,profile); return
    if page=='Discover jobs': discover_page(st,profile); return
    if page=='Saved searches': saved_page(st,profile); return
    if page=='Employers': portals_page(st,profile); return
    if page=='Job sources': source_page(st,profile); return
    if page=='Regional portals': regional_page(st); return
    if page=='Source health': source_health_page(st); return
    try:
        jobs=[personalize(j,profile) for j in load_jobs()]
        jobs.sort(key=lambda j:(j['expired'],j['excluded'],j['review']=='Insufficient information',-j['points'],j['id']))
    except (sqlite3.Error,FileNotFoundError,ValueError) as exc: st.error(str(exc)); return
    if page=='Dashboard':
        if not PROFILE.exists():
            st.info('Welcome to SmartJob. Add your own target roles, location and skills to personalize job discovery. You can also save a vacancy immediately.')
            st.button('Set up my profile',key='welcome_profile',type='primary',on_click=go_to,args=(st,'My profile'))
        dashboard(st,jobs)
    elif page=='Job explorer': explorer(st,jobs,profile)
    elif page=='Applications': tracker(st,jobs,profile)
    elif page=='Job diary': diary_page(st,jobs,profile)
    elif page=='Documents': documents_page(st,jobs)
    elif page=='Calendar': calendar_page(st,jobs)
    elif page=='Duplicates': duplicate_page(st,jobs)
    elif page=='Analytics': analytics(st,jobs)
    elif page=='AI assistant': assistant_page(st,jobs,profile)


def saved_page(st,profile):
    st.caption('Save your preferred searches and run them manually whenever you are looking for work.')
    presets=list_presets()
    scheduled=next((p for p in presets if p['scheduled']),None)
    a,b=st.columns(2)
    a.metric('Saved searches',len(presets),border=True)
    b.metric('Search mode','Manual',border=True)
    if scheduled:
        st.warning('A legacy daily preset is enabled. This release does not run unattended searches.')
        if st.button('Disable legacy daily preset'):
            set_daily(); st.rerun()
    st.button('Create a saved search',icon=':material/add:',on_click=go_to,args=(st,'Discover jobs'))
    permission=st.checkbox('I will use only sources I am permitted to query.',key='preset_permission')
    for p in presets:
        cfg=preset_config(**json.loads(p['config']))
        with st.container(border=True):
            st.subheader(p['name'])
            st.write(' · '.join(cfg['terms']))
            st.caption(f"{cfg['location']} | {', '.join(SOURCES[x] for x in cfg['sources'])} | {cfg['days']} days | {cfg['limit']} target per combination")
            if st.button('Run saved search',key=f'run_preset_{p["id"]}',width='stretch',disabled=not permission):
                progress=st.empty()
                try:
                    ok,report=run_saved(p['id'],progress=progress.info)
                    st.session_state['saved_run_report']=(ok,report)
                except Exception as exc: st.session_state['saved_run_report']=(False,str(exc))
                finally: progress.empty()
            with st.expander('Remove saved configuration'):
                confirm=st.checkbox('Remove this preset only (keep jobs and run history)',key=f'confirm_remove_{p["id"]}')
                if st.button('Remove preset',key=f'remove_{p["id"]}',disabled=not confirm):
                    delete_preset(p['id']); st.rerun()
    if 'saved_run_report' in st.session_state:
        ok,report=st.session_state['saved_run_report']
        (st.success if ok else st.warning)('Import completed; review possible partial results.' if ok else 'No import completed.')
        st.code(report,language=None,wrap_lines=True)
    st.subheader('Run history')
    runs=recent_runs()
    if not runs: st.info('No saved searches have run yet.')
    for r in runs:
        with st.expander(f"{r['name']} · {r['mode']} · {r['status']} · {r['started'][:19]}"):
            st.caption('Running may mean interrupted if the process was stopped before recording completion.' if r['status']=='Running' else 'Report from this attempt; not live vacancy verification.')
            st.code(r['report'] or 'No completed report.',language=None,wrap_lines=True)
    st.caption('Search history stays available locally. No background discovery in SmartJob 1.0.')


def cli():
    if sys.argv[1:]==['--check-schedule']:
        p=next((x for x in list_presets() if x['scheduled']),None)
        if p:
            print('Enabled daily preset:',p['name']); print(json.dumps(preset_config(**json.loads(p['config'])),indent=2,ensure_ascii=False))
        else: print('No daily search enabled.')
        print('Configuration check only. No network requests made.')
    elif sys.argv[1:]==['--run-daily']:
        print('Unattended discovery is disabled in SmartJob 1.0. Run saved searches from the dashboard.')
    else: main()


def open_diary(st,job_id):
    go_to(st,'Job diary',job_id)


def reset_diary_date_widgets(st,job_id):
    # Call before widgets are instantiated (or in a widget callback).
    for prefix in DIARY_DATE_WIDGETS.values():
        key=f'{prefix}_{job_id}'
        st.session_state.pop(key,None)
        st.session_state.pop(key+'_clear',None)


def _optional_date(st,label,value,key):
    selected=st.date_input(label,value=date.fromisoformat(value) if value else None,key=key,format='YYYY-MM-DD',min_value=date(1900,1,1),max_value=date(2100,12,31))
    clear=st.checkbox('Clear '+label.lower()+' on save',key=key+'_clear',help='Overrides the date above when you save the workspace.')
    return None if clear else selected


def calendar_remove_date(st,job_id,field,expected):
    try:
        changed=remove_diary_date(job_id,field,expected)
    except (sqlite3.Error,ValueError,FileNotFoundError) as exc:
        st.session_state['error_message']=str(exc)
    else:
        reset_diary_date_widgets(st,job_id)
        st.session_state['saved_message']='Saved date removed from calendar and dashboard.' if changed else 'This date is already cleared.'


def diary_page(st,jobs,profile):
    idx=diary_index()
    lookup={j['id']:j for j in jobs}
    if not lookup: st.info('Import a vacancy to begin your diary.'); return
    tracked=[j for j in jobs if j['status'] not in ('Not applied','Skip','Rejected') or idx[j['id']]['has_diary'] or j['notes']]
    with st.container(border=True):
        a,b,c=st.columns(3)
        a.metric('Jobs with diary activity',sum(x['has_diary'] for x in idx.values()),border=True)
        due=[j for j in jobs if j['status'] not in ('Skip','Rejected','Offer') and idx[j['id']]['follow_up_on'] and idx[j['id']]['follow_up_on']<=date.today().isoformat()]
        b.metric('Follow-ups due',len(due),border=True)
        c.metric('Upcoming interviews',sum(bool(idx[j['id']]['interview_on'] and idx[j['id']]['interview_on']>=date.today().isoformat() and j['status'] not in ('Skip','Rejected','Offer')) for j in jobs),border=True)
        if due:
            with st.expander('Follow-ups due',expanded=False):
                for j in due: st.text(f"{idx[j['id']]['follow_up_on']} · {j['title']} — {j['company']}")
        st.caption('Dates are entered by you. No background monitoring or automatic applications.')
    # All records are selectable, including past deadlines and skipped jobs.
    ordered=tracked+[j for j in jobs if j['id'] not in {x['id'] for x in tracked}]
    j=picker(st,ordered,'diary_picker','Choose a saved job')
    jid=j['id']; d,events=diary_read(jid); p=j['data']
    reset_id=st.session_state.pop('reset_diary_dates',None)
    if reset_id is not None: reset_diary_date_widgets(st,reset_id)
    with st.container(border=True):
        html(st,f'<div class="sj-job-title">{escape(j["title"])}</div><div class="sj-company">{escape(j["company"])} · {escape(j["location"])}</div>'+tags(j))
        st.caption(f"#{jid:04d} · {salary(p)} · Detected deadline: {p.get('closing_date') or 'Unknown'}")
        if j['expired']: st.warning('Recorded application deadline has passed; verify the listing.')
        if j['requirement_warning']: st.warning(j['requirement_warning'])
        a,b,c=st.columns(3)
        if valid_url(j['source_url']): a.link_button('Original listing',j['source_url'],width='stretch')
        b.button('Review full job',key=f'diary_review_{jid}',on_click=open_job,args=(st,jid),width='stretch')
        c.button('AI assistant',key=f'diary_ai_{jid}',on_click=go_to,args=(st,'AI assistant',jid),width='stretch')
    left,right=st.columns([3,2])
    with left:
        with st.container(border=True):
            st.subheader('Application workspace')
            st.caption('Save changes below. To remove a saved calendar date, tick its Clear checkbox and click Save workspace. Changing stage alone preserves recorded dates. A checklist is preparation progress, not evidence of submission.')
            with st.form(f'diary_form_{jid}'):
                status=st.selectbox('Current stage',STATUSES,index=STATUSES.index(j['status']) if j['status'] in STATUSES else 0)
                a,b=st.columns(2)
                with a: applied=_optional_date(st,'Application submitted on',d['applied_on'],f'd_applied_{jid}')
                with b: follow=_optional_date(st,'Next follow-up date',d['follow_up_on'],f'd_follow_{jid}')
                interview=_optional_date(st,'Interview date',d['interview_on'],f'd_interview_{jid}')
                reference=st.text_input('Application reference / confirmation',d['confirmation'],max_chars=1000)
                contact=st.text_input('Recruiter / contact (optional)',d['contact'],max_chars=1000)
                notes=st.text_area('Current application notes',j['notes'],height=140,max_chars=20000)
                st.subheader('Preparation checklist')
                checked=[t for i,t in enumerate(DIARY_TASKS) if st.checkbox(t,value=t in d['checklist'],key=f'd_task_{jid}_{i}')]
                submitted=st.form_submit_button('Save workspace',type='primary',width='stretch')
            if submitted:
                try:
                    changed=diary_save(jid,status,notes,dict(applied_on=applied,follow_up_on=follow,interview_on=interview,confirmation=reference,contact=contact),checked)
                except (sqlite3.Error,ValueError) as exc: st.error(str(exc))
                else:
                    st.session_state['saved_message']='Application workspace saved.' if changed else 'No changes to save.'
                    st.session_state['reset_diary_dates']=jid
                    st.rerun()
            st.progress(len(d['checklist'])/len(DIARY_TASKS))
            st.caption(f"{len(d['checklist'])} of {len(DIARY_TASKS)} preparation steps saved")
        with st.container(border=True):
            st.subheader('Add a journal entry')
            with st.form(f'diary_note_{jid}',clear_on_submit=True):
                note=st.text_area('What happened? What is your next step?',height=120,max_chars=10000)
                add=st.form_submit_button('Add dated entry',width='stretch')
            if add:
                try: diary_add_note(jid,note)
                except (sqlite3.Error,ValueError) as exc: st.error(str(exc))
                else: st.session_state['saved_message']='Journal entry added.'; st.rerun()
        render_job_documents(st,jid)
    with right:
        with st.container(border=True):
            st.subheader('Activity timeline')
            st.caption('Newest first. Status and note history starts when V13 is first opened; no earlier events are invented.')
            for e in events:
                st.caption(display_event_time(e['happened_at']))
                st.markdown('**'+e['kind']+'**')
                st.text(e['detail'])
                st.divider()
            st.caption(display_event_time(j['first_seen']))
            st.markdown('**First imported**')
            st.text('Saved job record created.')
            if not events: st.info('No diary activity yet. Add an entry or save a status change.')
            st.caption('Entries are append-only in this version. Edit current notes in the workspace above.')


def doc_download(st,d,key):
    # Load only the version the user explicitly chooses; avoid loading every BLOB into the UI.
    try: data=document_bytes(d['id'])
    except (ValueError,sqlite3.Error) as e: st.error(str(e)); return
    st.download_button('Download original file',data,file_name=d['filename'],mime=d['mime'],key=key,width='stretch')


def documents_page(st,jobs):
    docs=document_list()
    a,b,c=st.columns(3)
    a.metric('Active versions',sum(not d['archived'] for d in docs),border=True)
    b.metric('Linked versions',sum(d['linked_jobs']>0 for d in docs),border=True)
    c.metric('Storage',f'{sum(d["size_bytes"] for d in docs)/1024/1024:.1f} MiB',border=True)
    st.caption('Files stay in your local SQLite database. Each upload is an immutable version. Nothing is sent to ChatGPT or employers automatically.')
    with st.container(border=True):
        st.subheader('Add a document version')
        with st.form('doc_upload',clear_on_submit=False):
            kind=st.selectbox('Document type',DOC_KINDS)
            label=st.text_input('Version label',placeholder='e.g. Resume — version 2',max_chars=160)
            upload=st.file_uploader('Select a PDF, DOCX or TXT file',type=['pdf','docx','txt'],help='Maximum 10 MiB per file. Only upload files you trust.')
            submit=st.form_submit_button('Save document version',type='primary',width='stretch')
        if submit:
            if upload is None: st.error('Select a file first.')
            else:
                try:
                    did,new,archived=add_document(label,kind,upload.name,upload.getvalue())
                    st.session_state['saved_message']=f'Version #{did} saved.' if new else f'Identical content already exists as version #{did}'+(' (archived; restore it in the library).' if archived else '.')
                    st.rerun()
                except (ValueError,sqlite3.Error) as e: st.error(str(e))
    st.subheader('Document library')
    a,b,c=st.columns([2,1,1])
    q=a.text_input('Search versions',placeholder='Label or filename').casefold().strip()
    k=b.selectbox('Type',('All',)+DOC_KINDS)
    archived=c.checkbox('Include archived')
    shown=[d for d in docs if (archived or not d['archived']) and (k=='All' or d['kind']==k) and q in (d['label']+' '+d['filename']).casefold()]
    if not shown: st.info('No matching document versions. Add a file above.')
    for d in shown:
        with st.container(border=True):
            a,b=st.columns([3,1]); a.text(doc_label(d)); a.caption(f'{d["filename"]} · {d["size_bytes"]/1024:.1f} KiB · {d["linked_jobs"]} linked jobs')
            b.caption('Archived' if d['archived'] else 'Active')
            if b.button('Restore' if d['archived'] else 'Archive',key=f'archive_doc_{d["id"]}',width='stretch'):
                try: archive_document(d['id'],not d['archived']); st.rerun()
                except (ValueError,sqlite3.Error) as e: st.error(str(e))
    if shown:
        lookup={d['id']:d for d in shown}
        did=st.selectbox('Choose version to download',list(lookup),format_func=lambda i:doc_label(lookup[i]),key='doc_library_download_pick')
        doc_download(st,lookup[did],f'doc_library_download_{did}')
    st.caption('Archiving hides a version from new attachment choices but retains existing job links and file bytes. Database backups now include documents.')
    if jobs: st.button('Open job diary to attach documents',on_click=go_to,args=(st,'Job diary'),width='stretch')


def render_job_documents(st,job_id):
    with st.container(border=True):
        st.subheader('Application documents')
        st.caption('Link the exact version prepared or actually submitted. Linking does not submit an application or change its stage.')
        links=job_document_list(job_id)
        if not links: st.info('No document versions linked to this job yet.')
        for d in links:
            with st.container(border=True):
                st.text(doc_label(d)); st.caption(d['purpose']+' · '+display_event_time(d['linked_at'])+(' · Archived' if d['archived'] else ''))
                if st.button('Remove link',key=f'unlink_{job_id}_{d["id"]}_{d["purpose"]}'):
                    try: unlink_document(job_id,d['id'],d['purpose']); st.rerun()
                    except (ValueError,sqlite3.Error) as e: st.error(str(e))
        if links:
            lookup={d['id']:d for d in links}
            did=st.selectbox('Download linked version',list(lookup),format_func=lambda i:doc_label(lookup[i]),key=f'linked_download_pick_{job_id}')
            doc_download(st,lookup[did],f'linked_download_{job_id}_{did}')
        docs=document_list(include_archived=False)
        if docs:
            lookup={d['id']:d for d in docs}
            with st.form(f'link_doc_form_{job_id}'):
                did=st.selectbox('Choose a document version',list(lookup),format_func=lambda i:doc_label(lookup[i]))
                purpose=st.radio('Record as',DOC_PURPOSES,horizontal=True)
                submit=st.form_submit_button('Link document',width='stretch')
            if submit:
                try:
                    changed=link_document(job_id,did,purpose)
                    st.session_state['saved_message']='Document linked. Diary updated.' if changed else 'That version and purpose are already linked.'
                    st.rerun()
                except (ValueError,sqlite3.Error) as e: st.error(str(e))
        else: st.caption('Add a document version to your library before linking it.')
        st.button('Open document library',key=f'open_docs_{job_id}',on_click=go_to,args=(st,'Documents'),width='stretch')


def calendar_move(st,delta):
    current=st.session_state.get('calendar_month',date.today().replace(day=1))
    st.session_state['calendar_month']=calendar_shift_month(current,delta) if delta else date.today().replace(day=1)


def calendar_event_card(st,e,prefix):
    key=f'{prefix}_{e["job_id"]}_{CALENDAR_KINDS.index(e["kind"])}'
    with st.container(border=True):
        left,right=st.columns([3,1])
        with left:
            color=CALENDAR_COLORS[e['kind']]
            html(st,f'<div class="sj-cal-type" style="border-left-color:{color}">{escape(e["kind"])}</div><div class="sj-job-title">{escape(e["title"])}</div><div class="sj-company">{escape(e["company"])} · #{e["job_id"]:04d}</div>')
            st.caption(f'{e["when"].strftime("%a, %b %d, %Y")} · {e["status"]}'+(' · Overdue' if e['overdue'] else ' · History' if not e['actionable'] else ''))
        with right:
            st.button('Open diary',key=key,icon=':material/book:',width='stretch',on_click=open_diary,args=(st,e['job_id']))
            field={'Follow-up':'follow_up_on','Interview':'interview_on','Application submitted':'applied_on'}.get(e['kind'])
            if field:
                st.button('Remove saved date',key=key+'_remove',icon=':material/event_busy:',width='stretch',
                          help='Clears this date only, immediately. Your job, stage, documents and timeline remain saved.',
                          on_click=calendar_remove_date,args=(st,e['job_id'],field,e['when'].isoformat()))


def calendar_dashboard(st,jobs):
    events=calendar_events(jobs,diary_index()); summary=calendar_summary(events)
    with st.container(border=True):
        st.subheader('Coming up')
        a,b,c=st.columns(3)
        a.metric('Deadlines · 14d',len(summary['deadlines']))
        b.metric('Interviews · 14d',len(summary['interviews']))
        c.metric('Overdue follow-ups',len(summary['overdue']))
        if summary['overdue']: st.warning(f'{len(summary["overdue"])} recorded follow-up(s) overdue. Update dates in the job diary.')
        for e in summary['upcoming'][:4]:
            st.text(f'{e["when"].strftime("%b %d")} · {e["kind"]} · {e["title"]}')
        if not summary['upcoming']: st.caption('No active dated events in the next 14 days.')
        st.button('Open career calendar',key='dash_calendar',icon=':material/calendar_month:',width='stretch',on_click=go_to,args=(st,'Calendar'))


def calendar_page(st,jobs):
    today=date.today(); details=diary_index(); active=calendar_events(jobs,details,today)
    summary=calendar_summary(active,today)
    for col,(label,count) in zip(st.columns(4),[('Due today',len(summary['today'])),('Deadlines · 14d',len(summary['deadlines'])),('Interviews · 14d',len(summary['interviews'])),('Overdue follow-ups',len(summary['overdue']))]):
        col.metric(label,count,border=True)
    st.caption('Dates come from saved listings and your diary. A detected deadline is not a verified live vacancy. No email or background monitoring.')
    if summary['overdue']:
        with st.expander(f'Overdue follow-ups ({len(summary["overdue"])})',expanded=True):
            st.caption('Reschedule or clear completed follow-ups in the job diary. Dates remain due until you update them.')
            for e in summary['overdue']: calendar_event_card(st,e,'overdue')
    with st.container(border=True):
        a,b=st.columns([3,2])
        with a: kinds=st.multiselect('Event types',CALENDAR_KINDS,default=list(CALENDAR_KINDS),key='cal_types')
        with b: history=st.checkbox('Include past and closed events',value=False,key='cal_history',help='Also shows recorded submission dates and deadlines for jobs already applied to. Overdue open follow-ups remain visible by default.')
        events=[e for e in calendar_events(jobs,details,today,history) if e['kind'] in kinds]
        month=st.session_state.setdefault('calendar_month',today.replace(day=1))
        a,b,c,d=st.columns([1,3,1,1])
        a.button('Previous',icon=':material/chevron_left:',key='cal_prev',width='stretch',on_click=calendar_move,args=(st,-1))
        with b: st.subheader(month.strftime('%B %Y'))
        c.button('Today',key='cal_today',width='stretch',on_click=calendar_move,args=(st,0))
        d.button('Next',icon=':material/chevron_right:',key='cal_next',width='stretch',on_click=calendar_move,args=(st,1))
        month_events=[e for e in events if (e['when'].year,e['when'].month)==(month.year,month.month)]
        html(st,calendar_grid(month,month_events,today))
        html(st,'<div class="sj-cal-legend">'+''.join(f'<span style="border-left:3px solid {CALENDAR_COLORS[k]}">{escape(k)}</span>' for k in CALENDAR_KINDS)+'</div>')
        st.caption('The month grid shows up to three events per day; the agenda lists every matching event. Use Remove saved date in the agenda to clear a personal date immediately. Listing deadlines are not personal dates.')
    st.subheader('Agenda')
    view=st.radio('Date range',('Selected month','Next 14 days','All dated events'),horizontal=True,key='cal_agenda_range')
    if view=='Selected month': agenda=month_events
    elif view=='Next 14 days': agenda=[e for e in events if today<=e['when']<today+timedelta(days=14)]
    else: agenda=events
    if agenda:
        options=['All dates']+sorted({e['when'].isoformat() for e in agenda})
        chosen=st.selectbox('Focus on a date',options,key='cal_day_'+view.replace(' ','_'),format_func=lambda x:x if x=='All dates' else date.fromisoformat(x).strftime('%a, %b %d, %Y'))
        if chosen!='All dates': agenda=[e for e in agenda if e['when'].isoformat()==chosen]
        st.caption(f'{len(agenda)} recorded event(s)')
        for e in agenda: calendar_event_card(st,e,'agenda')
    else: st.info('No recorded events match this date range. Add dates in Job diary or change the filters.')
    unknown=sum(j['status'] in ('Not applied','Shortlisted') and not j.get('excluded',False) and not calendar_date(j['data'].get('closing_date')) for j in jobs)
    st.caption(f'{unknown} open saved listing(s) have no detected deadline. Check the original posting. Submission dates are visible with history enabled.')
    st.button('Manage dates in job diary',key='calendar_open_diary',width='stretch',on_click=go_to,args=(st,'Job diary'))


def source_page(st,profile):
    st.caption('Find vacancies directly from supported public employer boards or import job data from a file. All searches and imports are initiated by you.')
    a,b,c=st.columns(3)
    a.metric('Existing job boards',len(SOURCES),border=True); b.metric('Employer connectors',len(BOARD_NAMES),border=True); c.metric('Saved employer boards',len(list_boards()),border=True)
    st.button('Open multi-platform search',icon=':material/search:',on_click=go_to,args=(st,'Discover jobs'))
    st.button('Open employer directory / manual import',icon=':material/apartment:',on_click=go_to,args=(st,'Employers'))
    catalog_panel(st)
    st.caption('Workable reads public published listings. Personio reads employer-enabled English XML; missing descriptions and dates remain unknown. Workday, SuccessFactors and iCIMS require separate access evaluation; use manual import in the meantime.')
    mode=st.radio('Import source',['Public employer board','CSV file'],horizontal=True,key='v17_source_mode')
    if mode=='Public employer board':
        st.subheader('Employer board registry')
        st.caption('Supported URLs: job-boards.greenhouse.io/company, jobs.lever.co/company, jobs.eu.lever.co/company, jobs.ashbyhq.com/company, careers.smartrecruiters.com/company, apply.workable.com/company, company.jobs.personio.de or .com (enabled XML feed). Only use public boards where this access is permitted.')
        with st.form('v17_board_add'):
            name=st.text_input('Employer name',placeholder='AutoTrader.ca')
            url=st.text_input('Public job board URL',placeholder='https://job-boards.greenhouse.io/autotradercanada')
            add=st.form_submit_button('Save employer board')
        if add:
            try: save_board(name,url); st.success('Employer board saved.')
            except (ValueError,sqlite3.Error) as exc: st.error(str(exc))
        boards=list_boards()
        if boards:
            choices={r['id']:r for r in boards}
            chosen=st.multiselect('Choose employer boards (up to 5)',list(choices),default=list(choices)[:1],format_func=lambda i: choices[i]['name']+' · '+board_config(choices[i]['name'],choices[i]['url'])['provider'],key='v171_board_choices')
            st.caption(f'{len(chosen)} / 5 boards selected. SmartRecruiters fetches only the first 10 postings per board in this release.')
            if st.button('Fetch public vacancies',type='primary',icon=':material/download:',disabled=not 1<=len(chosen)<=5):
                st.session_state.pop('v17_preview',None); st.session_state.pop('v17_report',None)
                progress=st.empty()
                try:
                    rows,report=fetch_boards([choices[i] for i in chosen],progress=progress.info)
                    st.session_state['v17_preview']={'rows':rows,'label':'Selected employer boards','mode':mode,'version':time.time_ns(),'report':report}
                except Exception as exc: st.error(f'No data imported: {exc}')
                finally: progress.empty()
            with st.expander('Manage saved boards'):
                for ident,board in choices.items():
                    st.link_button('Open '+board['name'],board['url'])
                    if st.button('Remove '+board['name'],key=f'v171_remove_{ident}'):
                        delete_board(ident); st.session_state.pop('v17_preview',None); st.session_state.pop('v171_board_choices',None); st.rerun()
        else: st.info('Save a public employer board to begin.')
    else:
        st.subheader('Portable job data import')
        st.caption('Use a UTF-8 CSV from an authorized export or a spreadsheet you prepared. Missing descriptions are retained but marked insufficient for recommendations.')
        st.download_button('Download CSV template',','.join(k for k in IMPORT_COLUMNS if k!='site')+'\n',file_name='smartjob_import_template.csv',mime='text/csv')
        upload=st.file_uploader('Job CSV file',type=['csv'],key='v17_csv')
        if st.button('Preview CSV',disabled=upload is None):
            st.session_state.pop('v17_preview',None)
            try:
                rows,bad=parse_job_csv(upload.getvalue()); st.session_state['v17_preview']={'rows':rows,'label':upload.name,'mode':mode,'version':time.time_ns()}
                st.info(f'{bad} invalid rows skipped.')
            except Exception as exc: st.error(str(exc))
    preview=st.session_state.get('v17_preview')
    if not preview or preview['mode']!=mode: return
    rows=preview['rows']; version=preview['version']
    if preview.get('report'):
        with st.expander('Source fetch report',expanded=True):
            for line in preview['report']: st.write(line)
    st.subheader('Preview · '+preview['label'])
    st.caption(f'{len(rows)} unique URLs in the retrieved snapshot. Dates and salaries may be missing; no location or eligibility is inferred. The board may return roles outside your preferred city.')
    if not rows: st.info('No usable listings returned.'); return
    kw=st.text_area('Filter job titles (one keyword per line; blank = all)',key=f'v17_kw_{version}')
    loc=st.text_input('Filter location text (blank = all)',key=f'v17_loc_{version}')
    visible=filter_source_rows(rows,kw,loc)
    st.caption(f'{len(visible)} results match your filters. Showing up to 300 for selection; narrow filters to see other jobs.')
    if not visible: st.info('No matching rows. Clear or adjust filters.'); return
    visible=visible[:300]
    import pandas as pd
    frame=pd.DataFrame([{'Select':False,'Title':r['title'],'Employer':r['company'],'Source':BOARD_NAMES.get(r['site'][4:], 'CSV import') if r['site'].startswith('ats_') else r['site'],'Location':r['location'] or 'Not stated','Posted':r['date_posted'] or 'Unknown','Original link':r['job_url']} for r in visible])
    # Widget key changes with the actual filtered row set, so selection never shifts to another vacancy.
    digest=hashlib.sha256('\n'.join(r['job_url'] for r in visible).encode()).hexdigest()[:16]
    edited=st.data_editor(frame,hide_index=True,width='stretch',disabled=[c for c in frame.columns if c!='Select'],key=f'v17_select_{version}_{digest}',column_config={'Original link':st.column_config.LinkColumn('Original link')})
    picked=[r for r,selected in zip(visible,edited['Select']) if selected]
    st.caption(f'{len(picked)} selected · maximum 100 per import. Existing exact URLs are skipped; cross-platform candidates can be reviewed in Duplicates.')
    if st.button('Rank & save selected jobs',type='primary',disabled=not 1<=len(picked)<=100):
        progress=st.empty()
        try:
            ok,report=import_selected_sources(picked,progress=progress.info); st.session_state['v17_report']=(ok,report)
        except Exception as exc: st.session_state['v17_report']=(False,str(exc))
        finally: progress.empty()
    if 'v17_report' in st.session_state:
        ok,report=st.session_state['v17_report']; (st.success if ok else st.info)(report)
        st.button('Explore saved jobs',key='v17_explore',on_click=go_to,args=(st,'Job explorer'))


def catalog_panel(st):
    with st.expander('Employer source catalog · add boards without finding URLs',expanded=False):
        st.caption('Starter catalog of public employer boards, including Canadian and international examples. Not a guarantee of current Canadian or local vacancies; availability and access vary. Add only sources you are permitted to access.')
        q=st.text_input('Find an employer or industry',key='catalog_query').strip().casefold()
        known={board_config(b['name'],b['url'])['url'].casefold() for b in list_boards()}
        options=[r for r in CATALOG if q in ' '.join(r).casefold()]
        for name,industry,url in options:
            cfg=board_config(name,url)
            a,b,c=st.columns([3,1,1])
            a.write(name); a.caption(industry+' · '+BOARD_NAMES[cfg['provider']])
            b.link_button('Open board',url)
            exists=cfg['url'].casefold() in known
            if c.button('Saved' if exists else 'Add board',key='cat_'+cfg['provider']+'_'+cfg['slug'],disabled=exists):
                try: save_board(name,url); st.rerun()
                except (ValueError,sqlite3.Error) as exc: st.error(str(exc))
        if not options: st.info('No catalog entries match. You can still add a supported public board manually.')


def unified_preview(st,preview,namespace="unified"):
    import pandas as pd
    rows=preview['rows']; version=preview['version']
    with st.expander('Source fetch report',expanded=True):
        for line in preview['report']: st.write(line)
    st.subheader('Combined results')
    st.caption('Preview only. Unknown posting dates and locations are not inferred. Select vacancies to save; verify requirements and original postings.')
    if not rows: st.info('No usable matching rows. Check the source report.'); return
    q=st.text_input('Filter preview title or employer',key=f'unified_query_{version}').strip().casefold()
    visible=[r for r in rows if q in (r['title']+' '+r['company']).casefold()]
    st.caption(f'{len(visible)} matching rows; first 300 displayed. Narrow the filter to see others.')
    visible=visible[:300]
    if not visible: return
    digest=hashlib.sha256('\n'.join(r['job_url'] for r in visible).encode()).hexdigest()[:16]
    frame=pd.DataFrame([{'Select':False,'Title':r['title'],'Employer':r['company'],'Source':BOARD_NAMES.get(r['site'][4:],r['site']) if r['site'].startswith('ats_') else FEEDS[r['site']][0] if r['site'] in FEEDS else SOURCES.get(r['site'],r['site']),'Location':r['location'] or 'Not stated','Posted':r['date_posted'] or 'Unknown','Original link':r['job_url']} for r in visible])
    edited=st.data_editor(frame,hide_index=True,width='stretch',disabled=[c for c in frame.columns if c!='Select'],key=f'unified_select_{version}_{digest}',column_config={'Original link':st.column_config.LinkColumn('Original link')})
    picked=[r for r,selected in zip(visible,edited['Select']) if selected]
    st.caption(f'{len(picked)} selected · maximum 100 per import. Existing exact URLs are skipped; other duplicate candidates remain reviewable.')
    if st.button('Rank & save selected jobs',type='primary',disabled=not 1<=len(picked)<=100,key=namespace+'_import'):
        progress=st.empty()
        try: st.session_state[namespace+'_report']=import_selected_sources(picked,progress=progress.info)
        except Exception as exc: st.session_state[namespace+'_report']=(False,str(exc))
        finally: progress.empty()
    if namespace+'_report' in st.session_state:
        ok,report=st.session_state[namespace+'_report']; (st.success if ok else st.info)(report)
        st.button('Explore saved jobs',key=namespace+'_explore',on_click=go_to,args=(st,'Job explorer'))


def discover_page(st,profile):
    st.caption('Search major job platforms, preview the results and save only the vacancies you want to track. No background requests.')
    a,b,c=st.columns(3)
    a.link_button('Canada Job Bank','https://www.jobbank.gc.ca/jobsearch/',width='stretch')
    b.link_button('LinkedIn Jobs','https://www.linkedin.com/jobs/',width='stretch')
    c.link_button('Indeed','https://ca.indeed.com/',width='stretch')
    with st.container(border=True):
        raw=st.text_area('Job titles · one per line','\n'.join(profile['career_goals'][:8]),placeholder='e.g. Project coordinator',key='unified_terms')
        location=st.text_input('Location in Canada',(profile['locations'] or [''])[0],placeholder='City, province, Canada',key='unified_location')
        sources=st.multiselect('Major job platforms',list(SOURCES),default=[],format_func=lambda x:SOURCES[x],key='unified_sources',help='LinkedIn and ZipRecruiter may restrict access. Select only sources you are permitted to query.')
        regional=st.multiselect('Regional job feeds (optional)',list(FEEDS),format_func=lambda k:FEEDS[k][0],key='unified_regional')
        region_loc=st.text_input('Regional feed location filter (optional)',key='unified_region_loc') if regional else ''
        c,d=st.columns(2)
        days=c.selectbox('Posted within',[1,3,7,14,30],index=2,format_func=lambda n:f'{n} days',key='unified_days')
        limit=d.selectbox('Results per keyword / platform',[10,20,30],key='unified_limit')
        terms=list(dict.fromkeys(t.strip() for t in raw.splitlines() if t.strip()))
        combos=len(terms)*len(sources)
        st.caption(f'{combos} / 16 platform search combinations. Regional feeds are snapshots; the age filter does not apply to them.')
        valid=bool(1<=len(terms)<=8 and (sources or regional) and combos<=16 and len(regional)<=2 and (not sources or location.strip()))
        if not valid: st.caption('Enter 1–8 job titles, choose sources, and keep within 16 combinations and two regional feeds.')
        permission=st.checkbox('I will use only sources I am permitted to query.',key='search_permission')
        submitted=st.button('Find jobs',type='primary',icon=':material/search:',disabled=not(valid and permission),width='stretch',key='unified_run')
    with st.expander('Save this platform search'):
        name=st.text_input('Preset name',key='rc_preset_name',placeholder='My weekly search')
        st.caption('Saved presets store major job-platform settings only. Regional feed selections are not saved.')
        can_save=bool(1<=len(terms)<=8 and sources and combos<=16 and location.strip() and name.strip())
        if st.button('Save search',disabled=not can_save,key='rc_save_preset'):
            try: save_preset(name,preset_config(terms,location,days,limit,sources)); st.success('Saved. Open Saved searches above.')
            except (ValueError,sqlite3.Error) as exc: st.error(str(exc))
    st.caption('For individual employers, CSV exports or other feeds, open Settings → Advanced sources. For any job website, use Add a job.')
    if submitted:
        st.session_state.pop('unified_preview',None); st.session_state.pop('unified_report',None)
        progress=st.empty()
        try:
            rows,report=unified_fetch(terms,location,days,limit,sources,[],progress=progress.info,regional_keys=regional,regional_location=region_loc)
            st.session_state['unified_preview']={'rows':rows,'report':report,'version':time.time_ns()}
        except Exception as exc: st.error(str(exc))
        finally: progress.empty()
    if 'unified_preview' in st.session_state: unified_preview(st,st.session_state['unified_preview'])


def regional_page(st):
    st.caption('Official government portals and published RSS feeds. Fetch snapshots manually; no scraping of portal pages. Feed entries are incomplete and may be stale.')
    for name,url,detail in PORTALS:
        with st.container(border=True):
            a,b=st.columns([3,1]); a.write(name); a.caption(detail); b.link_button('Open portal',url)
    st.button('Import a job manually',on_click=go_to,args=(st,'Employers'),key='regional_manual')
    st.subheader('Public RSS snapshots')
    keys=st.multiselect('Choose one or two feeds',list(FEEDS),format_func=lambda k:FEEDS[k][0],key='regional_keys')
    st.caption('Only the first 300 feed entries per selected source are considered. No posting-age filter. Unknown employers and locations are not guessed; verify the original listing. RSS previews cannot establish eligibility.')
    if st.button('Fetch regional vacancies',type='primary',disabled=not 1<=len(keys)<=2,key='regional_run'):
        st.session_state.pop('regional_preview',None); st.session_state.pop('regional_report',None)
        progress=st.empty()
        try:
            with exclusive_search(SEARCH_LOCK):
                rows,report=fetch_regional(keys,progress=progress.info)
            st.session_state['regional_preview']={'rows':rows,'report':report,'version':time.time_ns()}
        except Exception as exc: st.error(str(exc))
        finally: progress.empty()
    if 'regional_preview' in st.session_state: unified_preview(st,st.session_state['regional_preview'],'regional')


def source_health_page(st):
    st.caption('Observed results from your own manual searches in V17.3 onward. No background tests, retries or live availability claims. A zero-result search is not evidence of a block.')
    try:
        latest,history=health_records()
    except (OSError,sqlite3.Error) as exc:
        st.error('Could not read the local diagnostics database.'); return
    by_key={r['source_key']:r for r in latest}
    known=[(key,label,'Job platform') for key,label in SOURCES.items()]
    known += [('board:'+cfg['provider']+':'+cfg['slug'], b['name'], BOARD_NAMES[cfg['provider']]) for b in list_boards() for cfg in [board_config(b['name'],b['url'])]]
    known += [(k,v[0],'Regional RSS') for k,v in FEEDS.items()]
    known += [(r['source_key'],r['label'],r['kind']) for r in latest if r['source_key'] not in {x[0] for x in known}]
    a,b,c=st.columns(3)
    a.metric('Sources observed',len(latest)); b.metric('Sources returning listings',sum(r['status']=='Returned listings' for r in latest)); c.metric('Last access/redirect/error',sum(r['status'] in ('Rate limited','Access restricted','Redirect','Provider error') for r in latest))
    for key,label,kind in known:
        r=by_key.get(key)
        with st.container(border=True):
            a,b=st.columns([3,2]); a.subheader(label); a.caption(kind)
            if not r:
                b.write('No recorded attempts'); continue
            b.write(r['status']); b.caption(f"{r['returned']} returned in last attempt")
            st.caption(r['observed_at']); st.write(r['detail'])
    st.subheader('Recent source attempts')
    if history:
        import pandas as pd
        st.dataframe(pd.DataFrame(history)[['observed_at','label','kind','returned','status','detail']],hide_index=True,width='stretch')
    else: st.info('Run a permitted search to populate the history.')
    st.caption('HTTP 307 is a redirect, not proof of a rate limit. HTTP 429 is a rate-limit signal. Do not immediately retry restricted sources. Manual vacancy import remains available.')

if __name__ == "__main__":
    cli()
