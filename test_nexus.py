import os, tempfile, unittest, json, time
from unittest.mock import patch, Mock
from pathlib import Path
from store import Store
import file_studio as F
from nexus import Nexus, context_pack, static_review, research_cost, research_sources, dependency_audit
from nexus_wallet import NexusWallet
from router import choose, model_hint
from test_core import model
from nexus_test_worker import validate

class NexusTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Store(str(Path(self.tmp.name)/'db')); F.vault_init(self.s)
        self.n=Nexus(self.s);self.w=NexusWallet(self.s.path,10)
    def tearDown(self): self.tmp.cleanup()
    def test_catalog(self):
        models=[model('anthropic/claude','0.000001'),model('openai/gpt'),model('openrouter/auto'),model('qwen/coder')]
        with patch.dict(os.environ,{'NEXUS_CATALOG':'1','VENICE_ONLY':'1','ALLOW_PAID':'1'}):
            self.assertCountEqual(choose(models,'code',paid=True),['anthropic/claude','openai/gpt','qwen/coder'])
            self.assertEqual(choose(models,'code','anthropic/claude',True),['anthropic/claude'])
            self.assertIn('coding',model_hint(models[-1]))
        with patch.dict(os.environ,{'NEXUS_CATALOG':'1','ALLOW_PAID':'0'}):
            self.assertNotIn('anthropic/claude',choose(models,'code',paid=True))
    def test_unknown_price_and_vision(self):
        bad=model('x/model');bad['pricing']['request']='0.25'
        vision=model('x/vision',ins=['text','image'])
        with patch.dict(os.environ,{'NEXUS_CATALOG':'1','ALLOW_PAID':'1'}):
            self.assertEqual(choose([bad],'code',paid=True),[])
            self.assertEqual(choose([vision],'vision',paid=True),['x/vision'])
    def test_checkpoint_restore_atomic(self):
        self.n.save_sources(1,{'main.py':'print(1)'})
        ident=self.n.snapshot(1,'first')
        self.n.save_sources(1,{'main.py':'print(2)','new.py':'print(3)'})
        F.save(self.s,1,{'unrelated.txt':b'keep'})
        with self.assertRaises(ValueError):self.n.restore(2,ident)
        self.n.restore(1,ident)
        self.assertEqual(self.s.workspace(1),{'main.py':'print(1)'})
        self.assertEqual(F.get(self.s,1,'main.py'),b'print(1)')
        self.assertIsNone(F.get(self.s,1,'new.py'))
        self.assertEqual(F.get(self.s,1,'unrelated.txt'),b'keep')
        self.assertGreaterEqual(len(self.n.checkpoints(1)),3)
    def test_checkpoint_quota(self):
        for i in range(15):self.n.snapshot(1,str(i))
        self.assertEqual(len(self.n.checkpoints(1)),10)
        with self.assertRaises(ValueError):self.n.save_sources(1,{'../bad.py':'x'})
        self.assertEqual(self.s.workspace(1),{})
    def test_memory_isolation(self):
        self.n.remember(1,'language','English')
        self.assertEqual(self.n.memories(2),[])
        self.assertEqual(self.n.memories(1),[('language','English')])
        with self.assertRaises(ValueError):self.n.remember(1,'api key','secret')
        self.n.forget(1,'ALL');self.assertEqual(self.n.memories(1),[])
    def test_context(self):
        rows=[('user','old '+str(i)+'x'*10000,'',0,0) for i in range(30)]
        ctx=context_pack(rows,[('style','concise')])
        self.assertLess(sum(len(x['content']) for x in ctx),24000)
        self.assertIn('concise',ctx[0]['content'])
        self.assertIn('old 29',ctx[-1]['content'])
    def test_pass_payment_idempotent_and_refund(self):
        self.w.setplan('Pro',200,1000)
        p,s,n=self.w.pass_invoice(1,'Pro')
        self.assertTrue(self.w.checkout(1,p,s,'XTR'))
        self.assertEqual(self.w.paid(1,p,s,'XTR','charge'),n)
        self.assertEqual(self.w.paid(1,p,s,'XTR','charge'),0)
        self.assertEqual(self.w.membership(1)['name'],'Pro')
        self.w.begin_refund('charge');self.w.finish_refund('charge')
        self.assertEqual(self.w.membership(1)['name'],'Standard');self.assertEqual(self.w.balance(1),10)
    def test_gift(self):
        self.w.balance(2)
        with self.assertRaises(ValueError): self.w.gift(1,2,1)
        p,s,n=self.w.invoice(1,'starter');self.w.checkout(1,p,s,'XTR');self.w.paid(1,p,s,'XTR','giftcharge')
        self.w.gift(1,2,50);self.assertEqual(self.w.balance(1),60);self.assertEqual(self.w.balance(2),60)
        with self.assertRaises(ValueError):self.w.gift(1,2,51)
    def test_research(self):
        with patch.dict(os.environ,{'ENABLE_WEB':'1','BRAVE_SEARCH_KEY':'test','RESEARCH_SEARCH_COST_USD':'0.005'}):
            self.assertEqual(research_cost(),10000)
            with patch('nexus.requests.get') as get:
                get.return_value.status_code=200
                get.return_value.json.return_value={'web':{'results':[{'title':'Example','url':'https://example.com','description':'public snippet'}]}}
                evidence,links=research_sources('question')
                self.assertIn('public snippet',evidence);self.assertIn('https://example.com',links);self.assertEqual(get.call_count,2)
    def test_audit_and_static(self):
        self.assertIn('syntax OK',static_review({'a.py':'x=1'}));self.assertIn('a.py:',static_review({'a.py':'def a('}))
        with patch('nexus.requests.post') as p:
            p.return_value.status_code=200;p.return_value.json.return_value={'results':[{'vulns':[{'id':'OSV-TEST'}]}]}
            self.assertIn('OSV-TEST',dependency_audit({'requirements.txt':'foo==1.0\nbar>=2'}))
            self.assertEqual(len(p.call_args.kwargs['json']['queries']),1)
    def test_worker_validation(self):
        self.assertEqual(validate({'test_a.py':'pass'}),{'test_a.py':'pass'})
        for bad in ({'../a.py':'x'},{'a.sh':'echo hi'}):
            with self.assertRaises(ValueError): validate(bad)
    def test_announcements(self):
        self.n.subscribe(1,True)
        i=self.n.schedule(time.time()+20,'message')
        with self.s.db() as c:c.execute('UPDATE nexus_announcements SET ts=0 WHERE id=?',(i,))
        a,users=self.n.take_announcements();self.assertEqual(a,[(i,'message')]);self.assertEqual(users,[1])
        self.assertEqual(self.n.take_announcements()[0],[])
if __name__=='__main__':unittest.main()
