"""SmartJob V17.3.2: calendar model (extracted from V17.3)."""
from datetime import date
from html import escape
import calendar as month_calendar
import re
from datetime import timedelta


CALENDAR_KINDS = ('Application deadline','Follow-up','Interview','Application submitted')


CALENDAR_COLORS = {'Application deadline':'#d5a04e','Follow-up':'#b5a3ed','Interview':'#51c99a','Application submitted':'#80b7ff'}


CALENDAR_CLOSED = {'Rejected','Skip','Offer'}


def calendar_date(value):
    try:
        if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value): return None
        return date.fromisoformat(value)
    except ValueError:
        return None


def calendar_events(jobs, details, today=None, include_history=False):
    """No inferred dates. Past deadlines and closed records are history; past follow-ups remain actionable."""
    today=today or date.today()
    events=[]
    for j in jobs:
        jid=j['id']; status=j['status']; d=details.get(jid,{})
        closed=status in CALENDAR_CLOSED
        for kind,value in zip(CALENDAR_KINDS,(j['data'].get('closing_date'),d.get('follow_up_on'),d.get('interview_on'),d.get('applied_on'))):
            when=calendar_date(value)
            if when is None: continue
            if kind=='Application deadline':
                actionable=not closed and not j.get('excluded',False) and status in ('Not applied','Shortlisted') and when>=today
            elif kind=='Follow-up':
                actionable=not closed
            elif kind=='Interview':
                actionable=not closed and when>=today
            else: actionable=False
            if not actionable and not include_history: continue
            events.append(dict(job_id=jid,title=j['title'],company=j['company'],status=status,kind=kind,when=when,
                actionable=actionable,overdue=actionable and kind=='Follow-up' and when<today))
    return sorted(events,key=lambda e:(e['when'],CALENDAR_KINDS.index(e['kind']),e['job_id']))


def calendar_summary(events,today=None,days=14):
    today=today or date.today(); end=today+timedelta(days=days-1)
    active=[e for e in events if e['actionable']]
    window=[e for e in active if today<=e['when']<=end]
    return {'overdue':[e for e in active if e['overdue']], 'today':[e for e in window if e['when']==today],
            'upcoming':window,'deadlines':[e for e in window if e['kind']=='Application deadline'],
            'interviews':[e for e in window if e['kind']=='Interview'], 'followups':[e for e in window if e['kind']=='Follow-up']}


def calendar_shift_month(value, delta):
    month_index=value.year*12+value.month-1+delta
    y,m=divmod(month_index,12)
    if not 1900<=y<=2100: return value.replace(day=1)
    return date(y,m+1,1)


def calendar_grid(month, events, today=None):
    """Accessible, escaped HTML month grid; actions live in the agenda below."""
    today=today or date.today()
    index={}
    for e in events: index.setdefault(e['when'],[]).append(e)
    parts=['<div class="sj-cal-scroll"><table class="sj-calendar" aria-label="Monthly career calendar"><thead><tr>']
    for day in ('Mon','Tue','Wed','Thu','Fri','Sat','Sun'): parts.append(f'<th scope="col">{day}</th>')
    parts.append('</tr></thead><tbody>')
    for week in month_calendar.Calendar(firstweekday=0).monthdatescalendar(month.year,month.month):
        parts.append('<tr>')
        for day in week:
            if day.month!=month.month:
                parts.append('<td class="sj-cal-out" aria-hidden="true"></td>'); continue
            classes='sj-cal-day'+(' sj-cal-today' if day==today else '')
            parts.append(f'<td class="{classes}"><div class="sj-cal-number">{day.day}'+(' <span class="sj-cal-today-label">Today</span>' if day==today else '')+'</div>')
            es=index.get(day,[])
            for e in es[:3]:
                color=CALENDAR_COLORS[e['kind']]
                label=e['kind']+' · '+e['title']
                if e['overdue']: label='Overdue · '+label
                if not e['actionable']: label='History · '+label
                short=(e['title'][:29]+'…') if len(e['title'])>30 else e['title']
                parts.append(f'<div class="sj-cal-event" title="{escape(label,quote=True)}" style="border-left-color:{color}"><small>{escape(e["kind"])}</small><div>{escape(short)}</div></div>')
            if len(es)>3: parts.append(f'<div class="sj-muted">+{len(es)-3} more in agenda</div>')
            parts.append('</td>')
        parts.append('</tr>')
    parts.append('</tbody></table></div>')
    return ''.join(parts)
