const web=data.websites||[], brands=sov.brands;
const webTopics=unique(web.flatMap(row=>row.topics)).sort();
options('webBrand',brands);options('webTopic',webTopics);
const inspected=r=>r.faq!=='Unchecked';
function websiteRows(){
 const term=$('webSearch').value.trim().toLowerCase();
 return web.filter(r=>(!$('webBrand').value||r.brand===$('webBrand').value)&&
  (!$('webType').value||r.kind===$('webType').value)&&
  (!$('webTopic').value||r.topics.includes($('webTopic').value))&&
  (!$('audited').checked||inspected(r))&&r.title.toLowerCase().includes(term));
}
function evidence(){
 const rows=websiteRows();
 $('webCount').textContent=rows.length+' matching pages · '+rows.filter(inspected).length+' inspected · CSV exports this selection';
 $('webRows').replaceChildren();
 for(const row of rows){
  const tr=$('webRows').insertRow(),a=elem('a',row.title);
  a.href=row.url;a.target='_blank';a.rel='noopener noreferrer';
  tr.insertCell().append(a);
  for(const key of ['brand','kind','faq','schema','checked'])tr.insertCell().textContent=row[key];
 }
}
function showPages(name,brand){
 $('webTopic').value=name;$('webBrand').value=brand;$('webSearch').value='';$('audited').checked=false;
 evidence();$('webEvidence').scrollIntoView();
}
function coverage(){
 const pages=web.filter(r=>!$('webType').value||r.kind===$('webType').value);
 const table=$('matrix'),gaps=[];
 table.replaceChildren();
 const head=table.createTHead().insertRow();
 for(const name of ['Topic',...brands])head.append(elem('th',name));
 const body=table.createTBody();
 const counts=webTopics.map(name=>{
  const rows=pages.filter(r=>r.topics.includes(name));
  return {name,values:brands.map(b=>rows.filter(r=>r.brand===b).length)};
 }).filter(t=>t.values.some(Boolean));
 for(const {name,values} of counts){
  const tr=body.insertRow();
  tr.insertCell().textContent=name;
  if(!values[0]&&pages.some(r=>r.brand==='Pilgrim'))gaps.push(name);
  values.forEach((n,i)=>{
   const cell=tr.insertCell();
   if(!n){cell.textContent='—';return}
   const btn=elem('button',n,'tag');
   btn.setAttribute('aria-label',brands[i]+' · '+name+' · '+n+' pages');
   btn.onclick=()=>showPages(name,brands[i]);cell.append(btn);
  });
 }
 $('gapBox').replaceChildren(elem('span',!pages.some(r=>r.brand==='Pilgrim')?'No Pilgrim sample for this selection.':gaps.length?'Check Pilgrim coverage for':'Pilgrim has a match for every topic in this selection.'));
 for(const name of gaps){
  const b=elem('button',name);b.onclick=()=>showPages(name,'');$('gapBox').append(b);
 }
 evidence();
}
for(const [label,n] of [['Brands sampled',unique(web.map(r=>r.brand)).length],['Indexed pages',web.length],['Topics detected',webTopics.length],['Product checks',web.filter(inspected).length]]){
 const card=elem('div',null,'card');card.append(elem('small',label),elem('b',n));$('webStats').append(card);
}
$('webReset').onclick=()=>{
 for(const id of ['webType','webBrand','webTopic','webSearch'])$(id).value='';
 $('audited').checked=false;coverage();
};
$('webType').onchange=coverage;
for(const id of ['webBrand','webTopic','webSearch','audited'])$(id).oninput=evidence;
coverage();
