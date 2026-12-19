"""Static inspection and constrained, offline Windows utilities. Never execute uploaded files."""
import collections, json, math, os, re, shutil, struct, subprocess, tempfile
from pathlib import Path


def inspect(data):
    counts=collections.Counter(data)
    entropy=-sum((v/len(data))*math.log2(v/len(data)) for v in counts.values()) if data else 0
    lines=[f'Entropy: {entropy:.3f} bits/byte (not a malware verdict)', 'First bytes: '+data[:32].hex(' ')]
    if data.startswith(b'MZ'):
        lines.append('DOS MZ signature')
        try:
            off=struct.unpack_from('<I',data,60)[0]
            if data[off:off+4]!=b'PE\0\0': raise ValueError()
            machine,nsects,_,_,_,opts,flags=struct.unpack_from('<HHIIIHH',data,off+4)
            magic=struct.unpack_from('<H',data,off+24)[0]
            if opts<2 or nsects>96 or off+24+opts+nsects*40>len(data): raise ValueError()
            lines.append(f'PE executable; architecture: { {0x14c:"x86",0x8664:"x64",0xaa64:"ARM64"}.get(machine,hex(machine))}; format: { {0x10b:"PE32",0x20b:"PE32+"}.get(magic,"unknown")}; sections: {nsects}; DLL: {bool(flags&0x2000)}')
            for i in range(nsects):
                p=off+24+opts+i*40
                name=data[p:p+8].split(b'\0',1)[0].decode('ascii','replace')
                size,ptr=struct.unpack_from('<II',data,p+16)
                lines.append(f'Section {name!r}: {size} bytes on disk; range valid: {ptr+size<=len(data)}')
        except (ValueError,struct.error,OverflowError): lines.append('Malformed or unsupported PE headers.')
    else:
        signatures=[(b'PK\x03\x04','ZIP'),(b'\x7fELF','ELF executable/object'),(b'%PDF','PDF'),(b'\x89PNG\r\n\x1a\n','PNG'),(b'\x1f\x8b','gzip'),(b'SQLite format 3\0','SQLite')]
        lines.append('Signature: '+next((n for s,n in signatures if data.startswith(s)),'unrecognized/raw data'))
    return '\n'.join(lines)+'\nStatic inspection only; no execution, decompilation or safety certification.'


