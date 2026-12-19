import base64, hashlib, hmac, io, json, os, tempfile, time, unittest
from types import SimpleNamespace as NS
from urllib.parse import urlencode
from mini_server import MiniAPI, Transport, Job, verify_init
from store import Store
from wallet import Wallet
import file_studio as F
from jobs import Jobs

TOKEN=__import__("secrets").token_hex(16)
def signed(uid,now=None,**extra):
    data={'auth_date':str(int(time.time() if now is None else now)), 'user':json.dumps({'id':uid,'first_name':'Test'},separators=(',',':')),**extra}
    key=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest()
    check='\n'.join(f'{k}={v}' for k,v in sorted(data.items()))
    data['hash']=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
    return urlencode(data)

class FakeBot:
    def __init__(self): self.sent=[]; self.invoice=None
    def send_message(self,u,text,*a,**kw): self.sent.append((u,text)); return NS(message_id=100)
    def send_document(self,u,doc): self.sent.append((u,doc.name,doc.read())); return True
    def create_invoice_link(self,*,title,description,payload,provider_token,currency,prices):
        self.invoice=(payload,currency,prices); return 'https://t.me/$TEST'

class MiniTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); db=os.path.join(self.tmp.name,'db.sqlite'); s=Store(db); F.vault_init(s); w=Wallet(db); self.raw=FakeBot(); self.transport=Transport(self.raw)
        self.core=NS(TOKEN=TOKEN,OWNER=1,S=s,W=w,F=F,JOBS=Jobs(1,2,2),AUTO='coding-auto',MAP={},allowed=lambda u:u in (1,2) and not w.banned(u))
        self.core.action=lambda u,a:self.transport.send_message(u,'action: '+a) if a!='admin' or u==1 else None
        def natural(u,t):
            self.transport.send_message(u,'Received: '+t)
            f=io.BytesIO(b'print(1)\n');f.name='answer.py';self.transport.send_document(u,f)
        self.core.natural=natural; self.core.dispatch=lambda u,c,a:self.transport.send_message(u,c+' '+a)
        self.core.text_file=lambda u,n,b,c:F.save(s,u,{n:b})
        self.api=MiniAPI(self.core,self.transport)
    def tearDown(self):
        self.core.JOBS.close()
        for j in self.api.jobs.values(): j.dir.cleanup()
        self.tmp.cleanup()
    def request(self,path,uid=1,method='GET',data=None,auth=True):
        b=json.dumps(data).encode() if data is not None else b''; env={'PATH_INFO':path,'REQUEST_METHOD':method,'CONTENT_LENGTH':str(len(b)),'wsgi.input':io.BytesIO(b)}
        if auth: env['HTTP_X_TELEGRAM_INIT_DATA']=signed(uid)
        status=[]; response=b''.join(self.api(env,lambda s,h:status.append((s,h))))
        return int(status[0][0].split()[0]), response
    def job(self,payload,uid=1):
        status,raw=self.request('/api/run',uid,'POST',payload); self.assertEqual(status,202,raw); jid=json.loads(raw)['id']
        for _ in range(100):
            status,raw=self.request('/api/job/'+jid,uid); self.assertEqual(status,200); j=json.loads(raw)
            if j['done']:return j
            time.sleep(.02)
        self.fail('Job timed out')
    def test_signature(self):
        self.assertEqual(verify_init(signed(1),TOKEN)['id'],1)
        with self.assertRaises(ValueError): verify_init(signed(1).replace('Test','Fake'),TOKEN)
    def test_expired(self):
        with self.assertRaises(ValueError): verify_init(signed(1,now=time.time()-90000),TOKEN)
    def test_no_auth(self): self.assertEqual(self.request('/api/state',auth=False)[0],401)
    def test_banned(self):
        self.core.W.ban(2,True);self.assertEqual(self.request('/api/state',2)[0],403)
    def test_non_owner(self):
        st,data=self.request('/api/state',2); self.assertEqual(st,200);d=json.loads(data);self.assertFalse(d['owner']);self.assertEqual(d['balance'],10)
    def test_owner_state(self):
        st,data=self.request('/api/state');self.assertTrue(json.loads(data)['owner']);self.assertIsNone(json.loads(data)['balance'])
    def test_file_isolation(self):
        j=self.job({'kind':'message','text':'create script'}); f=j['events'][1];path='/api/job/'+j['id']+'/file/'+f['id'];self.assertEqual(self.request(path)[1],b'print(1)\n');self.assertEqual(self.request(path,2)[0],404)
        self.assertEqual(self.request(path+'/send',2,'POST')[0],404);self.assertEqual(self.request(path+'/send',1,'POST')[0],200);self.assertEqual(self.raw.sent[-1],(1,'answer.py',b'print(1)\n'))
    def test_job_isolation(self):
        j=self.job({'kind':'message','text':'hello'});self.assertEqual(self.request('/api/job/'+j['id'],2)[0],404)
    def test_upload(self):
        self.job({'kind':'upload','name':'example.py','text':'','data':base64.b64encode(b'print(1)').decode()},2);self.assertEqual(F.get(self.core.S,2,'example.py'),b'print(1)');self.assertIsNone(F.get(self.core.S,1,'example.py'))
    def test_invoice_transport(self):
        j=Job(1)
        try:
            with self.transport.capture(j):self.transport.send_invoice(chat_id=1,title='test',description='credits',invoice_payload='abc',provider_token='',currency='XTR',prices=[1],start_parameter='v')
            self.assertEqual(self.raw.invoice,('abc','XTR',[1]));self.assertEqual(j.events[0]['kind'],'invoice')
            self.assertEqual(self.core.W.balance(1),10) # creation does not credit a payment
        finally:j.dir.cleanup()
    def test_other_recipient_not_captured(self):
        j=Job(1)
        try:
            with self.transport.capture(j):self.transport.send_message(2,'external');self.transport.send_message(1,'private')
            self.assertEqual(self.raw.sent,[(2,'external')]);self.assertEqual(j.events[0]['text'],'private')
        finally:j.dir.cleanup()
    def test_static(self): self.assertEqual(self.request('/',auth=False)[0],200);self.assertEqual(self.request('/.env',auth=False)[0],404)
    def test_invalid_kind(self): self.assertEqual(self.request('/api/run',1,'POST',{'kind':'unknown','text':'hello'})[0],400)
    def test_menu_capture(self):
        j=Job(1)
        try:
            with self.transport.capture(j):
                m=self.transport.send_message(1,'menu',reply_markup=NS(keyboard=[[NS(text='Wallet',callback_data='wallet')]]));self.transport.edit_message_text('Updated',1,m.message_id)
            self.assertEqual(j.events[0]['text'],'Updated');self.assertEqual(j.events[0]['rows'][0][0]['action'],'wallet')
        finally:j.dir.cleanup()
if __name__=='__main__': unittest.main()
