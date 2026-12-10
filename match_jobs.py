"""Local, explainable job triage. Run after rank_jobs.py; no web requests.
Requires XlsxWriter (already installed for export_excel.py).
Personalized scores are computed by the application using your saved profile.
"""
import csv
import re
from datetime import datetime
from pathlib import Path
import xlsxwriter

ROOT = Path(__file__).resolve().parent
def closing_date(description):
    # Detect only explicitly labelled deadlines in common English formats.
    m = re.search(r'(?:closing date|deadline to apply(?: for this position)?(?: is)?|application deadline)\s*[:*\s]*(?:[A-Za-z]+,\s*)?(\d{1,2}/\d{1,2}/\d{4}|[A-Za-z]+\s+\d{1,2},\s*\d{4})', description, re.I)
    if not m:
        return None
    for fmt in ('%m/%d/%Y', '%B %d, %Y', '%b %d, %Y'):
        try:
            return datetime.strptime(m.group(1), fmt).date()
        except ValueError:
            pass
    return None


def evaluate(row):
    """Import neutral metadata; SmartJob personalizes using the active profile."""
    deadline = closing_date(row.get('description') or '')
    expired = deadline is not None and deadline < datetime.now().date()
    return dict(row, match_points=0, match_review='Deadline passed' if expired else 'Review manually',
                matched_skills='', match_reasons='Personalized in the dashboard using your own profile.',
                closing_date=deadline.isoformat() if deadline else '')

def main():
    source = ROOT / 'ranked_jobs.csv'
    if not source.exists(): raise SystemExit('Run python rank_jobs.py first.')
    with source.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not {'title','description','experience_years_mentioned'}.issubset(reader.fieldnames or []):
            raise SystemExit('Unexpected CSV columns.')
        rows = [evaluate(r) for r in reader]
    if not rows: raise SystemExit('No jobs to match.')
    rows.sort(key=lambda r: (r['match_review'] == 'Deadline passed', -r['match_points']))
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    output = ROOT / f'Matched_Jobs_{stamp}.xlsx'
    with xlsxwriter.Workbook(str(output), {'strings_to_formulas':False,'strings_to_urls':False}) as book:
        jobs = book.add_worksheet('Matches')
        details = book.add_worksheet('Descriptions')
        head = book.add_format({'bold':True,'font_color':'white','bg_color':'#17354C','text_wrap':True,'valign':'vcenter'})
        body = book.add_format({'text_wrap':True,'valign':'vcenter'})
        link = book.add_format({'font_color':'#0563C1','underline':True,'valign':'vcenter'})
        styles = {k:book.add_format({'bg_color':v,'text_wrap':True,'valign':'vcenter'}) for k,v in {'Review first':'#DCFCE7','Review manually':'#FEF3C7','Low relevance':'#F1F5F9','Deadline passed':'#FEE2E2'}.items()}
        headers = ['ID','Review category','Points (heuristic)','Job title','Company','Location','Years mentioned','Closing date','Matched skills','Why ranked here','Apply','Status','Notes']
        for sheet, cols, widths, name, height in [(jobs,headers,[8,21,14,42,27,24,14,16,36,53,15,17,30],'MatchTable',60),(details,['ID','Job title','Full description','Original priority','Experience evidence'],[8,42,95,24,50],'DetailTable',65)]:
            sheet.freeze_panes(1,0); sheet.hide_gridlines(2); sheet.set_zoom(85); sheet.set_row(0,32)
            for i,w in enumerate(widths): sheet.set_column(i,i,w,body)
            sheet.add_table(0,0,len(rows),len(cols)-1,{'name':name,'style':'Table Style Medium 2','columns':[{'header':c,'header_format':head} for c in cols]})
            for i in range(1,len(rows)+1): sheet.set_row(i,height)
        for i,r in enumerate(rows,1):
            key=f'J{i:03d}'
            try: yrs=float(r.get('experience_years_mentioned',''))
            except (TypeError,ValueError): yrs=None
            jobs.write_row(i,0,[key,r['match_review'],r['match_points'],r['title'],r.get('company'),r.get('location'),yrs,r['closing_date'],r['matched_skills'],r['match_reasons'],None,'Not applied',None],body)
            jobs.write(i,1,r['match_review'],styles[r['match_review']])
            url=r.get('job_url_direct') or r.get('job_url') or ''
            if r.get('check_application_link','').lower()=='true': url=r.get('job_url') or url
            if url.startswith(('https://','http://')): jobs.write_url(i,10,url,link,'Open listing')
            details.write_row(i,0,[key,r['title'],r['description'],r.get('priority'),r.get('experience_evidence')],body)
        jobs.data_validation(1,11,len(rows),11,{'validate':'list','source':['Not applied','Shortlisted','Applied','Interview','Offer','Rejected','Skip']})
    print(f'Matched {len(rows)} jobs. Saved: {output.name}')
    for r in rows[:5]: print(f"{r['match_points']:3} points | {r['match_review']} | {r['title']} | {r.get('company','')}")
    print('Points are keyword-based, not a probability or eligibility decision. Verify all requirements and deadlines.')

if __name__ == '__main__': main()
