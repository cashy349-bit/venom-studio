"""Capability routing. No refusal-based retries; prices fail closed."""
import re, time, os, json
from decimal import Decimal, InvalidOperation
import requests

AUTO = 'coding-auto'
LEGACY_AUTO = 'openrouter/free'
# Explicit coding specialist families; not a refusal-behavior ranking.
CODING_FAMILIES = ('recursive/flint-', '~recursive/flint-', 'qwen/qwen3-coder', 'qwen/qwen-2.5-coder', 'qwen/qwen2.5-coder', 'deepseek/deepseek-coder', 'mistralai/devstral', 'moonshotai/kimi-k2.7-code')

# Model catalog is explicit, not a refusal ranking. Select for ordinary development.
VENICE = 'cognitivecomputations/dolphin-mistral-24b-venice-edition'
def nexus_catalog():
    return os.getenv('NEXUS_CATALOG','0')=='1'

def compatible(m, task='code'):
    ident=m.get('id','')
    # Dynamic router slugs and unknown/non-text fees cannot be reserved safely.
    if not isinstance(ident,str) or '/' not in ident or ident.startswith('openrouter/') or price(m) is None: return False
    if 'text' not in modalities(m,'input') or 'text' not in modalities(m,'output'): return False
    if task=='vision': return 'image' in modalities(m,'input') and free_model(m)
    return True

def model_hint(m):
    # Recommendations inferred from provider name/description/capabilities, not benchmarks.
    n=(m.get('id','')+' '+m.get('name','')).lower()
    d=(m.get('description') or '')[:2500].lower()
    if re.search(r'coder|coding|devstral|flint|\bcode\b',n): best='Software projects and coding'
    elif re.search(r'reason|thinking|deepseek-r1|\bo[134]\b',n): best='Reasoning, mathematics and debugging'
    elif re.search(r'flash|mini|lite|nano|haiku|small',n): best='Short tasks and lower-latency chat'
    elif 'image' in modalities(m,'input'): best='Multimodal understanding and general tasks'
    elif re.search(r'coding|programming|software engineering',d): best='Coding and general assistance'
    elif re.search(r'reasoning|mathematics',d): best='Reasoning and general assistance'
    else: best='General chat, writing and planning'
    if int(m.get('context_length') or 0)>=100000: best+='; long-context documents'
    return best

def coding_model(m):
    if nexus_catalog(): return compatible(m)
    ident = m.get('id','').lower()
    if os.getenv('VENICE_ONLY','0')=='1' and ident not in (VENICE,VENICE+':free'): return False
    return (ident in (VENICE,VENICE+':free') or any(ident.startswith(x) for x in CODING_FAMILIES) or ident in {x.strip().lower() for x in os.getenv('EXTRA_MODELS','').split(',') if x.strip()}) and 'text' in modalities(m,'input') and 'text' in modalities(m,'output') and price(m) is not None

def price(m):
    try:
        p=m['pricing']; a,b=Decimal(str(p['prompt'])),Decimal(str(p['completion']))
        if not all(v.is_finite() and v>=0 for v in (a,b)): return None
        # No request/image/audio charges or unrecognized nonzero pricing components.
        if any(Decimal(str(v))!=0 for k,v in p.items() if k not in ('prompt','completion','input_cache_read','input_cache_write') and v is not None): return None
        if any(Decimal(str(p.get(k) or 0))>a or Decimal(str(p.get(k) or 0))<0 for k in ('input_cache_read','input_cache_write')): return None
        return a,b
    except (KeyError,TypeError,ValueError,InvalidOperation): return None

def paid_allowed(): return os.getenv('ALLOW_PAID','0')=='1'

def estimate(catalog,ids,messages,max_tokens):
    # Conservative estimate, not a provider billing guarantee. No image charges permitted.
    chars=len(json.dumps(messages,ensure_ascii=False).encode('utf8'))+1024
    total=Decimal(0)
    for ident in ids:
        a,b=price(next(m for m in catalog if m['id']==ident))
        total+=a*chars+b*max_tokens
    return int((total*1000000).to_integral_value(rounding='ROUND_CEILING'))

