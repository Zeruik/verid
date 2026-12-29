// Browser acceptance harness. Starts its own local server and a new, project-scoped
// headless Chromium profile. Never connects to the operator's browser profile.
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';
import { randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';

const windows=process.platform==='win32';
const python=process.env.VERID_PYTHON||(windows?'py':'python3');
const browser=process.env.VERID_BROWSER||(windows?
  join(process.env['ProgramFiles(x86)'],'Microsoft','Edge','Application','msedge.exe'):'chromium');
const root=resolve('.');
const folder=join(root,'.work','browser',randomUUID());
const profile=join(folder,'profile'),downloads=join(folder,'downloads'),data=join(folder,'data');
const flags=windows&&python==='py'?['-3.12']:[];
const processes=new Set();
const messages=[];
let edge,server,socket,session,serverURL,origin;
const timeout=45000;
const requests=new Map();
let sequence=0,apiRequests=0;
const transfers=new Map();
function completedDownload(name){
  return until(()=>{
    const record=[...transfers.values()].find(x=>x.name===name);
    if(record?.state==='canceled')throw new Error('Browser canceled download');
    if(record?.state!=='completed')return false;
    for(const [guid,entry] of transfers)if(entry===record)transfers.delete(guid);
    return true;
  },'download completion: '+name);
}

async function until(test,description='browser ready',ms=timeout){
  const deadline=Date.now()+ms;
  while(Date.now()<deadline){
    const result=await test();
    if(result)return result;
    await wait(85);
  }
  throw new Error('Timed out waiting for '+description);
}

async function launchServer(readonly=false){
  const launcher=process.env.VERID_LAUNCHER||join(root,'launch.py');
  const exe=process.env.VERID_EXE;
  const prefix=exe?[]:[...flags,'-I','-B','-X','utf8',launcher];
  server=spawn(exe||python,[...prefix,'serve','--no-open','--control-stdin','--data-dir',data,
    ...(readonly?['--read-only']:process.env.VERID_EMPTY==='1'?['--empty']:[])],{cwd:root,windowsHide:true,stdio:['pipe','pipe','pipe']});
  server.stdin.on('error',()=>{});
  processes.add(server);
  let buffer='';
  server.stdout.setEncoding('utf8').on('data',c=>{buffer+=c;});
  let issue='';
  server.stderr.setEncoding('utf8').on('data',s=>{issue+=s;});
  const link=await until(()=>{
    if(server.exitCode!==null)throw new Error('Launcher failed '+server.exitCode+' '+issue.slice(-100));
    return buffer.match(/http:\/\/127\.0\.0\.1:\d+\/#[a-zA-Z0-9_-]{43}/)?.[0];
  },'private server URL',75000);
  serverURL=link;origin=new URL(link).origin;
}

async function connect(){
  const headed=process.env.VERID_HEADED==='1';
  if(headed&&(process.platform!=='linux'||!process.env.DISPLAY))throw new Error('Use an isolated X11 display');
  edge=spawn(browser,[...(headed?['--ozone-platform=x11']:['--headless=new']),'--no-first-run','--no-default-browser-check','--disable-sync',
    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost',
    '--disable-background-networking','--disable-extensions','--disable-component-update','--disable-default-apps',
    '--disable-features=msEdgeFirstRunExperience,msEdgeShoppingAssistant','--disable-gpu',
    '--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+profile,
    '--disk-cache-size=2097152','--window-size=1440,1000','about:blank'],
    {cwd:root,windowsHide:true,stdio:'ignore',env:{...process.env,TMP:folder,TEMP:folder}});
  processes.add(edge);
  const endpoint=await until(async()=>{
    // Edge may return success after handing the new, private profile to a child.
    if(edge.exitCode!==null&&!(windows&&edge.exitCode===0))throw new Error('Browser exited '+edge.exitCode);
    const port=await readFile(join(profile,'DevToolsActivePort'),'utf8').catch(()=>'');
    const [n,p]=port.trim().split(/\r?\n/);
    if(/^\d+$/.test(n)&&p?.startsWith('/devtools/browser/'))return 'ws://127.0.0.1:'+n+p;
  },'new isolated browser');
  if(edge.exitCode===0)console.log('Launcher returned 0 before the private endpoint was ready');
  socket=new WebSocket(endpoint);
  await once(socket,'open');
  socket.onmessage=ev=>{
    const event=JSON.parse(ev.data);
    if(event.id){
      const pair=requests.get(event.id);requests.delete(event.id);
      if(!pair)return;
      clearTimeout(pair.timer);
      if(event.error)pair.reject(new Error(event.error.message));
      else pair.resolve(event.result);
    }else if(event.method==='Browser.downloadWillBegin'){
      transfers.set(event.params.guid,{name:event.params.suggestedFilename});
    }else if(event.method==='Browser.downloadProgress'){
      const record=transfers.get(event.params.guid);
      if(record)record.state=event.params.state;
    }else if(event.method==='Runtime.exceptionThrown'){
      messages.push('JS exception: '+event.params.exceptionDetails.text);
    }else if(event.method==='Log.entryAdded'&&event.params.entry.source==='security'){
      messages.push('Browser security: '+event.params.entry.text.replaceAll(serverURL,'[local]'));
    }else if(event.method==='Network.requestWillBeSent'){
      const url=event.params.request.url;
      if(url.startsWith(origin+'/api/'))apiRequests++;
      if(/^https?:/.test(url)&&new URL(url).origin!==origin)messages.push('Non-local request from app');
    }
  };
  const {targetId}=await send('Target.createTarget',{url:'about:blank'},false);
  session=(await send('Target.attachToTarget',{targetId,flatten:true},false)).sessionId;
  await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads,eventsEnabled:true},false);
  for(const name of ['Page','Runtime','Network','Log','DOM'])await send(name+'.enable');
  await send('Emulation.setTimezoneOverride',{timezoneId:'UTC'});
  await viewport(1440,1000);
}

