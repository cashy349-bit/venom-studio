import sqlite3, json, os, time, io, zipfile, re
from pathlib import PurePosixPath
from contextlib import contextmanager

class Store:
    def __init__(self,path):
        self.path=path
        with self.db() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS prefs(uid INTEGER,k TEXT,v TEXT,PRIMARY KEY(uid,k));
            CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY,uid INTEGER,name TEXT);
            CREATE TABLE IF NOT EXISTS msgs(id INTEGER PRIMARY KEY,chat INTEGER,role TEXT,body TEXT,model TEXT DEFAULT '',tokens INTEGER DEFAULT 0,ts INTEGER);
            CREATE TABLE IF NOT EXISTS versions(uid INTEGER,path TEXT,body TEXT,PRIMARY KEY(uid,path));
            CREATE TABLE IF NOT EXISTS files(uid INTEGER,path TEXT,body TEXT,PRIMARY KEY(uid,path));
            CREATE TABLE IF NOT EXISTS saved(uid INTEGER,label TEXT,body TEXT,PRIMARY KEY(uid,label));
            CREATE TABLE IF NOT EXISTS stats(uid INTEGER PRIMARY KEY,n INTEGER,tokens INTEGER);
            CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY);''')
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=15)
        try:
            with c: yield c
        finally: c.close()
    def get(self,u,k,default=''):
        with self.db() as c: r=c.execute('SELECT v FROM prefs WHERE uid=? AND k=?',(u,k)).fetchone()
        return r[0] if r else default
    def put(self,u,k,v):
        with self.db() as c: c.execute('INSERT OR REPLACE INTO prefs VALUES(?,?,?)',(u,k,str(v)))
    def chats(self,u):
        with self.db() as c: return c.execute('SELECT id,name FROM chats WHERE uid=? ORDER BY id DESC',(u,)).fetchall()
    def new(self,u,name='New chat'):
        with self.db() as c: i=c.execute('INSERT INTO chats(uid,name) VALUES(?,?)',(u,name[:80])).lastrowid
        self.put(u,'chat',i); return i
    def active(self,u):
        i=int(self.get(u,'chat','0'))
        return i if any(a==i for a,b in self.chats(u)) else self.new(u)
    def history(self,u,limit=1000):
        i=self.active(u)
        with self.db() as c: return c.execute('SELECT role,body,model,tokens,ts FROM msgs WHERE chat=? ORDER BY id DESC LIMIT ?',(i,limit)).fetchall()[::-1]
    def record(self,u,prompt,answer,model,tokens):
        i=self.active(u)
        with self.db() as c:
            if self.get(u,'memory','on')=='on': c.executemany('INSERT INTO msgs(chat,role,body,model,tokens,ts) VALUES(?,?,?,?,?,?)',[(i,'user',prompt,'',0,int(time.time())),(i,'assistant',answer,model,tokens,int(time.time()))])
            c.execute('INSERT INTO stats VALUES(?,1,?) ON CONFLICT(uid) DO UPDATE SET n=n+1,tokens=tokens+excluded.tokens',(u,tokens))
    def clear(self,u):
        i=self.active(u)
        with self.db() as c: c.execute('DELETE FROM msgs WHERE chat=?',(i,))
        for k in ('last','prompt','last_model'): self.put(u,k,'')
    def rename(self,u,name):
        i=self.active(u)
        with self.db() as c: c.execute('UPDATE chats SET name=? WHERE id=? AND uid=?',(name[:80],i,u))
    def stats(self,u):
        with self.db() as c: return c.execute('SELECT n,tokens FROM stats WHERE uid=?',(u,)).fetchone() or (0,0)
    def save(self,u,label,body):
        with self.db() as c: c.execute('INSERT OR REPLACE INTO saved VALUES(?,?,?)',(u,label[:80],body))
    def saved(self,u):
        with self.db() as c: return c.execute('SELECT label,body FROM saved WHERE uid=?',(u,)).fetchall()
    def workspace(self,u):
        with self.db() as c: return dict(c.execute('SELECT path,body FROM files WHERE uid=?',(u,)).fetchall())
    def addfiles(self,u,files):
        with self.db() as c:
            for p,b in files.items():
                p=safe_path(p)
                old=c.execute('SELECT body FROM files WHERE uid=? AND path=?',(u,p)).fetchone()
                if old and old[0]!=b: c.execute('INSERT OR REPLACE INTO versions VALUES(?,?,?)',(u,p,old[0]))
                c.execute('INSERT OR REPLACE INTO files VALUES(?,?,?)',(u,p,b))
    def previous(self,u,path):
        with self.db() as c: r=c.execute('SELECT body FROM versions WHERE uid=? AND path=?',(u,path)).fetchone()
        return r[0] if r else None
    def clearfiles(self,u):
        with self.db() as c:
            c.execute('DELETE FROM files WHERE uid=?',(u,)); c.execute('DELETE FROM versions WHERE uid=?',(u,))
    def users(self):
        with self.db() as c: return {r[0] for r in c.execute('SELECT uid FROM users')}
    def allow(self,u,yes):
        with self.db() as c:
            if yes: c.execute('INSERT OR IGNORE INTO users VALUES(?)',(u,))
            else: c.execute('DELETE FROM users WHERE uid=?',(u,))
    def backup(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p=os.path.join(t,'backup.db')
            with self.db() as src:
                dst=sqlite3.connect(p)
                try: src.backup(dst)
                finally: dst.close()
            with open(p,'rb') as f: return f.read()

def safe_path(p):
    if not isinstance(p,str) or len(p)>180 or '\\' in p or ':' in p or '\0' in p: raise ValueError('Unsafe filename')
    q=PurePosixPath(p)
    if q.is_absolute() or '..' in q.parts or not q.parts or any(x.startswith('.') for x in q.parts): raise ValueError('Unsafe filename')
    if any(x.lower() in ('secrets','credentials','node_modules','__pycache__') for x in q.parts): raise ValueError('Excluded filename')
    return str(q)

def read_zip(raw):
    out={}; total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist()[:200]:
            if info.is_dir() or info.file_size>100000 or info.flag_bits&1 or (info.external_attr>>16)&0o170000==0o120000: continue
            try: p=safe_path(info.filename)
            except ValueError: continue
            if total+info.file_size>250000: break
            try: body=z.read(info).decode('utf-8')
            except (UnicodeError,RuntimeError): continue
            if '\0' in body: continue
            out[p]=body; total+=info.file_size
    return out

def make_zip(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for p,v in files.items(): z.writestr(safe_path(p),v)
    return b.getvalue()

def parse_project(answer):
    out={}
    for p,body in re.findall(r'(?m)^FILE:\s*([^\r\n]+)\r?\n```[^\r\n]*\r?\n(.*?)^```[ \t]*$',answer,re.S|re.M):
        try: out[safe_path(p.strip())]=body
        except ValueError: pass
    return out
