(()=>{const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
/* ---------- 卡片翻页 ---------- */
const cards=$$('.card');let cur=0;
function go(i){if(!cards.length)return;i=Math.max(0,Math.min(cards.length-1,i));cards[cur].classList.remove('on');cur=i;cards[cur].classList.add('on');
  $('.track i').style.width=((cur+1)/cards.length*100)+'%';$('.count').textContent=(cur+1)+' / '+cards.length;
  $('#prev').disabled=cur===0;$('#next').disabled=cur===cards.length-1;history.replaceState(null,'','#'+(cur+1));dispatchEvent(new Event('lesson:navigate'));}
window.goCard=n=>go(n-1);
$('#prev').onclick=()=>go(cur-1);$('#next').onclick=()=>go(cur+1);
addEventListener('keydown',e=>{if(e.target.closest('input,textarea,select,button,pre,code,[contenteditable]'))return;if(e.key==='ArrowRight')go(cur+1);if(e.key==='ArrowLeft')go(cur-1)});
let touch=null;
addEventListener('touchstart',e=>{
  touch=null;
  if(e.target.closest('pre,code,input,.sim,.quiz,.flow-scroll'))return;
  for(let n=e.target;n&&n!==document.body;n=n.parentElement){
    if(n.scrollWidth>n.clientWidth && /auto|scroll/.test(getComputedStyle(n).overflowX))return;
  }
  touch=[e.touches[0].clientX,e.touches[0].clientY];
},{passive:true});
addEventListener('touchend',e=>{if(!touch)return;
  const dx=e.changedTouches[0].clientX-touch[0],dy=e.changedTouches[0].clientY-touch[1];
  if(Math.abs(dx)>60&&Math.abs(dx)>Math.abs(dy)*1.5)go(cur+(dx<0?1:-1));touch=null;
});
addEventListener('touchcancel',()=>touch=null);
// Show the card before parsing any component data.
go(Math.max(0,(parseInt(location.hash.slice(1).replace(/^s/,''))||1)-1));

window.lessonNav={layout:'deck',go:n=>window.goCard(n),returnTo:box=>window.goCard(cards.indexOf(box.closest('.card'))+1)};
})();
