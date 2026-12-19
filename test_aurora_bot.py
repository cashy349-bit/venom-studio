"""Exercise bot orchestration with mocked transport and model. No network or secrets."""
import unittest,tempfile,os,sys,types,importlib.util
from unittest.mock import patch,Mock
from test_core import model
from router import VENICE

class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); stub=types.ModuleType('telebot'); stub.types=types.SimpleNamespace()
        with patch.dict(sys.modules,{'telebot':stub}), patch.dict(os.environ,{'DATABASE':os.path.join(self.tmp.name,'db'),'WELCOME_CREDITS':'0','OWNER_ID':'999','ALLOW_PAID':'0','VENICE_ONLY':'1','BOT_TOKEN':'','OPENROUTER_API_KEY':''}):
            spec=importlib.util.spec_from_file_location('aurora_bot_test','bot.py'); self.b=importlib.util.module_from_spec(spec); spec.loader.exec_module(self.b)
        self.b.send=Mock(return_value=types.SimpleNamespace(message_id=1)); self.b.update=Mock(); self.b.rich=Mock(); self.b.deliver_source=Mock()
        self.b.R.models=Mock(return_value=[model(VENICE+':free')]); self.b.R.chat=Mock(side_effect=self.reply)
    def tearDown(self):self.b.JOBS.close();self.tmp.cleanup()
    def reply(self,ids,messages,*a,**kw):
        text=messages[-1]['content']; ans='Example answer'
        if 'Current stage: Implement' in text: ans='FILE: main.py\n```python\nprint(1)\n```'
        return ans,ids[0],{'total_tokens':30},[]
    def test_pause_before_call_then_continue(self):
        b=self.b
        with patch.dict(os.environ,{'ALLOW_PAID':'0','VENICE_ONLY':'1'}):
            b.natural(1,'Write Python code for a calculator');self.assertEqual(b.R.chat.call_count,0);self.assertEqual(b.V7.job(1,b.S.active(1))[1],'paused')
            b.W.daily(1);b.resume(1);self.assertEqual(b.R.chat.call_count,1);self.assertIsNone(b.V7.job(1,b.S.active(1)))
    def test_agent_resume_next_stage(self):
        b=self.b;b.W.daily(1)
        with patch.dict(os.environ,{'ALLOW_PAID':'0','VENICE_ONLY':'1'}):
            b.agent(1,{'kind':'agent','goal':'Build a calculator','step':0,'previous':''});self.assertEqual(b.R.chat.call_count,2);p,state=b.V7.job(1,b.S.active(1));self.assertEqual(p['step'],2);self.assertEqual(state,'paused');b.W.adjust(1,20);b.resume(1);self.assertEqual(b.R.chat.call_count,3);self.assertIsNone(b.V7.job(1,b.S.active(1)))
