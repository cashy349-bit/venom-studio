import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
import venom_runtime as r

URL = "https://demo.app.lhr.life"

class RuntimeTest(unittest.TestCase):
    def test_url_parsing(self):
        self.assertEqual(r.observed_url("demo.app.lhr.life tunneled with tls termination, " + URL), URL)
        self.assertEqual(r.observed_url("Visit https://admin.localhost.run/"), "")
        self.assertEqual(r.observed_url("tunneled with tls termination, https://abc.app.lhr.life.evil.example"), "")
        self.assertFalse(r.valid_url(URL + "/.env"))

    def test_state_expiry_and_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "state.json"
            self.assertEqual(r.active_url(p, now=1000), "")
            r.publish(URL, p, now=1000)
            self.assertEqual(r.active_url(p, now=1001), URL)
            self.assertEqual(r.active_url(p, now=1240), "")
            other = "https://another.app.lhr.life"
            r.publish(other, p, now=1010)
            self.assertEqual(r.active_url(p, now=1010), other)
            r.publish("", p, now=1020)
            self.assertEqual(r.active_url(p, now=1020), "")
            p.write_text("{bad")
            self.assertEqual(r.active_url(p, now=1020), "")

    def test_no_stale_env_fallback_managed(self):
        with patch.dict(os.environ, {"MINI_APP_URL": URL,"VENOM_MANAGED_TUNNEL":"1","MINI_APP_ENABLED":"1"}):
            with patch.object(r, "active_url", return_value=""):
                self.assertEqual(r.current_url(), "")
            with patch.object(r, "active_url", return_value=URL):
                self.assertEqual(r.current_url(), URL)
        with patch.dict(os.environ, {"MINI_APP_URL":URL,"VENOM_MANAGED_TUNNEL":"0","MINI_APP_ENABLED":"1"}):
            self.assertEqual(r.current_url(), URL)
        with patch.dict(os.environ, {"MINI_APP_ENABLED":"0"}):
            self.assertEqual(r.current_url(), "")

    def test_real_page_and_fake_200(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.server.page == b"redirect":
                    self.send_response(302)
                    self.send_header("Location", "/")
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(self.server.page)
            def log_message(self, *args):
                pass
        with HTTPServer(("127.0.0.1",0), Handler) as server:
            thread=threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            try:
                server.page=(r.ROOT/"miniapp"/"index.html").read_bytes()
                self.assertTrue(r.healthy(base))
                server.page=b"<title>No tunnel here</title>"
                self.assertFalse(r.healthy(base))
                server.page=b"redirect"
                self.assertFalse(r.healthy(base))
            finally:
                server.shutdown()
                thread.join()

if __name__=="__main__":
    unittest.main()
