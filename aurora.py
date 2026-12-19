"""Persistent checkpoints and user-owned project snapshots. No execution of generated code."""
import json,time,secrets,hashlib,re
class Aurora:
    def __init__(self,store):
        self.s=store
        with store.db() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS aurora_jobs(uid INTEGER,chat INTEGER,payload TEXT,state TEXT,ts INTEGER,PRIMARY KEY(uid,chat));
            CREATE TABLE IF NOT EXISTS aurora_projects(uid INTEGER,name TEXT,body TEXT,PRIMARY KEY(uid,name));
            CREATE TABLE IF NOT EXISTS aurora_assistants(uid INTEGER,name TEXT,body TEXT,PRIMARY KEY(uid,name));
            CREATE TABLE IF NOT EXISTS aurora_keys(uid INTEGER PRIMARY KEY,digest TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS aurora_market(id TEXT PRIMARY KEY,title TEXT,filename TEXT,body BLOB,price INTEGER);
            CREATE TABLE IF NOT EXISTS aurora_orders(uid INTEGER,item TEXT,PRIMARY KEY(uid,item));''')
    def save_job(self,u,chat,payload,state='pending'):
        with self.s.db() as c: c.execute('INSERT OR REPLACE INTO aurora_jobs VALUES(?,?,?,?,?)',(u,chat,json.dumps(payload),state,int(time.time())))
    def job(self,u,chat):
        with self.s.db() as c: r=c.execute('SELECT payload,state FROM aurora_jobs WHERE uid=? AND chat=?',(u,chat)).fetchone()
        return (json.loads(r[0]),r[1]) if r else None
    def clear(self,u,chat):
        with self.s.db() as c: c.execute('DELETE FROM aurora_jobs WHERE uid=? AND chat=?',(u,chat))
    def recover(self):
        with self.s.db() as c: c.execute("UPDATE aurora_jobs SET state='interrupted' WHERE state='running'")
    def save_project(self,u,name):
        if not re.fullmatch(r'[\w .-]{1,60}',name): raise ValueError('Invalid project name.')
        data=json.dumps(self.s.workspace(u))
        if len(data)>2_000_000: raise ValueError('Project too large.')
        with self.s.db() as c: c.execute('INSERT OR REPLACE INTO aurora_projects VALUES(?,?,?)',(u,name,data))
    def open_project(self,u,name):
        with self.s.db() as c: r=c.execute('SELECT body FROM aurora_projects WHERE uid=? AND name=?',(u,name)).fetchone()
        if not r: raise ValueError('Unknown project.')
        self.s.addfiles(u,json.loads(r[0])); return len(json.loads(r[0]))
    def names(self,u,kind):
        table={'project':'aurora_projects','assistant':'aurora_assistants'}[kind]
        with self.s.db() as c: return [r[0] for r in c.execute('SELECT name FROM '+table+' WHERE uid=? ORDER BY name',(u,))]
    def assistant(self,u,name,body=None):
        if not re.fullmatch(r'[\w .-]{1,60}',name): raise ValueError('Invalid assistant name.')
        with self.s.db() as c:
            if body is not None: c.execute('INSERT OR REPLACE INTO aurora_assistants VALUES(?,?,?)',(u,name,body[:1000])); return
            r=c.execute('SELECT body FROM aurora_assistants WHERE uid=? AND name=?',(u,name)).fetchone()
        if not r: raise ValueError('Unknown assistant.')
        self.s.put(u,'persona',r[0])
    def key(self,u):
        token='venom_'+secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
        with self.s.db() as c: c.execute('INSERT OR REPLACE INTO aurora_keys VALUES(?,?)',(u,digest))
        return token
    def auth(self,token):
        if not token.startswith('venom_') or len(token)>100: return None
        with self.s.db() as c: r=c.execute('SELECT uid FROM aurora_keys WHERE digest=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        return r[0] if r else None
    def revoke(self,u):
        with self.s.db() as c: c.execute('DELETE FROM aurora_keys WHERE uid=?',(u,))
    def purge(self,u):
        with self.s.db() as c:
            for t in ('aurora_jobs','aurora_projects','aurora_assistants','aurora_keys'): c.execute('DELETE FROM '+t+' WHERE uid=?',(u,))
    def export(self,u):
        with self.s.db() as c:
            return {'chats':[(i,n,c.execute('SELECT role,body,model,ts FROM msgs WHERE chat=?',(i,)).fetchall()) for i,n in self.s.chats(u)],'settings':c.execute('SELECT k,v FROM prefs WHERE uid=?',(u,)).fetchall(),'projects':c.execute('SELECT name,body FROM aurora_projects WHERE uid=?',(u,)).fetchall(),'assistants':c.execute('SELECT name,body FROM aurora_assistants WHERE uid=?',(u,)).fetchall()}
    def publish(self,title,filename,body,price):
        if not 1<=price<=100000 or not 1<=len(title)<=80 or len(body)>2_000_000: raise ValueError('Invalid listing or file size.')
        item=secrets.token_hex(4)
        with self.s.db() as c:
            if c.execute('SELECT COUNT(*) FROM aurora_market').fetchone()[0]>=100: raise ValueError('Catalog full.')
            c.execute('INSERT INTO aurora_market VALUES(?,?,?,?,?)',(item,title,filename,body,price))
        return item
    def listings(self):
        with self.s.db() as c: return c.execute('SELECT id,title,filename,price FROM aurora_market ORDER BY title').fetchall()
    def buy(self,w,u,item):
        # Paid/permanent wallet only; order and debit commit together.
        with w.tx() as c:
            r=c.execute('SELECT filename,body,price FROM aurora_market WHERE id=?',(item,)).fetchone()
            if not r: raise ValueError('Unknown listing.')
            if not c.execute('SELECT 1 FROM aurora_orders WHERE uid=? AND item=?',(u,item)).fetchone():
                w.change(c,u,-r[2],'marketplace purchase'); c.execute('INSERT INTO aurora_orders VALUES(?,?)',(u,item))
            return r[:2]
