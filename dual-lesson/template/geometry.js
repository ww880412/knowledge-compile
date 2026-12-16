/* Reveal an offscreen simulator first, then move only its local SVG viewport. */
(function(root){
function delta(start,end,low,high,pad=16){if(start<low+pad)return start-low-pad;if(end>high-pad)return end-high+pad;return 0}
function focus(svg,scroller){
 let frame=scroller.getBoundingClientRect(),bottom=innerHeight-88;
 const top=document.querySelector('.top')?.getBoundingClientRect().bottom||56;
 if(frame.bottom<=top||frame.top+112>bottom){
  scroller.closest('.sim').scrollIntoView({block:'start',behavior:'instant'});
  frame=scroller.getBoundingClientRect();
 }
 for(let p=scroller.parentElement;p&&p!==document.body;p=p.parentElement){const c=getComputedStyle(p);if(/auto|scroll|hidden|clip/.test(c.overflowY)){const r=p.getBoundingClientRect();bottom=Math.min(bottom,r.top+p.clientHeight)}}
 const space=Math.max(112,Math.min(innerHeight*.4,bottom-frame.top));scroller.style.maxHeight=space+'px';
 frame=scroller.getBoundingClientRect();const node=svg.querySelector('.fl-node.act');if(!node)return;const r=node.getBoundingClientRect();
 scroller.scrollTop+=delta(r.top,r.bottom,frame.top,frame.top+scroller.clientHeight);
 scroller.scrollLeft+=delta(r.left,r.right,frame.left,frame.left+scroller.clientWidth);
}
root.LessonGeometry={delta,focus};if(typeof module!=='undefined')module.exports={delta,focus};
})(typeof window==='undefined'?globalThis:window);
