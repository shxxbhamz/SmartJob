"""Offline regression baseline for SmartJob V17.3. Run with python -m unittest -v test_smartjob_v17_3_2.
All writes use temporary directories; no calls to live job providers.
"""
import copy
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import date
import app as app


class DiscoveryTests(unittest.TestCase):
    def test_rate_limit(self):
        self.assertEqual(app.classify_source(0, ['HTTP 429'])[0], 'Rate limited')

    def test_redirect(self):
        self.assertEqual(app.classify_source(0, ['HTTP 307'])[0], 'Redirect')

    def test_zero_results_not_block(self):
        self.assertEqual(app.classify_source(0)[0], 'No results')

    def test_success(self):
        self.assertEqual(app.classify_source(3)[0], 'Returned listings')

    def test_unknown_salary_handling(self):
        import pandas as pd
        data = pd.DataFrame({'salary': [100.0, float('nan')], 'title': ['A', 'B']})
        result = app.blank_missing(data).to_dict('records')
        self.assertEqual(result[0]['salary'], 100.0)
        self.assertEqual(result[1]['salary'], '')
        self.assertTrue(pd.isna(data.loc[1, 'salary']))

    def test_employer_board_validation(self):
        cfg = app.board_config('Example', 'https://job-boards.greenhouse.io/example')
        self.assertEqual(cfg['provider'], 'greenhouse')
        with self.assertRaises(ValueError):
            app.board_config('Example', 'https://example.com/jobs')

    def test_tracking_parameters_not_job_identity(self):
        a = 'https://example.com/jobs/123?utm_source=a'
        b = 'https://example.com/jobs/123?utm_source=b'
        self.assertEqual(app.canonical_listing_url(a), app.canonical_listing_url(b))
        self.assertNotEqual(app.canonical_listing_url(a), app.canonical_listing_url('https://example.com/jobs/456'))

    def test_source_filter(self):
        rows = [{'title':'Data Analyst','location':'Regina, Canada'}, {'title':'Data Analyst','location':'Toronto, Canada'}]
        self.assertEqual(app.filter_source_rows(rows,'data analyst','Regina'), rows[:1])

    def test_health_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'health.db'
            self.assertTrue(app.record_source('test','Example','Job platform',3,'Returned listings','test',path))
            self.assertTrue(app.record_source('test','Example','Job platform',0,'No results','test',path))
            latest, history = app.health_records(path)
            self.assertEqual(len(history), 2)
            self.assertEqual(len(latest), 1)
            self.assertEqual(latest[0]['status'], 'No results')


class WorkspaceTests(unittest.TestCase):
    def test_incomplete_description(self):
        job = {'points':70,'title':'Summer Student','expired':False,'data':{'description':'a'}}
        out = app.personalize(job,copy.deepcopy(app.DEFAULT_PROFILE))
        self.assertEqual(out['points'],0)
        self.assertEqual(out['review'],'Insufficient information')

    def test_title_exclusion(self):
        profile = copy.deepcopy(app.DEFAULT_PROFILE)
        profile['excluded_titles'] = ['Example restricted internship']
        job = {'points':70,'title':'Example restricted internship','expired':False,'data':{}}
        self.assertTrue(app.personalize(job, profile)['excluded'])

    def test_diary_status_and_date_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'career.db'
            # The transaction context commits or rolls back; closing releases the file handle.
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute('CREATE TABLE jobs(id INTEGER PRIMARY KEY, status TEXT, notes TEXT)')
                conn.execute("INSERT INTO jobs VALUES (1,'Not applied','')")
            task = app.DIARY_TASKS[0]
            app.diary_save(1,'Shortlisted','test note',{'interview_on':'2030-01-01'},[task],path)
            details, events = app.diary_read(1,path)
            self.assertEqual(details['interview_on'],'2030-01-01')
            self.assertTrue(any(e['kind']=='Status changed' for e in events))
            app.diary_save(1,'Shortlisted','test note',{'interview_on':''},[task],path)
            details, events = app.diary_read(1,path)
            self.assertEqual(details['interview_on'],'')
            self.assertEqual(details['checklist'],[task])
            self.assertTrue(any(e['kind']=='Diary date removed' for e in events))
            with closing(sqlite3.connect(path)) as conn:
                self.assertEqual(conn.execute('SELECT status,notes FROM jobs').fetchone(),('Shortlisted','test note'))

    def test_calendar_reflects_removed_interview(self):
        jobs=[{'id':1,'status':'Shortlisted','title':'Example','company':'Example','data':{},'location':'Regina'}]
        before=app.calendar_events(jobs,{1:{'interview_on':'2030-01-01'}},today=date(2029,12,1))
        after=app.calendar_events(jobs,{1:{'interview_on':''}},today=date(2029,12,1))
        self.assertEqual(len(before),1)
        self.assertEqual(len(after),0)

if __name__ == '__main__':
    unittest.main()
