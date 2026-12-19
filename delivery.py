"""Plan source-first delivery without joining unrelated snippets or executing code."""
import ast, re
from formatting import FENCE, blocks, code_box, prose
from store import parse_project

EXT={'python':'py','py':'py','javascript':'js','js':'js','typescript':'ts','ts':'ts','html':'html','css':'css','bash':'sh','sh':'sh','java':'java','kotlin':'kt','kt':'kt','cpp':'cpp','c++':'cpp','c':'c','csharp':'cs','cs':'cs','json':'json','sql':'sql','go':'go','rust':'rs','yaml':'yaml','markdown':'md','php':'php','swift':'swift','dart':'dart'}

def source_plan(answer, preferred=''):
    """Return (files, explanation, inline code); incomplete fences are not exported."""
    remaining=FENCE.sub('',answer)
    if re.search(r'(?m)^```',remaining):
        raise ValueError('AI output contains an incomplete code block. Increase output tokens or request a smaller program.')
    project=parse_project(answer)
    if project:
        return project, re.sub(r'(?m)^FILE: [^\n]*\n?', '',remaining).strip(), []
    snippets=blocks(answer)
    if not snippets:
        return {},answer,[]
    known=[]
    for lang,body in snippets:
        ext=EXT.get(lang) or (preferred.rsplit('.',1)[-1] if preferred and not lang else '')
        if not ext: continue
        if ext=='py':
            try: ast.parse(body)
            except SyntaxError: continue
        item=(ext,body,lang)
        if item not in known: known.append(item)
    if preferred:
        ext=preferred.rsplit('.',1)[-1]
        matching=[item for item in known if item[0]==ext]
        # A single-file request is not satisfied by arbitrary other-language snippets.
        if not matching: raise ValueError('No complete '+ext+' source block returned. Try a smaller request.')
        known=matching
    if not known:
        return {},answer,[]
    files={}
    for i,(ext,body,lang) in enumerate(known,1):
        name=preferred if preferred and len(known)==1 else ('generated.'+ext if len(known)==1 else f'code_{i}.{ext}')
        files[name]=body
    return files,remaining.strip(),known
