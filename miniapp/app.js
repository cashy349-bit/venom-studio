'use strict';
const $=id=>document.getElementById(id), tg=window.Telegram?.WebApp;
const E=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el};
const btn=(text,fn,cls='secondary')=>{let b=E('button',cls,text);b.type='button';b.addEventListener('click',fn);return b};
const ICON={attach:'M8 12l6-6a4 4 0 0 1 6 6l-9 9a6 6 0 0 1-8-8l9-9 M6 15l9-9',mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M5 10v2a7 7 0 0 0 14 0v-2 M12 19v3 M9 22h6',send:'M12 20V4 M5 11l7-7 7 7',chat:'M4 4h16v13H9l-5 4z M8 9h8 M8 13h5',studio:'M8 7l-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16',files:'M3 6h7l2 3h9v11H3z',wallet:'M3 5h17v15H3z M3 9h18 M17 14h3',history:'M3 12a9 9 0 1 1 3 7 M3 4v8h8 M12 7v5l4 3',settings:'M12 3v3 M12 18v3 M3 12h3 M18 12h3 M5.6 5.6l2.1 2.1 M16.3 16.3l2.1 2.1 M18.4 5.6l-2.1 2.1 M7.7 16.3l-2.1 2.1 M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z',web:'M3 4h18v16H3z M3 8h18 M6 6h1 M9 6h1',phone:'M7 3h10v18H7z M10 18h4',box:'M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 4 9-4 M12 11v10',shield:'M12 3l8 3v6c0 4-4 8-8 9-4-1-8-5-8-9V6z M8 12l3 3 5-6',doc:'M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h8',spark:'M12 2l2.6 7.4L22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6z'};
function icon(name){const ns='http://www.w3.org/2000/svg',s=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');p.setAttribute('d',ICON[name]||ICON.spark);s.append(p);return s}
const NAV=[['chat','Chat'],['studio','Studio'],['files','Files'],['wallet','Wallet'],['history','History'],['settings','Settings']];let state=null,current='chat',busy=false,attachment=null,authenticated=false,lastHaptic=0,stickToBottom=true;
const fmt=n=>Number(n||0).toLocaleString(),bytes=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB';
function note(s){$('notice').textContent=s;$('notice').classList.toggle('hidden',!s)}
function nav(view){current=view;for(const [k,v] of NAV){$(k+'View').classList.toggle('active',k===view);document.querySelectorAll('[data-nav="'+k+'"]').forEach(b=>{b.classList.toggle('active',k===view);b.setAttribute('aria-current',k===view?'page':'false')})} $('pageTitle').textContent=NAV.find(x=>x[0]===view)?.[1]||'Workspace';if(view==='files')renderFiles();if(view==='chat')scrollChat();}
for(const [k,v] of NAV){for(const [id,cls] of [['desktopnav','nav-item'],['bottomnav','']]){let b=E('button',cls);b.dataset.nav=k;b.append(icon(k),E('span','',v));b.onclick=()=>{feedback();nav(k)};$(id).append(b)}}
async function api(path,options={}){if(!tg?.initData)throw Error('Open VENOM Studio from the Telegram bot menu or its inline Open Studio button.');let r=await fetch(path,{...options,cache:'no-store',headers:{'X-Telegram-Init-Data':tg.initData,...(options.body?{'Content-Type':'application/json'}:{}),...(options.headers||{})}});if(!r.ok){let d=await r.json().catch(()=>({}));throw Error(d.error||'Request failed ('+r.status+')')}return r;}
async function json(path,options){return (await api(path,options)).json()}
function syncLaunch(){
    const empty=!$('welcome').classList.contains('hidden');
    $('chatView').dataset.empty=String(empty);
    $('launchActions').classList.toggle('hidden',!empty);
    if(empty)$('jumpLatest').classList.add('hidden');
    return empty;
}
function scrollChat(force=false){
    const m=$('messages');
    if(syncLaunch()){m.scrollTop=0;stickToBottom=true;return}
    if(force||stickToBottom){m.scrollTop=m.scrollHeight;stickToBottom=true;$('jumpLatest').classList.add('hidden')}
}
$('messages').addEventListener('scroll',()=>{
    if(syncLaunch())return;
    const m=$('messages');stickToBottom=m.scrollHeight-m.clientHeight-m.scrollTop<80;
    $('jumpLatest').classList.toggle('hidden',stickToBottom);
},{passive:true});
$('jumpLatest').onclick=()=>scrollChat(true);
$('openHistory').onclick=()=>nav('history');
function renderQuickChats(s){
    const all=[...(s.chats||[])].sort((a,b)=>Number(String(b[0])===s.pinned)-Number(String(a[0])===s.pinned));
    const entries=all.filter(([id])=>String(id)!==String(s.chat)).slice(0,4);
    function recent([id,name]){
        const b=E('button','recent-row');
        b.append(icon('chat'),E('span','',name||'Conversation'),E('small','','›'));
        b.setAttribute('aria-label','Open conversation '+name);
        b.onclick=()=>{nav('chat');action('chat:'+id,'Open conversation')};
        return b;
    }
    $('homeRecentList').replaceChildren(...entries.slice(0,2).map(recent));
    $('desktopRecentList').replaceChildren(...all.slice(0,4).map(recent));
    $('launchRecents').classList.toggle('hidden',!entries.length);
    $('sidebarRecents').classList.toggle('hidden',!all.length);
}
function feedback(){const now=Date.now();if(now-lastHaptic<130)return;lastHaptic=now;try{tg?.HapticFeedback?.impactOccurred('light')}catch(e){}}
document.addEventListener('click',e=>{const b=e.target.closest?.('button');if(b&&!b.disabled&&e.isTrusted)feedback()});
function copy(text,b){const good=()=>{b.textContent='Copied';feedback();setTimeout(()=>b.textContent='Copy',1200)};if(navigator.clipboard?.writeText)navigator.clipboard.writeText(text).then(good).catch(()=>fallback());else fallback();function fallback(){const t=E('textarea');t.value=text;t.className='sheet-input';document.body.append(t);t.select();try{if(document.execCommand('copy'))good();else throw Error()}catch(e){note('Copy is unavailable in this Telegram client. Select the code manually or download its file.')}t.remove()}}
function codeBlock(code,language='code'){const box=E('div','code-card'),head=E('div','code-header'),pre=E('pre'),out=E('code');head.append(E('span','',language.toUpperCase()),btn('Copy',e=>copy(code,e.currentTarget),''));box.append(head,pre);pre.append(out);const re=/(#[^\n]*|\/\/[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:def|class|import|from|return|if|elif|else|for|while|try|except|finally|with|as|in|not|and|or|raise|pass|break|continue|async|await|function|const|let|var|new|public|private|static|void|int|char|bool|float|true|false|null|None|True|False|export|switch|case)\b|\b\d+(?:\.\d+)?\b)/g;let last=0;if(code.length<120000){for(const m of code.matchAll(re)){out.append(document.createTextNode(code.slice(last,m.index)));let s=m[0],cls=s.startsWith('#')||s.startsWith('//')?'tok-comment':s.startsWith('"')||s.startsWith("'")?'tok-string':/^\d/.test(s)?'tok-num':'tok-key';out.append(E('span',cls,s));last=m.index+s.length}}out.append(document.createTextNode(code.slice(last)));return box}
function markdown(target,text){const re=/^```([\w+.-]*)[ \t]*\r?\n([\s\S]*?)^```[ \t]*$/gm;let last=0;function prose(s){if(!s.trim())return;for(let l of s.split('\n')){if(/^#{1,6}\s/.test(l)){target.append(E('h3','',l.replace(/^#+\s*/,'')));continue}let p=E('p');let idx=0;for(const m of l.matchAll(/\*\*([^*]+)\*\*/g)){p.append(document.createTextNode(l.slice(idx,m.index)),E('strong','',m[1]));idx=m.index+m[0].length}p.append(document.createTextNode(l.slice(idx)));if(!l)p.append(document.createElement('br'));target.append(p)}}for(const m of text.matchAll(re)){prose(text.slice(last,m.index));target.append(codeBlock(m[2],m[1]||'code'));last=m.index+m[0].length}prose(text.slice(last))}
function telegramHTML(target,text){const d=new DOMParser().parseFromString(text,'text/html');function safe(n,dst){if(n.nodeType===3){dst.append(document.createTextNode(n.textContent));return}if(n.nodeType!==1)return;if(n.tagName==='PRE'){let c=n.querySelector('code');dst.append(codeBlock(n.textContent,c?.className?.replace(/^language-/,'')||'code'));return}if(n.tagName==='BR'){dst.append(E('br'));return}let tag={B:'strong',STRONG:'strong',I:'em',EM:'em',CODE:'code',U:'u',S:'s'}[n.tagName],o=tag?E(tag):dst;for(const child of n.childNodes)safe(child,o);if(tag)dst.append(o)}for(const n of d.body.childNodes)safe(n,target)}
function addUser(text){$('welcome').classList.add('hidden');let m=E('div','message user');m.append(E('div','bubble',text));$('messages').append(m);scrollChat(true)}
function assistant(){let m=E('div','message assistant'),a=E('div','author');a.append(E('i','','V'),E('span','','VENOM AI'));m.append(a);$('messages').append(m);return m}
function renderHistory(){const m=$('messages'),welcome=$('welcome');m.replaceChildren(welcome);const h=state?.history||[];welcome.classList.toggle('hidden',h.length>0);for(const [role,body] of h){if(role==='user')addUser(body);else if(role==='assistant'){let a=assistant(),b=E('div','body');markdown(b,body);a.append(b)}}scrollChat(true)}
function row(label,fn,detail='›'){let b=E('button','action-row');b.append(E('span','',label),E('small','',detail));b.onclick=fn;return b}
function rows(id,arr){$(id).replaceChildren(...arr.map(([label,fn,detail])=>row(label,fn,detail)))}
function fill(text,mode=''){nav('chat');$('prompt').value=text;$('mode').value=mode;syncMode();$('prompt').focus()}
function launchText(text,title){return run({kind:'message',text},false,title||text)}function action(a,title){return run({kind:'action',text:a},false,title||a)}
function sheet(title){$('sheetTitle').textContent=title;$('sheetBody').replaceChildren();if(!$('sheet').open)$('sheet').showModal();return $('sheetBody')}
function ask(title,command,placeholder){if(busy)return note('Wait for your current request.');let body=sheet(title),i=E('input','sheet-input');i.placeholder=placeholder||'Enter text…';i.setAttribute('aria-label',title);i.autocomplete='off';let b=btn('Run',()=>{let v=i.value.trim();if(v){$('sheet').close();launchText(command+' '+v,title)}},'primary');i.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();b.click()}};body.append(i,b);i.focus()}
function confirmAction(title,a){let body=sheet(title);body.append(E('p','','This action changes stored data. Confirm to continue.'),btn('Confirm',()=>{$('sheet').close();action(a,title)},'primary'),btn('Cancel',()=>$('sheet').close()))}
function renderFiles(){let box=$('fileList'),q=$('fileSearch').value.toLowerCase(),entries=Object.entries(state?.files||{}).filter(([n])=>n.toLowerCase().includes(q));box.replaceChildren();if(!entries.length){box.append(E('div','empty','No matching files. Generate code or upload a file to start.'));return}for(const [name,size] of entries){let r=E('div','file-row'),t=E('div','file-title',name);t.append(E('small','',bytes(size)));r.append(E('div','file-type',(name.split('.').pop()||'FILE').slice(0,5).toUpperCase()),t,btn('Open',()=>launchText('/get '+name,name)));if(/\.(py|js|ts|html|css|json|md|txt|sql|sh|kt|java|cpp)$/i.test(name))r.append(btn('Edit',()=>editFile(name)));box.append(r)}}
function updateState(s){state=s;authenticated=true;$('connection').textContent='Connected to bot';$('welcomeStatus').textContent='Workspace connected';document.documentElement.dataset.connection='online';let bal=s.owner?'∞':fmt(s.balance);$('balance').textContent=bal;$('walletBalance').textContent=s.owner?'Unlimited':bal;$('profile').textContent=(s.name||'V').slice(0,1).toUpperCase();$('modelName').replaceChildren(E('span','',s.model==='coding-auto'||s.model==='openrouter/free'?'Smart routing':s.model.split('/').pop()));$('modelName').setAttribute('aria-label','Choose AI model: '+$('modelName').textContent);$('requests').textContent=fmt(s.requests);if($('membershipTag'))$('membershipTag').textContent=(s.membership?.name||'Standard')+' · '+fmt(s.streak||0)+' day streak';let b=s.credit_breakdown;$('creditBreakdown').textContent=b?`${fmt(b.daily)} daily · ${fmt(b.permanent)} permanent`: 'Owner account · unlimited internal credits';$('dailyStatus').textContent=b?.claimed?'Claimed today. Renews at 00:00 IST.':'Unused daily credits expire at midnight IST.';$('dailyBtn').disabled=!!b?.claimed;$('dailyBtn').textContent=b?.claimed?'Claimed':'Claim 67';$('resumeNotice').classList.toggle('hidden',!s.pending);$('tokens').textContent=fmt(s.tokens);$('adminPanel').classList.toggle('hidden',!s.owner);$('packs').replaceChildren(...Object.entries(s.packs).map(([k,[stars,credits]])=>{let b=E('button','pack');b.append(E('small','',k),E('strong','',fmt(credits)+' credits'),E('span','','★ '+fmt(stars)+' Stars'));b.onclick=()=>action('buy:'+k,'Buy '+fmt(credits)+' credits');return b}));$('chatList').replaceChildren(...[...s.chats].sort((a,b)=>Number(String(b[0])===s.pinned)-Number(String(a[0])===s.pinned)).map(([id,name])=>row((String(id)===s.pinned?'★ ':'')+(id===s.chat?'● ':'')+name,()=>action('chat:'+id,'Open conversation'),id===s.chat?'Active':'›')));if(!s.chats.length)$('chatList').append(E('div','empty','No conversations.'));rows('settingRows',[['AI model',()=>modelPicker(),s.model==='coding-auto'?'Auto':s.model.split('/').pop()],['Task mode',()=>action('modes','Choose task mode'),s.mode],['Conversation memory',()=>action('toggle:memory','Memory'),s.settings.memory],['Live generation',()=>action('toggle:stream','Streaming'),s.settings.stream],['Response preferences',()=>launchText('/settings','Response settings'),'›'],['Custom style',()=>ask('Custom style','/persona','Example: concise explanations'),'›'],['Long-term memory',()=>launchText('/memory','Saved memory'),'›'],['Save a memory',()=>ask('Remember','/remember','Label | preference'),'›'],['Forget memory',()=>ask('Forget memory','/forget','Label or ALL'),'›'],['Agent model selection',()=>agentPicker(),'›']]);renderFiles();renderQuickChats(s)}
async function refresh(){let old=state?.chat,s=await json('/api/state');updateState(s);if(old!==undefined&&old!==s.chat)renderHistory();return s}
function fileCard(e,job){let r=E('div','event-file'),t=E('div','file-title',e.name);t.append(E('small','',bytes(e.size)));r.append(E('div','file-type',e.name.split('.').pop().slice(0,5).toUpperCase()),t,btn('Download',()=>download(job,e)),btn('To chat',async()=>{try{await json('/api/job/'+job+'/file/'+e.id+'/send',{method:'POST'});note('Sent to your Telegram chat.')}catch(x){note(x.message)}}));return r}
async function download(job,e){try{let r=await api('/api/job/'+job+'/file/'+e.id),blob=await r.blob(),url=URL.createObjectURL(blob),a=E('a');a.href=url;a.download=e.name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);note('If the download does not start, use To chat.')}catch(x){note(x.message)}}
function invoiceCard(e){let r=E('div','invoice');r.append(E('strong','','Telegram Stars invoice'),E('p','',e.text),btn('★ Pay with Stars',()=>{if(!tg?.openInvoice){note('Update Telegram to use in-app payments.');return}try{tg.openInvoice(e.url,async status=>{note(status==='paid'?'Payment reported by Telegram. Waiting for verified credit delivery.':'Payment '+status+'.');for(let i=0;i<4;i++){await new Promise(r=>setTimeout(r,1200));try{await refresh()}catch(x){note(x.message)}}})}catch(x){note('Could not open invoice. Try /buy in bot chat.')}},'primary'));return r}
function eventsInto(target,result,isChat){target.replaceChildren();for(const e of result.events){let r=E('div',isChat?'sheet-event':'sheet-event');if(e.kind==='file')r.append(fileCard(e,result.id));else if(e.kind==='invoice')r.append(invoiceCard(e));else{let b=E('div','body');if(e.kind==='markdown')markdown(b,e.text);else if(e.html)telegramHTML(b,e.text);else b.textContent=e.text;r.append(b);if(e.rows?.length){let group=E('div','event-buttons');for(const list of e.rows)for(const it of list)group.append(btn(it.label,()=>action(it.action,it.label),''));r.append(group)}}target.append(r)}}
function setBusy(v){busy=v;$('sendBtn').disabled=v;$('activity').classList.toggle('hidden',!v);if(v)$('activityText').textContent='Processing request…';try{if(v)tg?.enableClosingConfirmation?.();else tg?.disableClosingConfirmation?.()}catch(e){}}
async function run(payload,isChat=false,title='Workspace'){if(busy){note('Wait for the current request to finish.');return}if(!authenticated){note('Open this workspace from the Telegram bot menu to authenticate.');return}setBusy(true);note('');feedback();let target;if(isChat){nav('chat');$('welcome').classList.add('hidden');let m=assistant();target=E('div','');m.append(target);target.append(E('div','status-line','Connecting…'));scrollChat()}else{target=sheet(title);target.append(E('div','status-line','Connecting…'))}try{let started=await json('/api/run',{method:'POST',body:JSON.stringify(payload)});sessionStorage.setItem('nexus-job',started.id);await followJob(started.id,target,isChat);sessionStorage.removeItem('nexus-job');await refresh();if(payload.text==='clear'||payload.text==='/purgecontent CONFIRM')renderHistory();}catch(x){target.append(E('p','status-error',x.message));note(x.message)}finally{setBusy(false)}}
async function send(){if(busy)return;if(!authenticated)return note('Open VENOM Studio from the Telegram bot menu.');let t=$('prompt').value.trim(),f=attachment;if(!t&&!f)return;$('prompt').value='';$('prompt').style.height='';if(f){addUser('📎 '+f.name+(t?'\n'+t:''));setAttachment(null);setBusy(true);try{let base=await new Promise((ok,fail)=>{let r=new FileReader();r.onload=()=>ok(String(r.result).split(',')[1]);r.onerror=fail;r.readAsDataURL(f)});setBusy(false);run({kind:'upload',name:f.name,data:base,text:t},true)}catch(x){setBusy(false);note('Unable to read file.')}}else{let pref=t.startsWith('/')?'':$('mode').value;addUser(t);run({kind:'message',text:pref+t},true)}}
function setAttachment(f){attachment=f;let b=$('attachment');b.replaceChildren();b.classList.toggle('hidden',!f);if(f)b.append(E('span','',f.name+' · '+bytes(f.size)),btn('Remove',()=>setAttachment(null),'secondary'))}
const starters=[['studio','Write code','Scripts, functions and software','Write a Python program that '],['web','Build a website','Responsive web projects','Build a responsive website for '],['phone','Create an app','Android source projects','Create an Android app for '],['shield','Debug code','Find errors and suggest fixes','Review my code and explain ']];
function tile([ico,title,desc,prompt],cls){let b=E('button',cls),i=E('span','tool-icon');b.title=desc;i.append(icon(ico));let label=E('span','tile-label');label.append(E('strong','',title),E('small','',desc));b.append(i,label,E('span','tile-arrow','›'));b.onclick=()=>{feedback();fill(prompt)};return b}
const launchStarters=[
    starters[0],starters[1],['spark','AI agents','Plan, build, review and test a project','/agent '],
    ['web','Research','Find and synthesize public sources','/research '],
    starters[2],starters[3]
];
$('starters').append(...launchStarters.map(t=>tile(t,'starter')));$('studioTools').append(...[...starters,['spark','Agent workflow','Plan, build and review in stages','/agent '],['doc','Presentation studio','PowerPoint slides','/make presentation.pptx '],['doc','Document studio','Professional Word document','/make report.docx '],['box','Multi-file project','Source and ZIP output','Create a complete multi-file project for '],['doc','Document maker','PDF, DOCX, XLSX, PPTX','Create a PDF about '],['studio','Windows utility','Supported EXE source builder','Create a Windows calculator EXE for '],['spark','Compare models','Available text models','/compare '],['files','Binary data','BIN data generation','Create a BIN data file containing ']].map(t=>tile(t,'tool-card')));
rows('workspaceTools',[['Resume saved work',()=>launchText('/continue','Resume work')],['Resume Mini App request',()=>resumeMiniJob()],['Project snapshots',()=>launchText('/projects','Saved projects')],['Save workspace snapshot',()=>ask('Save project','/saveproject','Project name')],['Open saved project',()=>ask('Open project','/openproject','Project name')],['Knowledge base',()=>ask('Ask uploaded documents','/askdocs','Your question')],['Convert document',()=>ask('Convert document','/convertfile','filename.pdf docx')],['Custom assistants',()=>launchText('/assistants','Assistants')],['Create assistant',()=>ask('Create assistant','/assistant','Name | instructions')],['Template marketplace',()=>launchText('/market','Marketplace')],['Buy template',()=>ask('Buy template','/marketbuy','Listing ID')],['Built-in integrations',()=>launchText('/plugins','Tools')],['Review stored workspace',()=>launchText('/review','Review workspace')],['Download source ZIP',()=>launchText('/zip','Workspace ZIP')],['Export last response',()=>action('exports','Export response')],['Convert code',()=>ask('Convert language','/convert','Python, JavaScript…')],['Compare file revisions',()=>diffPicker()],['Review public GitHub README',()=>ask('GitHub repository','/github','owner/repo')],['Import public GitHub repository',()=>ask('Import public repository','/importgithub','owner/repo')],['Create project checkpoint',()=>ask('Checkpoint','/checkpoint','Version label')],['Restore checkpoint',()=>ask('Restore source workspace','/restore','CHECKPOINT_ID CONFIRM')],['List and export checkpoints',()=>launchText('/checkpoints','Project checkpoints')],['Static syntax checks',()=>launchText('/check','Static analysis')],['AI debugging',()=>ask('AI debugging','/debug','Describe the issue')],['Generate unit tests',()=>launchText('/testgen','Test generation')],['Dependency review',()=>launchText('/deps','Dependency review')],['OSV dependency scan',()=>{let b=sheet('Dependency scan');b.append(E('p','muted','Sends up to 20 exact dependency names and versions to OSV.'),btn('Scan',()=>launchText('/audit CONFIRM'),'primary'))}],['Database designer',()=>ask('Database designer','/schema','Tables and requirements')],['Deep research',()=>ask('Research public sources','/research','Topic — no private data')],['Configure agent models',()=>agentPicker()],['Build last Android project',()=>launchText('/buildapk','Build APK')],['Clear workspace and vault',()=>confirmAction('Clear workspace and vault','clearfiles')]]);
rows('walletActions',[['Transactions',()=>launchText('/transactions','Transaction history')],['Daily reward · 67 credits',()=>launchText('/daily','Daily reward')],['Redeem promo code',()=>ask('Redeem code','/redeem','Promo code')],['Invite friends',()=>launchText('/invite','Referral link')],['Service pricing',()=>launchText('/prices','Credit pricing')],['Payment support',()=>ask('Payment support','/paysupport','Describe the payment issue')],['30-day membership passes',()=>launchText('/plans','Membership')],['Check-in streak',()=>launchText('/streak','Daily streak')],['Referral leaderboard',()=>launchText('/leaderboard','Referrals')],['Gift credits',()=>ask('Gift credits','/gift','USER_ID AMOUNT CONFIRM')]]);
rows('historyActions',[['Rename conversation',()=>ask('Rename chat','/rename','New conversation name')],['Export history JSON',()=>action('historyexport','Export history')],['Saved answers',()=>action('saved','Saved answers')],['Find in active conversation',()=>ask('Search conversation','/find','Search text')],['Clear active conversation',()=>confirmAction('Clear conversation','clear')],['Pin active conversation',()=>launchText('/pinchat','Pin conversation')],['Unpin conversation',()=>launchText('/unpinchat','Unpin conversation')]]);
rows('supportActions',[['Export privacy data',()=>launchText('/privacy','Privacy export')],['Completion notifications',()=>ask('Notifications','/notify','on or off')],['Announcements',()=>ask('Announcements','/announcements','on or off')],['Revoke personal API key',()=>launchText('/revokeapi','Revoke API key')],['Service terms',()=>launchText('/terms','Service terms')],['Contact support',()=>ask('Support','/support','Describe your issue')],['Delete stored content',()=>{let b=sheet('Delete your content');b.append(E('p','','This deletes conversations, files and settings. Payment records remain.'),btn('Delete content',()=>launchText('/purgecontent CONFIRM','Delete stored content'),'primary'))}],['Open bot chat',()=>tg?.close?.()]]);
rows('adminActions',[['Publish original template',()=>ask('Publish template','/publish','filename | title | credits')],['Revenue ledger',()=>launchText('/revenue','Revenue')],['Admin command guide',()=>launchText('/admin','Admin panel')],['Change user credits',()=>ask('Change credits','/credits','USER_ID DELTA')],['Edit credit package',()=>ask('Edit package','/pack','NAME STARS CREDITS')],['Create promo code',()=>ask('Promo code','/promo','CODE CREDITS USES')],['Review referrals',()=>launchText('/referrals','Referrals')],['Grant referral reward',()=>ask('Referral reward','/rewardref','BUYER_ID CREDITS')],['Ban user',()=>ask('Ban user','/ban','USER_ID')],['Unban user',()=>ask('Unban user','/unban','USER_ID')],['Allowlist user',()=>ask('Allow user','/allow','USER_ID')],['Payment refund',()=>ask('Refund payment','/refund','Telegram charge ID')],['Reply to support ticket',()=>ask('Support reply','/replyticket','USER_ID message')],['Broadcast to allowlist',()=>ask('Broadcast','/broadcast','Message')],['Maintenance mode',()=>ask('Maintenance','/maintenance','on or off')],['Private database backup',()=>launchText('/backup','Database backup')],['System health',()=>launchText('/health','Health')],['Isolated Python test worker',()=>{let b=sheet('Run reviewed tests');b.append(E('p','muted','Owner-only; requires a configured disposable worker.'),btn('Run reviewed tests',()=>launchText('/sandbox CONFIRM'),'primary'))}],['Live owner dashboard',()=>dashboard()],['API spending limits',()=>ask('API budget','/budget','DAILY_USD REQUEST_USD CONFIRM')],['Set membership pass',()=>ask('Configure pass','/setplan','Pro STARS CREDITS')],['Enable or disable a model',()=>ask('Model access','/modelblock','MODEL_ID on|off')],['Schedule announcement',()=>ask('Announcement','/schedule','YYYY-MM-DD HH:MM | message (IST)')]]);
$('fileSearch').oninput=renderFiles;$('vaultZip').onclick=()=>action('vaultzip','Export file vault');$('uploadBtn').onclick=()=>{nav('chat');$('fileInput').click()};$('attachBtn').onclick=()=> $('fileInput').click();$('fileInput').onchange=e=>{let f=e.target.files[0];if(f&&f.size<=15000000)setAttachment(f);else if(f)note('Maximum upload size is 15 MB.');e.target.value=''};$('sendBtn').onclick=send;$('prompt').onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();send()}};$('prompt').oninput=()=>{$('prompt').style.height='auto';$('prompt').style.height=Math.min($('prompt').scrollHeight,180)+'px'};$('modelName').onclick=()=>modelPicker();$('newChat').onclick=$('historyNew').onclick=$('desktopnew').onclick=()=>action('new','New conversation');$('walletChip').onclick=()=>nav('wallet');$('profile').onclick=()=>nav('settings');$('closeSheet').onclick=()=>$('sheet').close();$('commandGo').onclick=()=>{let t=$('commandInput').value.trim();if(t){$('commandInput').value='';launchText(t,'Command result')}};
$('dailyBtn').onclick=()=>launchText('/daily','Daily check-in');$('resumeBtn').onclick=()=>launchText('/continue','Resume saved work');$('cancelResume').onclick=()=>{let b=sheet('Cancel saved work?');b.append(E('p','muted','This removes the saved checkpoint, not your completed files.'),btn('Cancel saved job',()=>launchText('/canceljob','Cancel saved work'),'primary'))};
async function editFile(name){try{const d=await json('/api/editor',{method:'POST',body:JSON.stringify({name})});const b=sheet(name),area=E('textarea','editor-area');area.setAttribute('aria-label','Edit '+name);area.spellcheck=false;area.value=d.text;const controls=E('div','sheet-btns');controls.append(btn('Save',async()=>{try{let j=await json('/api/editor',{method:'POST',body:JSON.stringify({name,text:area.value,save:true})});for(let i=0;i<40;i++){await new Promise(r=>setTimeout(r,300));let x=await json('/api/job/'+j.id);if(x.done){eventsInto(b,x,false);await refresh();return}}note('Save still processing.')}catch(e){note(e.message)}},'primary'));if(name.endsWith('.html'))controls.append(btn('Safe preview',()=>previewHTML(area.value)));b.append(area,controls)}catch(e){note(e.message)}}
function previewHTML(text){const d=new DOMParser().parseFromString(text,'text/html'),b=sheet('Static website preview'),canvas=E('div','preview-canvas');const allowed=new Set(['DIV','SECTION','MAIN','HEADER','FOOTER','ARTICLE','H1','H2','H3','H4','P','SPAN','STRONG','EM','UL','OL','LI','BR','HR','BUTTON','TABLE','TR','TD','TH','PRE','CODE','BLOCKQUOTE']);function add(n,out){if(n.nodeType===3){out.append(document.createTextNode(n.textContent));return}if(n.nodeType!==1||!allowed.has(n.tagName))return;let el=E(n.tagName.toLowerCase());for(const c of n.childNodes)add(c,el);out.append(el)}for(const n of d.body.childNodes)add(n,canvas);b.append(E('p','muted','Static structure only. Scripts, styles, links and network resources are not executed.'),canvas)}
// Empty typed storage from Atelier cannot override Obsidian's dark-on-first-load theme.
// Use a custom task chooser rather than the Android native select highlight.
function syncMode(){
  const mode=$('mode'),label=mode.options[mode.selectedIndex]?.textContent||'Auto';
  $('modeBtn').replaceChildren(document.createTextNode(label+' '),E('span','','⌄'));
  $('modeBtn').setAttribute('aria-label','Choose task mode: '+label);
}
$('modeBtn').onclick=()=>{
  const b=sheet('Choose task mode');
  for(const opt of $('mode').options){
    const pick=E('button','mode-choice');
    const descriptions={'':'Automatically route requests','/code ':'Coding and debugging','/project ':'Multi-file source project','/compare ':'Compare two models','/research ':'Search public sources','/agent ':'Multi-agent project workflow'};
    pick.append(E('span','',opt.textContent),E('small','',descriptions[opt.value]||''));
    pick.setAttribute('aria-pressed',String($('mode').value===opt.value));
    pick.onclick=()=>{$('mode').value=opt.value;syncMode();$('sheet').close()};
    b.append(pick);
  }
};
syncMode();
// Fit Telegram's actual viewport as Android/iOS keyboards open and close.
let viewportFrame=0,viewportBaseline=0,viewportWidth=0;
function fitViewport(){
    cancelAnimationFrame(viewportFrame);
    viewportFrame=requestAnimationFrame(()=>{
      const vv=window.visualViewport;
      const heights=[window.innerHeight,vv?.height,tg?.viewportHeight].filter(v=>Number.isFinite(v)&&v>0);
      const height=Math.floor(Math.min(...heights));
      if(height>0)document.documentElement.style.setProperty('--app-height',height+'px');
      const width=window.innerWidth||vv?.width||0;
      const editing=['INPUT','TEXTAREA'].includes(document.activeElement?.tagName);
      if(Math.abs(width-viewportWidth)>60){viewportWidth=width;viewportBaseline=height}
      if(!editing||height>viewportBaseline)viewportBaseline=height;
      const keyboard=(vv&&window.innerHeight-vv.height>120)||(editing&&viewportBaseline-height>120);
      document.documentElement.dataset.keyboard=keyboard?'open':'closed';
    });
}
window.addEventListener('resize',fitViewport,{passive:true});
document.addEventListener('focusin',fitViewport);document.addEventListener('focusout',fitViewport);
window.visualViewport?.addEventListener('resize',fitViewport,{passive:true});
try{tg?.onEvent?.('viewportChanged',fitViewport)}catch(e){}
fitViewport();
// Studio search groups existing working actions, rather than adding inert shortcuts.
const workspaceBox=$('workspaceTools');
const workspaceGroups=[
  ['Projects',/resume|snapshot|saved project|checkpoint|source ZIP|workspace and vault/i],
  ['Code quality',/review|debug|test|syntax|scan|revisions|convert code|database|dependency/i],
  ['Research and agents',/knowledge|research|assistant|agent|integrations/i],
  ['Files and integrations',/./]
];
const grouped=new Map();
for(const child of [...workspaceBox.children]){
  const label=child.querySelector('span')?.textContent||child.textContent;
  const group=workspaceGroups.find(([_,pattern])=>pattern.test(label))[0];
  if(!grouped.has(group)){
    const el=E('section','tool-group');el.append(E('h3','',group));
    grouped.set(group,el);
  }
  grouped.get(group).append(child);
}
workspaceBox.replaceChildren(...workspaceGroups.map(([name])=>grouped.get(name)).filter(Boolean));
let studioFilter='all';
const filterGroups=[['all','All tools'],['create','Create'],['Projects','Projects'],['Code quality','Review'],['Research and agents','AI & research'],['Files and integrations','Integrations']];
for(const [key,label] of filterGroups){
    const b=E('button','studio-filter',label);b.dataset.filter=key;b.setAttribute('aria-pressed',String(key==='all'));
    b.onclick=()=>{studioFilter=key;applyStudioFilter()};$('studioFilters').append(b);
}
function applyStudioFilter(){
    const q=$('studioSearch').value.trim().toLowerCase();let createCount=0,workspaceCount=0;
    for(const b of $('studioFilters').children)b.setAttribute('aria-pressed',String(b.dataset.filter===studioFilter));
    for(const item of document.querySelectorAll('#studioTools .tool-card')){
        const visible=(studioFilter==='all'||studioFilter==='create')&&item.textContent.toLowerCase().includes(q);
        item.classList.toggle('hidden',!visible);if(visible)createCount++;
    }
    for(const [name,group] of grouped){
        let count=0;
        for(const item of group.querySelectorAll('.action-row')){
            const visible=(studioFilter==='all'||studioFilter===name)&&item.textContent.toLowerCase().includes(q);
            item.classList.toggle('hidden',!visible);if(visible)count++;
        }
        group.classList.toggle('hidden',count===0);workspaceCount+=count;
    }
    $('studioLaunch').classList.toggle('hidden',!createCount);
    $('workspacePanel').classList.toggle('hidden',!workspaceCount);
    $('noStudioResults').classList.toggle('hidden',createCount+workspaceCount>0);
}
$('studioSearch').oninput=applyStudioFilter;
applyStudioFilter();
const drop=$('composerDrop');
drop.addEventListener('dragover',e=>{if(e.dataTransfer?.types?.includes('Files')){e.preventDefault();drop.classList.add('drag-over')}});
drop.addEventListener('dragleave',()=>drop.classList.remove('drag-over'));
drop.addEventListener('drop',e=>{
  e.preventDefault();drop.classList.remove('drag-over');
  const f=e.dataTransfer?.files?.[0];
  if(f&&f.size<=15000000)setAttachment(f);else if(f)note('Maximum upload size is 15 MB.');
});
const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;$('voiceInput').onclick=()=>{if(!Speech)return note('Voice dictation is not supported in this Telegram browser. Use your device keyboard microphone.');try{let r=new Speech();r.lang=localStorage.getItem('aurora-language')==='hi'?'hi-IN':'en-IN';r.onresult=e=>{$('prompt').value+=(($('prompt').value?' ':'')+e.results[0][0].transcript);$('prompt').focus()};r.onerror=()=>note('Voice permission unavailable. Use keyboard dictation.');r.start();note('Listening…')}catch(e){note('Voice unavailable on this device.')}};
function setTheme(){
    const theme=localStorage.getItem('venom-liquid-theme')==='light'?'light':'dark';
    document.documentElement.dataset.theme=theme;
    const color=theme==='dark'?'#000000':'#eef1ef';
    document.querySelector('meta[name="theme-color"]').content=color;
    try{tg?.setHeaderColor?.(color);tg?.setBackgroundColor?.(color);tg?.setBottomBarColor?.(color)}catch(e){}
}
function appearance(){setTheme();let lang=localStorage.getItem('aurora-language')||'en';document.documentElement.classList.toggle('low-motion',localStorage.getItem('aurora-motion')==='low');rows('appearanceRows',[["Appearance",()=>{localStorage.setItem('venom-liquid-theme',document.documentElement.dataset.theme==='dark'?'light':'dark');appearance()},document.documentElement.dataset.theme==='dark'?'Dark':'Light'],[lang==='hi'?'प्रदर्शन मोड':'Reduce animations',()=>{localStorage.setItem('aurora-motion',document.documentElement.classList.contains('low-motion')?'full':'low');appearance()},document.documentElement.classList.contains('low-motion')?'On':'Off'],['Interface language / भाषा',()=>{localStorage.setItem('aurora-language',lang==='hi'?'en':'hi');appearance()},lang==='hi'?'हिन्दी':'English'],['Read last answer aloud',()=>{let last=(state?.history||[]).filter(x=>x[0]==='assistant').at(-1);if(!last||!window.speechSynthesis)return note('No saved answer or device speech unavailable.');speechSynthesis.cancel();let u=new SpeechSynthesisUtterance(last[1].slice(0,3000));u.lang=lang==='hi'?'hi-IN':'en-IN';speechSynthesis.speak(u)}],['Stop speaking',()=>window.speechSynthesis?.cancel()]]);$('prompt').placeholder=lang==='hi'?'आप क्या बनाना चाहते हैं?':'What can I help you build?';}
for(const [id,name] of [['attachBtn','attach'],['voiceInput','mic'],['sendBtn','send']])$(id).replaceChildren(icon(name));appearance();nav('chat');syncLaunch();try{tg?.ready();tg?.expand();setTheme()}catch(e){}
refresh().then(()=>{renderHistory();resumeMiniJob()}).catch(e=>{note(e.message);$('connection').textContent='Telegram login required';$('welcomeStatus').textContent='Open from Telegram to connect';document.documentElement.dataset.connection='offline';$('sendBtn').disabled=true});

/* Nexus model catalog and development tools. All user actions use authenticated API routes. */
async function followJob(id,target,isChat){
    let wait=1000,failures=0,last='';
    for(;;){
        await new Promise(r=>setTimeout(r,document.hidden?Math.max(wait,3500):wait));
        let result;
        try{result=await json('/api/job/'+id);failures=0;wait=1000;}
        catch(e){if(++failures>=6)throw Error('Connection interrupted. Saved job can be reopened using Resume Mini App request. '+e.message);wait=Math.min(12000,wait*2);$('activityText').textContent='Reconnecting…';continue;}
        const signature=JSON.stringify(result.events);
        if(signature!==last){eventsInto(target,result,isChat);last=signature;if(isChat)scrollChat()}
        if(result.done)return;
        $('activityText').textContent='Generating or processing…';
    }
}
async function resumeMiniJob(){
    const id=sessionStorage.getItem('nexus-job');
    if(!id||busy||!/^[a-f0-9]{32}$/.test(id))return;
    let body=sheet('Resume Mini App request');
    body.append(E('p','muted','Reopen the existing job without starting a duplicate request.'),btn('Resume',async()=>{
        if(busy)return;setBusy(true);body.replaceChildren(E('p','','Reconnecting to saved job…'));
        try{await followJob(id,body,false);sessionStorage.removeItem('nexus-job');await refresh()}
        catch(e){body.append(E('p','status-error',e.message),btn('Dismiss saved reference',()=>{sessionStorage.removeItem('nexus-job');$('sheet').close()}))}
        finally{setBusy(false)}
    },'primary'),btn('Dismiss reference',()=>{sessionStorage.removeItem('nexus-job');$('sheet').close()}));
}
async function modelPicker(role=''){
    if(busy)return note('Finish the current request first.');
    const body=sheet(role?role[0].toUpperCase()+role.slice(1)+' agent model':'Choose your model');
    const query=E('input','sheet-input');query.placeholder='Search model, provider, or task…';query.autocomplete='off';query.type='search';query.setAttribute('aria-label','Search models');
    const summary=E('p','muted','Every request uses credits. Recommendations are based on model capabilities and metadata, not benchmark rankings.');
    const list=E('div','model-list'),navBar=E('div','picker-nav');
    let page=0,serial=0,timer;
    const selectModel=id=>{if(role)return launchText('/agentmodel '+role+' '+(id==='coding-auto'?'auto':id),'Agent model');return id==='coding-auto'?action('auto','Smart routing'):launchText('/use '+id,'Selected model')};
    body.append(query,btn('Automatic model selection',()=>selectModel('coding-auto'),'primary'),summary,list,navBar);
    async function load(){
        const request=++serial;
        list.replaceChildren(E('p','muted','Loading model catalog…'));
        try{
            let data=await json('/api/catalog?q='+encodeURIComponent(query.value)+'&page='+page);
            if(request!==serial)return;
            list.replaceChildren();
            for(const m of data.models){
                let r=E('button','model-card');r.type='button';
                let top=E('div','model-card-top');top.append(E('strong','',m.name),E('span','model-cost','Credit access'));
                r.append(top,E('small','model-best',m.best),E('div','model-meta',fmt(m.context)+' context tokens · ~'+fmt(m.example_credits)+' credits for example coding job'));
                if(m.vision_enabled)r.append(E('small','model-best','Vision available'));
                if(!role&&m.id===data.selected)r.classList.add('selected');
                r.onclick=()=>selectModel(m.id);list.append(r);
            }
            if(!data.models.length)list.append(E('p','muted','No matching eligible models.'));
            let prev=btn('Previous',()=>{page--;load()}),next=btn('Next',()=>{page++;load()});
            prev.disabled=page===0;next.disabled=(page+1)*20>=data.total;
            navBar.replaceChildren(prev,E('span','muted',fmt(data.total)+' models · page '+(page+1)),next);
        }catch(e){if(request===serial)list.replaceChildren(E('p','status-error',e.message),btn('Retry',load))}
    }
    query.oninput=()=>{clearTimeout(timer);page=0;timer=setTimeout(load,300)};await load();
}
function agentPicker(){
    let b=sheet('Multi-agent model assignment');
    b.append(E('p','muted','Select a separate model for each role. Each stage is metered and saved; /continue resumes the next unfinished stage.'));
    for(const role of ['planner','developer','reviewer','tester'])b.append(row(role[0].toUpperCase()+role.slice(1),()=>modelPicker(role),'Choose model'));
    b.append(btn('Start agent workflow',()=>{$('sheet').close();fill('/agent ')},'primary'));
}
function diffPicker(){
    const b=sheet('Compare source revisions'),input=E('input','sheet-input');
    input.placeholder='Workspace filename…';input.setAttribute('aria-label','Workspace filename');input.autocomplete='off';
    b.append(input,btn('Compare',async()=>{
        try{let d=await json('/api/diff?name='+encodeURIComponent(input.value.trim()));
            let p=sheet('Source comparison'),g=E('div','diff-grid');
            let a=E('div',''),c=E('div','');a.append(E('h3','','Previous'),codeBlock(d.before));c.append(E('h3','','Current'),codeBlock(d.after));g.append(a,c);p.append(g);
        }catch(e){note(e.message)}
    },'primary'));
}
async function dashboard(){
    if(!state?.owner)return note('Owner access required.');
    let b=sheet('Owner dashboard');b.append(E('p','muted','Loading…'));
    try{
        let d=await json('/api/dashboard'),g=E('div','metrics');
        const data=[['Wallets',d.wallets],['Active ledger users / 24h',d.active_24h],['Paid Stars recorded',d.stars],['Paid purchases',d.purchases],['API cost estimate today','$'+d.estimated_usd.toFixed(4)],['Pending refunds',d.refund_pending],['Total requests',d.requests],['Uptime',Math.floor(d.uptime_seconds/60)+' min'],['Daily API cap','$'+d.daily_cap_usd],['Request cap','$'+d.request_cap_usd],['Model blocks',d.disabled_models],['Tunnel',d.tunnel?'Available':'Unavailable']];
        for(const [name,v] of data){let card=E('div','metric');card.append(E('small','',name),E('strong','',typeof v==='number'?fmt(v):String(v)));g.append(card)}
        b.replaceChildren(g,E('p','muted','Recorded revenue and estimated API usage; not net profit or payout balance.'),btn('Refresh',dashboard,'primary'));
    }catch(e){b.replaceChildren(E('p','status-error',e.message))}
}
if($('chatSearch'))$('chatSearch').oninput=()=>{let q=$('chatSearch').value.toLowerCase();for(let child of $('chatList').children)child.classList.toggle('hidden',!child.textContent.toLowerCase().includes(q))};
