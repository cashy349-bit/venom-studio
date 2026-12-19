"""Optional OWNER-ONLY test service for a dedicated disposable Linux VM.
Docker is not a perfect security boundary. Do not run this on a host with secrets,
customer data or privileged workloads. Bind loopback; no public port exposure.
"""
import hmac, json, os, re, selectors, subprocess, tempfile, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from store import safe_path

MAX_IN=1_000_000
MAX_OUT=32000
KEY=os.getenv('NEXUS_TEST_WORKER_KEY','')
IMAGE=os.getenv('NEXUS_TEST_IMAGE','python:3.12-slim')
slot=threading.BoundedSemaphore(1)

def validate(files):
    if not isinstance(files,dict) or not files or len(files)>100: raise ValueError('Expected 1–100 Python files.')
    out={}
    for p,body in files.items():
        name=safe_path(p)
        if not name.endswith('.py') or not isinstance(body,str) or len(body.encode())>200000: raise ValueError('Only Python source files up to 200 KB each.')
        out[name]=body
    if sum(len(x.encode()) for x in out.values())>MAX_IN: raise ValueError('Project too large.')
    return out

def run_tests(files):
    files=validate(files)
    if not any(Path(n).name.startswith('test') for n in files): raise ValueError('No test*.py files. Generate unit tests first.')
    name='venom-test-'+uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='nexus-test-') as root:
        # Only this disposable source directory is mounted; make input readable by container user.
        path=Path(root);path.chmod(0o755)
        for n,body in files.items():
            p=path/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body);p.chmod(0o444)
        cmd=['docker','run','--rm','--name',name,'--pull=never','--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=32','--memory=256m','--memory-swap=256m','--cpus=.5','--user=65534:65534','--log-driver=none','--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=16m','--mount','type=bind,src='+str(path)+',dst=/project,readonly','-w','/project',IMAGE,'python','-B','-m','unittest','discover','-v']
        p=None; output=bytearray(); limited=False; deadline=time.monotonic()+35
        try:
            p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout,selectors.EVENT_READ)
                while time.monotonic()<deadline:
                    if not sel.select(timeout=.25):
                        if p.poll() is not None: break
                        continue
                    chunk=os.read(p.stdout.fileno(),4096)
                    if not chunk: break
                    output.extend(chunk)
                    if len(output)>=MAX_OUT: limited=True; break
            if p.poll() is None:
                try:p.wait(timeout=1)
                except subprocess.TimeoutExpired:limited=True
            return {'exit_code':p.returncode,'truncated_or_timeout':limited or time.monotonic()>=deadline,'output':output[:MAX_OUT].decode('utf-8','replace')}
        finally:
            if p and p.poll() is None: p.kill(); p.wait()
            if p and p.stdout: p.stdout.close()
            try: subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
            except (OSError,subprocess.TimeoutExpired): pass

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,code,data):
        raw=json.dumps(data).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        if self.path!='/test' or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+KEY):
            self.reply(403,{'error':'Denied'});return
        if not slot.acquire(False): self.reply(429,{'error':'Worker busy'});return
        try:
            self.connection.settimeout(10)
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=MAX_IN+100000: raise ValueError('Input limit exceeded.')
            self.reply(200,run_tests(json.loads(self.rfile.read(n))['files']))
        except (ValueError,KeyError,TypeError): self.reply(400,{'error':'Invalid Python project'})
        except Exception: self.reply(500,{'error':'Isolated worker failed'})
        finally: slot.release()

if __name__=='__main__':
    if len(KEY)<32: raise SystemExit('Set a random NEXUS_TEST_WORKER_KEY (32+ characters).')
    if os.getenv('CONFIRM_DISPOSABLE_VM')!='1': raise SystemExit('Run only on a dedicated disposable VM; set CONFIRM_DISPOSABLE_VM=1 after reviewing the restrictions.')
    ThreadingHTTPServer(('127.0.0.1',8791),Handler).serve_forever()
