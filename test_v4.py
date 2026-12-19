import unittest, struct, json, threading, io, zipfile
from intent import detect, Intent
from jobs import Jobs
import binary_studio as X
import file_studio as F
class V4Tests(unittest.TestCase):
    def test_natural(self):
        for text,expected in [('make a website',Intent('file','website.zip')),('create an app for Windows as exe',Intent('file','utility.exe')),('make an Android app',Intent('apk','android_project.zip')),('create numbers.bin',Intent('file','numbers.bin')),('create a zip',Intent('file','project.zip')),('how do I create a website',Intent('chat'))]:
            with self.subTest(text=text): self.assertEqual(detect(text),expected)
    def test_data(self):
        self.assertEqual(X.make_bin('{"uint16":[1,256,65535]}'),b'\x01\x00\x00\x01\xff\xff')
        self.assertEqual(X.make_bin('{"text":"abc"}'),b'abc')
        self.assertEqual(X.make_bin('{"bytes":[0,255]}'),b'\x00\xff')
        for bad in ['{"bytes":[256]}','{"bytes":[true]}','{"text":"MZabc"}','{"text":""}','[]']:
            with self.assertRaises(ValueError): X.make_bin(bad)
    def test_binary_inspect(self):
        self.assertIn('unrecognized/raw',X.inspect(b'\x01\x02'))
        self.assertIn('Malformed',X.inspect(b'MZ'))
        b=bytearray(128); b[:2]=b'MZ';struct.pack_into('<I',b,60,64);b[64:68]=b'PE\0\0';struct.pack_into('<HHIIIHH',b,68,0x8664,0,0,0,0,2,0);struct.pack_into('<H',b,88,0x20b)
        self.assertIn('x64',X.inspect(b))
    def test_exe_template(self):
        source=X.exe_source(json.dumps({'kind':'note','title':'hello','text':'"; injected();'})); self.assertIn('MessageBoxW',source); self.assertNotIn('injected',source)
        self.assertIn('Calculate',X.exe_source('{"kind":"calculator"}'))
        with self.assertRaises(ValueError): X.exe_source('{"kind":"unsupported"}')
    def test_zip(self):
        b=F.render('website.zip','FILE: index.html\n```html\n<h1>Hi</h1>\n```'); self.assertEqual(F.unpack('website.zip',b),{'index.html':b'<h1>Hi</h1>\n'})
    def test_priority(self):
        jobs=Jobs(123456,owner_workers=1,user_workers=1); gate=threading.Event(); started=threading.Event()
        try:
            self.assertTrue(jobs.submit(7,lambda:gate.wait(2)))
            self.assertFalse(jobs.submit(8,lambda:None))
            self.assertTrue(jobs.submit(123456,started.set)); self.assertTrue(started.wait(1))
        finally: gate.set();jobs.close()
if __name__=='__main__': unittest.main()