BASE = 'https://openrouter.ai/api/v1'

def free_model(m):
    p = m.get('pricing') or {}
    try:
        return all(k in p and Decimal(str(p[k])) == 0 for k in ('prompt','completion')) and all(Decimal(str(v)) == 0 for v in p.values() if v is not None)
    except (InvalidOperation, ValueError, TypeError):
        return False

def modalities(m, key):
    a=m.get('architecture') or {}
    return set(a.get(key+'_modalities') or (['text'] if key in ('input','output') else []))

def classify(text, mode='auto', media=None):
    if media: return media
    if mode != 'auto': return mode
    t=text.lower()
    if re.search(r'\b(generate|create|draw) (?:an? |the )?(?:image|picture|illustration)\b',t): return 'image'
    if re.search(r'\b(multi-file|project zip|full project|complete project|entire project)\b',t): return 'project'
    if re.search(r'\b(code|coding|programming|debug|python|javascript|typescript|html|css|kotlin|arduino|termux|api|repository|script|software|compile|traceback|backend|frontend|developer)\b',t): return 'code'
    if re.search(r'\b(latest|current news|today|web search|search the web)\b',t): return 'research'
    if re.search(r'\b(prove|derive|reasoning|equation|calculate|logic|math)\b',t): return 'reason'
    return 'chat'

def score(m, task):
    n=(m['id']+' '+m.get('name','')).lower()
    s=min(int(m.get('context_length') or 0),256000)/256000*8
    if task in ('code','project'):
        s+= 60*bool(re.search(r'coder|coding|code\b|devstral',n))
        s+= 22*bool(re.search(r'qwen|deepseek|glm|kimi|nemotron|mistral',n))
    elif task=='reason':
        s+=50*bool(re.search(r'reason|thinking|deepseek|qwq|\br1\b',n))
    elif task=='fast': s+=40*bool(re.search(r'flash|mini|lite|air|small|lightning',n))
    elif task=='vision': s+=40*bool(re.search(r'vision|\bvl\b|gemma|gemini',n))
    else: s+=12*bool(re.search(r'glm|qwen|kimi|deepseek|gemma|nemotron',n))
    return s

def choose(catalog, task, manual='', paid=False, needed=0):
    if nexus_catalog():
        if task=='image': return []
        task='chat' if task=='research' else task
        eligible=[m for m in catalog if compatible(m,task) and (free_model(m) or paid and paid_allowed()) and (not needed or int(m.get('context_length') or 0)>=needed)]
        ids=list(dict.fromkeys(m['id'] for m in sorted(eligible,key=lambda m:(-score(m,task),sum(price(m)),m['id']))))
        if manual and manual not in (AUTO,LEGACY_AUTO):
            if manual not in ids: raise ValueError('Selected model is unavailable, over its context limit, or not enabled. Choose another model.')
            return [manual]
        return ids
    if task in ('image','research'): return []
    if task=='vision':
        # Only explicit zero-priced vision models; no accidental paid image charges.
        target=os.getenv('VISION_MODEL','')
        return [m['id'] for m in catalog if target and m.get('id')==target and free_model(m) and price(m) is not None and 'image' in modalities(m,'input') and 'text' in modalities(m,'output') and (not needed or (m.get('context_length') or 0)>=needed)]
    eligible=[m for m in catalog if coding_model(m) and (free_model(m) or paid and paid_allowed() and not m['id'].endswith(':free')) and (not needed or (m.get('context_length') or 0)>=needed)]
    def rank(m):
        return (not free_model(m), -score(m,task), m['id'])
    ids=list(dict.fromkeys(m['id'] for m in sorted(eligible,key=rank)))
    if manual and manual not in (AUTO, LEGACY_AUTO):
        if manual not in ids: raise ValueError('Pinned model is not an available allowed text model. Use /auto.')
        return [manual]
    return ids

