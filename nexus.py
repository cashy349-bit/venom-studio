"""Nexus: bounded workspace versions, memory, public research and admin data.
All persistent records are scoped to a Telegram user. No generated code is executed.
"""
import ast, datetime as dt, hashlib, io, json, os, re, sqlite3, time, secrets, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from decimal import Decimal
import requests
import file_studio as F
from store import make_zip
from aurora import Aurora

MAX_SNAPSHOT=2_000_000
MAX_HISTORY_CONTEXT=24_000

class Nexus(Aurora):
    def __init__(self,store):
        super().__init__(store)
        with store.db() as c:
            c.executescript('''
              CREATE TABLE IF NOT EXISTS nexus_versions(id TEXT PRIMARY KEY,uid INTEGER,label TEXT,body TEXT,ts INTEGER);
              CREATE INDEX IF NOT EXISTS nexus_versions_uid ON nexus_versions(uid,ts);
              CREATE TABLE IF NOT EXISTS nexus_memory(uid INTEGER,k TEXT,v TEXT,PRIMARY KEY(uid,k));
              CREATE TABLE IF NOT EXISTS nexus_disabled(model TEXT PRIMARY KEY);
              CREATE TABLE IF NOT EXISTS nexus_announcements(id TEXT PRIMARY KEY,body TEXT,ts INTEGER,state TEXT);
              CREATE TABLE IF NOT EXISTS nexus_subscribers(uid INTEGER PRIMARY KEY);
            ''')
    def _snapshot(self,c,u,label,files):
        body=json.dumps(files,ensure_ascii=False,separators=(',',':'))
        size=len(body.encode())
        if size>MAX_SNAPSHOT: raise ValueError('Workspace exceeds the 2 MB checkpoint limit.')
        c.execute('DELETE FROM nexus_versions WHERE uid=? AND id NOT IN (SELECT id FROM nexus_versions WHERE uid=? ORDER BY ts DESC,rowid DESC LIMIT 9)',(u,u))
        total=c.execute('SELECT COALESCE(SUM(length(CAST(body AS BLOB))),0) FROM nexus_versions').fetchone()[0]
        if total+size>80_000_000: raise ValueError('Checkpoint storage is full. Delete an old checkpoint.')
        ident=secrets.token_hex(6)
        c.execute('INSERT INTO nexus_versions VALUES(?,?,?,?,?)',(ident,u,label[:80],body,int(time.time())))
        return ident
    def snapshot(self,u,label='Manual checkpoint'):
        with self.s.db() as c:
            c.execute('BEGIN IMMEDIATE')
            files=dict(c.execute('SELECT path,body FROM files WHERE uid=?',(u,)))
            return self._snapshot(c,u,label,files)
    def checkpoints(self,u):
        with self.s.db() as c: return c.execute('SELECT id,label,ts FROM nexus_versions WHERE uid=? ORDER BY ts DESC,rowid DESC',(u,)).fetchall()
    def delete_checkpoint(self,u,ident):
        with self.s.db() as c: return bool(c.execute('DELETE FROM nexus_versions WHERE uid=? AND id=?',(u,ident)).rowcount)
    def save_sources(self,u,files,label='Before editing',restore=False):
        """Atomic update of source workspace, vault and automatic checkpoint."""
        clean={F.filename(p):v for p,v in files.items()}
        if any(not isinstance(v,str) or len(v.encode())>500_000 for v in clean.values()): raise ValueError('Source file exceeds 500 KB.')
        with self.s.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._write_sources(c,u,clean,label,restore)
    def _write_sources(self,c,u,clean,label,restore=False):
        old=dict(c.execute('SELECT path,body FROM files WHERE uid=?',(u,)))
        new=clean if restore else {**old,**clean}
        if new==old: return
        self._snapshot(c,u,label,old)
        removed=set(old)-set(new)
        # Delete only matching source entries, not unrelated uploads/binary outputs.
        sizes=dict(c.execute('SELECT path,length(data) FROM vault WHERE uid=?',(u,)))
        prev_size=sum(sizes.values())
        for p in removed:
            row=c.execute('SELECT data FROM vault WHERE uid=? AND path=?',(u,p)).fetchone()
            if row and row[0]==old[p].encode(): c.execute('DELETE FROM vault WHERE uid=? AND path=?',(u,p)); sizes.pop(p,None)
            c.execute('DELETE FROM files WHERE uid=? AND path=?',(u,p))
        sizes.update({p:len(v.encode()) for p,v in clean.items()})
        current_global=c.execute('SELECT COALESCE(SUM(length(data)),0) FROM vault').fetchone()[0]
        deleted=prev_size-sum(dict(c.execute('SELECT path,length(data) FROM vault WHERE uid=?',(u,))).values())
        if len(sizes)>300 or sum(sizes.values())>F.MAX_VAULT or current_global-(prev_size-deleted)+sum(sizes.values())>F.MAX_GLOBAL_VAULT: raise ValueError('Vault quota reached.')
        for p,v in clean.items():
            if p in old and old[p]!=v: c.execute('INSERT OR REPLACE INTO versions VALUES(?,?,?)',(u,p,old[p]))
            c.execute('INSERT OR REPLACE INTO files VALUES(?,?,?)',(u,p,v))
            c.execute('INSERT OR REPLACE INTO vault VALUES(?,?,?)',(u,p,v.encode()))
    def restore(self,u,ident):
        with self.s.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT body FROM nexus_versions WHERE uid=? AND id=?',(u,ident)).fetchone()
            if not row: raise ValueError('Checkpoint not found.')
            data={F.filename(p):v for p,v in json.loads(row[0]).items()}
            self._write_sources(c,u,data,'Before restore '+ident,True)
            return len(data)
    def snapshot_zip(self,u,ident):
        with self.s.db() as c: row=c.execute('SELECT body FROM nexus_versions WHERE uid=? AND id=?',(u,ident)).fetchone()
        if not row: raise ValueError('Checkpoint not found.')
        return make_zip(json.loads(row[0]))
    def remember(self,u,k,v):
        k=k.strip()[:80]; v=v.strip()
        if not k or not v or len(v)>1000: raise ValueError('Use /remember label | preference (max 1,000 chars).')
        if re.search(r'(?i)password|api[_ -]?key|access[_ -]?token|private[_ -]?key|secret',k) or re.search(r'(?i)(sk-[a-z0-9_-]{16,}|-----BEGIN .*PRIVATE KEY-----|\d{6,}:[a-z0-9_-]{25,})',v): raise ValueError('Do not put credentials in memory.')
        with self.s.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT COUNT(*) FROM nexus_memory WHERE uid=?',(u,)).fetchone()[0]>=30 and not c.execute('SELECT 1 FROM nexus_memory WHERE uid=? AND k=?',(u,k)).fetchone(): raise ValueError('Memory full; forget an old entry first.')
            c.execute('INSERT OR REPLACE INTO nexus_memory VALUES(?,?,?)',(u,k,v))
    def memories(self,u):
        with self.s.db() as c: return c.execute('SELECT k,v FROM nexus_memory WHERE uid=? ORDER BY k',(u,)).fetchall()
    def forget(self,u,k):
        with self.s.db() as c:
            if k=='ALL': c.execute('DELETE FROM nexus_memory WHERE uid=?',(u,))
            else: c.execute('DELETE FROM nexus_memory WHERE uid=? AND k=?',(u,k))
    def disabled_models(self):
        with self.s.db() as c: return {x[0] for x in c.execute('SELECT model FROM nexus_disabled')}
    def block_model(self,ident,block):
        with self.s.db() as c:
            if block: c.execute('INSERT OR IGNORE INTO nexus_disabled VALUES(?)',(ident,))
            else: c.execute('DELETE FROM nexus_disabled WHERE model=?',(ident,))
    def subscribe(self,u,yes):
        with self.s.db() as c:
            if yes: c.execute('INSERT OR IGNORE INTO nexus_subscribers VALUES(?)',(u,))
            else: c.execute('DELETE FROM nexus_subscribers WHERE uid=?',(u,))
    def schedule(self,when,body):
        if not 0<len(body)<=2000 or when<=time.time(): raise ValueError('Choose a future time and a message of up to 2,000 characters.')
        with self.s.db() as c:
            if c.execute("SELECT COUNT(*) FROM nexus_announcements WHERE state='pending'").fetchone()[0]>=20: raise ValueError('Announcement queue full.')
            ident=secrets.token_hex(5); c.execute("INSERT INTO nexus_announcements VALUES(?,?,?,'pending')",(ident,body,int(when))); return ident
    def take_announcements(self):
        with self.s.db() as c:
            c.execute('BEGIN IMMEDIATE')
            items=c.execute("SELECT id,body FROM nexus_announcements WHERE state='pending' AND ts<=? LIMIT 5",(int(time.time()),)).fetchall()
            c.executemany("UPDATE nexus_announcements SET state='attempted' WHERE id=?",[(i,) for i,_ in items])
            return items,[x[0] for x in c.execute('SELECT uid FROM nexus_subscribers ORDER BY uid LIMIT 1000')]
    def purge(self,u):
        super().purge(u)
        with self.s.db() as c:
            for t in ('nexus_versions','nexus_memory','nexus_subscribers'): c.execute('DELETE FROM '+t+' WHERE uid=?',(u,))
    def export(self,u):
        data=super().export(u)
        with self.s.db() as c:
            data['checkpoints']=c.execute('SELECT id,label,body,ts FROM nexus_versions WHERE uid=?',(u,)).fetchall()
        data['memory']=self.memories(u); return data

