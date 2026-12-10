"""SmartJob V17.3.2: documents (extracted from V17.3)."""
from pathlib import Path
from contextlib import closing
import hashlib
import io
import re
import sqlite3
import zipfile
from .common import (now_local)
from .config import (DB)
from .diary import (_diary_event, init_diary)


DOC_KINDS = ('Resume','Cover letter','Other')


DOC_PURPOSES = ('Prepared','Submitted')


DOC_LIMIT = 10 * 1024 * 1024


DOC_MIMES = {'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.txt':'text/plain'}


def init_documents(db=DB):
    init_diary(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY, label TEXT NOT NULL, kind TEXT NOT NULL,
            filename TEXT NOT NULL, mime TEXT NOT NULL, size_bytes INTEGER NOT NULL,
            sha256 TEXT NOT NULL, content BLOB NOT NULL, created_at TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0, UNIQUE(kind,sha256)
        );
        CREATE TABLE IF NOT EXISTS job_documents (
            job_id INTEGER NOT NULL REFERENCES jobs(id), document_id INTEGER NOT NULL REFERENCES documents(id),
            purpose TEXT NOT NULL, linked_at TEXT NOT NULL,
            PRIMARY KEY(job_id,document_id,purpose)
        );
        CREATE INDEX IF NOT EXISTS job_documents_doc ON job_documents(document_id);
        ''')


def validate_document(filename, content):
    filename=re.sub(r'[\x00-\x1f\x7f]', '', str(filename).replace('\\','/').split('/')[-1]).strip()
    suffix=Path(filename).suffix.lower()
    if suffix not in DOC_MIMES or len(filename)>240: raise ValueError('Choose a PDF, DOCX or UTF-8 TXT file with a valid filename.')
    if not 0<len(content)<=DOC_LIMIT: raise ValueError('File must be nonempty and at most 10 MiB.')
    if suffix=='.pdf' and not content.startswith(b'%PDF-'): raise ValueError('File does not have a PDF signature.')
    if suffix=='.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                names=set(z.namelist())
                if not {'[Content_Types].xml','word/document.xml'}<=names or any(n.lower().endswith('vbaproject.bin') for n in names):
                    raise ValueError('Expected a non-macro DOCX document.')
        except zipfile.BadZipFile as e: raise ValueError('Invalid DOCX container.') from e
    if suffix=='.txt':
        try: content.decode('utf-8-sig')
        except UnicodeError as e: raise ValueError('Text file must be UTF-8 encoded.') from e
    return filename,DOC_MIMES[suffix]


def add_document(label,kind,filename,content,db=DB):
    label=str(label).strip()
    if not 1<=len(label)<=160: raise ValueError('Enter a version label of 1–160 characters.')
    if kind not in DOC_KINDS: raise ValueError('Invalid document type.')
    filename,mime=validate_document(filename,content)
    digest=hashlib.sha256(content).hexdigest()
    init_documents(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute('SELECT id,archived FROM documents WHERE kind=? AND sha256=?',(kind,digest)).fetchone()
        if existing: return existing[0],False,bool(existing[1])
        did=c.execute('INSERT INTO documents(label,kind,filename,mime,size_bytes,sha256,content,created_at) VALUES (?,?,?,?,?,?,?,?)',
            (label,kind,filename,mime,len(content),digest,sqlite3.Binary(content),now_local())).lastrowid
        return did,True,False


def document_list(db=DB,include_archived=True):
    init_documents(db)
    with closing(sqlite3.connect(db,timeout=10)) as c:
        c.row_factory=sqlite3.Row
        return [dict(r) for r in c.execute('''SELECT d.id,d.label,d.kind,d.filename,d.mime,d.size_bytes,d.created_at,d.archived,
            (SELECT COUNT(DISTINCT job_id) FROM job_documents l WHERE l.document_id=d.id) AS linked_jobs
            FROM documents d WHERE (? OR d.archived=0) ORDER BY d.id DESC''',(int(include_archived),))]


def document_bytes(document_id,db=DB):
    with closing(sqlite3.connect(db,timeout=10)) as c:
        row=c.execute('SELECT content,sha256 FROM documents WHERE id=?',(document_id,)).fetchone()
        if not row: raise ValueError('Document not found.')
        if hashlib.sha256(row[0]).hexdigest()!=row[1]: raise ValueError('Document integrity check failed.')
        return row[0]


def archive_document(document_id,archived,db=DB):
    init_documents(db)
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        if c.execute('UPDATE documents SET archived=? WHERE id=?',(int(bool(archived)),document_id)).rowcount!=1:
            raise ValueError('Document not found.')


def link_document(job_id,document_id,purpose,db=DB):
    if purpose not in DOC_PURPOSES: raise ValueError('Invalid attachment purpose.')
    init_documents(db)
    with closing(sqlite3.connect(db,timeout=10)) as c,c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM jobs WHERE id=?',(job_id,)).fetchone(): raise ValueError('Job not found.')
        doc=c.execute('SELECT label,kind,archived FROM documents WHERE id=?',(document_id,)).fetchone()
        if not doc or doc[2]: raise ValueError('Choose an active document version.')
        changed=c.execute('INSERT OR IGNORE INTO job_documents(job_id,document_id,purpose,linked_at) VALUES (?,?,?,?)',(job_id,document_id,purpose,now_local())).rowcount
        if changed: _diary_event(c,job_id,'Document linked',f'{doc[1]} · {doc[0]} (version #{document_id}, {purpose.lower()})')
        return bool(changed)


def unlink_document(job_id,document_id,purpose,db=DB):
    init_documents(db)
    with closing(sqlite3.connect(db,timeout=10)) as c,c:
        c.execute('BEGIN IMMEDIATE')
        changed=c.execute('DELETE FROM job_documents WHERE job_id=? AND document_id=? AND purpose=?',(job_id,document_id,purpose)).rowcount
        if changed: _diary_event(c,job_id,'Document link removed',f'Version #{document_id} · {purpose}. Original file retained.')
        return bool(changed)


def job_document_list(job_id,db=DB):
    init_documents(db)
    with closing(sqlite3.connect(db,timeout=10)) as c:
        c.row_factory=sqlite3.Row
        return [dict(r) for r in c.execute('''SELECT d.id,d.label,d.kind,d.filename,d.mime,d.size_bytes,d.archived,l.purpose,l.linked_at
            FROM job_documents l JOIN documents d ON d.id=l.document_id WHERE l.job_id=? ORDER BY l.linked_at DESC,d.id DESC''',(job_id,))]


def doc_label(d):
    return f'#{d["id"]:03d} · {d["kind"]} · {d["label"]}'
