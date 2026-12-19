"""Optional isolated build service. Run separately, not with the bot's secrets."""
import os, io, json, hmac, tempfile, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from android_studio import project
KEY=os.getenv('APK_BUILD_KEY','')
LOCK=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path!='/build' or not KEY or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+KEY): self.send_error(403); return
        if not LOCK.acquire(False): self.send_error(429,'Builder busy'); return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=650_000: self.send_error(413); return
            data=json.loads(self.rfile.read(n)); files=project(data['name'],data['assets'])
            with tempfile.TemporaryDirectory() as d:
                for p,b in files.items():
                    path=Path(d,p); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(b,encoding='utf-8')
                env={k:v for k,v in os.environ.items() if k!='APK_BUILD_KEY'}
                subprocess.run(['gradle','--offline','--no-daemon','--max-workers=2','assembleDebug'],cwd=d,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=240,check=True)
                apk=Path(d,'app/build/outputs/apk/debug/app-debug.apk').read_bytes()
                if len(apk)>20_000_000: raise ValueError('APK too large')
            self.send_response(200); self.send_header('Content-Type','application/vnd.android.package-archive'); self.send_header('Content-Length',str(len(apk))); self.end_headers(); self.wfile.write(apk)
        except (ValueError,KeyError,TypeError): self.send_error(400,'Invalid app assets')
        except (subprocess.SubprocessError,OSError): self.send_error(500,'Android build failed; check builder SDK and cached dependencies')
        finally: LOCK.release()
if __name__=='__main__':
    if len(KEY)<24: raise SystemExit('Configure a random APK_BUILD_KEY of at least 24 characters.')
    ThreadingHTTPServer(('0.0.0.0',8787),Handler).serve_forever()