def make_bin(answer):
    """Serialize data, not compiled programs or firmware."""
    obj=json.loads(answer)
    if not isinstance(obj,dict): raise ValueError('Expected a JSON data object.')
    if set(obj)=={'text'} and isinstance(obj['text'],str): out=obj['text'].encode('utf-8')
    elif set(obj)=={'uint16'} and isinstance(obj['uint16'],list) and len(obj['uint16'])<=32768 and all(type(x) is int and 0<=x<=65535 for x in obj['uint16']):
        out=struct.pack('<'+'H'*len(obj['uint16']),*obj['uint16'])
    elif set(obj)=={'bytes'} and isinstance(obj['bytes'],list) and len(obj['bytes'])<=65536 and all(type(x) is int and 0<=x<=255 for x in obj['bytes']): out=bytes(obj['bytes'])
    else: raise ValueError('BIN data must be text, unsigned 16-bit values or a byte array within limits.')
    if not out or len(out)>65536: raise ValueError('BIN data must contain 1–65536 bytes.')
    if out.startswith((b'MZ',b'\x7fELF',b'#!',b'\xca\xfe\xba\xbe',b'\xcf\xfa\xed\xfe',b'\xfe\xed\xfa\xcf',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xce')): raise ValueError('Executable binary payloads are not a supported BIN output.')
    return out


def exe_source(answer):
    """Model provides data only. Compiler inputs are a fixed trusted C template."""
    obj=json.loads(answer)
    if not isinstance(obj,dict) or set(obj)-{'title','text','kind'} or obj.get('kind') not in ('note','calculator'):
        raise ValueError('Windows builder supports offline note/info and calculator utilities only.')
    title=obj.get('title','Venom Utility'); text=obj.get('text','')
    if not isinstance(title,str) or not isinstance(text,str) or len(title)>100 or len(text)>4000: raise ValueError('Invalid Windows utility content.')
    def wide(s):
        raw=s.encode('utf-16-le'); return ','.join(str(x[0]) for x in struct.iter_unpack('<H',raw))+(',' if raw else '')+'0'
    prefix='#include <windows.h>\n#include <wchar.h>\n#include <stdlib.h>\nstatic const WCHAR title[]={'+wide(title)+'};\nstatic const WCHAR body[]={'+wide(text)+'};\n'
    if obj['kind']=='note':
        return prefix+'int WINAPI WinMain(HINSTANCE a,HINSTANCE b,LPSTR c,int d){MessageBoxW(NULL,body,title,MB_OK|MB_ICONINFORMATION);return 0;}\n'
    return prefix+r'''
static HWND a,b,result,op;
static LRESULT CALLBACK proc(HWND h,UINT m,WPARAM w,LPARAM l){
 if(m==WM_CREATE){
 CreateWindowW(L"STATIC",L"First number / second number",WS_CHILD|WS_VISIBLE,12,12,300,22,h,0,0,0);
 a=CreateWindowW(L"EDIT",L"0",WS_CHILD|WS_VISIBLE|WS_BORDER,12,40,145,26,h,0,0,0);
 b=CreateWindowW(L"EDIT",L"0",WS_CHILD|WS_VISIBLE|WS_BORDER,170,40,145,26,h,0,0,0);
 op=CreateWindowW(L"COMBOBOX",L"",WS_CHILD|WS_VISIBLE|CBS_DROPDOWNLIST,12,78,100,150,h,0,0,0);
 SendMessageW(op,CB_ADDSTRING,0,(LPARAM)L"+");SendMessageW(op,CB_ADDSTRING,0,(LPARAM)L"-");SendMessageW(op,CB_ADDSTRING,0,(LPARAM)L"*");SendMessageW(op,CB_ADDSTRING,0,(LPARAM)L"/");SendMessageW(op,CB_SETCURSEL,0,0);
 CreateWindowW(L"BUTTON",L"Calculate",WS_CHILD|WS_VISIBLE,130,78,185,28,h,(HMENU)1,0,0);
 result=CreateWindowW(L"STATIC",L"Result",WS_CHILD|WS_VISIBLE,12,120,310,50,h,0,0,0);return 0;}
 if(m==WM_COMMAND && LOWORD(w)==1){WCHAR x[128],y[128],o[128],*end1,*end2;GetWindowTextW(a,x,128);GetWindowTextW(b,y,128);double n=wcstod(x,&end1),p=wcstod(y,&end2);int k=(int)SendMessageW(op,CB_GETCURSEL,0,0);if(end1==x||end2==y||*end1||*end2||(k==3&&p==0)){SetWindowTextW(result,L"Invalid number or division by zero");return 0;}double v=k==0?n+p:k==1?n-p:k==2?n*p:n/p;swprintf(o,128,L"Result: %.10g",v);SetWindowTextW(result,o);return 0;}
 if(m==WM_DESTROY){PostQuitMessage(0);return 0;}return DefWindowProcW(h,m,w,l);}
int WINAPI WinMain(HINSTANCE inst,HINSTANCE prev,LPSTR cmd,int show){WNDCLASSW wc={0};wc.lpfnWndProc=proc;wc.hInstance=inst;wc.lpszClassName=L"VenomCalc";wc.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);RegisterClassW(&wc);HWND h=CreateWindowW(wc.lpszClassName,title,WS_OVERLAPPEDWINDOW,100,100,355,235,0,0,inst,0);if(!h)return 1;ShowWindow(h,show);MSG msg;while(GetMessageW(&msg,0,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}return 0;}
'''


def compile_exe(source):
    # Only call with source produced by exe_source. Never compile uploaded/model C directly.
    compiler=shutil.which('x86_64-w64-mingw32-gcc')
    if not compiler: raise ValueError('Windows compiler not installed. Source ZIP supplied; install MinGW-w64 on Linux or use the optional Docker build setting.')
    with tempfile.TemporaryDirectory(prefix='venom-win-') as t:
        p=Path(t); (p/'main.c').write_text(source,encoding='utf-8')
        r=subprocess.run([compiler,'-O2','-s','-mwindows','main.c','-o','utility.exe','-luser32'],cwd=t,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=45,check=False)
        if r.returncode: raise ValueError('Windows compiler failed; source ZIP supplied.')
        raw=(p/'utility.exe').read_bytes()
        if len(raw)>15_000_000 or 'PE executable;' not in inspect(raw): raise ValueError('Compiler output invalid or too large.')
        return raw
