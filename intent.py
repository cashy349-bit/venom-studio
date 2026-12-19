"""Conservative natural-language artifact routing; no extra API call."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Intent:
    kind: str
    name: str = ''

EXTENSIONS = set('txt py js ts jsx tsx html htm css scss java kt kts c cpp h hpp cs go rs rb php lua sh bash ps1 bat cmd sql json jsonl xml yaml yml toml ini cfg conf md rst csv tsv log svg gradle properties dart swift r m vue svelte tex ipynb diff patch zip pdf docx xlsx pptx apk exe bin'.split())

def detect(text):
    t=text.strip(); low=t.lower()
    # Questions about how to create something are not creation orders.
    if re.match(r'(?i)^(?:how\b|what\b|why\b|explain\b|teach\b|show me how\b|tell me how\b|can (?:i|we)\b)',t):
        return Intent('chat')
    if not re.match(r'(?i)^(?:(?:please|hey|now|bro|ok|okay|see)[, ]+)*(?:(?:can|could|would|will) you\s+|i (?:want|need) (?:you to\s+)?|help me\s+)?(?:make|create|generate|build|develop|design|write|prepare|give me|send me|export|convert|turn|save|package)\b',t):
        return Intent('chat')
    # Match explicit output filenames, not mentioned inputs (e.g. "from old.py").
    names=list(re.finditer(r'(?i)(?<![\w./-])([\w-][\w.-]{0,100}\.([a-z][a-z0-9]{0,8}))(?![\w./-])',t))
    for m in names:
        before=low[:m.start()].rstrip()
        if re.search(r'\b(?:from|using|based on|read|analyze|analyse|review|in)\s*(?:the\s+)?$',before): continue
        if m.group(2).lower() in EXTENSIONS:
            return Intent('apk' if m.group(2).lower()=='apk' else 'file',m.group(1))
    # Detect explicit formats before broad project types.
    if re.search(r'\b(?:exe|windows executable|windows app(?:lication)?|windows program|app(?:lication)? for windows|desktop app(?:lication)?|pc app(?:lication)?)\b',low): return Intent('file','utility.exe')
    if re.search(r'\b(?:bin|binary data file|binary file)\b',low): return Intent('file','data.bin')
    if re.search(r'\b(?:apk|android\s+(?:app(?:lication)?|game)|(?:mobile|phone)\s+app|(?:an?|my|the)\s+app(?:lication)?\b)',low) and not re.search(r'\b(?:web|desktop|ios|iphone)\s+app\b',low): return Intent('apk','android_project.zip')
    formats=[(r'\b(?:exe|windows executable|windows app(?:lication)?|windows program)\b','utility.exe'),(r'\b(?:bin|binary data file|binary file)\b','data.bin'),(r'\b(?:zip|archive|project folder)\b','project.zip'),(r'\bpdf\b','document.pdf'),(r'\b(?:docx|word document)\b','document.docx'),(r'\b(?:xlsx|excel|spreadsheet)\b','spreadsheet.xlsx'),(r'\b(?:pptx|powerpoint|slides|presentation)\b','presentation.pptx'),(r'\b(?:txt|text file)\b','document.txt'),(r'\b(?:csv|tsv|json|yaml|xml|markdown)\b',None)]
    for pat,name in formats:
        m=re.search(pat,low)
        if m: return Intent('file',name or 'data.'+{'markdown':'md'}.get(m.group(),m.group()))
    if re.search(r'\b(?:python|py)\b',low) and not re.search(r'\b(?:multi.file|full.stack|frontend and backend|complete project)\b',low): return Intent('file','generated.py')
    if re.search(r'\b(?:website|web\s*site|web\s*app|landing page|full.stack|frontend and backend|multi.file|complete project|telegram bot|discord bot|game project)\b',low): return Intent('file','website.zip' if re.search(r'website|web\s*site|landing page',low) else 'project.zip')
    for pat,ext in [(r'\b(?:python|py)\b','py'),(r'\bjavascript\b','js'),(r'\btypescript\b','ts'),(r'\bhtml\b','html'),(r'\bcss\b','css'),(r'\bkotlin\b','kt'),(r'\bjava\b','java'),(r'\bc\+\+\b','cpp'),(r'\b(?:bash|shell script)\b','sh')]:
        if re.search(pat,low): return Intent('file','generated.'+ext)
    if re.search(r'\b(?:script|program|source code|software|project)\b',low): return Intent('file','project.zip')
    return Intent('chat')
