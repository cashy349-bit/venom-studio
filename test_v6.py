import unittest, tempfile, os, concurrent.futures
from unittest.mock import patch
from wallet import Wallet
from formatting import parts
from router import choose, VENICE, estimate
from test_core import model

class V6(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.w=Wallet(os.path.join(self.tmp.name,'db'),10)
    def tearDown(self): self.tmp.cleanup()
    def pay(self,u=1):
        p,s,n=self.w.invoice(u,'starter'); self.assertTrue(self.w.checkout(u,p,s,'XTR')); return p,s,n
    def test_payment(self):
        p,s,n=self.pay(); self.assertEqual(self.w.paid(1,p,s,'XTR','charge1'),n); self.assertEqual(self.w.paid(1,p,s,'XTR','charge1'),0); self.assertEqual(self.w.balance(1),110)
        self.assertFalse(self.w.checkout(1,p,s,'XTR'))
        self.assertEqual(self.w.begin_refund('charge1'),1); self.w.finish_refund('charge1'); self.w.finish_refund('charge1'); self.assertEqual(self.w.balance(1),10)
    def test_invoice_validation(self):
        p,s,n=self.w.invoice(1,'starter'); self.assertFalse(self.w.checkout(2,p,s,'XTR')); self.assertFalse(self.w.checkout(1,p,s+1,'XTR')); self.assertFalse(self.w.checkout(1,p,s,'USD')); self.assertTrue(self.w.checkout(1,p,s,'XTR'))
        with self.assertRaises(ValueError): self.w.paid(1,p,s,'USD','x')
        self.assertEqual(self.w.balance(1),10)
    def test_charge_uniqueness(self):
        p,s,n=self.pay(); self.w.paid(1,p,s,'XTR','same'); q,s,n=self.pay(2)
        with self.assertRaises(Exception): self.w.paid(2,q,s,'XTR','same')
        self.assertEqual(self.w.balance(2),10)
    def test_reserve(self):
        k=self.w.reserve(1,7,500,1000); self.assertEqual(self.w.balance(1),3)
        with self.assertRaises(ValueError): self.w.reserve(1,4,100,1000)
        self.w.settle(k,False); self.w.settle(k,False); self.assertEqual(self.w.balance(1),10)
        with self.assertRaises(ValueError): self.w.reserve(2,1,600,1000)
        k=self.w.reserve(2,2,500,1000); self.w.recover(); self.assertEqual(self.w.balance(2),10)
    def test_concurrent(self):
        def job(_):
            try: self.w.reserve(1,6,0,100); return True
            except ValueError: return False
        with concurrent.futures.ThreadPoolExecutor(8) as ex: self.assertEqual(sum(ex.map(job,range(8))),1)
        self.assertEqual(self.w.balance(1),4)
    def test_promos(self):
        self.w.promo('ABC',7,1); self.assertEqual(self.w.redeem(1,'abc'),7)
        for u in (1,2):
            with self.assertRaises(ValueError): self.w.redeem(u,'ABC')
        self.assertEqual(self.w.daily(1,2),2)
        with self.assertRaises(ValueError): self.w.daily(1,2)
    def test_price_gates(self):
        free=model(VENICE+':free'); paid=model(VENICE,'0.000001'); cat=[paid,free]
        with patch.dict(os.environ,{'ALLOW_PAID':'0'}): self.assertEqual(choose(cat,'code',paid=True),[free['id']])
        with patch.dict(os.environ,{'ALLOW_PAID':'1'}):
            self.assertEqual(choose(cat,'code',paid=True),[free['id'],paid['id']]); self.assertEqual(choose(cat,'code',paid['id'],True),[paid['id']]); self.assertGreater(estimate(cat,[paid['id']],[{'role':'user','content':'test'}],1024),0)
    def test_referral(self):
        self.w.balance(2); self.w.refer(1,2)
        self.assertEqual(self.w.pending_refs(),[])
        p,s,n=self.pay(); self.w.paid(1,p,s,'XTR','refcharge')
        self.assertEqual(self.w.pending_refs(),[(1,2)])
        self.assertEqual(self.w.reward_ref(1,5),2)
        self.assertEqual(self.w.balance(2),15)
        with self.assertRaises(ValueError): self.w.reward_ref(1,5)
    def test_format(self):
        out=list(parts('## Example\n**Hi** <x>\n```python\nprint("<tag>")\n```'))
        self.assertIn('<b>Example</b>',out[0]); self.assertIn('&lt;x&gt;',out[0]); self.assertIn('<pre><code class="language-python">',out[1]); self.assertIn('&lt;tag&gt;',out[1]); self.assertEqual(len(list(parts('```python\n'+'x'*10000+'\n```'))),1)
if __name__=='__main__': unittest.main()
