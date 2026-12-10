import re
import pandas as pd

# Load only the current import batch.
jobs = pd.read_csv('all_jobs.csv', keep_default_na=False)

# Detect years of experience, including written numbers.
words = dict(zip('zero one two three four five six seven eight nine ten'.split(), range(11)))
number = r'\d+|' + '|'.join(words)
pattern = re.compile(
    rf'\b(?P<low>{number})\s*(?:\(\s*\d+\s*\))?'
    rf'(?:\s*(?:[-–—]|to)\s*(?:{number}))?'
    r'\s*\+?\s*(?:years?|yrs?)\b', re.I
)

def experience(description):
    found = []
    description = re.sub(r'(experience:)\s*\n\s*', r'\1 ', description, flags=re.I)
    for match in pattern.finditer(description):
        before = description[max(0, match.start()-60):match.start()]
        after = description[match.end():match.end()+100]
        before = re.split(r'[.!?;\n]', before)[-1]
        after = re.split(r'[.!?;\n]', after)[0]
        evidence = (before + match.group() + after).strip()
        # Skip common company-history statements, not candidate requirements.
        if re.search(r'\b(?:we[’\']re|we are|our company|our team|alumni|in business)\b', before, re.I):
            continue
        if re.search(r'\bexperience\b', after, re.I) or re.search(r'\bexperience\b[^.!?;]*$', before, re.I):
            value = match.group('low').lower()
            years = int(value) if value.isdigit() else words[value]
            found.append((years, evidence))
    if found:
        return max(found, key=lambda item: item[0])
    return None, 'No clear experience duration detected'

jobs[['experience_years_mentioned', 'experience_evidence']] = pd.DataFrame(
    jobs['description'].apply(experience).tolist(), index=jobs.index
)

# Remove duplicates with the same direct URL and job title.
# Keep different titles that share a URL and flag them for review.
jobs['_title_key'] = jobs['title'].str.strip().str.lower()
jobs['_url_key'] = jobs['job_url_direct'].where(
    jobs['job_url_direct'].ne(''), jobs['job_url']
)
jobs['check_application_link'] = (
    jobs['_url_key'].ne('') &
    jobs.groupby('_url_key')['_title_key'].transform('nunique').gt(1)
)
with_url = jobs['_url_key'].ne('')
jobs = jobs[~(with_url & jobs.duplicated(['_url_key', '_title_key']))].copy()

# Assign preliminary application priority. Experience is a heuristic,
# not a verified mandatory requirement or resume match.
def priority(row):
    return '3 - Manual review'

jobs['priority'] = jobs.apply(priority, axis=1)
jobs = jobs.sort_values(['priority', 'date_posted'], ascending=[True, False])
columns = ['priority', 'title', 'company', 'location', 'job_type', 'experience_years_mentioned', 'experience_evidence', 'date_posted', 'min_amount', 'max_amount', 'interval', 'currency', 'job_url', 'job_url_direct', 'check_application_link', 'description']
jobs.reindex(columns=columns).to_csv('ranked_jobs.csv', index=False, encoding='utf-8-sig')
print(jobs['priority'].value_counts().sort_index().to_string())
print(f'\nSaved {len(jobs)} jobs to ranked_jobs.csv')
