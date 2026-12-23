'use strict';
const $=(s,r=document)=>r.querySelector(s), post=m=>window.webkit&&webkit.messageHandlers.jarvis?webkit.messageHandlers.jarvis.postMessage(JSON.stringify(m)):window.mock&&mock(m);
const h=(tag,props={},...kids)=>{const e=document.createElement(tag);for(const[k,v]of Object.entries(props||{})){if(v==null||v===false)continue;if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else if(k==='style')e.style.cssText=v;else if(k in e&&k!=='list')e[k]=v;else e.setAttribute(k,v)}for(const c of kids.flat())if(c!=null&&c!==false)e.append(c);return e};
let nid=0;const waits={};const rpc=(method,params={})=>new Promise((ok,no)=>{const id=++nid;waits[id]=[ok,no];post({cmd:'rpc',id,method,params})});
const nat=(ask,extra={})=>new Promise(ok=>{const id=++nid;waits[id]=[ok,ok];post({native:ask,id,...extra})});
let toastT;const toast=t=>{const e=$('#toast');e.textContent=t;e.classList.add('show');clearTimeout(toastT);toastT=setTimeout(()=>e.classList.remove('show'),3200)};
const tryIt=async f=>{try{return await f()}catch(e){toast(String(e))}};
const S={page:'talk',state:'idle',level:0,status:{},personas:[],voices:{},log:[],pending:null,chat:null,note:null,edit:null,folder:'',mark:null};
const ICON={talk:'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',notes:'M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h5',todos:'M4 6.5l1.7 1.7L9 5M4 16.5l1.700 1.700L9 15M12.500 7H20M12.500 17H20',memory:'M12 20.500S4 16 4 9.800A4.300 4.300 0 0 1 12 7.500a4.300 4.300 0 0 1 8 2.300C20 16 12 20.500 12 20.500z',people:'M9 11a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM2.500 20a6.500 6.500 0 0 1 13 0M16 4.500a3.500 3.500 0 0 1 0 6.200M18 14.500a6.500 6.500 0 0 1 3.500 5.500',links:'M10 14a4 4 0 0 0 5.700 0l3-3A4 4 0 0 0 13 5.300l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3A4 4 0 0 0 11 18.700l1-1',settings:'M4 7h9M17 7h3M4 17h3M11 17h9M15 9.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5zM9 19.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z'};
const PAGES=[['talk','Talk'],['notes','Notes'],['todos','To-dos and reminders'],['memory','Memory'],['people','Personalities'],['links','Connections'],['settings','Settings']];
const svg=d=>{const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');const p=document.createElementNS('http://www.w3.org/2000/svg','path');p.setAttribute('d',d);s.append(p);return s};
const persona=()=>S.personas.find(p=>p.id===(S.status.persona))||{name:'Jarvis',color:'#f0a43a'};

function menu(){$('#menu').replaceChildren(...PAGES.map(([id,t])=>h('a',{className:S.page===id?'on':'',tabIndex:0,role:'button',onclick:()=>go(id),onkeydown:e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go(id)}}},svg(ICON[id]),t)))}
function go(p){S.page=p;S.note=null;S.edit=null;menu();draw()}
function foot(){const s=S.status,net=s.blocked&&S.appBlocked!==false;
 $('#foot').replaceChildren(
  h('div',{title:net?'Checked just now: macOS refuses Jarvis and everything it starts any network connection.':'macOS is not blocking Jarvis from the network right now.'},h('i',{className:s.blocked==null?'':net?'good':'bad'}),h('span',{},s.blocked==null?'Checking network block':net?'Offline: network blocked':'Network block is OFF')),
  h('div',{title:s.error||''},h('i',{className:s.error?'bad':s.ready?'good':''}),h('span',{},s.error?'Model problem':s.loading?s.loading+'…':s.model||'No model')),
  h('div',{title:s.mic_error||s.mic||''},h('i',{className:s.muted?'':s.mic_allowed===false||s.mic_error||!s.mic?'bad':'good'}),h('span',{},s.muted?'Microphone muted':s.mic_allowed===false?'Microphone not allowed':s.mic_error?'Microphone problem':s.mic||'No microphone')))}