class Router:
    def __init__(self,key): self.key=key; self.cached=[]; self.when=0
    def headers(self): return {'Authorization':'Bearer '+self.key,'X-Title':'Venom AI V8 Nexus'}
    def models(self,force=False):
        if not force and self.cached and time.monotonic()-self.when<300: return self.cached
        r=requests.get(BASE+'/models',headers=self.headers(),timeout=20); r.raise_for_status()
        self.cached=r.json()['data']; self.when=time.monotonic(); return self.cached
    def chat(self, candidates, messages, temperature=.4, max_tokens=4096, stream=True, progress=None, research=False, image=False, reserved_catalog=None):
        if research or image: raise ValueError('Use the separate metered research integration; image generation is not supported by this text route.')
        catalog=reserved_catalog if reserved_catalog is not None else self.models()
        allowed=set(choose(catalog, 'vision' if any(isinstance(m.get('content'),list) and any(p.get('type')=='image_url' for p in m['content']) for m in messages) else 'code',paid=paid_allowed()))
        if not candidates or any(m not in allowed for m in candidates): raise ValueError('No eligible text model or invalid model selection.')
        last='No available model';
        for model in candidates[:3]:
            body={'model':model,'messages':messages,'temperature':temperature,'max_tokens':max_tokens,'stream':stream and not image and not research,'plugins':[],'provider':{'allow_fallbacks':False,'max_price':{'request':0,'image':0,'prompt':float(price(next(m for m in catalog if m['id']==model))[0]*1000000),'completion':float(price(next(m for m in catalog if m['id']==model))[1]*1000000)}}}
            if research: body['tools']=[{'type':'openrouter:web_search','parameters':{'max_results':3}}]
            if image: body['modalities']=['image','text'] if 'text' in modalities(next((m for m in catalog if m['id']==model),{}),'output') else ['image']
            try:
                with requests.post(BASE+'/chat/completions',headers=self.headers(),json=body,stream=body['stream'],timeout=(15,150)) as r:
                    if r.status_code in (404,429): last='HTTP '+str(r.status_code); continue
                    if not r.ok: raise ValueError('OpenRouter HTTP '+str(r.status_code)+'. Check API key, credits, or model compatibility.')
                    if not body['stream']:
                        d=r.json(); choice=d['choices'][0]
                        if choice.get('finish_reason')=='length': raise ValueError('AI reached its output limit. Choose 8K tokens in Settings or request a smaller program; no complete file was produced.')
                        msg=choice['message']; return msg.get('content') or '',d.get('model',model),d.get('usage') or {},msg.get('images') or []
                    answer=''; actual=model; usage={}; finished=False
                    for line in r.iter_lines(chunk_size=1024):
                        if not line.startswith(b'data: '): continue
                        raw=line[6:]
                        if raw==b'[DONE]': finished=True; break
                        d=json.loads(raw)
                        if d.get('error'): raise ValueError('Provider reported a streaming error.')
                        actual=d.get('model') or actual; usage=d.get('usage') or usage
                        for ch in d.get('choices') or []:
                            answer+=(ch.get('delta') or {}).get('content') or ''
                            if ch.get('finish_reason')=='length': raise ValueError('AI reached its output limit. Choose 8K tokens in Settings or request a smaller program; no complete file was produced.')
                            if ch.get('finish_reason'): finished=True
                        if progress and answer: progress(answer)
                    if not answer: raise ValueError('Provider returned no text.')
                    if not finished: raise ValueError('Streaming connection ended before completion.')
                    return answer,actual,usage,[]
            except requests.ConnectTimeout: raise ValueError('Connection timed out; no automatic retry.')
        raise ValueError('Available models failed: '+last+'. Try again later.')
