/* Chrome DevTools Protocol over local pipes. Built-in Node APIs only. */
import {spawn} from 'node:child_process';
import {mkdir,readFile,writeFile,rm,mkdtemp} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {tmpdir} from 'node:os';
export function parseArgs(args){
 const [file,directory,...rest]=args;if(!file||!directory)throw Error('用法：shot.sh page.html output-dir [卡号 ...] [--section s3] [--full] [--q "?sim=3&zoom=1"]');
 const options={file:resolve(file),directory:resolve(directory),query:process.env.Q||'',targets:[]};
 for(let i=0;i<rest.length;i++){const a=rest[i];if(a==='--section'){const v=rest[++i];if(!v||!/^[\w-]+$/.test(v))throw Error('--section 缺有效 id');options.targets.push({section:v})}else if(a==='--full')options.targets.push({full:true});else if(a==='--q'){if(rest[i+1]===undefined)throw Error('--q 缺参数');options.query=rest[++i]}else if(/^\d+$/.test(a)&&+a>0)options.targets.push({card:+a});else throw Error('未知参数：'+a)}
 if(!options.targets.length)options.targets.push({});if(options.query&&!options.query.startsWith('?'))throw Error('--q 必须以 ? 开始');return options;
}
export class PipeCDP{
 constructor(input,output){this.input=input;this.pending=new Map();this.id=0;input.on('error',error=>this.fail(error));output.on('error',error=>this.fail(error));let buffer='';output.setEncoding('utf8');output.on('data',chunk=>{buffer+=chunk;let i;while((i=buffer.indexOf('\0'))>=0){const line=buffer.slice(0,i);buffer=buffer.slice(i+1);if(!line)continue;const msg=JSON.parse(line),p=this.pending.get(msg.id);if(p){this.pending.delete(msg.id);clearTimeout(p.timer);msg.error?p.reject(Error(msg.error.message)):p.resolve(msg.result)}}});output.on('end',()=>this.fail(Error('Chrome 协议管道已关闭')))}
 fail(error){this.error=error;for(const p of this.pending.values()){clearTimeout(p.timer);p.reject(error)}this.pending.clear()}
 send(method,params={},sessionId){if(this.error)return Promise.reject(this.error);return new Promise((resolve,reject)=>{const id=++this.id,timer=setTimeout(()=>{this.pending.delete(id);reject(Error('Chrome 超时：'+method))},15000);this.pending.set(id,{resolve,reject,timer});this.input.write(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})})+'\0')})}
}
export async function capture(options){
 await readFile(options.file);await mkdir(options.directory,{recursive:true});const profile=await mkdtemp(join(tmpdir(),'xuexi-chrome-profile-'));
 const chrome=spawn(process.env.CHROME||'google-chrome',['--headless=new','--no-sandbox','--disable-gpu','--hide-scrollbars','--force-prefers-reduced-motion','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--remote-debugging-pipe','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe','pipe','pipe']});
 const closed=new Promise(resolve=>chrome.once('close',resolve));
 let stderr='';chrome.stderr.on('data',x=>stderr+=x);const cdp=new PipeCDP(chrome.stdio[3],chrome.stdio[4]);chrome.on('error',e=>cdp.fail(Error('Chrome 不可用：'+e.message)));
 try{
  const {targetId}=await cdp.send('Target.createTarget',{url:'about:blank'});const {sessionId}=await cdp.send('Target.attachToTarget',{targetId,flatten:true});const send=(m,p)=>cdp.send(m,p,sessionId);
  const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
  await send('Page.enable');await send('Network.enable');await send('Network.setBlockedURLs',{urls:['http://*','https://*']});await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  for(const [size,width,height] of [['desktop',1280,800],['mobile',390,844]])for(const target of options.targets){
   const label=target.full?'full':target.section|| (target.card?'card'+target.card:'first');const name=label+'-'+encodeURIComponent(options.query||'default')+'-'+size+'.png';const output=join(options.directory,name);await rm(output,{force:true});
   await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:size==='mobile'});const url=pathToFileURL(options.file);url.search=options.query;url.hash=target.section||String(target.card||'');await send('Page.navigate',{url:url.href});
   let ready=false;for(let i=0;i<120;i++){if(await evaluate('document.readyState==="complete"&&!!document.querySelector("main.deck")')){ready=true;break}await new Promise(r=>setTimeout(r,50))}if(!ready)throw Error('页面未就绪：'+url.href);
   await evaluate(`(async()=>{await document.fonts.ready;for(const img of document.images){img.loading='eager';try{await img.decode()}catch(e){throw Error('图片未加载：'+img.getAttribute('src'))}}})()`);
   const state=await evaluate(`(()=>{const t=${JSON.stringify(target)},H=document.documentElement,cards=[...document.querySelectorAll('.card')];const deck=H.dataset.layout==='deck'||(!H.classList.contains('sa')&&!H.dataset.layout&&cards.length);if(t.full&&deck){cards.forEach(c=>{c.classList.add('on');c.style.cssText='display:block;position:static;height:auto;max-height:none;overflow:visible;margin:24px auto;padding:20px';c.querySelectorAll('.stage,.say,.doc-body,.sim,.sim .body').forEach(n=>n.style.cssText='height:auto;max-height:none;overflow:visible;display:block')});document.querySelector('.deck').style.cssText='position:static;display:block;padding:80px 24px 120px';document.querySelector('.bottom')?.remove()}else{let el=t.section?document.getElementById(t.section):null;if(t.card){el=deck?cards[t.card-1]:document.getElementById('s'+t.card);if(!el&&!deck)el=document.querySelectorAll('section.sec')[t.card-1]}if(t.section&&!el)throw Error('节不存在：'+t.section);if(t.card&&!el)throw Error('卡/节不存在：'+t.card);if(el){if(deck)window.goCard(cards.indexOf(el.closest('.card'))+1);else{el.scrollIntoView({block:'start',behavior:'instant'});history.replaceState(null,'','#'+el.id)}}}if(t.full){scrollTo(0,0);document.querySelectorAll('.pair-source,.code-panel').forEach(s=>s.style.cssText='position:static;max-height:none;overflow:visible')}document.querySelectorAll('.sim .flow-scroll.zoom').forEach(s=>window.LessonGeometry?.focus(s.querySelector('svg'),s));return {layout:deck?'deck':H.dataset.layout||'article',text:document.querySelector('main.deck').innerText.length}})()`);
   if(state.text<10)throw Error('拒绝白屏：main.deck 没有可见内容');await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');
   let clip;if(target.full){const {cssContentSize}=await send('Page.getLayoutMetrics');clip={x:0,y:0,width:Math.ceil(cssContentSize.width),height:Math.ceil(cssContentSize.height),scale:1}}
   const {data}=await send('Page.captureScreenshot',{format:'png',fromSurface:true,captureBeyondViewport:!!target.full,...(clip?{clip}:{})});const png=Buffer.from(data,'base64');if(png.length<100||png.subarray(0,8).toString('hex')!=='89504e470d0a1a0a')throw Error('Chrome 未返回有效 PNG');await writeFile(output,png);console.log(output+' · '+state.layout);
  }
 }catch(error){throw Error(error.message+(stderr?'\n'+stderr.slice(-1200):''))}finally{
  const terminate=setTimeout(()=>chrome.kill('SIGTERM'),3000),force=setTimeout(()=>chrome.kill('SIGKILL'),6000);
  try{if(chrome.pid&&chrome.exitCode===null&&chrome.signalCode===null)await cdp.send('Browser.close')}catch{}
  await closed;clearTimeout(terminate);clearTimeout(force);
  try{await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:100})}catch(error){console.warn('WARN Chrome 临时目录清理失败：'+profile+' · '+error.message)}
 }
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){try{await capture(parseArgs(process.argv.slice(2)))}catch(error){console.error('没截：'+error.message);process.exitCode=1}}
