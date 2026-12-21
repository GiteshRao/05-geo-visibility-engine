(()=>{
 const box=$('blindReview'), score=$('blindScore');
 const fingerprint=text=>{
  let n=2166136261;
  for(const c of text)n=Math.imul(n^c.charCodeAt(0),16777619);
  return (n>>>0).toString(36);
 };
 const cache=new Map();
 function read(key){
  try{return cache.get(key)??JSON.parse(localStorage.getItem(key))}
  catch{return cache.get(key)}
 }
 function save(key,value){
  cache.set(key,value);
  try{localStorage.setItem(key,JSON.stringify(value))}
  catch{alert('Storage unavailable. Review saved for this page only.')}
 }
 const entries=answers.map(a=>({a,id:'geo.label.'+fingerprint(JSON.stringify([a.date,a.model,a.question,a.answer,a.citations]))}));
 const labels=()=>entries.flatMap(({id,a})=>{
  const actual=read(id);
  return Array.isArray(actual)?[{id,date:a.date,question:a.question,model:a.model,actual,predicted:a.brands}]:[];
 });
 const pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'N/A';
 function review(){
  const done=labels();
  let tp=0,pred=0,gold=0;
  for(const r of done){
   tp+=r.actual.filter(x=>r.predicted.includes(x)).length;
   pred+=r.predicted.length;gold+=r.actual.length;
  }
  score.textContent=done.length+' / '+entries.length+' reviewed · Precision '+pct(tp,pred)+' · Recall '+pct(tp,gold)+' · F1 '+pct(2*tp,pred+gold);
  $('reviewExport').disabled=!done.length;
  box.replaceChildren();
  const entry=entries.find(x=>!Array.isArray(read(x.id)));
  if(!entry){box.textContent=entries.length?'All answers reviewed.':'No answers available.';return}
  const {a,id}=entry;
  const checks=elem('div',null,'checklist');
  for(const name of Object.keys(data.aliases)){
   const label=elem('label'),input=elem('input');
   input.type='checkbox';input.value=name;label.append(input,' '+name);checks.append(label);
  }
  const submit=elem('button','Submit labels');
  submit.onclick=()=>{
   save(id,[...checks.querySelectorAll(':checked')].map(x=>x.value));
   review();
   score.textContent+=' · Previous prediction: '+(a.brands.join(', ')||'None');
  };
  box.append(elem('strong',a.question),elem('pre',[a.answer,...a.citations].join('\n')),checks,submit);
 }
 $('reviewExport').onclick=()=>{
  const a=elem('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(labels(),null,2)],{type:'application/json'}));
  a.download='pilgrim-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 };
 for(const draft of document.querySelectorAll('.draftCheck')){
  const key='geo.edit.'+fingerprint(draft.querySelector('pre').textContent);
  const inputs=[...draft.querySelectorAll('input')];
  const update=()=>draft.querySelector('small').textContent=inputs.filter(x=>x.checked).length+' / '+inputs.length+' checks complete';
  inputs.forEach((el,i)=>{
   el.checked=!!read(key)?.[i];el.onchange=()=>{save(key,inputs.map(x=>x.checked));update()};
  });
  update();
 }
 review();
})();
