"""Authenticated Mini App. Shares the bot's dispatch, wallet and bounded job queue.
No bot token or OpenRouter key reaches the browser. No generated code is run here.
"""
import hashlib,hmac,json,time,os,threading,tempfile,io,re,uuid,logging
from urllib.parse import parse_qsl,parse_qs
from pathlib import Path
from types import SimpleNamespace
from contextlib import contextmanager

log=logging.getLogger('venom.mini')
ROOT=Path(__file__).resolve().parent/'miniapp'

def verify_init(raw,token,now=None):
    if not raw or len(raw)>16384: raise ValueError('Open the app using the Telegram bot menu.')
    pairs=parse_qsl(raw,keep_blank_values=True,strict_parsing=True,max_num_fields=40)
    d=dict(pairs)
    if len(d)!=len(pairs): raise ValueError('Invalid Telegram data.')
    supplied=d.pop('hash','')
    check='\n'.join(f'{k}={v}' for k,v in sorted(d.items()))
    key=hmac.new(b'WebAppData',token.encode(),hashlib.sha256).digest()
    expected=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,supplied): raise ValueError('Invalid Telegram signature.')
    age=(time.time() if now is None else now)-int(d['auth_date'])
    if age < -60 or age > 86400: raise ValueError('Session expired. Reopen the Mini App.')
    user=json.loads(d['user'])
    if type(user.get('id')) is not int or user['id']<=0: raise ValueError('Invalid Telegram user.')
    return user

class Job:
    def __init__(self,uid):
        self.uid=uid; self.id=uuid.uuid4().hex; self.events=[]; self.files={}; self.done=False; self.at=time.time(); self.lock=threading.RLock(); self.dir=tempfile.TemporaryDirectory(prefix='venom-mini-'); self.bytes=0
    def add(self,event):
        with self.lock:
            if len(self.events)>=500: raise ValueError('Response output limit reached.')
            self.events.append(event); self.at=time.time(); return len(self.events)
    def edit(self,mid,text):
        with self.lock:
            if 1<=mid<=len(self.events): self.events[mid-1].update(text=str(text)); self.at=time.time()
    def file(self,name,data):
        with self.lock:
            if self.bytes+len(data)>48_000_000: raise ValueError('Mini App attachment quota reached; use Telegram chat to export.')
            fid=uuid.uuid4().hex; p=Path(self.dir.name)/fid; p.write_bytes(data); self.files[fid]=(name,p); self.bytes+=len(data)
            self.add({'kind':'file','name':name,'size':len(data),'id':fid})
    def result(self):
        with self.lock: return {'id':self.id,'done':self.done,'events':[dict(e) for e in self.events]}

class Transport:
    """Only responses to the current web user are captured. Other recipients go to Telegram."""
    def __init__(self,bot): self.bot=bot; self.local=threading.local()
    def __getattr__(self,name): return getattr(self.bot,name)
    @contextmanager
    def capture(self,job):
        self.local.job=job
        try: yield
        finally: self.local.job=None
    def current(self,u):
        j=getattr(self.local,'job',None); return j if j and j.uid==u else None
    def send_message(self,chat_id,text,*args,**kw):
        j=self.current(chat_id)
        if not j: return self.bot.send_message(chat_id,text,*args,**kw)
        rows=[]
        for row in getattr(kw.get('reply_markup'),'keyboard',[]) or []:
            items=[{'label':x.text,'action':x.callback_data} for x in row if getattr(x,'callback_data',None)]
            if items: rows.append(items)
        mid=j.add({'kind':'text','text':str(text),'html':kw.get('parse_mode')=='HTML','rows':rows})
        return SimpleNamespace(message_id=mid)
    def edit_message_text(self,text,chat_id=None,message_id=None,*args,**kw):
        j=self.current(chat_id)
        if not j: return self.bot.edit_message_text(text,chat_id,message_id,*args,**kw)
        j.edit(message_id,text); return True
    def send_document(self,chat_id,document,*args,**kw):
        j=self.current(chat_id)
        if not j: return self.bot.send_document(chat_id,document,*args,**kw)
        name=Path(getattr(document,'name','download.bin')).name
        raw=document.read(48_000_001) if hasattr(document,'read') else bytes(document)
        j.file(name,raw); return True
    def send_sticker(self,chat_id,*args,**kw):
        if self.current(chat_id): return True
        return self.bot.send_sticker(chat_id,*args,**kw)
    def send_invoice(self,chat_id,**kw):
        j=self.current(chat_id)
        if not j: return self.bot.send_invoice(chat_id=chat_id,**kw)
        kw.pop('start_parameter',None)
        link=self.bot.create_invoice_link(title=kw['title'],description=kw['description'],payload=kw['invoice_payload'],provider_token='',currency='XTR',prices=kw['prices'])
        j.add({'kind':'invoice','url':link,'text':kw['description']}); return True

