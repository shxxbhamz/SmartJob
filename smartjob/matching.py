"""SmartJob V17.3.2: matching (extracted from V17.3)."""
import json
from copy import deepcopy
import re
from .config import (PROFILE)


DEFAULT_PROFILE = {
    'excluded_titles': [], 'preferred_titles': [], 'experience_limit': 10,
    'education': '', 'experience_summary': '', 'skills': [], 'certifications': [],
    'work_types': [], 'locations': [], 'career_goals': [],
}


EXCLUDED = 'Excluded by preference'


NEEDS_REVIEW = 'Check requirements'


def read_profile(path=PROFILE):
    if not path.exists():
        return deepcopy(DEFAULT_PROFILE)
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Preferences file must contain an object.')
    out = deepcopy(DEFAULT_PROFILE)
    for k in ('excluded_titles', 'preferred_titles', 'skills', 'certifications', 'work_types', 'locations', 'career_goals'):
        if k in data:
            if not isinstance(data[k], list) or not all(isinstance(x, str) for x in data[k]):
                raise ValueError(f'Invalid list in preferences: {k}')
            out[k] = data[k]
    if 'experience_limit' in data:
        if type(data['experience_limit']) is not int or not 0 <= data['experience_limit'] <= 10:
            raise ValueError('Experience limit must be an integer from 0 to 10.')
        out['experience_limit'] = data['experience_limit']
    for key in ('education', 'experience_summary'):
        if isinstance(data.get(key), str):
            out[key] = data[key]
    return out


def write_profile(profile, path=PROFILE):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def normalized(s):
    return ' '.join(re.findall(r'\w+', str(s).casefold()))


def phrase_in_title(phrase, title):
    phrase = normalized(phrase)
    return bool(phrase) and f' {phrase} ' in f' {normalized(title)} '


def description_complete(text):
    # A heuristic quality gate, not verification of authenticity.
    return len(re.findall(r'\b\w+\b', str(text))) >= 40


ROLE_ALIASES = {
    'it support': ('help desk', 'service desk', 'technical support', 'desktop support', 'tech assistant', 'it technician'),
    'help desk': ('service desk', 'it support', 'desktop support'),
    'data analyst': ('reporting analyst', 'business intelligence analyst', 'bi analyst'),
    'cybersecurity': ('cyber security', 'security analyst', 'soc analyst'),
    'summer student': ('summer opportunities', 'summer help', 'summer intern', 'student internship'),
    'software engineer': ('software developer', 'application developer'),
    'developer': ('programmer', 'software engineer'),
}


