"""First-run, profile neutrality and release integration checks, using only synthetic data."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
import shutil
from datetime import date
from smartjob.database import initialize_workspace, load_jobs
from smartjob.matching import read_profile, write_profile, personalize
from smartjob.documents import init_documents, add_document, link_document, document_bytes
from smartjob.diary import diary_save, diary_index, diary_read
from smartjob.calendar_model import calendar_events
from smartjob.discovery import import_selected_sources
from smartjob.boards import import_row
from smartjob.config import ROOT
from match_jobs import evaluate
import app

class ReleaseTests(unittest.TestCase):
    def test_blank_first_run(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/'career.db'
            initialize_workspace(db); init_documents(db)
            self.assertEqual(load_jobs(db),[])
            self.assertEqual(diary_index(db),{})
            with closing(sqlite3.connect(db)) as c:
                self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_profile_is_neutral_and_independent(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'profile.json'
            p=read_profile(path)
            for k in ('education','experience_summary','skills','career_goals','locations','certifications','excluded_titles'):
                self.assertFalse(p[k],k)
            p['skills'].append('Example skill')
            self.assertFalse(read_profile(path)['skills'])
            p['career_goals']=['Accountant']; p['locations']=['Ottawa, Canada']
            write_profile(p,path)
            self.assertEqual(read_profile(path),p)

    def test_unrelated_student_role_is_not_recommended(self):
        with TemporaryDirectory() as tmp:
            p=read_profile(Path(tmp)/'profile.json')
            p['career_goals']=['Accountant']
            j={'title':'Summer Student','points':90,'expired':False,'data':{'description':'General duties and responsibilities. '*20}}
            out=personalize(j,p)
            self.assertEqual(out['points'],0)
            self.assertNotEqual(out['review'],'Review first')
            self.assertEqual(evaluate({'title':'Summer Student','description':'CompTIA A+ and customer service.'})['match_points'],0)

    def test_navigation_groups_cover_every_route(self):
        routes=[r for v in app.NAV.values() for r in v]
        self.assertEqual(len(app.NAV),9)
        self.assertEqual(set(routes),set(app.PAGES))
        self.assertEqual(len(routes),len(set(routes)))
        self.assertEqual(app.navigation_group('Job diary'),'Applications')
        self.assertEqual(app.navigation_group('Job sources'),'Settings')

    def test_fresh_import_to_diary_and_documents(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'career_intelligence.db'
            for name in ('rank_jobs.py','match_jobs.py','job_database.py'):
                shutil.copyfile(ROOT/name,root/name)
            initialize_workspace(db); init_documents(db)
            row=import_row(title='Accountant',company='Example',location='Ottawa',job_url='https://example.com/job/123',description='Prepare reports and reconcile accounts. '*20,site='csv_import')
            ok,report=import_selected_sources([row],root=root,lock_path=root/'lock.db')
            self.assertTrue(ok,report)
            j=load_jobs(db)[0]; jid=j['id']
            diary_save(jid,'Shortlisted','Example note',{'interview_on':'2028-05-10'},[],db)
            did,_,_=add_document('Example resume','Resume','resume.txt',b'Synthetic example',db)
            self.assertTrue(link_document(jid,did,'Prepared',db))
            initialize_workspace(db); init_documents(db)
            j=load_jobs(db)[0]
            self.assertEqual((j['id'],j['status'],j['notes']),(jid,'Shortlisted','Example note'))
            self.assertEqual(document_bytes(did,db),b'Synthetic example')
            self.assertTrue(any(e['kind']=='Document linked' for e in diary_read(jid,db)[1]))
            self.assertTrue(any(e['kind']=='Interview' for e in calendar_events([j],diary_index(db),today=date(2028,5,1))))

if __name__=='__main__': unittest.main()
