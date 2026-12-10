"""Offline checks of additional employer adapters. No network or personal data."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from contextlib import closing
import sqlite3
import shutil
from smartjob import boards, discovery, diagnostics, config, diary, database
import app as app

W={'jobs':[{'title':'IT Support','city':'Regina','state':'Saskatchewan','country':'Canada','shortlink':'https://apply.workable.com/j/ABC123','published_on':'2026-12-01','description':'<p>Support users and devices.</p>','employment_type':'Full-time','workplace_type':'hybrid'}, {'title':'Data Analyst','location':{'location_str':'Toronto, Canada'},'url':'https://example.workable.com/jobs/456','created_at':'2026-12-01','description':'<p>Analyze data.</p>'}, {'title':'Private','state':'draft','url':'https://example.workable.com/jobs/999'}, {'title':'Bad link','url':'https://evil.example/job'}]}
P=b'''<workzag-jobs><position><id>123</id><name>IT Support</name><office>Berlin</office><additionalOffices><office>Munich</office></additionalOffices><jobDescriptions><jobDescription><name>Tasks</name><value><![CDATA[<p>Support users</p>]]></value></jobDescription></jobDescriptions><schedule>full-time</schedule><createdAt>2026-12-01T12:00:00Z</createdAt></position><position><id>bad/1</id><name>Invalid</name></position></workzag-jobs>'''
WB={'name':'Example','url':'https://apply.workable.com/example'}
PB={'name':'Example P','url':'https://example.jobs.personio.de'}

class ExtraBoardTests(unittest.TestCase):
    def test_board_urls_and_endpoints(self):
        w=boards.board_config(**WB); p=boards.board_config(**PB)
        self.assertEqual(boards.board_endpoint(w),'https://www.workable.com/api/accounts/example?details=true')
        self.assertEqual(boards.board_endpoint(p),'https://example.jobs.personio.de/xml?language=en')
        self.assertEqual(boards.board_config('Example','https://example.jobs.personio.com/')['provider'],'personio')
        for url in ('https://apply.workable.com/example/j/123','https://example.jobs.personio.de.evil.com','https://user@example.jobs.personio.de','https://example.jobs.personio.de:443','https://example.jobs.personio.de/job/123','http://example.jobs.personio.de'):
            with self.assertRaises(ValueError): boards.board_config('Example',url)
    def test_workable_mapping(self):
        rows=boards.board_rows(boards.board_config(**WB),W)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['location'],'Regina, Saskatchewan, Canada · Hybrid')
        self.assertEqual(rows[0]['description'],'Support users and devices.')
        self.assertEqual(rows[0]['date_posted'],'2026-12-01')
        self.assertEqual(rows[1]['date_posted'],'')
        self.assertEqual(rows[0]['min_amount'],'')
    def test_personio_mapping(self):
        rows=boards.board_rows(boards.board_config(**PB),P)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['job_url'],'https://example.jobs.personio.de/job/123')
        self.assertEqual(rows[0]['location'],'Berlin; Munich')
        self.assertEqual(rows[0]['description'],'Tasks\nSupport users')
        self.assertEqual(rows[0]['date_posted'],'')
    def test_malformed_and_empty_payloads(self):
        w=boards.board_config(**WB); p=boards.board_config(**PB)
        for raw in (b'<!DOCTYPE workzag-jobs><workzag-jobs/>',b'<html/>',b'<workzag-jobs>',b'\x00'):
            with self.assertRaises(ValueError): boards.board_rows(p,raw)
        with self.assertRaises(ValueError): boards.board_rows(w,{'wrong':[]})
        self.assertEqual(boards.board_rows(w,{'jobs':[]}),[])
        self.assertEqual(boards.board_rows(p,b'<workzag-jobs/>'),[])
    def test_default_transport_dispatch(self):
        with patch('smartjob.boards.public_xml',return_value=P) as mocked:
            rows,_=boards.fetch_board_report(**PB,pause=0)
            self.assertEqual(len(rows),1)
            mocked.assert_called_once_with('https://example.jobs.personio.de/xml?language=en')
    def test_registry_and_catalog(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'registry.db'
            for b in (WB,PB): boards.save_board(**b,path=path)
            self.assertEqual(len(boards.list_boards(path)),2)
        self.assertTrue(all(boards.board_config(name,url) for name,_,url in boards.CATALOG))
        self.assertIn('Job sources',app.PAGES)
    def test_mixed_sources_error_isolation(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'health.db'; calls=[]
            def mock(url):
                calls.append(url)
                if 'workable' in url: raise ValueError('HTTP 429')
                return P
            rows,report=boards.fetch_boards([WB,{'name':'Another','url':'https://apply.workable.com/another'},PB],fetch=mock,pause=0,health_path=path)
            self.assertEqual(len(rows),1)
            self.assertEqual(len(calls),2)
            self.assertIn('skipped',report[1])
            self.assertEqual({x['status'] for x in diagnostics.health_records(path)[0]},{'Rate limited','Returned listings'})
    def test_unified_preview_and_import(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); health=root/'health.db'
            for name in ('rank_jobs.py','match_jobs.py','job_database.py'): shutil.copyfile(config.ROOT/name,root/name)
            with patch('smartjob.discovery.fetch_boards',side_effect=lambda *a,**k:boards.fetch_boards(*a,**k,health_path=health)):
                rows,report=discovery.unified_fetch(['IT support'],'Regina',7,10,[],[WB,PB],fetch=lambda u: W if 'workable' in u else P,board_pause=0,lock_path=root/'lock.db')
            self.assertEqual(len(rows),2)
            self.assertIn('nothing saved yet',report[-1]); self.assertFalse((root/'career_intelligence.db').exists())
            ok,report=discovery.import_selected_sources(rows,root=root,lock_path=root/'lock.db'); self.assertTrue(ok,report)
            db=root/'career_intelligence.db'; jobs=database.load_jobs(db)
            self.assertEqual({boards.job_source(j) for j in jobs},{'Workable','Personio'})
            diary.diary_save(jobs[0]['id'],'Shortlisted','keep note',{},[],db)
            ok,_=discovery.import_selected_sources(rows,root=root,lock_path=root/'lock.db'); self.assertFalse(ok)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT status,notes FROM jobs WHERE id=?',(jobs[0]['id'],)).fetchone(),('Shortlisted','keep note'))

if __name__=='__main__': unittest.main()
