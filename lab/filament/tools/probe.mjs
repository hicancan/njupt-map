import {writeFile} from 'node:fs/promises';
const [base='http://127.0.0.1:9662',dest='out/desktop-web',seconds='160']=process.argv.slice(2);
const sleep=ms=>new Promise(ok=>setTimeout(ok,ms));
const data=await (await fetch(base+'/json/list')).json(),tab=data.find(t=>t.type==='page'&&t.url.includes('8862'))||data.find(t=>t.type==='page');
const ws=new WebSocket(tab.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});let id=0;
function call(method,params={}){return new Promise((ok,no)=>{const i=++id;const fn=e=>{const a=JSON.parse(e.data);if(a.id!==i)return;ws.removeEventListener('message',fn);a.error?no(Error(a.error.message)):ok(a.result)};ws.addEventListener('message',fn);ws.send(JSON.stringify({id:i,method,params}));});}
const evaljs=async s=>(await call('Runtime.evaluate',{expression:s,returnByValue:true})).result.value;
try{
  const until=Date.now()+Number(seconds)*1000;
  for(;;){let p=await evaljs('window.twin?.progress');if(p?.errors.length)throw Error(p.errors.join('; '));
    const b=await evaljs('window.twin?.benchmark');if(b){await writeFile(dest+'.json',JSON.stringify(b,null,2)+'\n');console.log(b);break;}
    if(Date.now()>until)throw Error('Timed out: '+JSON.stringify(p));await sleep(1200);}
  const cap=await call('Page.captureScreenshot',{format:'png'});await writeFile(dest+'.png',Buffer.from(cap.data,'base64'));
}finally{ws.close();}
