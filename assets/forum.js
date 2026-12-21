'use strict';
const bar=document.getElementById('filterbar');
if(bar){
 const search=document.getElementById('search'), buttons=bar.querySelectorAll('button'), rows=document.querySelectorAll('article[data-topic]');
 let filter='全部';
 function show(){
  const term=search.value.trim().toLowerCase();
  let n=0;
  for(const row of rows){
   row.hidden=!(filter==='全部'||row.dataset.topic===filter)||!row.textContent.toLowerCase().includes(term);
   if(!row.hidden)n++;
  }
  for(const btn of buttons)btn.setAttribute('aria-pressed',String(btn.dataset.filter===filter));
  document.getElementById('total').textContent='资料快照 · 2026-12-20　/　共 '+n+' 份';
  document.getElementById('empty').hidden=n!==0;
 }
 function reset(){filter='全部';search.value='';show()}
 for(const btn of buttons)btn.onclick=()=>{filter=btn.dataset.filter;show()};
 search.oninput=show;
 document.getElementById('reset').onclick=reset;
 window.addEventListener('hashchange',()=>{const node=document.getElementById(location.hash.slice(1));if(node?.hidden&&node.matches('article')){reset();node.scrollIntoView()}});
 bar.hidden=false;
}
