"""Frontend structure and interaction integration contracts for Liquid 8.3."""
from pathlib import Path
from html.parser import HTMLParser
import unittest

class Tree(HTMLParser):
    def __init__(self,source):
        super().__init__();self.ids={};self.stack=[];self.feed(source)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a:self.ids[a['id']]={'tag':tag,'attrs':a,'parent':list(self.stack)}
        if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:self.stack.append(a.get('id',tag))
    def handle_endtag(self,tag):
        if self.stack:self.stack.pop()

class LiquidTests(unittest.TestCase):
    def setUp(self):
        p=Path(__file__).resolve().parent/'miniapp'
        self.html=(p/'index.html').read_text()
        self.css=(p/'style.css').read_text()
        self.js=(p/'app.js').read_text()
        self.tree=Tree(self.html)
    def test_launch_has_brand_composer_and_actions(self):
        self.assertIn('logo-emblem hero-logo',self.html)
        self.assertIn('data-empty="true"',self.html)
        self.assertIn('chatContent',self.tree.ids['composerDrop']['parent'])
        self.assertIn('chatContent',self.tree.ids['launchActions']['parent'])
        self.assertEqual(self.html.count('id="prompt"'),1)
        self.assertIn('function syncLaunch()',self.js)
        self.assertIn("dataset.empty=String(empty)",self.js)
        self.assertIn('.chat-view[data-empty="true"] .chat-content',self.css)
    def test_actual_chats_and_tool_filters(self):
        for ident in ('homeRecentList','desktopRecentList','studioFilters','jumpLatest'):
            self.assertIn(ident,self.tree.ids)
        self.assertIn('renderQuickChats(s)',self.js)
        self.assertIn("action('chat:'+id,'Open conversation')",self.js)
        self.assertIn('applyStudioFilter',self.js)
        self.assertIn('stickToBottom',self.js)
    def test_liquid_material_and_responsive_keyboard(self):
        self.assertIn('--liquid-reflection',self.css)
        self.assertIn('clip-path:polygon',self.css)
        self.assertIn('backdrop-filter:blur(26px)',self.css)
        self.assertIn('viewportBaseline-height>120',self.js)
        self.assertIn('v=83-liquid',self.html)

if __name__=='__main__':unittest.main()