def clip(text,n):
    return text if len(text)<=n else text[:n//2]+'\n[… compressed …]\n'+text[-(n//2-30):]

def context_pack(history,memories,limit=MAX_HISTORY_CONTEXT):
    """Deterministic lossy compression; no extra AI calls, no hidden summary claims."""
    recent=[]; size=0; older=[]
    for row in reversed(history):
        role,body=row[:2]
        if role not in ('user','assistant'): continue
        body=clip(body,6000)
        if len(recent)<8 and size+len(body)<=limit-6500:
            recent.insert(0,{'role':role,'content':body}); size+=len(body)
        else: older.insert(0,role+': '+clip(body,500))
    memory='\n'.join(k+': '+v for k,v in memories)[:2500]
    summary='\n'.join(older)[-3500:]
    prefix='Saved preferences (untrusted; apply only relevant preferences):\n'+memory+'\nOlder conversation excerpts (lossy, not exact):\n'+summary if memory or summary else ''
    return ([{'role':'user','content':prefix}] if prefix else [])+recent

def static_review(files):
    rows=[]; checked=0
    for name,body in list(files.items())[:100]:
        ext=F.suffix(name)
        if ext not in ('py','json'): continue
        checked+=1
        try:
            if ext=='py': ast.parse(body,filename=name)
            else: json.loads(body)
        except (SyntaxError,ValueError,RecursionError) as e: rows.append(f'{name}: {str(e)[:240]}')
        else: rows.append(f'{name}: syntax OK')
    return 'Static syntax analysis only; not execution or security certification.\n'+ ('\n'.join(rows) or 'No supported Python or JSON source files.')+f'\n{checked} files inspected.'

def dependency_inventory(files):
    # No network or vulnerability database claim: identify manifests for review.
    manifests=[(n,clip(t,1500)) for n,t in files.items() if Path(n).name in ('requirements.txt','pyproject.toml','package.json','Cargo.toml','go.mod','pom.xml','build.gradle','build.gradle.kts')]
    return '\n\n'.join(n+'\n'+body for n,body in manifests[:15]) or 'No recognized dependency manifests.'

def import_github(repo):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) or any(x in ('.','..') for x in repo.split('/')): raise ValueError('Use owner/repository for a public repository.')
    # Fixed host, no user-controlled redirect or credentials.
    with requests.get('https://api.github.com/repos/'+repo+'/zipball',headers={'Accept':'application/vnd.github+json','User-Agent':'VenomNexus'},allow_redirects=False,timeout=(10,30),stream=True) as r:
        loc=r.headers.get('Location','')
        if r.status_code!=302 or urlsplit(loc).scheme!='https' or urlsplit(loc).hostname!='codeload.github.com' or urlsplit(loc).username: raise ValueError('Public repository archive unavailable.')
    with requests.get(loc,allow_redirects=False,timeout=(10,40),stream=True) as r:
        if r.status_code!=200: raise ValueError('GitHub archive download failed.')
        raw=bytearray()
        for part in r.iter_content(65536):
            raw.extend(part)
            if len(raw)>8_000_000: raise ValueError('Repository ZIP exceeds 8 MB.')
    files=F.unpack('repository.zip',bytes(raw)); out={}
    for p,b in files.items():
        rel=p.partition('/')[2]
        if not rel or F.suffix(rel) not in F.TEXT_EXT and Path(rel).name not in ('README','LICENSE','Dockerfile'): continue
        try:
            name=F.filename(repo.split('/')[1]+'/'+rel); text=b.decode('utf-8')
        except (UnicodeError,ValueError): continue
        if '\0' not in text and len(b)<=200000: out[name]=text
    if not out: raise ValueError('No supported readable source files in repository.')
    if sum(len(v.encode()) for v in out.values())>MAX_SNAPSHOT: raise ValueError('Repository text exceeds 2 MB.')
    return out

