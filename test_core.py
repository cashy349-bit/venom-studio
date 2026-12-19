import unittest,tempfile,os,io,zipfile
from router import classify,choose,free_model,AUTO
from store import Store,read_zip,make_zip,parse_project,safe_path

def model(id,price='0',ins=['text'],outs=['text']):
    return {'id':id,'name':id,'pricing':{'prompt':price,'completion':price},'architecture':{'input_modalities':ins,'output_modalities':outs},'context_length':32000}
class Test(unittest.TestCase):
    def test_code(self):
        self.assertEqual(classify('Debug my Python script'),'code')
        self.assertEqual(classify('please calculate x'),'reason')
        self.assertEqual(classify('anything',media='vision'),'vision')
        self.assertEqual(choose([model('a/chat'),model('qwen/qwen3-coder:free'),model('paid/coder','1')],'code')[0],'qwen/qwen3-coder:free')
    def test_prices(self):
        self.assertFalse(free_model({'pricing':{}})); self.assertFalse(free_model(model('x','1')))
        self.assertFalse(free_model({'pricing':{'prompt':'0','completion':'0','request':'0.1'}}))
        with self.assertRaises(ValueError): choose([model('x','1')],'chat','x')
    def test_vision(self):
        self.assertEqual(choose([model('text'),model('qwen/qwen3-coder-vision:free',ins=['text','image'])],'vision'),[])
        self.assertEqual(choose([model('text')],'image'),[])
    def test_zip(self):
        self.assertEqual(read_zip(make_zip({'a.py':'print(1)'})),{'a.py':'print(1)'})
        with self.assertRaises(ValueError): safe_path('../evil')
        self.assertEqual(parse_project('FILE: a.py\n```python\nprint(1)\n```'),{'a.py':'print(1)\n'})
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z: z.writestr('../bad','oops'); z.writestr('ok.py','x')
        self.assertEqual(read_zip(b.getvalue()),{'ok.py':'x'})
    def test_db(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(os.path.join(d,'a.db')); s.record(1,'q','a','m',2)
            self.assertEqual(s.stats(1),(1,2)); self.assertEqual(s.history(1)[0][1],'q'); self.assertEqual(s.history(2),[])
            s.addfiles(1,{'a.py':'1'}); s.addfiles(1,{'a.py':'2'}); self.assertEqual(s.previous(1,'a.py'),'1')
            s.clear(1); self.assertEqual(s.history(1),[]); self.assertTrue(s.backup())
if __name__=='__main__': unittest.main()
