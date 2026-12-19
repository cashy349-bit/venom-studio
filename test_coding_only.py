import unittest
from unittest.mock import patch
from router import choose, Router, AUTO
from test_core import model

class CodingOnly(unittest.TestCase):
    def setUp(self):
        self.good=model('recursive/flint-v1.1:free')
        self.other=model('qwen/qwen3-coder:free')
        self.generic=model('example/chat:free')
        self.paid=model('qwen/qwen3-coder-paid:free','1')
        self.cat=[self.generic,self.paid,self.other,self.good,model('openrouter/free')]
    def test_all_text_tasks(self):
        for task in ('code','project','chat','reason','fast'):
            self.assertCountEqual(choose(self.cat,task,paid=True),[self.good['id'],self.other['id']])
    def test_no_general_fallback(self):
        self.assertEqual(choose([self.generic], 'code'),[])
        self.assertEqual(choose(self.cat,'code','openrouter/free'),choose(self.cat,'code',AUTO))
        with self.assertRaises(ValueError): choose(self.cat,'code',self.generic['id'])
    def test_no_incompatible_models(self):
        for task in ('image','research','vision'):
            self.assertEqual(choose(self.cat,task),[])
        self.assertEqual(choose(self.cat,'code',needed=50000),[])
    def test_final_api_gate(self):
        r=Router('not-a-key')
        with patch.object(r,'models',return_value=self.cat),patch('router.requests.post') as post:
            for ids in ([self.generic['id']],['openrouter/free'],[self.paid['id']]):
                with self.assertRaises(ValueError):r.chat(ids,[{'role':'user','content':'hi'}])
            post.assert_not_called()

    def test_no_retry_on_forbidden(self):
        r=Router('not-a-key')
        with patch.object(r,'models',return_value=self.cat),patch('router.requests.post') as post:
            response=post.return_value.__enter__.return_value
            response.status_code=403; response.ok=False
            with self.assertRaises(ValueError): r.chat([self.good['id'],self.other['id']],[{'role':'user','content':'test'}])
            self.assertEqual(post.call_count,1)