async function chats(){const l=await tryIt(()=>rpc('chats',{search:$('#chatq').value}))||[];
 $('#chatlist').replaceChildren(...l.map(c=>h('div',{className:'chat'+(c.id===S.chat?' on':''),tabIndex:0,role:'button',onkeydown:e=>e.key==='Enter'&&e.target===e.currentTarget&&openChat(c.id),onclick:()=>openChat(c.id)},h('span',{title:c.title},c.title),
  sure('×','Delete?',async()=>{await rpc('chat_delete',{id:c.id});if(S.chat===c.id){S.chat=null;S.log=[];draw()}chats()},'icon','Delete this chat')))),
 l.length||$('#chatlist').append(h('div',{className:'small',style:'padding:6px 11px'},$('#chatq').value?'No chats match.':'Your chats will appear here.'))}
async function openChat(id){const r=await tryIt(()=>rpc('chat_open',{id}));if(!r)return;S.chat=id;S.pending=null;S.log=r.map(m=>({who:m.role,text:m.text}));S.page='talk';menu();draw();chats()}
// a button that asks "are you sure" in place
function sure(label,ask,fn,cls='quiet danger',title){const b=h('button',{className:cls,title,'aria-label':title||label,onclick:e=>{e.stopPropagation();if(b.dataset.on){clearTimeout(b.t);tryIt(fn);return}b.dataset.on=1;b.textContent=ask;b.style.width='auto';b.style.color='var(--bad)';b.t=setTimeout(()=>{delete b.dataset.on;b.textContent=label;b.style.width='';b.style.color=''},3500)}},label);return b}