function send(method,params={},target=true){
  const id=++sequence;
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{requests.delete(id);reject(new Error('Browser command timed out: '+method));},timeout);
    requests.set(id,{resolve,reject,timer});
    socket.send(JSON.stringify({id,method,params,...(target?{sessionId:session}:{})}));
  });
}

async function expression(script){
  const result=await send('Runtime.evaluate',{expression:script,returnByValue:true,awaitPromise:true});
  if(result.exceptionDetails)throw new Error('Page evaluation failed: '+result.exceptionDetails.text);
  return result.result.value;
}
const selector=s=>'document.querySelector('+JSON.stringify(s)+')';
const find=s=>until(()=>expression('Boolean('+selector(s)+')'),s);
const ready=()=>find('main #content .panel');
const text=s=>expression(selector(s)+'.innerText');
async function viewport(width,height){
  await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
}
async function click(s){
  await find(s);
  const point=await until(()=>expression(`(()=>{
    const el=${selector(s)}; if(!el||el.disabled)return null;
    el.scrollIntoView({block:"nearest",inline:"nearest"});
    const r=el.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
    return el.contains(document.elementFromPoint(x,y))?{x,y}:null;
  })()`),'clickable '+s);
  for(const type of ['mouseMoved','mousePressed','mouseReleased']){
    await send('Input.dispatchMouseEvent',{type,...point,button:type==='mouseMoved'?'none':'left',clickCount:1});
  }
}
async function press(key,code){
  for(const type of ['keyDown','keyUp'])await send('Input.dispatchKeyEvent',{type,key,code:key,windowsVirtualKeyCode:code});
}
async function type(s,string){
  await click(s);
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:'a',code:'KeyA',modifiers:2,windowsVirtualKeyCode:65});
  await send('Input.insertText',{text:string});
}
async function attach(files,selector='input[type=file]'){
  const doc=await send('DOM.getDocument');
  const {nodeId}=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector});
  await send('DOM.setFileInputFiles',{nodeId,files});
}
async function screenshot(name,full=false){
  await expression('document.fonts.ready.then(()=>true)');
  await expression('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))');
  let params={format:'png',fromSurface:true};
  if(full){
    const {cssContentSize:box}=await send('Page.getLayoutMetrics');
    params={...params,captureBeyondViewport:true,clip:{x:0,y:0,width:Math.max(box.width,await expression("window.innerWidth")),height:Math.ceil(box.height),scale:1}};
  }
  const {data}=await send('Page.captureScreenshot',params);
  await writeFile(join(folder,name+'.png'),Buffer.from(data,'base64'));
}
async function navigate(url){
  if(new URL(url).origin!==origin)throw new Error('Use this launch only');
  await send('Page.navigate',{url});
  await until(()=>expression('document.readyState==="complete"'));
}
async function stopServer(){
  if(!server||server.exitCode!==null)return;
  const stopped=once(server,'exit');
  server.stdin.end('stop\n');
  const forced=setTimeout(()=>{if(server.exitCode===null)server.kill();},15000);
  await stopped;clearTimeout(forced);processes.delete(server);
  if(server.exitCode!==0)throw new Error('Server did not stop cleanly');
}
async function restart(readonly=false){
  await stopServer();
  await launchServer(readonly);
  await navigate(serverURL);await ready();
}
async function finish(){
  if(socket?.readyState===WebSocket.OPEN){
    await send('Browser.close',{},false).catch(()=>{});
    socket.close();
    await wait(500);
  }
  await stopServer();
  for(const p of processes)if(p.exitCode===null&&!p.killed)p.kill();
  for(const pair of requests.values())clearTimeout(pair.timer);
}

export async function run(test){
  if(!existsSync('verid/static/index.html'))throw new Error('Run at the Verid source root');
  await mkdir(join(root,'.work','browser'),{recursive:true});
  await mkdir(folder);await mkdir(profile);await mkdir(downloads);
  console.log('Acceptance directory',folder.slice(root.length+1));
  try{
    await launchServer();await connect();await navigate(serverURL);await ready();
    const version=await send('Browser.getVersion',{},false);
    console.log('Browser',version.product);
    await test({completedDownload,until,find,click,press,type,attach,screenshot,viewport,text,expression,
      folder,downloads,data,messages,restart,send,wait,python,flags,apiCount:()=>apiRequests,origin:()=>origin,navigate});
    if(messages.length)throw new Error(messages.join(', '));
    console.log('PASS. No page exceptions, CSP violations or non-local page requests observed.');
  }catch(e){
    if(session&&socket?.readyState===WebSocket.OPEN){
      await screenshot('failure').catch(()=>{});
      console.error('Page state',await expression('document.body.innerText.slice(0,900)').catch(()=>'unavailable'));
    }
    throw e;
  }finally{await finish();}
}
