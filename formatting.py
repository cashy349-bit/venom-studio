"""Safe Telegram HTML formatting; never split a source block across messages."""
import re, html

LIMIT = 3900
FENCE = re.compile(r'^```([\w+.-]{0,32})[ \t]*\r?\n(.*?)^```[ \t]*$', re.M | re.S)

def units(s):
    return len(s.encode('utf-16-le')) // 2

def split(s):
    while s:
        n=min(LIMIT,len(s))
        while units(s[:n])>LIMIT: n-=1
        cut=s.rfind('\n',0,n)
        if n<len(s) and cut>n//2: n=cut+1
        yield s[:n]; s=s[n:]

def blocks(text):
    return [(m[1].lower(),m[2]) for m in FENCE.finditer(text)]

def code_box(lang,body):
    if units(body)>LIMIT:
        return None
    return '<pre><code'+(f' class="language-{lang}"' if re.fullmatch(r'[\w+.-]{1,32}',lang) else '')+'>'+html.escape(body)+'</code></pre>'

def prose(s):
    for x in split(s.strip()):
        x=html.escape(x)
        x=re.sub(r'(?m)^#{1,6}\s+([^\n]+)',r'<b>\1</b>',x)
        x=re.sub(r'\*\*([^*\n]+)\*\*',r'<b>\1</b>',x)
        yield x

def parts(text):
    """Ordinary responses keep their original order; code is never fragmented."""
    pos=0
    for m in FENCE.finditer(text):
        yield from prose(text[pos:m.start()])
        box=code_box(m[1].lower(),m[2])
        yield box or '<b>Long code:</b> Use /export to download the full response.'
        pos=m.end()
    tail=text[pos:]
    if re.search(r'(?m)^```',tail):
        yield from prose('Incomplete code block received; no complete source can be guaranteed.')
    else:
        yield from prose(tail)
