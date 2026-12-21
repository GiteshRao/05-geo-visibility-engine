const data={{data|tojson}}, $=id=>document.getElementById(id), sov=data.sov;
const nav=[...document.querySelectorAll('nav a')];
function page(){
 const active=nav.find(a=>a.hash===location.hash)||nav[0];
 for(const a of nav){
  a.classList.toggle('active',a===active);
  if(a===active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
  $(a.hash.slice(1)).hidden=a!==active;
 }
 $('crumb').textContent=active.childNodes[1].textContent.trim();
 window.scrollTo(0,0);
}
window.onhashchange=page;page();
function theme(dark){
 document.body.classList.toggle('dark',dark);
 $('theme').lastElementChild.textContent=dark?'Light mode':'Dark mode';
 try{localStorage.pilgrimTheme=dark?'dark':'light'}catch{}
}
$('theme').onclick=()=>theme(!document.body.classList.contains('dark'));
try{theme(localStorage.pilgrimTheme==='dark')}catch{}
function bars(el,rows){
 el.replaceChildren();
 for(const r of rows){
  const line=document.createElement('div');
  line.className='rank'+(r.brand==='Pilgrim'?' ours':'');
  line.innerHTML='<span></span><div class="track"><div></div></div><b></b>';
  line.firstChild.textContent=r.brand;
  line.children[1].firstChild.style.width=r.share_pct+'%';
  line.lastChild.textContent=r.share_pct+'%';
  line.title=r.answers_mentioning+' of '+r.total_questions+' answers';
  el.append(line);
 }
}
function overviewRows(){
 const rows=sov.rows.filter(r=>r.run_date===$('date').value&&(!$('scope').value||r.model===$('scope').value));
 return sov.brands.map(brand=>{
  const matches=rows.filter(r=>r.brand===brand);
  const sum=key=>matches.reduce((n,r)=>n+r[key],0);
  const total_questions=sum('total_questions'),answers_mentioning=sum('answers_mentioning');
  return {brand,total_questions,answers_mentioning,share_pct:total_questions?Math.round(1000*answers_mentioning/total_questions)/10:0};
 }).filter(r=>r.total_questions).sort((a,b)=>b.share_pct-a.share_pct);
}
function overview(){
 const rows=overviewRows(), p=rows.find(r=>r.brand==='Pilgrim'),top=rows[0];
 bars($('bars'),rows);
 $('k1').textContent=p?p.share_pct+'%':'—';
 $('sub1').textContent=p?p.answers_mentioning+' of '+p.total_questions+' answers':'No data';
 $('k2').textContent=p?.total_questions??0;
 const n=sov.rows.filter(r=>r.run_date===$('date').value&&r.brand==='Pilgrim'&&(!$('scope').value||r.model===$('scope').value)).length;
 $('sub2').textContent=n+' model'+(n===1?'':'s')+' measured';
 $('lead').textContent=!p?'No AI measurements available.':top.share_pct===p.share_pct?'Pilgrim shares the highest measured rate or leads this sample.':top.brand+' appeared in '+top.answers_mentioning+' of '+top.total_questions+' answers. Pilgrim appeared in '+p.answers_mentioning+'.';
}
for(const d of [...sov.dates].reverse())$('date').add(new Option(d,d));
$('scope').onchange=$('date').onchange=overview;overview();
const colors=['#00726c','#ffc105','#00aebd','#e88257','#8bc8aa','#395366'];
let start=0,stops=[];
document.querySelectorAll('[data-jump]').forEach((btn,i)=>{
 const name=btn.dataset.jump,c=colors[i%colors.length],end=start+data.india.topics[name]*360/data.india.rows.length;
 btn.firstChild.style.background=c;stops.push(c+' '+start+'deg '+(end-1)+'deg','var(--paper) '+(end-1)+'deg '+end+'deg');start=end;
 btn.onclick=()=>{
  $('filter').value=$('kind').value='';
  [...$('topics').children].find(b=>b.dataset.topic===name).click();
  location.hash='india';
 };
});
if(stops.length)$('ring').style.background='conic-gradient('+stops.join(',')+')';
$('export').onclick=()=>{
 const key=nav.find(a=>a.classList.contains('active')).hash.slice(1);
 const rows=key==='evaluation'?data.evaluation.metrics:key==='home'?overviewRows().map(r=>({date:$('date').value,model:$('scope').value||'All',...r})):
 key==='executive'?data.executive.brands.map(b=>({date:data.executive.day,brand:b.name,mentions:b.hits,answers:data.executive.total,rate_pct:b.rate,change_pp:b.delta})):
 key==='advanced'?advancedExport():
 key==='monitor'?monitorExport():
 key==='actions'?actionExport():
 key==='opportunities'?data.opportunities.filter((r,i)=>!opportunityCards[i].hidden):
 key==='competitors'?websiteRows():
 key==='citations'?citationExport():
 key==='answers'?filteredAnswers():
 key==='ai'?sov.rows.filter(r=>r.model===$('model').value):
 key==='india'?data.india.rows.filter((_,i)=>!$('results').rows[i].hidden):
 key==='forums'?data.questions:[...data.drafts,...savedDrafts.map(d=>({title:d.topic,format:d.format,group_id:'studio-'+d.id,markdown:d.markdown,sources:d.evidence.threads}))].map(d=>({title:d.title,format:d.format,markdown:d.markdown,sources:d.sources}));
 if(!rows.length)return alert('No rows to export.');
 const cell=v=>{
  let s=Array.isArray(v)?v.join('; '):String(v??'');
  if(/^\s*[=+@-]/.test(s))s="'"+s;
  return '"'+s.replaceAll('"','""')+'"';
 };
 const csv=[Object.keys(rows[0]),...rows.map(r=>Object.values(r))].map(row=>row.map(cell).join(',')).join('\r\n');
 const link=document.createElement('a');link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
 link.download='pilgrim-'+key+'.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