const draws={
 talk(){const m=$('#main');
  m.replaceChildren(h('div',{className:'talk'},h('button',{className:'orb',id:'orb','aria-label':'Talk to Jarvis',onclick:()=>S.state==='speaking'||S.state==='thinking'?post({cmd:'stop'}):post({cmd:'talk'})},h('canvas',{id:'grille'})),h('div',{id:'hint','aria-live':'polite'}),h('div',{id:'log'}),h('div',{id:'ask'}),
   h('div',{id:'say'},h('form',{onsubmit:e=>{e.preventDefault();const i=$('#typed'),t=i.value.trim();if(t){post({cmd:'text',text:t});i.value=''}}},h('input',{id:'typed',placeholder:'Or type here',autocomplete:'off','aria-label':'Type a message'}),h('button',{className:'main'},'Send')))));
  hint();log();ask()},
 async notes(){
  if(S.note){const n=S.note,t=h('input',{value:n.title,placeholder:'Title',disabled:!n.isNew,'aria-label':'Title'}),b=h('textarea',{value:n.text,'aria-label':'Note text'});
   return page(n.isNew?'New note':n.title,null,n.isNew&&h('label',{className:'f'},t),b,h('div',{className:'bar'},h('button',{className:'main',onclick:()=>tryIt(async()=>{await rpc('note_save',{title:t.value||'Untitled',text:b.value,new:!!n.isNew});toast('Saved');S.note=null;draw()})},'Save'),h('button',{onclick:()=>{S.note=null;draw()}},'Back'),!n.isNew&&h('button',{className:'quiet',onclick:()=>nat('open',{path:n.path})},'Open in another app'),!n.isNew&&sure('Delete','Delete this note?',async()=>{await rpc('note_delete',{title:n.title});S.note=null;draw()})))}
  const l=await rpc('notes');page('Notes','Each note is an ordinary file you can open in any app.',h('div',{className:'bar',style:'margin:0 0 14px'},h('button',{className:'main',onclick:()=>{S.note={isNew:1,title:'',text:''};draw()}},'New note'),h('button',{onclick:()=>nat('open',{path:S.folder})},'Show the folder')),
   l.length?l.map(n=>h('div',{className:'item'},h('div',{className:'grow'},n.title,h('small',{},'Changed '+when(n.updated))),h('button',{onclick:()=>tryIt(async()=>{S.note={...n,text:await rpc('note',{title:n.title})};draw()})},'Open'))):empty('No notes yet. Say "Hey Jarvis, make a note that the boiler was serviced today."'))},
 async todos(){const[t,r]=await Promise.all([rpc('todos'),rpc('reminders')]);
  const add=adder('Add a to-do','Add',v=>rpc('todo_add',{text:v}));const rt=h('input',{placeholder:'Remind me to…','aria-label':'Reminder'}),rw=h('input',{placeholder:'When? e.g. tomorrow at 3pm','aria-label':'When'});
  page('To-dos and reminders',null,add,t.length?t.map(x=>h('div',{className:'item'+(x.done?' done':'')},h('input',{type:'checkbox',checked:!!x.done,'aria-label':'Done: '+x.text,onchange:e=>rpc('todo_done',{id:x.id,done:e.target.checked})}),h('div',{className:'grow'},x.text),sure('Delete','Delete it?',()=>rpc('todo_delete',{id:x.id})))):empty('Nothing to do. Enjoy it while it lasts.'),
   h('h2',{},'Reminders and timers'),h('form',{className:'add',onsubmit:e=>{e.preventDefault();tryIt(async()=>{toast(await rpc('reminder_add',{text:rt.value,when:rw.value}))})}},rt,rw,h('button',{className:'main'},'Add')),
   r.length?r.map(x=>h('div',{className:'item'},h('div',{className:'grow'},x.kind==='timer'?'Timer'+(x.text?': '+x.text:''):x.text,h('small',{},x.kind==='timer'?'Ends at '+new Date(x.due*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}):x.says.replace(x.text+', ',''))),sure('Cancel','Cancel it?',()=>rpc('reminder_delete',{id:x.id})))):empty('No reminders set. They are spoken aloud while Jarvis is running.'))},
 async memory(){const f=await rpc('facts');page('Memory','What Jarvis knows about you. It stays on this computer, and you can delete any of it.',adder('Add something, e.g. I take my coffee black','Add',v=>rpc('fact_add',{fact:v})),
   f.length?f.map(x=>h('div',{className:'item'},h('div',{className:'grow'},x.text),sure('Forget','Forget it?',()=>rpc('fact_delete',{id:x.id})))):empty('Nothing saved yet. Say "Remember that my sister is called Ana."'),
   h('h2',{},'Delete everything'),h('div',{className:'bar'},sure('Forget all facts','Really forget every fact?',()=>rpc('facts_clear')),sure('Delete all past chats','Really delete every chat?',async()=>{await rpc('chats_clear');S.chat=null;S.log=[];chats();toast('All chats deleted')})))},
 async people(){S.personas=await rpc('personas');
  if(S.edit){const p=S.edit,n=h('input',{value:p.name||'',maxLength:30}),a=h('input',{value:p.about||'',maxLength:80}),st=h('textarea',{value:p.style||'',style:'min-height:130px',placeholder:'e.g. A cheerful ship’s captain who loves the sea and keeps answers short.'}),v=voiceSel(p.voice),c=h('input',{type:'color',value:p.color||'#f0a43a'}),sp=h('input',{type:'range',min:.7,max:1.3,step:.02,value:p.speed||1});
   const f=(t,e)=>h('label',{className:'f'},h('span',{},t),e);
   return page(p.id?'Edit '+p.name:'New personality',null,f('Name',n),f('In a few words',a),f('How should it talk?',st),f('Voice',v),f('Talking speed',sp),f('Colour',c),h('div',{className:'bar'},h('button',{className:'main',onclick:()=>tryIt(async()=>{await rpc('persona_save',{spec:{id:p.id,name:n.value,about:a.value,style:st.value,voice:v.value,color:c.value,speed:+sp.value}});S.edit=null;draw()})},'Save'),h('button',{onclick:()=>tryIt(()=>rpc('preview',{voice:v.value,speed:+sp.value}))},'Hear it'),h('button',{onclick:()=>{S.edit=null;draw()}},'Back'),p.id&&sure('Delete','Delete it?',async()=>{await rpc('persona_delete',{id:p.id});S.edit=null;draw()})))}
  page('Personalities','Choose one here, or just say "Be the Professor."',h('div',{className:'people'},S.personas.map(p=>h('button',{className:'person'+(p.id===S.status.persona?' on':''),style:'--c:'+p.color,'aria-pressed':String(p.id===S.status.persona),onclick:()=>tryIt(()=>rpc('persona_set',{id:p.id}))},h('i',{className:'dot'}),h('b',{},p.name),h('span',{className:'small'},p.about),p.id===S.status.persona&&h('em',{},'In use')))),
   h('div',{className:'bar',style:'margin-top:22px'},h('button',{onclick:()=>{S.edit={};draw()}},'Write your own'),S.personas.filter(p=>!p.builtin).map(p=>h('button',{className:'quiet',onclick:()=>{S.edit=p;draw()}},'Edit '+p.name))))},
 async links(){const l=await rpc('connections');const add=async kind=>{let target,name;if(kind==='shortcut'){const n=await rpc('shortcuts');S.edit={kind,list:n};return draw()}target=await nat('pick',{kind});if(!target)return;name=target.split('/').pop().replace(/\.\w+$/,'');S.edit={kind,target,name};draw()};
  if(S.edit){const e=S.edit,sel=e.list&&h('select',{},e.list.map(x=>h('option',{},x))),n=h('input',{value:e.name||(e.list&&e.list[0])||'',maxLength:60});if(sel)sel.onchange=()=>n.value=sel.value;
   return page('What will you call it?','This is the name you say out loud.',e.list&&!e.list.length&&empty('You have no shortcuts in the Shortcuts app yet.'),sel&&h('label',{className:'f'},h('span',{},'Shortcut'),sel),e.target&&h('p',{className:'small'},e.target),h('label',{className:'f'},h('span',{},'Name'),n),h('div',{className:'bar'},h('button',{className:'main',onclick:()=>tryIt(async()=>{await rpc('connection_add',{name:n.value,kind:e.kind,target:sel?sel.value:e.target});S.edit=null;toast('Connected');draw()})},'Save'),h('button',{onclick:()=>{S.edit=null;draw()}},'Back')))}
  const K={app:'App',folder:'Folder',script:'Script',shortcut:'Shortcut'};
  page('Connections','Add your own things here, then use them by voice: "Open my project folder" or "Run backup".',h('div',{className:'bar',style:'margin:0 0 14px'},h('button',{onclick:()=>add('app')},'Add an app'),h('button',{onclick:()=>add('folder')},'Add a folder'),h('button',{onclick:()=>add('script')},'Add a script'),h('button',{onclick:()=>tryIt(()=>add('shortcut'))},'Add a shortcut')),
   l.length?l.map(c=>h('div',{className:'item'},h('div',{className:'grow'},c.name,h('small',{className:c.exists?'':'warn'},K[c.kind]+(c.exists?', '+c.target:': it has been moved or deleted'))),sure('Remove','Remove it?',()=>rpc('connection_delete',{id:c.id})))):empty('Nothing connected yet.'),
   h('h2',{},'Good to know'),h('p',{className:'sub'},'Jarvis always asks before running a script or shortcut. Scripts run with the network blocked, so ones that need the internet will fail. Shortcuts and apps are run by macOS itself, so they keep their normal internet access. Adding a folder lets Jarvis find and read the files inside it.'))},
 settings(){const s=S.status,g=s.settings||{},set=(k,v)=>tryIt(()=>rpc('setting',{key:k,value:v})),row=(t,d,c)=>h('div',{className:'set'},h('div',{},t,d&&h('small',{className:'small'},d)),c),tog=(k,l)=>h('input',{type:'checkbox',checked:!!g[k],'aria-label':l,onchange:e=>set(k,e.target.checked)}),dev=(k,l,a)=>h('select',{'aria-label':l,onchange:e=>set(k,e.target.value||null)},h('option',{value:''},'Choose for me'),(a||[]).map(x=>h('option',{value:x,selected:g[k]===x},x)));
  page('Settings',null,row('Model','Bigger models know more but use more memory. Switching takes a few seconds.',h('select',{'aria-label':'Model',onchange:e=>tryIt(()=>rpc('model_set',{id:e.target.value}))},(s.models||[]).map(m=>h('option',{value:m.id,selected:m.id===s.model_id},m.label)))),
   row('Voice speed',null,h('input',{type:'range',min:.7,max:1.4,step:.05,value:g.speed||1,'aria-label':'Voice speed',onchange:e=>set('speed',+e.target.value)})),row('Read typed answers aloud',null,tog('speak_typed','Read typed answers aloud')),
   row('Listen for "Hey Jarvis"','Your voice is never saved.',tog('wake','Listen for Hey Jarvis')),row('How easily it wakes','Move right if it misses you, left if it wakes by mistake.',h('input',{type:'range',min:.2,max:.85,step:.05,value:1.05-(g.wake_sensitivity||.5),'aria-label':'How easily it wakes',onchange:e=>set('wake_sensitivity',+(1.05-e.target.value).toFixed(2))})),
   row('Mute the microphone',null,tog('muted','Mute the microphone')),row('Microphone','Using: '+(s.mic||'none'),dev('mic','Microphone',s.mics)),row('Speaker','Using: '+(s.speaker||'none'),dev('speaker','Speaker',s.speakers)),
   row('Look',null,h('select',{'aria-label':'Look',onchange:e=>set('theme',e.target.value)},[['dark','Dark'],['light','Light']].map(([v,t])=>h('option',{value:v,selected:g.theme===v},t)))),
   row('Shortcut to start talking','Works in any app.',h('b',{},S.hotkey===false?'Not available':'⌃ ⌥ Space')),
   row('Network block',s.blocked&&S.appBlocked!==false?'On. macOS refuses every connection from Jarvis and the programs it starts. Apps it opens for you keep their own access.':'Off. Quit Jarvis Private and open it again.',h('b',{className:s.blocked&&S.appBlocked!==false?'':'warn'},s.blocked&&S.appBlocked!==false?'On':'Off')),
   s.error&&h('p',{className:'warn'},s.error),s.mic_allowed===false&&h('p',{className:'warn'},'macOS isn’t letting Jarvis use the microphone. Open System Settings, then Privacy and Security, then Microphone, and turn on Jarvis Private.'),
   h('div',{className:'bar',style:'margin-top:30px'},h('button',{onclick:()=>nat('quit')},'Quit Jarvis')))}
};
const page=(t,sub,...k)=>$('#main').replaceChildren(h('div',{className:'page'},h('div',{className:'in'},h('h1',{},t),sub?h('p',{className:'sub'},sub):h('div',{style:'height:20px'}),...k)));
const empty=t=>h('p',{className:'empty'},t);const adder=(ph,b,fn)=>{const i=h('input',{placeholder:ph,'aria-label':ph});return h('form',{className:'add',onsubmit:e=>{e.preventDefault();if(i.value.trim())tryIt(async()=>{await fn(i.value.trim());i.value=''})}},i,h('button',{className:'main'},b))};
const voiceSel=v=>h('select',{},Object.entries(S.voices).map(([k,t])=>h('option',{value:k,selected:k===v},t)));
const when=ts=>new Date(ts*1000).toLocaleString([],{day:'numeric',month:'long',hour:'numeric',minute:'2-digit'});
async function draw(){await tryIt(()=>draws[S.page]())}
function hint(){const e=$('#hint');if(!e)return;const s=S.status;e.textContent=s.error?s.error:s.loading?s.loading+'…':S.state==='listening'?'Listening':S.state==='thinking'?'Thinking':S.state==='speaking'?'Talk over me, or say "stop"':s.muted?'Microphone muted. You can still type.':s.mic_allowed===false?'Microphone not allowed yet. You can still type.':s.settings&&!s.settings.wake?'Click the circle to talk':'Say "Hey Jarvis"'}
function log(){const e=$('#log');if(!e)return;e.replaceChildren(...S.log.map(m=>h('div',{className:m.who},m.text)));e.scrollTop=e.scrollHeight}
function ask(){const e=$('#ask');if(e)e.replaceChildren(S.pending?h('div',{className:'ask'},h('button',{className:'main',onclick:()=>post({cmd:'text',text:'yes'})},'Yes'),h('button',{onclick:()=>post({cmd:'text',text:'no'})},'No')):'')}
window.jarvis=m=>{switch(m.ev){
 case'rpc':{const w=waits[m.id];delete waits[m.id];if(w)m.error?w[1](m.error):w[0](m.result);break}
 case'status':{const p=S.status.persona,l=S.status.loading;S.status=m;document.documentElement.dataset.theme=m.settings.theme;foot();hint();paint();if(S.page==='settings'||(S.page==='people'&&p!==m.persona&&!S.edit))draw();break}
 case'app':S.appBlocked=m.blocked;S.hotkey=m.hotkey;foot();break;
 case'state':S.state=m.state;if(m.state==='idle')S.level=0;hint();break;
 case'level':S.level=m.v;break;
 case'user':S.pending=null;ask();if(m.chat!==S.chat){S.chat=m.chat;S.log=[]}S.log.push({who:'user',text:m.text});S.open=false;log();break;
 case'say':if(S.open)S.log[S.log.length-1].text+=' '+m.text;else S.log.push({who:'assistant',text:m.text});S.open=true;log();break;
 case'announce':S.open=false;S.log.push({who:'assistant note',text:m.text});log();break;
 case'turn_end':S.open=false;S.pending=m.pending;ask();chats();break;
 case'stopped':S.open=false;S.pending=null;ask();break;
 case'persona':S.status.persona=m.id;paint();if(S.page==='people'&&!S.edit)draw();break;
 case'changed':{const f={notes:'notes',todos:'todos',reminders:'todos',facts:'memory',connections:'links'}[m.what];if(f===S.page&&!S.note&&!S.edit)draw();break}
 case'log':console.log(m.text);break}};