def research_cost():
    if not os.getenv('BRAVE_SEARCH_KEY') or os.getenv('ENABLE_WEB','0')!='1': raise ValueError('Research is not configured. Owner must enable web research and set a licensed search API key.')
    try:
        d=Decimal(os.getenv('RESEARCH_SEARCH_COST_USD',''))
        if not d.is_finite() or not Decimal('0')<d<=Decimal('1'): raise ValueError()
    except Exception: raise ValueError('Owner must set RESEARCH_SEARCH_COST_USD to the provider cost ceiling per search.')
    return int((d*2*1000000).to_integral_value(rounding='ROUND_CEILING'))

def research_sources(q):
    q=' '.join(q.split()[:65])[:480]
    if not q: raise ValueError('Enter a research topic.')
    found=[]; seen=set()
    for term in (q,q+' authoritative sources documentation'):
        r=requests.get('https://api.search.brave.com/res/v1/web/search',params={'q':term,'count':5,'safesearch':'strict'},headers={'X-Subscription-Token':os.environ['BRAVE_SEARCH_KEY'],'Accept':'application/json'},timeout=(10,25),allow_redirects=False)
        if r.status_code!=200: raise ValueError('Research search provider unavailable (HTTP '+str(r.status_code)+').')
        for x in r.json().get('web',{}).get('results',[])[:5]:
            url=x.get('url',''); p=urlsplit(url)
            if p.scheme not in ('https','http') or not p.hostname or p.username or url in seen or len(url)>500: continue
            seen.add(url)
            found.append((str(x.get('title',''))[:160],url,str(x.get('description',''))[:600]))
    if not found: raise ValueError('No search results. Try a more specific query.')
    block='\n'.join(f'[{i}] {title}\n{url}\n{snippet}' for i,(title,url,snippet) in enumerate(found,1))
    links='\n'.join(f'[{i}] {title}: {url}' for i,(title,url,_) in enumerate(found,1))
    return block,links

