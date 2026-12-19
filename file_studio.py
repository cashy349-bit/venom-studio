"""Bounded file ingestion and real document serialization; never executes input."""
import io, json, csv, zipfile, hashlib, re, tarfile, gzip, mimetypes
from pathlib import PurePosixPath
from store import safe_path, make_zip, parse_project
MAX_UPLOAD=15_000_000
MAX_VAULT=60_000_000
MAX_TEXT=60_000
MAX_GLOBAL_VAULT=500_000_000
TEXT_EXT=set('txt py js ts jsx tsx html htm css scss java kt kts c cpp h hpp cs go rs rb php lua sh bash ps1 bat cmd sql json jsonl xml yaml yml toml ini cfg conf md rst csv tsv log svg gradle properties dart swift r m vue svelte tex ipynb diff patch dockerfile'.split())
DOC_EXT={'pdf','docx','xlsx','pptx','odt','ods','odp'}
IMAGE_EXT={'png','jpg','jpeg','webp','gif'}
ARCHIVE_EXT={'zip','tar','gz','tgz','bz2','xz','7z','rar'}
def filename(p):
    p=safe_path(p)
    if any(re.search(r'(?i)(^\.env|^id_rsa|^id_ed25519|^credentials(?:\.|$)|^secrets(?:\.|$)|\.(pem|key|p12|pfx|jks|keystore)$)',x) for x in PurePosixPath(p).parts): raise ValueError('Credential files are not accepted.')
    return p

def vault_init(s):
    with s.db() as c: c.execute('CREATE TABLE IF NOT EXISTS vault(uid INTEGER,path TEXT,data BLOB,PRIMARY KEY(uid,path))')
def save(s,u,files):
    clean={filename(p):bytes(b) for p,b in files.items()}
    if any(len(b)>MAX_UPLOAD for b in clean.values()): raise ValueError('File exceeds studio limit.')
    with s.db() as c:
        c.execute('BEGIN IMMEDIATE')
        sizes=dict(c.execute('SELECT path,length(data) FROM vault WHERE uid=?',(u,)))
        old=sum(sizes.values()); sizes.update({p:len(b) for p,b in clean.items()})
        if c.execute('SELECT COALESCE(SUM(length(data)),0) FROM vault').fetchone()[0]-old+sum(sizes.values())>MAX_GLOBAL_VAULT: raise ValueError('Server storage limit reached.')
        if sum(sizes.values())>MAX_VAULT or len(sizes)>300: raise ValueError('Workspace quota reached. Export and clear it first.')
        c.executemany('INSERT OR REPLACE INTO vault VALUES(?,?,?)',[(u,p,b) for p,b in clean.items()])
def list_files(s,u):
    with s.db() as c: return dict(c.execute('SELECT path,length(data) FROM vault WHERE uid=? ORDER BY path',(u,)))
def get(s,u,p):
    with s.db() as c: r=c.execute('SELECT data FROM vault WHERE uid=? AND path=?',(u,filename(p))).fetchone()
    return r[0] if r else None
def all_files(s,u):
    with s.db() as c: return dict(c.execute('SELECT path,data FROM vault WHERE uid=?',(u,)))
def delete(s,u,p=None):
    with s.db() as c:
        if p is None: c.execute('DELETE FROM vault WHERE uid=?',(u,))
        else: c.execute('DELETE FROM vault WHERE uid=? AND path=?',(u,filename(p)))
def suffix(p): return PurePosixPath(p).suffix.lower().lstrip('.')
def metadata(p,b): return f'File: {p}\nBytes: {len(b)}\nMIME guess: {mimetypes.guess_type(p)[0] or "application/octet-stream"}\nSHA-256: {hashlib.sha256(b).hexdigest()}'
def zip_guard(b,limit=30_000_000):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        entries=z.infolist()
        if len(entries)>1000 or sum(x.file_size for x in entries)>limit: raise ValueError('Archive expands beyond safe limit.')
        if any(x.flag_bits&1 for x in entries): raise ValueError('Encrypted archives cannot be inspected.')
def unpack(p,b):
    out={}; total=0
    def add(n,d):
        nonlocal total
        try: n=filename(n)
        except ValueError: return
        if len(d)>5_000_000 or total+len(d)>20_000_000 or len(out)>=150: raise ValueError('Archive extraction limit reached.')
        if n in out: raise ValueError('Duplicate archive filename.')
        out[n]=d; total+=len(d)
    if zipfile.is_zipfile(io.BytesIO(b)):
        zip_guard(b)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            for x in z.infolist():
                if x.is_dir() or ((x.external_attr>>16)&0o170000) in (0o120000,0o060000,0o020000): continue
                if x.file_size>5_000_000: raise ValueError('Archive entry too large.')
                with z.open(x) as f: add(x.filename,f.read(5_000_001))
    elif suffix(p) in {'tar','tgz','gz','bz2','xz'}:
        try:
            with tarfile.open(fileobj=io.BytesIO(b),mode='r|*') as t:
                for i,x in enumerate(t):
                    if i>=200 or x.size>5_000_000: raise ValueError('Archive limit reached.')
                    if not x.isfile(): continue
                    f=t.extractfile(x)
                    if f: add(x.name,f.read(5_000_001))
        except tarfile.ReadError:
            if suffix(p)!='gz': raise ValueError('Unsupported or damaged archive.')
            with gzip.GzipFile(fileobj=io.BytesIO(b)) as f: add(PurePosixPath(p).stem,f.read(5_000_001))
    else: raise ValueError('Automatic extraction supports ZIP and TAR variants. Other archives can be stored and returned.')
    return out

