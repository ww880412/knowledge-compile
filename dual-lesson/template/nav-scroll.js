/* Article/pair navigation only. No global swipe or arrow-key paging. */
(()=>{
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const H=document.documentElement, views=window.lessonViews, sections=$$('main.deck > .sec, main.deck > .hero, .pair-notes > .sec');
if(!sections.length)return;
const ids=new Set($$('[id]').map(n=>n.id));
sections.forEach((s,i)=>{if(!s.id){let n=i+1,id=s.classList.contains('hero')?'intro':'s'+n;while(ids.has(id))id='s'+(++n);s.id=id;ids.add(id)}});
const title=s=>s.dataset.toc||$('h2,h1,h3',s)?.textContent||s.id;
const toc=document.createElement('nav');toc.className='toc';toc.id='lesson-toc';toc.setAttribute('aria-label','目录');
const heading=document.createElement('b');heading.textContent='目录';toc.appendChild(heading);const ol=document.createElement('ol');toc.appendChild(ol);
sections.forEach((s,i)=>{const li=document.createElement('li'),a=document.createElement('a');a.href='#'+s.id;a.textContent=(views ? (/^s\d+$/.test(s.id) ? s.id.slice(1).padStart(2,'0')+'　' : '') : (i+1)+'. ')+title(s);li.appendChild(a);ol.appendChild(li)});document.body.appendChild(toc);
const links=$$('a',toc),toggle=$('.toc-toggle'),count=$('.count'),bar=$('.track i');
const shade=document.createElement('div');shade.className='toc-backdrop';document.body.appendChild(shade);
function open(value){H.classList.toggle('toc-open',value);toggle?.setAttribute('aria-expanded',String(value));if(value)links.find(a=>a.getAttribute('aria-current')==='true')?.focus();else toggle?.focus()}
if(toggle){toggle.setAttribute('aria-controls',toc.id);toggle.onclick=()=>open(!H.classList.contains('toc-open'))}shade.onclick=()=>open(false);
addEventListener('keydown',e=>{if(e.key==='Escape'&&H.classList.contains('toc-open'))open(false)});
function locate(hash){if(views)return views.locate(hash);let id;try{id=decodeURIComponent(hash.replace(/^#/,''))}catch(e){return null}if(/^\d+$/.test(id))return sections[+id-1];return document.getElementById(id)}
function jump(target){if(!target)return;if(views)return views.navigate(target,{write:true,focus:true});H.classList.remove('toc-open');toggle?.setAttribute('aria-expanded','false');target.scrollIntoView({block:'start',behavior:'instant'});history.replaceState(null,'','#'+target.id);update();dispatchEvent(new Event('lesson:navigate'))}
window.lessonNav={layout:H.dataset.layout,go:n=>jump(document.getElementById('s'+n)||sections[n-1]),returnTo:box=>jump(box.closest('.sec')||box),jump,refresh:update};window.goCard=n=>window.lessonNav.go(n);
if(!views)toc.onclick=e=>{const a=e.target.closest('a');if(!a)return;e.preventDefault();jump(locate(a.hash))};
const key='pos:'+location.pathname;let queued=false,restoring=true;
function update(){queued=false;let current=sections[0];const line=views ? views.line() : H.dataset.layout==='pair'&&innerWidth<=820?innerHeight*.4+90:100;for(const s of sections)if(s.getBoundingClientRect().top<=line)current=s;
 if(views && window.scrollY+innerHeight>=H.scrollHeight-1)current=sections.at(-1);
 count.textContent=title(current);links.forEach(a=>a.setAttribute('aria-current',String(a.hash==='#'+current.id)));if(views && innerWidth>=1180){
 const active=links[sections.indexOf(current)], box=toc.getBoundingClientRect(), row=active.getBoundingClientRect();
 if(row.bottom>box.bottom)toc.scrollTop+=row.bottom-box.bottom;
 else if(row.top<box.top)toc.scrollTop-=box.top-row.top;
 }
 const max=H.scrollHeight-innerHeight;bar.style.width=Math.max(0,Math.min(100,max>0?scrollY/max*100:100))+'%';
 if(!restoring)try{localStorage.setItem(key,JSON.stringify({id:current.id,offset:views?0:-current.getBoundingClientRect().top}))}catch(e){}
 return current;
}
addEventListener('scroll',()=>{if(!queued){queued=true;requestAnimationFrame(update)}},{passive:true});addEventListener('resize',update);if(!views)addEventListener('hashchange',()=>jump(locate(location.hash)));
addEventListener('load',()=>{const hash=window.__H||location.hash;let target=locate(hash),offset=0;if(!hash){try{const pos=JSON.parse(localStorage.getItem(key)||'null');if(pos){target=document.getElementById(pos.id);offset=Number(pos.offset)||0}}catch(e){}}
 if(views)views.navigate(target,{focus:views.isPrivate(target)});else if(target){target.scrollIntoView({block:'start',behavior:'instant'});if(!hash)scrollBy(0,offset+72)}restoring=false;update();
});update();
})();
