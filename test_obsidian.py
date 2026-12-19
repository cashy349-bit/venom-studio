"""Contract checks for the self-contained Obsidian frontend."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parent/'miniapp'

class Markup(HTMLParser):
    def __init__(self,markup):
        super().__init__(); self.ids=[]; self.nodes={}; self.feed(markup)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a: self.ids.append(a['id']); self.nodes[a['id']]=(tag,a)

class ObsidianTests(unittest.TestCase):
    def setUp(self):
        self.html=(ROOT/'index.html').read_text(); self.css=(ROOT/'style.css').read_text(); self.js=(ROOT/'app.js').read_text()
        self.doc=Markup(self.html)

    def test_js_targets_and_unique_ids(self):
        ids=self.doc.ids
        self.assertEqual(len(ids),len(set(ids)))
        refs=set(re.findall(r"\$\(['\"]([\w-]+)['\"]\)",self.js))
        self.assertFalse(refs-set(ids))
        for view in ['chat','studio','files','wallet','history','settings']:
            self.assertIn(view+'View',ids)
        self.assertIn('sheetTitle',ids)

    def test_dark_default_cache_bust(self):
        self.assertIn('data-theme="dark"',self.html)
        self.assertIn('venom-liquid-theme',self.js)
        self.assertNotIn("localStorage.getItem('atelier-theme')",self.js)
        self.assertIn('--bg:#000;',self.css)
        self.assertIn('/style.css?v=83-liquid',self.html)
        self.assertIn('/app.js?v=83-liquid',self.html)

    def test_press_keyboard_responsiveness(self):
        self.assertIn('-webkit-tap-highlight-color:transparent',self.css)
        self.assertIn(':focus-visible',self.css)
        self.assertIn('prefers-reduced-motion',self.css)
        self.assertIn('visualViewport',self.js)
        self.assertIn('viewportChanged',self.js)
        self.assertIn('data-keyboard=open',self.css)
        self.assertIn('@media(min-width:820px)',self.css)
        for name in ['modeBtn','attachBtn','voiceInput','sendBtn','profile','closeSheet']:
            self.assertEqual(self.doc.nodes[name][0],'button')
            self.assertTrue(self.doc.nodes[name][1].get('aria-label'))

    def test_health_title_and_login_gate(self):
        self.assertIn('<title>Venom — Nexus</title>',self.html)
        self.assertIn('X-Telegram-Init-Data',self.js)
        self.assertIn('tg?.initData',self.js)
        self.assertIn('modelPicker',self.js)
        self.assertIn('studioSearch',self.js)
        self.assertIn('/api/catalog',self.js)
        self.assertIn('/api/dashboard',self.js)

if __name__=='__main__': unittest.main()
