/* 精读模式：滚动进度、目录高亮、「回到第 N 张」改成滚动定位。只在精读页拼进来。 */
(()=>{
document.documentElement.classList.add('read');
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const cards=$$('.card'),steps=$$('.step'),bar=$('.track i'),cnt=$('.count');
cards.forEach((c,i)=>c.id='c'+(i+1));
window.goCard=n=>{const c=cards[n-1];c&&c.scrollIntoView({behavior:'smooth'})};
window.lessonNav={layout:'deck',go:n=>window.goCard(n),returnTo:box=>box.closest('.card').scrollIntoView({behavior:'smooth'})};
const links=$$('.toc a');
function upd(){const h=document.documentElement,max=h.scrollHeight-innerHeight;bar.style.width=(max>0?scrollY/max*100:100)+'%';
  const y=scrollY+innerHeight*0.3;let lab='导读',on=null;
  steps.forEach((s,i)=>{if(s.offsetTop<=y){lab='论证 '+(i+1)+' / '+steps.length;on=s.id}});
  cards.forEach((c,i)=>{if(c.offsetTop<=y){lab='消化 '+(i+1)+' / '+cards.length;on='digest'}});
  cnt.textContent=lab;const dg=document.getElementById('digest');document.documentElement.classList.toggle('indigest',!!dg&&dg.offsetTop-innerHeight*0.6<=scrollY);links.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+on))}
addEventListener('scroll',upd,{passive:true});addEventListener('resize',upd);
cnt.title='回到目录';cnt.onclick=()=>{const t=$('.toc.inline');(t&&t.offsetParent?t:document.body).scrollIntoView({behavior:'smooth'})};
/* main.js 会把 #3 当卡片号；精读页的锚点是 #s3 / #c3 / #digest，自己定位 */
history.replaceState(null,'',location.pathname+location.search+(window.__H||''));const h=(window.__H||'').slice(1);if(h){const t=/^\d+$/.test(h)?cards[+h-1]:document.getElementById(h);t&&setTimeout(()=>t.scrollIntoView(),0)}
upd();
})();