def personalize(job, profile):
    # Presentation-only overlay; the legacy database and notes remain intact.
    j = dict(job)
    j['base_points'] = j['points']
    j.update(excluded=False, preference_reason='', requirement_warning='', evidence=[], matched_profile_skills=[])
    p = j['data']
    title = j['title']
    description = str(p.get('description') or '')
    excluded = [x for x in profile['excluded_titles'] if phrase_in_title(x, title)]
    if excluded:
        j.update(excluded=True, points=0, preference_reason='Title matches your exclusion preference: ' + ', '.join(excluded), review='Deadline passed' if j['expired'] else EXCLUDED)
        return j
    if not description_complete(description):
        j.update(points=0, review='Deadline passed' if j['expired'] else 'Insufficient information', requirement_warning='Description has fewer than 40 words. Verify the original listing; no recommendation is made.')
        return j
    preferred = [x for x in profile['preferred_titles'] if phrase_in_title(x, title)]
    goals = [x for x in profile['career_goals'] if any(phrase_in_title(y, title) for y in (x, *ROLE_ALIASES.get(normalized(x), ())))]
    matched = list(dict.fromkeys(x for x in profile['skills'] + profile['certifications'] if phrase_in_title(x, description)))
    j['matched_profile_skills'] = matched
    student = bool(re.search(r'\b(?:intern(?:ship)?|co[- ]?op|summer (?:student|opportunities|help|intern)|student (?:position|internship)|entry[- ]level|junior)\b', title, re.I))
    points = (30 if goals else 0) + (10 if preferred else 0) + min(25, 5*len({normalized(x) for x in matched})) + (25 if student and goals else 0)
    reasons = []
    if goals: reasons.append('Target role +30: ' + ', '.join(goals))
    if preferred: reasons.append('Preferred title +10: ' + ', '.join(preferred))
    if matched: reasons.append('Profile skill mentions: ' + ', '.join(matched))
    if student and goals: reasons.append('Early-career target role +25')
    warnings, evidence = [], []
    def flag(message, snippet=''):
        if message not in warnings: warnings.append(message)
        if snippet and snippet not in evidence: evidence.append(snippet.strip()[:350])
    # Do not treat ordinary employment-equity statements as eligibility restrictions.
    if re.search(r'\b(?:indigenous|first nations|m[ée]tis|inuit)\b', title, re.I) and student:
        flag('Targeted student program: confirm the specific eligibility requirements.', title)
    for line in description.splitlines():
        line = line.strip()
        if not line: continue
        if re.search(r'\b(?:must|required|only|eligible|eligibility|minimum|restricted to|open to)\b', line, re.I) and re.search(r'\b(?:indigenous|first nations|m[ée]tis|inuit)\b', line, re.I) and not re.search(r'\b(?:encourage|diversity|equity|equal opportunity|designated groups)\b', line, re.I):
            flag('Possible targeted-program restriction; verify eligibility.', line)
        if re.search(r'\b(?:nursing|paramedicine|acute care|clinical experience|registered nurse)\b', line, re.I) and re.search(r'\b(?:degree|diploma|experience|must|required|minimum|certificate)\b', line, re.I):
            flag('Possible specialized clinical qualification.', line)
        if re.search(r'\b(?:driver.s licen[cs]e|security clearance|citizenship|permanent resident|authorized to work|legally entitled to work|return(?:ing)? to (?:school|studies)|enrolled|graduat(?:ed|ion))\b', line, re.I) and re.search(r'\b(?:must|required|eligible|valid|minimum|need|currently|returning|authorized|entitled)\b', line, re.I):
            flag('Possible licence, clearance, work authorization or student-status requirement.', line)
        if re.search(r'\b(?:bachelor.s|master.s|doctoral|phd|university degree|degree in|degree or|diploma in)\b', line, re.I) and not re.search(r'\b(?:preferred|asset|nice to have)\b', line, re.I):
            flag('Education requirement: compare with your completion status.', line)
    try:
        years = float(p.get('experience_years_mentioned'))
        if years > profile['experience_limit']:
            points -= 20
            flag(f'{years:g} years mentioned exceeds your review threshold; confirm mandatory versus preferred.', str(p.get('experience_evidence') or ''))
        else:
            reasons.append('Experience mention within your review threshold (not a verified qualification)')
    except (ValueError, TypeError):
        reasons.append('Experience duration unknown; no points awarded')
    if re.search(r'\b(?:senior|sr|director|principal|intermediate|manager|lead)\b', title, re.I):
        flag('Advanced title; verify level and responsibilities.', title)
    kind = normalized(p.get('job_type') or '')
    if profile['work_types'] and kind and kind not in [normalized(x) for x in profile['work_types']]:
        flag('Work type differs from your preferences: ' + kind)
    if not (profile['career_goals'] or profile['preferred_titles'] or profile['skills'] or profile['certifications']):
        j.update(points=0,review='Deadline passed' if j['expired'] else NEEDS_REVIEW if warnings else 'Review manually',preference_reason='Set up your profile to receive personalized recommendations.',requirement_warning=' '.join(warnings),evidence=evidence[:10])
        return j
    j['points'] = max(0, min(100, points))
    j['preference_reason'] = ' | '.join(reasons) or 'No target title or profile skill match detected.'
    j['requirement_warning'] = ' '.join(warnings)
    j['evidence'] = evidence[:10]
    j['review'] = 'Deadline passed' if j['expired'] else NEEDS_REVIEW if warnings else 'Review first' if j['points'] >= 55 and goals else 'Review manually' if j['points'] >= 25 else 'Low relevance'
    return j


def filter_jobs(jobs, query='', statuses=(), reviews=(), minimum=0, include_expired=False, latest_only=False, include_excluded=False):
    q = query.strip().casefold()
    return [j for j in jobs if (include_expired or not j['expired'])
            and (include_excluded or not j.get('excluded', False))
            and (not latest_only or j['latest'])
            and (not statuses or j['status'] in statuses)
            and (not reviews or j['review'] in reviews)
            and j['points'] >= minimum
            and (not q or q in ' '.join([j['title'], j['company'], j['location']]).casefold())]
