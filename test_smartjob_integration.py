"""Offline integration tests for the extracted modules. No real personal data or provider calls."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import sqlite3
import unittest
from unittest.mock import patch

import app as app
from smartjob import config, diary, documents, discovery, diagnostics, presets


class IntegrationTests(unittest.TestCase):
    def test_storage_paths_stay_in_project_folder(self):
        root = Path(app.__file__).resolve().parent
        self.assertEqual(config.ROOT, root)
        for path in (config.DB, config.PROFILE, config.PRESETS, config.SEARCH_LOCK):
            self.assertEqual(path.parent, root)
        self.assertIs(app.diary_save, diary.diary_save)
        self.assertIs(app.unified_fetch, discovery.unified_fetch)

    def test_saved_search_and_board_registry(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'saved.db'
            cfg = presets.preset_config(['IT support'], 'Regina', 7, 10, ['indeed'])
            presets.save_preset('Test', cfg, path)
            self.assertEqual(presets.list_presets(path)[0]['name'], 'Test')
            app.save_board('Example', 'https://job-boards.greenhouse.io/example', path)
            self.assertEqual(app.list_boards(path)[0]['name'], 'Example')
            preset_id = presets.list_presets(path)[0]['id']
            ok, report = discovery.run_saved(preset_id=preset_id, path=path,
                lock_path=Path(tmp)/'lock.db', collect=lambda **kwargs: (True, 'offline test'))
            self.assertTrue(ok)
            self.assertEqual(presets.recent_runs(path)[0]['status'], 'Imported')

    def test_document_and_diary_persistence(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'career.db'
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute('CREATE TABLE jobs(id INTEGER PRIMARY KEY, status TEXT, notes TEXT)')
                conn.execute("INSERT INTO jobs VALUES(1,'Shortlisted','keep note')")
            raw = b'Example resume text; no personal data.'
            did, created, archived = documents.add_document('Test resume','Resume','resume.txt',raw,path)
            self.assertTrue(created)
            self.assertTrue(documents.link_document(1,did,'Submitted',path))
            documents.archive_document(did,True,path)
            self.assertEqual(documents.document_bytes(did,path),raw)
            self.assertEqual(documents.job_document_list(1,path)[0]['purpose'],'Submitted')
            self.assertTrue(any(e['kind']=='Document linked' for e in diary.diary_read(1,path)[1]))
            with closing(sqlite3.connect(path)) as conn:
                self.assertEqual(conn.execute('SELECT status,notes FROM jobs').fetchone(),('Shortlisted','keep note'))

    def test_mock_search_error_isolation(self):
        import pandas as pd
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            called = []
            def scrape(**kw):
                site = kw['site_name'][0]
                called.append(site)
                if site == 'linkedin':
                    raise RuntimeError('HTTP 429')
                return pd.DataFrame([{'title':'IT support','company':'Example','job_url':'https://example.com/jobs/1','location':'Regina'}])
            rows, report = discovery._collect_search(['IT support','help desk'],'Regina',7,10,
                scrape=scrape,root=root,pause=0,sources=('linkedin','indeed'),preview=True)
            self.assertEqual(called,['linkedin','indeed','indeed'])
            self.assertEqual(len(rows),1)
            latest, history = diagnostics.health_records(root/config.HEALTH_FILENAME)
            self.assertEqual({x['status'] for x in latest},{'Rate limited','Returned listings'})
            self.assertEqual(len(history),3)
            self.assertFalse((root/'career_intelligence.db').exists())

    def test_legacy_import_pipeline_keeps_existing_application(self):
        # Use copies of the existing scripts from the user's project, never their database.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('rank_jobs.py','match_jobs.py','job_database.py'):
                shutil.copyfile(config.ROOT/name, root/name)
            row = app.import_row(title='IT support',company='Example',location='Regina',
                job_url='https://example.com/jobs/1',description='IT support and customer service. '*15,site='csv_import')
            ok, report = discovery.import_selected_sources([row],root=root,lock_path=root/'lock.db')
            self.assertTrue(ok, report)
            db=root/'career_intelligence.db'
            j=app.load_jobs(db)[0]
            diary.diary_save(j['id'],'Shortlisted','keep note',{},[],db)
            ok, report=discovery.import_selected_sources([row],root=root,lock_path=root/'lock.db')
            self.assertFalse(ok)
            jobs=app.load_jobs(db)
            self.assertEqual(len(jobs),1)
            self.assertEqual((jobs[0]['id'],jobs[0]['status'],jobs[0]['notes']),(j['id'],'Shortlisted','keep note'))

if __name__ == '__main__':
    unittest.main()
