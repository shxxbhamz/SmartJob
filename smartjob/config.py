"""SmartJob V17.3.2: config (extracted from V17.3)."""
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


DB = ROOT / 'career_intelligence.db'


STATUSES = ('Not applied', 'Shortlisted', 'Applied', 'Interview', 'Offer', 'Rejected', 'Skip')


PROFILE = ROOT / 'job_preferences.json'


SOURCES = {'indeed': 'Indeed', 'glassdoor': 'Glassdoor', 'zip_recruiter': 'ZipRecruiter', 'linkedin': 'LinkedIn'}


DEFAULT_TERMS = ""


PRESETS = ROOT / 'smartjob_searches.db'


SEARCH_LOCK = ROOT / 'smartjob_search_lock.db'


BOARD_NAMES = {'greenhouse':'Greenhouse', 'lever':'Lever', 'ashby':'Ashby', 'smartrecruiters':'SmartRecruiters', 'workable':'Workable', 'personio':'Personio'}


IMPORT_COLUMNS = ('title','company','location','job_url','job_url_direct','description','job_type','date_posted','min_amount','max_amount','interval','currency','site')


HEALTH_FILENAME = 'smartjob_source_health.db'