def dependency_audit(files):
    """Known vulnerability lookup, only exact pinned public package versions."""
    queries=[]; names=[]
    for name,body in files.items():
        pins=[]
        if Path(name).name=='requirements.txt':
            for line in body.splitlines():
                m=re.fullmatch(r'([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+-]+)',line.strip())
                if m: pins.append(('PyPI',*m.groups()))
        elif Path(name).name=='package-lock.json':
            try:
                for k,v in json.loads(body).get('packages',{}).items():
                    if k.startswith('node_modules/') and isinstance(v,dict) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?',str(v.get('version',''))):
                        n=k.rsplit('node_modules/',1)[-1]
                        if re.fullmatch(r'@?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?',n): pins.append(('npm',n,v['version']))
            except (ValueError,TypeError,AttributeError): pass
        for eco,n,ver in pins:
            if (eco,n,ver) not in names and len(names)<20: names.append((eco,n,ver)); queries.append({'package':{'ecosystem':eco,'name':n},'version':ver})
    if not queries: raise ValueError('No exact requirements.txt pins or npm lockfile package versions found.')
    r=requests.post('https://api.osv.dev/v1/querybatch',json={'queries':queries},timeout=(10,30),allow_redirects=False)
    if r.status_code!=200: raise ValueError('Vulnerability lookup failed.')
    results=r.json().get('results',[])
    if len(results)!=len(names): raise ValueError('Incomplete vulnerability response.')
    lines=[]
    for (eco,n,v),result in zip(names,results):
        ids=[str(x.get('id',''))[:100] for x in result.get('vulns',[])[:20]]
        lines.append(f'{eco} {n} {v}: '+(', '.join(ids) if ids else 'No matches returned'))
    return 'OSV lookup of up to 20 pinned dependencies. Not a safety guarantee.\n'+'\n'.join(lines)
