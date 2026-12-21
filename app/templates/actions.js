function buildWork(snapshot){
 const assisted=snapshot.citations.rows,latest=assisted.map(r=>r.date).sort().at(-1);
 const sources=snapshot.citations.domains.Pilgrim;
 const onSite=url=>{
  const host=new URL(url).hostname;
  return host===sources||host.endsWith('.'+sources);
 };
 return snapshot.opportunities.map(o=>{
  const relevant=r=>o.questions.includes(r.question);
  const runs=assisted.filter(r=>r.date===latest&&relevant(r));
  const offered=runs.filter(r=>r.candidates.some(onSite));
  const links=runs.flatMap(r=>r.links);
  const evidence=links.filter(l=>l.matched&&l.brand!=='Pilgrim')
   .sort((a,b)=>Number(Boolean(b.brand))-Number(Boolean(a.brand)))[0];
  const cited=runs.filter(r=>r.links.some(l=>l.brand==='Pilgrim')).length;
  const tags=snapshot.studio.tags[o.topic]||[o.topic];
  const matches=snapshot.websites.filter(p=>tags.some(t=>p.topics.includes(t)||p.title.toLowerCase().includes(t.toLowerCase())));
  const candidate=offered.flatMap(r=>r.candidates).find(onSite);
  const page=matches.find(p=>p.brand==='Pilgrim'&&p.url===candidate)||
   (candidate?{url:candidate,title:new URL(candidate).pathname}:matches.find(p=>p.brand==='Pilgrim'));
  const rival=matches.find(p=>p.brand!=='Pilgrim'&&o.brands.includes(p.brand))||matches.find(p=>p.brand!=='Pilgrim');
  const kind=page?'Improve page':'Explore new content';
  const task=!page?'Check the site for an existing answer before commissioning a '+o.format+' draft.':
   offered.length&&!cited?'Compare the opening answer with the cited sources. Add a concise answer and references where evidence is missing.':
   'Check the page against the buyer questions. Add missing FAQs and link to the guide from related pages.';
  const history=snapshot.answers.filter(relevant);
  const previous=history.map(r=>r.date).filter(d=>d<o.run_date).sort().at(-1);
  const key=r=>JSON.stringify([r.model,r.question]);
  const before=new Map(history.filter(r=>r.date===previous).map(r=>[key(r),r]));
  const pairs=history.filter(r=>r.date===o.run_date&&before.has(key(r)));
  const hits=rows=>rows.filter(r=>r.brands.includes('Pilgrim')).length;
  const trend=pairs.length?
   'Pilgrim mentions · '+previous+' → '+o.run_date+' · '+hits(pairs.map(r=>before.get(key(r))))+' → '+hits(pairs)+' across '+pairs.length+' identical model/question pairs.':
   'Awaiting a second AI run with the same questions and models.';
  const faq=[...new Set([...o.questions,...o.terms.filter(t=>t.endsWith('?'))])].slice(0,4);
  return {o,kind,task,page,rival,evidence,faq,trend,latest,offered:offered.length,cited,total:runs.length};
 });
}