def extract(p,b):
    e=suffix(p)
    if e in DOC_EXT-{'pdf'}: zip_guard(b)
    if e=='pdf':
        from pypdf import PdfReader
        r=PdfReader(io.BytesIO(b)); return '\n'.join((x.extract_text() or '')[:12000] for x in r.pages[:30])[:MAX_TEXT]
    if e=='docx':
        from docx import Document
        d=Document(io.BytesIO(b)); return ('\n'.join(x.text for x in d.paragraphs)+'\n'+'\n'.join(' | '.join(c.text for c in row.cells) for t in d.tables for row in t.rows))[:MAX_TEXT]
    if e=='xlsx':
        from openpyxl import load_workbook
        w=load_workbook(io.BytesIO(b),read_only=True,data_only=False,keep_links=False); parts=[]
        try:
            for sh in w.worksheets[:12]:
                parts.append('SHEET '+sh.title)
                for row in sh.iter_rows(max_row=min(sh.max_row or 200,200),max_col=min(sh.max_column or 30,30),values_only=True): parts.append('\t'.join(str(x or '')[:300] for x in row))
        finally: w.close()
        return '\n'.join(parts)[:MAX_TEXT]
    if e=='pptx':
        from pptx import Presentation
        r=Presentation(io.BytesIO(b)); return '\n'.join('SLIDE '+str(i+1)+'\n'+'\n'.join(sh.text for sh in sl.shapes if sh.has_text_frame) for i,sl in enumerate(r.slides) if i<40)[:MAX_TEXT]
    if e in {'odt','ods','odp'}:
        from defusedxml.ElementTree import fromstring
        with zipfile.ZipFile(io.BytesIO(b)) as z: root=fromstring(z.read('content.xml'))
        return ' '.join(root.itertext())[:MAX_TEXT]
    if e in ARCHIVE_EXT or e in IMAGE_EXT or e in {'apk','exe','dll','so','bin','mp3','mp4','wav','ogg','db','sqlite','jar','class','woff','ttf'}: return None
    for enc in ('utf-8-sig','utf-16') if b.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig',):
        try:
            t=b.decode(enc)
            if '\0' not in t and sum(ord(c)<32 and c not in '\n\r\t' for c in t)<max(1,len(t)//100): return t[:MAX_TEXT]
        except UnicodeError: pass
    return None

def generated_content(answer):
    m=re.fullmatch(r'\s*```[^\n]*\n(.*?)\n```\s*',answer,re.S)
    return m.group(1) if m else answer

def render(p,answer):
    e=suffix(filename(p)); t=generated_content(answer)
    if e in TEXT_EXT or not e:
        if e=='json': json.loads(t)
        if e=='jsonl': [json.loads(x) for x in t.splitlines() if x.strip()]
        return t.encode()
    if e=='zip':
        files=parse_project(answer)
        if not files: raise ValueError('No complete project files received. Try /project with a smaller scope.')
        return make_zip({filename(k):v for k,v in files.items()})
    if e=='docx':
        from docx import Document
        d=Document()
        for line in t.splitlines(): d.add_paragraph(line)
        f=io.BytesIO(); d.save(f); return f.getvalue()
    if e=='pdf':
        from reportlab.pdfgen import canvas
        from reportlab.lib.utils import simpleSplit
        f=io.BytesIO(); c=canvas.Canvas(f); y=780
        for line in t.splitlines():
            for seg in simpleSplit(line,'Helvetica',10,490) or ['']:
                if y<50: c.showPage(); y=780
                c.setFont('Helvetica',10); c.drawString(50,y,seg); y-=14
        c.save(); return f.getvalue()
    if e=='xlsx':
        from openpyxl import Workbook
        w=Workbook(); s=w.active
        for row in csv.reader(io.StringIO(t)):
            s.append([("'"+x) if x.startswith(('=','+','-','@')) else x for x in row])
        f=io.BytesIO(); w.save(f); return f.getvalue()
    if e=='pptx':
        from pptx import Presentation
        r=Presentation()
        for section in re.split(r'(?m)^---\s*$',t)[:30]:
            lines=section.strip().splitlines()
            if not lines: continue
            sl=r.slides.add_slide(r.slide_layouts[1]); sl.shapes.title.text=lines[0].lstrip('# '); sl.placeholders[1].text='\n'.join(lines[1:])
        if not r.slides: raise ValueError('No slide content.')
        f=io.BytesIO(); r.save(f); return f.getvalue()
    raise ValueError('No serializer for this format. Use /make with a supported text/document format, /project for ZIP or /apk for Android.')