class MiniAPI:
    def __init__(self,core,transport):
        self.core=core; self.transport=transport; self.jobs={}; self.lock=threading.RLock(); self.last={}; self.last_send={}
    def prune(self):
        now=time.time()
        for k,j in list(self.jobs.items()):
            if j.done and now-j.at>1800: self.jobs.pop(k); j.dir.cleanup()
        for cache in (self.last,self.last_send):
            for u,t in list(cache.items()):
                if now-t>1800: cache.pop(u,None)
    def start(self,u,fn):
        with self.lock:
            self.prune()
            if any(j.uid==u and not j.done for j in self.jobs.values()): raise ValueError('Your previous Mini App request is still running.')
            if time.time()-self.last.get(u,0)<0.7: raise ValueError('Please wait briefly before another request.')
            if len(self.jobs)>=24:
                old=next((k for k,j in self.jobs.items() if j.done),None)
                if old is None: raise ValueError('Server busy.')
                self.jobs.pop(old).dir.cleanup()
            j=Job(u); self.jobs[j.id]=j; self.last[u]=time.time()
        def run():
            with self.transport.capture(j):
                try:
                    if not self.core.allowed(u): raise ValueError('Access denied.')
                    if u!=self.core.OWNER and self.core.S.get(self.core.OWNER,'maintenance','off')=='on': raise ValueError('Under maintenance.')
                    fn()
                except ValueError as e: j.add({'kind':'text','text':'❌ '+str(e)[:400]})
                except Exception as e: log.warning('Mini App action failed: %s',type(e).__name__); j.add({'kind':'text','text':'❌ Action failed. Check the server log.'})
                finally:
                    with j.lock: j.done=True; j.at=time.time()
                    if self.core.S.get(u,'notify','off')=='on':
                        try: self.transport.bot.send_message(u,'VENOM: Your workspace request finished. Open the Mini App or /vault for saved files.')
                        except Exception: pass
        if not self.core.JOBS.submit(u,run):
            with self.lock: self.jobs.pop(j.id,None); j.dir.cleanup()
            raise ValueError('Bot busy; retry after the current request finishes.')
        return {'id':j.id}
    def execute(self,u,d):
        c=self.core; kind=d.get('kind'); text=d.get('text','')
        if kind=='upload':
            import base64
            name=d.get('name',''); raw=base64.b64decode(d.get('data',''),validate=True)
            if len(raw)>c.F.MAX_UPLOAD: raise ValueError('File too large.')
            if u!=c.OWNER and c.W.balance(u)<=0: raise ValueError('Insufficient credits.')
            return self.start(u,lambda:c.text_file(u,name,raw,text[:3000]))
        if not isinstance(text,str) or not text.strip() or len(text)>80000: raise ValueError('Enter a request of up to 80,000 characters.')
        text=text.strip()
        if kind=='action':
            if len(text)>100: raise ValueError('Invalid action.')
            return self.start(u,lambda:c.action(u,text))
        if kind!='message': raise ValueError('Unknown request type.')
        def work():
            if text in c.MAP: return c.action(u,c.MAP[text])
            if text.startswith('/'):
                cmd,_,arg=text[1:].partition(' '); return c.dispatch(u,cmd.split('@')[0].lower(),arg.strip())
            return c.natural(u,text)
        return self.start(u,work)
    def state(self,u,user):
        c=self.core; n,t=c.S.stats(u)
        return {'name':str(user.get('first_name','User'))[:80],'owner':u==c.OWNER,'balance':None if u==c.OWNER else c.W.balance(u),'model':c.S.get(u,'model',c.AUTO),'mode':c.S.get(u,'mode','auto'),'chat':c.S.active(u),'chats':c.S.chats(u)[:50],'history':c.S.history(u,30),'files':c.F.list_files(c.S,u),'requests':n,'tokens':t,'packs':c.W.packs(),'credit_breakdown':c.W.breakdown(u) if hasattr(c.W,'breakdown') and u!=c.OWNER else None,'pending':bool(c.V7.job(u,c.S.active(u))) if hasattr(c,'V7') else False,'settings':{k:c.S.get(u,k,v) for k,v in [('memory','on'),('stream','on'),('style','balanced'),('language','auto'),('tokens','4096'),('temperature','.4')]}}
    def __call__(self,env,start):
        def reply(status,body,ctype='application/json; charset=utf-8',extra=()):
            if not isinstance(body,bytes): body=json.dumps(body,ensure_ascii=False).encode()
            start(status,[('Content-Type',ctype),('Content-Length',str(len(body))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'self'; script-src 'self' https://telegram.org; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'")]+list(extra)); return [body]
        path=env.get('PATH_INFO',''); method=env.get('REQUEST_METHOD','GET')
        if path in ('/','/index.html','/app.js','/style.css') and method in ('GET','HEAD'):
            name='index.html' if path=='/' else path[1:]; typ={'index.html':'text/html','app.js':'application/javascript','style.css':'text/css'}[name]; return reply('200 OK',(ROOT/name).read_bytes() if method=='GET' else b'',typ+'; charset=utf-8')
        if not path.startswith('/api/'): return reply('404 Not Found',{'error':'Not found'})
        try:
            bearer=env.get('HTTP_AUTHORIZATION','')
            if bearer and os.getenv('PERSONAL_API_ENABLED','0')=='1' and hasattr(self.core,'V7'):
                u=self.core.V7.auth(bearer.removeprefix('Bearer '))
                if not u or u==self.core.OWNER or not (path=='/api/run' or re.fullmatch(r'/api/job/[a-f0-9]{32}',path)): raise ValueError('Invalid API access.')
                user={'id':u}; personal=True
            else:
                user=verify_init(env.get('HTTP_X_TELEGRAM_INIT_DATA',''),self.core.TOKEN); u=user['id']; personal=False
        except (ValueError,KeyError,TypeError): return reply('401 Unauthorized',{'error':'Invalid or expired Telegram session. Open from the bot menu.'})
        if not self.core.allowed(u): return reply('403 Forbidden',{'error':'This bot is private or your account is restricted.'})
        try:
            if method=='GET' and path=='/api/state':
                result=self.state(u,user)
                if hasattr(self.core.W,'membership'):
                    result.update(membership=self.core.W.membership(u),streak=self.core.W.streak(u),pinned=self.core.S.get(u,'pin_chat',''))
                return reply('200 OK',result)
            if not personal and method=='GET' and path=='/api/catalog' and hasattr(self.core,'catalog_view'):
                params=parse_qs(env.get('QUERY_STRING','')[:2000])
                query=params.get('q',[''])[0]
                page=min(10000,max(0,int(params.get('page',['0'])[0])))
                return reply('200 OK',self.core.catalog_view(u,query,page))
            if not personal and method=='GET' and path=='/api/dashboard':
                if u!=self.core.OWNER: return reply('403 Forbidden',{'error':'Owner only.'})
                return reply('200 OK',self.core.owner_dashboard())
            if not personal and method=='GET' and path=='/api/diff':
                params=parse_qs(env.get('QUERY_STRING','')[:2000]); name=self.core.F.filename(params.get('name',[''])[0])
                before=self.core.S.previous(u,name); after=self.core.S.workspace(u).get(name)
                if before is None or after is None: raise ValueError('Need two stored revisions.')
                return reply('200 OK',{'before':before[:200000],'after':after[:200000]})
            if method=='POST' and path=='/api/editor' and not personal:
                n=int(env.get('CONTENT_LENGTH') or 0)
                if not 0<n<=600000: raise ValueError('Editor request too large.')
                d=json.loads(env['wsgi.input'].read(n)); name=self.core.F.filename(d['name'])
                if self.core.F.suffix(name) not in self.core.F.TEXT_EXT: raise ValueError('Only text source files can be edited.')
                if d.get('save') is True:
                    if u!=self.core.OWNER and self.core.S.get(self.core.OWNER,'maintenance','off')=='on': raise ValueError('Under maintenance.')
                    text=d.get('text','')
                    if not isinstance(text,str) or len(text.encode())>500000: raise ValueError('Text exceeds editor limit.')
                    def save():
                        if hasattr(self.core,'V7') and hasattr(self.core.V7,'save_sources'): self.core.V7.save_sources(u,{name:text},'Before editor save')
                        else: self.core.F.save(self.core.S,u,{name:text.encode()}); self.core.S.addfiles(u,{name:text})
                        self.core.send(u,'Saved '+name)
                    return reply('202 Accepted',self.start(u,save))
                raw=self.core.F.get(self.core.S,u,name)
                if raw is None or len(raw)>500000: raise ValueError('File missing or too large.')
                return reply('200 OK',{'name':name,'text':raw.decode('utf-8')})
            if method=='POST' and path=='/api/run':
                n=int(env.get('CONTENT_LENGTH') or 0)
                if not 0<n<=21_000_000: raise ValueError('Invalid request size.')
                d=json.loads(env['wsgi.input'].read(n))
                if personal and (d.get('kind')!='message' or not isinstance(d.get('text'),str) or d['text'].lstrip().startswith('/') or d['text'].strip() in self.core.MAP): raise ValueError('Personal API accepts ordinary AI messages only.')
                return reply('202 Accepted',self.execute(u,d))
            m=re.fullmatch(r'/api/job/([a-f0-9]{32})(?:/file/([a-f0-9]{32})(/send)?)?',path)
            if m and (method=='GET' and not m[3] or method=='POST' and m[3]):
                with self.lock:
                    self.prune(); j=self.jobs.get(m[1])
                    if not j or j.uid!=u: return reply('404 Not Found',{'error':'Job not found or expired.'})
                    if m[2]:
                        with j.lock:
                            f=j.files.get(m[2])
                            if not f: return reply('404 Not Found',{'error':'Attachment not found.'})
                            name,p=f; raw=p.read_bytes()
                        if m[3]:
                            if len(raw)>45_000_000: raise ValueError('File exceeds Telegram send limit.')
                            if time.time()-self.last_send.get(u,0)<3: raise ValueError('Wait a few seconds before sending another attachment.')
                            self.last_send[u]=time.time()
                    else: return reply('200 OK',j.result())
                if m[3]:
                    # Send only to the verified Telegram user, outside the shared job lock.
                    stream=io.BytesIO(raw); stream.name=name
                    self.transport.bot.send_document(u,stream)
                    return reply('200 OK',{'sent':True})
                from urllib.parse import quote
                return reply('200 OK',raw,'application/octet-stream',[('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name,safe=''))])
            return reply('404 Not Found',{'error':'Not found'})
        except (ValueError,TypeError,KeyError) as e: return reply('400 Bad Request',{'error':str(e)[:300]})
        except Exception as e: log.warning('Mini API error: %s',type(e).__name__); return reply('500 Internal Server Error',{'error':'Server error.'})

def launch(core):
    from waitress import serve
    transport=Transport(core.B); core.B=transport
    app=MiniAPI(core,transport)
    port=int(os.getenv('MINI_APP_PORT','8765'))
    threading.Thread(target=lambda:serve(app,host='127.0.0.1',port=port,threads=4,max_request_body_size=21_000_000,channel_timeout=30,connection_limit=80),name='mini-app',daemon=True).start()
    return app
