import unittest
from delivery import source_plan
from formatting import code_box,parts
from intent import detect,Intent

class DeliveryTests(unittest.TestCase):
    def test_one_file(self):
        answer='Intro\n```python\nprint("hello")\n```\n**Usage:** Run Python.'
        files,explanation,blocks=source_plan(answer,'generated.py')
        self.assertEqual(files,{'generated.py':'print("hello")\n'})
        self.assertIn('Usage:',explanation)
        self.assertNotIn('print(',explanation)
        self.assertIn('language-python',code_box(blocks[0][2],blocks[0][1]))
    def test_large_file(self):
        body='# long comment\n'*350+'print(1)\n'
        files,_,_=source_plan('```python\n'+body+'```','generated.py')
        self.assertEqual(files['generated.py'],body)
        self.assertIsNone(code_box('python',body))
    def test_no_merge(self):
        f,_,_=source_plan('```python\nprint(1)\n```\n```python\nprint(2)\n```','generated.py')
        self.assertEqual(len(f),2)
    def test_project(self):
        f,_,_=source_plan('FILE: main.py\n```python\nprint(1)\n```\nFILE: README.md\n```markdown\nInstructions\n```')
        self.assertEqual(set(f),{'main.py','README.md'})
    def test_incomplete(self):
        with self.assertRaises(ValueError): source_plan('```python\nprint(1)','generated.py')
        self.assertEqual(source_plan('No code.','generated.py'),({},'No code.',[]))
    def test_python_syntax(self):
        with self.assertRaises(ValueError): source_plan('```python\ndef f(\n```','generated.py')
    def test_intents(self):
        self.assertEqual(detect('Create a Python Telegram bot'),Intent('file','generated.py'))
        self.assertEqual(detect('Create a desktop application'),Intent('file','utility.exe'))
        self.assertEqual(detect('Create an Android app'),Intent('apk','android_project.zip'))
    def test_unicode(self):
        self.assertIsNone(code_box('python','😀'*2000))
        self.assertIsNotNone(code_box('python','x'*3500))
if __name__=='__main__': unittest.main()
