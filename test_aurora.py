import tempfile,os,unittest,concurrent.futures
from unittest.mock import patch
from aurora_wallet import AuroraWallet
from aurora import Aurora
from store import Store
from router import choose
from test_core import model
class AuroraTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); db=os.path.join(self.t.name,'db'); self.s=Store(db);self.w=AuroraWallet(db,10);self.a=Aurora(self.s)
    def tearDown(self):self.t.cleanup()
    def test_daily_midnight(self):
        with patch.object(self.w,'local_day',return_value='2026-12-17'):
            self.assertEqual(self.w.daily(1),67);self.assertEqual(self.w.balance(1),77)
            with self.assertRaises(ValueError):self.w.daily(1)
            h=self.w.reserve(1,30,0,100);self.w.settle(h,True);self.assertEqual(self.w.balance(1),47)
        with patch.object(self.w,'local_day',return_value='2026-12-18'):
            self.assertEqual(self.w.balance(1),10);self.w.daily(1);self.assertEqual(self.w.balance(1),77)
    def test_paid_not_expired(self):
        p,s,n=self.w.invoice(1,'starter');self.assertTrue(self.w.checkout(1,p,s,'XTR'));self.w.paid(1,p,s,'XTR','paid')
        with patch.object(self.w,'local_day',return_value='2026-12-17'): self.w.daily(1)
        with patch.object(self.w,'local_day',return_value='2026-12-18'):self.assertEqual(self.w.balance(1),110)
    def test_refund_same_day(self):
        self.w.daily(1);h=self.w.reserve(1,72,0,100);self.assertEqual(self.w.balance(1),5);self.w.settle(h,False);self.w.settle(h,False);self.assertEqual(self.w.balance(1),77)
    def test_refund_expired(self):
        with patch.object(self.w,'local_day',return_value='2026-12-17'):
            self.w.daily(1);h=self.w.reserve(1,72,0,100)
        with patch.object(self.w,'local_day',return_value='2026-12-18'):
            self.w.recover();self.assertEqual(self.w.balance(1),10);self.w.daily(1);self.assertEqual(self.w.balance(1),77)
    def test_concurrent_daily(self):
        def claim(_):
            try:self.w.daily(1);return 1
            except ValueError:return 0
        with concurrent.futures.ThreadPoolExecutor(8) as ex:self.assertEqual(sum(ex.map(claim,range(8))),1)
        self.assertEqual(self.w.balance(1),77)
    def test_referral_once(self):
        self.w.balance(1);self.w.join_referral(2,1);self.assertEqual(self.w.balance(1),30);self.assertEqual(self.w.balance(2),30)
        for u,ref in ((2,1),(1,2),(3,3)):
            with self.assertRaises(ValueError):self.w.join_referral(u,ref)
    def test_referral_concurrent(self):
        self.w.balance(1)
        def join(_):
            try:self.w.join_referral(2,1);return 1
            except ValueError:return 0
        with concurrent.futures.ThreadPoolExecutor(8) as ex:self.assertEqual(sum(ex.map(join,range(8))),1)
        self.assertEqual(self.w.balance(1),30)
    def test_checkpoint(self):
        self.a.save_job(1,9,{'kind':'agent','step':1},'running');self.a.recover();self.assertEqual(self.a.job(1,9),({'kind':'agent','step':1},'interrupted'));self.assertIsNone(self.a.job(2,9));self.a.clear(1,9);self.assertIsNone(self.a.job(1,9))
    def test_projects(self):
        self.s.addfiles(1,{'main.py':'print(1)'});self.a.save_project(1,'Example');self.s.clearfiles(1);self.a.open_project(1,'Example');self.assertEqual(self.s.workspace(1),{'main.py':'print(1)'})
        with self.assertRaises(ValueError):self.a.open_project(2,'Example')
    def test_assistant(self):
        self.a.assistant(1,'Tutor','Explain clearly');self.a.assistant(1,'Tutor');self.assertEqual(self.s.get(1,'persona'),'Explain clearly');self.a.purge(1);self.assertEqual(self.a.names(1,'assistant'),[])
    def test_market_atomic(self):
        i=self.a.publish('Template','main.py',b'print(1)',6);self.assertEqual(self.a.buy(self.w,1,i),('main.py',b'print(1)'));self.assertEqual(self.w.balance(1),4);self.a.buy(self.w,1,i);self.assertEqual(self.w.balance(1),4)
    def test_key(self):
        k=self.a.key(2);self.assertEqual(self.a.auth(k),2);self.a.key(2);self.assertIsNone(self.a.auth(k));self.a.revoke(2)
    def test_vision_explicit_free(self):
        v=model('vision/free:free',ins=['text','image']); p=model('vision/paid','0.1',ins=['text','image'])
        with patch.dict(os.environ,{'VISION_MODEL':v['id'],'VENICE_ONLY':'1'}):self.assertEqual(choose([v,p],'vision',paid=True),[v['id']])
        with patch.dict(os.environ,{'VISION_MODEL':p['id']}):self.assertEqual(choose([v,p],'vision',paid=True),[])
