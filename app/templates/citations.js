function citationRows(){
 const query=$('citeQuery').value.trim().toLowerCase(),state=$('citeState').value;
 return data.citations.rows.filter(r=>r.date===$('citeDay').value &&
  (!$('citeModel').value||r.model===$('citeModel').value) &&
  (r.question.toLowerCase().includes(query)||r.links.some(l=>l.domain.includes(query))) &&
  (!state||(state==='none'?!r.links.length:state==='review'?r.invalid||r.links.some(l=>!l.matched):r.links.some(l=>l.matched))));
}
function citationExport(){
 return citationRows().flatMap(r=>(r.links.length?r.links:[{}]).map(l=>({
  date:r.date,model:r.model,question:r.question,answer:r.answer,candidates:r.candidates,
  rejected_ids:r.invalid,domain:l.domain,brand:l.brand,url:l.url,quote:l.quote,
  status:!l.url?'No link':l.matched?'Excerpt matched':'Unverified'
 })));
}
function showCitations(){
 const rows=citationRows(),links=rows.flatMap(r=>r.links),matched=links.filter(l=>l.matched).length;
 const stats=[['Assisted answers',rows.length],['Citations',links.length],['Excerpt matches',matched],['Unverified links',links.length-matched]];
 $('citeStats').replaceChildren(...stats.map(([label,n])=>{
  const tile=elem('div',null,'card');tile.append(elem('small',label),elem('b',n));return tile;
 }));
 function line(id,...cells){
  const tr=elem('tr');
  for(const cell of cells){const td=elem('td');td.append(cell);tr.append(td)}
  $(id).append(tr);
 }
 for(const id of ['citeBrands','citeSites','citeRows'])$(id).replaceChildren();
 if(!rows.length){
  $('citeRows').textContent=data.citations.rows.length?'No answers match these filters.':'No measurements yet. Run python -m app.pipeline.citations and refresh.';
  return;
 }
 for(const [name,site] of Object.entries(data.citations.domains)){
  const offered=rows.filter(r=>r.candidates.some(url=>{
   const host=new URL(url).hostname;
   return host===site||host.endsWith('.'+site);
  })).length;
  const cited=rows.filter(r=>r.links.some(l=>l.brand===name));
  const label=elem(name==='Pilgrim'?'strong':'span',name);label.title=site;
  line('citeBrands',label,offered,cited.length,cited.filter(r=>r.links.some(l=>l.brand===name&&l.matched)).length);
 }
 const sites=new Map();
 for(const l of links){
  if(!sites.has(l.domain))sites.set(l.domain,{count:0,hits:0});
  const site=sites.get(l.domain);site.count++;if(l.matched)site.hits++;
 }
 for(const [domain,s] of [...sites].sort((a,b)=>b[1].count-a[1].count)){
  const btn=elem('button',domain);
  btn.onclick=()=>{$('citeQuery').value=domain;showCitations()};
  line('citeSites',btn,s.count,s.hits);
 }
 for(const r of rows){
  const box=elem('details'),summary=elem('summary',r.question);
  summary.append(elem('small',' · '+r.model.split(':')[0]+' · '+r.links.length+' links'));
  box.append(summary,elem('p',r.answer));
  if(r.invalid)box.append(elem('p',r.invalid+' invalid references rejected'));
  for(const l of r.links){
   const a=elem('a',l.domain+' ↗');
   a.href=l.url;a.target='_blank';a.rel='noopener noreferrer';a.title=l.title;
   const p=elem('p');p.append(a,elem('strong',l.matched?' · Excerpt matched':' · Unverified'));
   if(l.matched)p.append(elem('div','“'+l.quote+'”'));
   box.append(p);
  }
  $('citeRows').append(box);
 }
}
options('citeDay',data.citations.rows.map(r=>r.date).sort().reverse());
options('citeModel',data.citations.rows.map(r=>r.model));
for(const id of ['citeDay','citeQuery','citeModel','citeState'])$(id).oninput=showCitations;
$('citeReset').onclick=()=>{
 for(const id of ['citeQuery','citeModel','citeState'])$(id).value='';
 showCitations();
};
showCitations();