function paint(){document.documentElement.style.setProperty('--accent',persona().color)}
// ---- the speaker grille
const RINGS=13,DOTS=[];for(let r=0;r<RINGS;r++){const n=r?Math.round(r*6.283):1;for(let i=0;i<n;i++)DOTS.push([r/(RINGS-1),i/n*6.28318+(r%2)*.12])}
let sm=0,mix={idle:1,listening:0,thinking:0,speaking:0},lastT=0;const calm=matchMedia('(prefers-reduced-motion:reduce)');const hist=new Float32Array(RINGS+2);
function frame(now){requestAnimationFrame(frame);const c=$('#grille');if(!c||document.hidden||now-lastT<(S.state==='idle'?40:15))return;const dt=Math.min(.1,(now-lastT)/1000);lastT=now;const t=now/1000,d=devicePixelRatio||1,w=c.clientWidth;if(!w)return;if(c.width!==Math.round(w*d))c.width=c.height=Math.round(w*d);
 sm+=(S.level-sm)*Math.min(1,dt*18);for(const k in mix)mix[k]+=((S.state===k?1:0)-mix[k])*Math.min(1,dt*7);for(let i=hist.length-1;i>0;i--)hist[i]+=(hist[i-1]-hist[i])*Math.min(1,dt*26);hist[0]=sm;
 const x=c.getContext('2d'),R=c.width/2,cs=getComputedStyle(document.documentElement),light=document.documentElement.dataset.theme==='light',col=cs.getPropertyValue('--accent').trim(),base=light?'#a9a297':'#575a5f';x.clearRect(0,0,c.width,c.height);const still=calm.matches;
 for(const[r,a]of DOTS){const ring=Math.round(r*(RINGS-1));const breathe=still?.4:.5+.5*Math.sin(t*1.15-r*2.2),rip=Math.min(1,hist[ring]*1.7+.1*(.5+.5*Math.sin(t*3-r*7))),diff=still?1:((t*2.3-a)%6.28318+6.28318)%6.28318,sweep=still?.5:Math.pow(1-diff/6.28318,3.2)*(.35+.65*r),pulse=Math.min(1,sm*1.9*(1-r*.55)+.12);
  const v=mix.idle*breathe*.42+mix.listening*rip+mix.thinking*sweep+mix.speaking*pulse,push=(mix.listening*hist[ring]*.035+mix.speaking*sm*.03)*(still?0:1),rad=r*.93*(1+push)*R*.985,size=R*(.0125+.0135*v)*(1-.16*r);
  const px=R+Math.cos(a-1.5708)*rad,py=R+Math.sin(a-1.5708)*rad;x.globalAlpha=light?.75:.62;x.fillStyle=base;x.beginPath();x.arc(px,py,size,0,6.2832);x.fill();x.globalAlpha=Math.min(1,.1+v*1.25);x.fillStyle=col;x.beginPath();x.arc(px,py,size,0,6.2832);x.fill()}
 x.globalAlpha=1}
requestAnimationFrame(frame);
let st;$('#chatq').addEventListener('input',()=>{clearTimeout(st);st=setTimeout(chats,180)});$('#newchat').onclick=()=>tryIt(async()=>{await rpc('chat_new');S.chat=null;S.log=[];S.pending=null;S.page='talk';menu();draw();chats()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')post({cmd:'stop'})});
menu();foot();draw();rpc('hello').then(r=>{S.personas=r.personas;S.voices=r.voices;S.folder=r.notes_folder;paint();chats()});
