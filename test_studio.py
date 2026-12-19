import io,json,zipfile,tempfile,unittest
from pathlib import Path
from store import Store, make_zip
import file_studio as F
import android_studio as A
class StudioTests(unittest.TestCase):
    def test_vault_binary_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(str(Path(d,'db'))); F.vault_init(s); F.save(s,1,{'raw.bin':b'\x00\xff','hello.py':b'print(1)'})
            self.assertEqual(F.get(s,1,'raw.bin'),b'\x00\xff'); self.assertIsNone(F.get(s,2,'raw.bin'))
            F.delete(s,1,'raw.bin'); self.assertNotIn('raw.bin',F.list_files(s,1))
            with self.assertRaises(ValueError): F.save(s,1,{'keys.pem':b'no'})
    def test_archive(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:
            z.writestr('../bad',b'x'); z.writestr('test.py',b'print(1)'); z.writestr('a.bin',b'\x00\xff')
        self.assertEqual(F.unpack('a.zip',b.getvalue()),{'test.py':b'print(1)','a.bin':b'\x00\xff'})
    def test_text_binary(self):
        self.assertEqual(F.extract('test.py',b'print(1)'),'print(1)'); self.assertIsNone(F.extract('app.apk',b'abc'))
        self.assertEqual(F.render('test.py','```python\nprint(1)\n```'),b'print(1)')
        self.assertEqual(json.loads(F.render('x.json','{"ok":true}')),{'ok':True})
        with self.assertRaises(ValueError): F.render('x.exe','hello')
    def test_zip_output(self):
        b=F.render('x.zip','FILE: main.py\n```python\nprint(1)\n```')
        with zipfile.ZipFile(io.BytesIO(b)) as z: self.assertEqual(z.read('main.py'),b'print(1)\n')
    def test_android_template(self):
        p=A.project('Test & app',{'index.html':'<h1>Hello</h1>','app.js':'console.log(1)'})
        self.assertIn('app/src/main/assets/index.html',p); self.assertNotIn('uses-permission',p['app/src/main/AndroidManifest.xml'])
        j=p['app/src/main/java/app/venom/shell/MainActivity.java']; self.assertIn('setAllowFileAccess(false)',j); self.assertNotIn('addJavascriptInterface',j)
        with self.assertRaises(ValueError): A.project('Bad',{'index.html':'x','build.gradle':'evil'})
        self.assertEqual(A.parse_assets('FILE: index.html\n```html\n<h1>Hi</h1>\n```'),{'index.html':'<h1>Hi</h1>\n'})
    def test_docs(self):
        for ext,content,magic in [('pdf','Hello',b'%PDF'),('docx','Hello',b'PK'),('xlsx','Name,Score\nA,5',b'PK'),('pptx','Title\nBody',b'PK')]:
            with self.subTest(ext=ext):
                b=F.render('a.'+ext,content); self.assertTrue(b.startswith(magic)); self.assertIn('Hello' if ext in ('pdf','docx') else 'Title' if ext=='pptx' else 'Name',F.extract('a.'+ext,b))
if __name__=='__main__': unittest.main()
