"""Offline fixture tests for regional RSS. No live requests."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from smartjob.regional import parse_rss, fetch_regional
from smartjob.discovery import unified_fetch
from smartjob.diagnostics import health_records
from smartjob.boards import job_source
from smartjob.matching import description_complete

SASK=b'''<?xml version="1.0"?><rss version="2.0"><channel><title>Jobs</title>
<item><title>IT support</title><link>https://www.saskjobs.ca/jsp/joborder/detail.jsp?job_order_id=123</link><employer>Example</employer><location>Regina</location><description>Help desk role</description><pubDate>Thu, 10 Dec 2026 00:00:00 GMT</pubDate></item>
<item><title>IT support</title><link>https://www.saskjobs.ca/jsp/joborder/detail.jsp?job_order_id=123</link><employer>Example</employer><location>Regina</location></item>
<item><title>Untrusted</title><link>https://example.org/job</link></item>
</channel></rss>'''
MB=b'''<rss version="2.0"><channel><item><title>Data analyst</title><link>https://jobsearch.gov.mb.ca/jow/result.action?ID=123</link></item></channel></rss>'''

class RegionalTests(unittest.TestCase):
    def test_feed_rows_and_deduplication(self):
        rows,total,skipped=parse_rss('rss_saskjobs',SASK)
        self.assertEqual((len(rows),total,skipped),(1,3,1))
        self.assertEqual(rows[0]['company'],'Example')
        self.assertEqual(rows[0]['location'],'Regina')
        self.assertEqual(rows[0]['date_posted'],'')
        self.assertFalse(description_complete(rows[0]['description']))
        self.assertEqual(job_source({'data':rows[0],'source_url':rows[0]['job_url']}),'SaskJobs RSS')
    def test_unknown_fields_not_invented(self):
        rows,_,_=parse_rss('rss_manitoba',MB)
        self.assertEqual(rows[0]['location'],'')
        self.assertEqual(rows[0]['company'],'Employer not stated')
        self.assertEqual(rows[0]['min_amount'],'')
    def test_invalid_xml_and_entities(self):
        for raw in (b'<html>not RSS</html>',b'<!DOCTYPE rss [<!ENTITY x "bad">]><rss/>',b'<rss>',b'\x00'):
            with self.assertRaises(ValueError): parse_rss('rss_saskjobs',raw)
    def test_error_isolation_and_health(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'health.db'
            def mock(key):
                if key=='rss_saskjobs': raise ValueError('HTTP 429')
                return MB
            rows,report=fetch_regional(['rss_saskjobs','rss_manitoba'],fetch=mock,health_path=path)
            self.assertEqual(len(rows),1)
            self.assertEqual({r['status'] for r in health_records(path)[0]},{'Rate limited','Returned listings'})
    def test_unified_preview_feed_only(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'health.db'
            with patch('smartjob.discovery.fetch_regional', side_effect=lambda keys,terms,place,progress,**kw: fetch_regional(keys,terms,place,progress,health_path=path,**kw)):
                rows,report=unified_fetch(['IT support'],'Regina',7,10,[],[],lock_path=Path(tmp)/'lock.db',regional_keys=['rss_saskjobs'],regional_fetch=lambda k:SASK)
            self.assertEqual(len(rows),1)
            self.assertIn('nothing saved yet',report[-1])
            self.assertFalse((Path(tmp)/'career_intelligence.db').exists())
    def test_filter_and_limit(self):
        with TemporaryDirectory() as tmp:
            rows,_=fetch_regional(['rss_saskjobs'],['accountant'],'',fetch=lambda k:SASK,health_path=Path(tmp)/'health.db')
            self.assertEqual(rows,[])
            with self.assertRaises(ValueError): fetch_regional(['rss_saskjobs','rss_manitoba','rss_manitoba_it'],fetch=lambda k:SASK)

    def test_regional_import_preserves_source_and_incomplete_status(self):
        import shutil
        import app as app
        from smartjob.config import ROOT
        from smartjob.discovery import import_selected_sources
        from smartjob.database import load_jobs
        from smartjob.matching import personalize, DEFAULT_PROFILE
        self.assertIn('Regional portals', app.PAGES)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('rank_jobs.py','match_jobs.py','job_database.py'):
                shutil.copyfile(ROOT/name,root/name)
            rows,_,_=parse_rss('rss_saskjobs',SASK)
            ok,report=import_selected_sources(rows,root=root,lock_path=root/'lock.db')
            self.assertTrue(ok,report)
            jobs=load_jobs(root/'career_intelligence.db')
            self.assertEqual(len(jobs),1)
            self.assertEqual(job_source(jobs[0]),'SaskJobs RSS')
            j=personalize(jobs[0],DEFAULT_PROFILE)
            self.assertEqual(j['review'],'Insufficient information')
            self.assertEqual(j['points'],0)

if __name__=='__main__': unittest.main()