const actionExport=(()=>{
 const items=buildWork(data),storageKey='pilgrim.geo.actions.v1';
 let progress={};
 const warn=()=>$('workNotice').textContent='Browser storage unavailable. Export your progress before leaving.';
 try{progress=JSON.parse(localStorage.getItem(storageKey))||{}}catch{warn()}
 const stage=w=>progress[w.o.topic]?.stage||'To do';
 const visible=()=>{
  const q=$('workSearch').value.trim().toLowerCase();
  return items.filter(w=>(!$('workKind').value||w.kind===$('workKind').value)&&
   (!$('workStage').value||stage(w)===$('workStage').value)&&
   [w.o.topic,...w.faq,w.page?.url,w.rival?.url,w.evidence?.url].join(' ').toLowerCase().includes(q));
 };
 function render(keep){
  const rows=visible(),list=$('workList');
  list.replaceChildren();
  $('workCount').textContent=rows.length?rows.length+' of '+items.length+' actions · highest opportunity score first':
   items.length?'No matching actions. Try resetting the filters.':'Run AI visibility measurements to create actions.';
  const stats=[['Total actions',items.length],...['To do','In progress','Published'].map(s=>[s,items.filter(w=>stage(w)===s).length])];
  $('workStats').replaceChildren(...stats.map(([label,n])=>{
   const tile=elem('div',null,'card');tile.append(elem('small',label),elem('b',n));return tile;
  }));
  for(const w of rows){
   const {o,page,evidence,rival}=w;
   const box=elem('details',null,'workItem'),head=elem('summary');
   box.open=keep===w||(!keep&&w===rows[0]);
   head.append(elem('span',o.score,'tag'),elem('strong',o.topic),elem('small',w.kind),elem('span',stage(w),'tag'));
   box.append(head,elem('p',w.task));
   if(page)box.append(sourceLink(page.title+' ↗',page.url));
   else box.append(elem('small','No related Pilgrim page found in the sample.'));
   const panels=elem('div',null,'panels'),brief=elem('div'),proof=elem('div');
   brief.append(elem('h3','Suggested questions'));
   const ul=elem('ul');for(const q of w.faq)ul.append(elem('li',q));brief.append(ul);
   brief.append(elem('small',o.suggestions+' India suggestions · '+o.threads+' forum threads'));
   proof.append(elem('h3','Visibility evidence'),elem('p',o.run_date+' · Pilgrim mentioned in '+o.pilgrim+'/'+o.answers+' unaided answers. Competitors in '+o.competitors+'/'+o.answers+'.'));
   if(w.total)proof.append(elem('p',w.latest+' · In '+w.total+' assisted answers, Pilgrim was offered '+w.offered+' times and cited '+w.cited+' times.'));
   if(evidence)proof.append(sourceLink('Matched quote · '+evidence.domain+' ↗',evidence.url),elem('p','“'+evidence.quote+'”'));
   if(rival)proof.append(sourceLink('Compare related page · '+rival.brand+' ↗',rival.url));
   proof.append(elem('p',w.trend));
   panels.append(brief,proof);
   const controls=elem('div',null,'flex'),select=elem('select');
   select.setAttribute('aria-label','Status for '+o.topic);
   for(const s of ['To do','In progress','Published'])select.add(new Option(s,s));
   select.value=stage(w);
   select.onchange=()=>{
    progress[o.topic]={stage:select.value,changed:new Date().toISOString()};
    try{localStorage.setItem(storageKey,JSON.stringify(progress))}catch{warn()}
    render(w);if(data.monitor)refreshPublished();
   };
   const draft=elem('button','Prepare brief →');
   draft.onclick=()=>{
    briefTopic.value=o.topic;briefInfo();
    if(page&&products.some(p=>p.url===page.url))$('briefProduct').value=page.url;
    location.hash='drafts';report('Brief ready for '+o.topic+'. Review the inputs before generating.');
   };
   controls.append(select,draft);
   if(w.total){
    const inspect=elem('button','Inspect citations');
    inspect.onclick=()=>{
     $('citeReset').click();$('citeDay').value=w.latest;
     $('citeQuery').value=o.questions.find(q=>data.citations.rows.some(r=>r.date===w.latest&&r.question===q));
     showCitations();location.hash='citations';
    };
    controls.append(inspect);
   }
   box.append(panels,controls);list.append(box);
  }
 }
 for(const id of ['workSearch','workKind','workStage'])$(id).oninput=()=>render();
 $('workReset').onclick=()=>{
  for(const id of ['workSearch','workKind','workStage'])$(id).value='';
  render();
 };
 render();
 return ()=>visible().map(w=>({topic:w.o.topic,score:w.o.score,status:stage(w),updated:progress[w.o.topic]?.changed,
  action:w.kind,instructions:w.task,page:w.page?.url,questions:w.faq,comparison:w.rival?.url,
  citation:w.evidence?.url,assisted_date:w.latest,assisted_answers:w.total,offered:w.offered,cited:w.cited,
  visibility_date:w.o.run_date,answers:w.o.answers,mentions:w.o.pilgrim,trend:w.trend}));
})();
