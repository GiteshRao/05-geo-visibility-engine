function refreshPublished(){
 const box=$('publishedRows');box.replaceChildren();
 let saved;
 try{saved=JSON.parse(localStorage.getItem('pilgrim.geo.actions.v1'))||{}}catch{saved={}}
 for(const [topic,state] of Object.entries(saved)){
  if(state.stage!=='Published')continue;
  const date=state.changed.slice(0,10),questions=data.opportunities.find(o=>o.topic===topic)?.questions||[];
  const rows=data.answers.filter(r=>questions.includes(r.question)),dates=rows.map(r=>r.date).sort();
  const pre=dates.filter(d=>d<date).at(-1),post=dates.filter(d=>d>date).at(-1);
  const key=r=>JSON.stringify([r.model,r.question]);
  const old=new Map(rows.filter(r=>r.date===pre).map(r=>[key(r),r]));
  const pairs=rows.filter(r=>r.date===post&&old.has(key(r)));
  const n=rs=>rs.filter(r=>r.brands.includes('Pilgrim')).length;
  box.append(elem('b',topic+' · '+date),elem('p',pairs.length?
   pre+' → '+post+' · '+n(pairs.map(r=>old.get(key(r))))+' → '+n(pairs)+' mentions in '+pairs.length+' comparable answers.':
   'Waiting for comparable runs on both sides of publication.'));
 }
 if(!box.children.length)box.append(elem('p','Mark an action Published to start tracking.'));
}
const monitorExport=(()=>{
 const cfg=data.monitor,days=cfg.days;
 const feed=days.flatMap(d=>d.alerts.map(a=>({date:d.date,...a})));
 const id=a=>JSON.stringify([a.date,a.kind,a.text,a.url]);
 let read=new Set();
 try{read=new Set(JSON.parse(localStorage.getItem('pilgrim.alerts'))||[])}catch{}
 const status=label=>$('monitorStatus').textContent=label+' · '+cfg.schedule+' · Email '+(cfg.email?'enabled':'off')+' · Scheduled citations '+(cfg.citations?'enabled':'off');
 status(online?'Scheduler status unavailable':'Offline report');
 if(online)fetch('/health').then(r=>r.json()).then(h=>status(h.scheduler?'Scheduler running':'Scheduler stopped')).catch(()=>{});

 $('reportDay').add(new Option('Latest summary · all alerts',''));
 options('reportDay',days.map(d=>d.date));options('alertKind',feed.map(a=>a.kind));
 const selected=()=>days.find(d=>d.date===$('reportDay').value);
 const visible=()=>feed.filter(a=>(!selected()||a.date===selected().date)&&
  (!$('alertKind').value||a.kind===$('alertKind').value)&&(!$('onlyUnread').checked||!read.has(id(a))));
 function save(){
  try{localStorage.setItem('pilgrim.alerts',JSON.stringify([...read]))}catch{$('alertNote').textContent='Read status could not be saved.'}
 }
 function draw(){
  const day=selected(),vday=day||days.find(d=>d.visibility),sday=day||days.find(d=>d.sources);
  const v=vday?.visibility,s=sday?.sources,p=v?.brands.find(b=>b.name==='Pilgrim');
  const alerts=visible(),unread=feed.filter(a=>!read.has(id(a))).length;
  const tab=nav.find(a=>a.hash==='#monitor');
  tab.childNodes[1].textContent='Monitoring'+(unread?' ('+unread+')':'');
  const stats=[['Unread · all dates',unread],['Pilgrim visibility',p?p.rate+'%':'—'],['Comparable answers',v?.pairs??'—'],['Matched pages',s?.pages??'—']];
  $('reportStats').replaceChildren(...stats.map(([label,n])=>{
   const tile=elem('div',null,'card');tile.append(elem('small',label),elem('b',n));return tile;
  }));
  $('alertNote').textContent=(alerts.length?alerts.length+' alerts':'No matching alerts')+
   (s?' · Assisted sources '+sday.date+(s.previous?' vs '+s.previous:' · baseline'):'')+
   ' · Email '+((day||days.find(d=>d.delivery))?.delivery||'not sent');
  $('ackAll').disabled=!alerts.some(a=>!read.has(id(a)));
  $('alertRows').replaceChildren();
  for(const a of alerts){
   const row=elem('p',null,'flex'),button=elem('button',read.has(id(a))?'Mark unread':'Mark read');
   button.onclick=()=>{if(!read.delete(id(a)))read.add(id(a));draw();save()};
   row.append(elem('small',a.date),elem('span',a.kind,'tag'),elem('span',a.text),button);
   if(a.url)row.append(sourceLink(new URL(a.url).hostname+' ↗',a.url));
   $('alertRows').append(row);
  }
  $('baseNote').textContent=v?vday.date+' · Rates use all answers. '+(v.pairs?'Change in percentage points vs '+v.previous+' uses identical model and question pairs.':'Baseline only. Waiting for comparable answers.'):'No visibility measurements for this date.';
  $('reportBrands').replaceChildren();
  for(const b of v?.brands||[]){
   const tr=elem('tr');
   for(const value of [b.name,b.hits+'/'+v.total,b.rate+'%',b.delta==null?'—':(b.delta>0?'+':'')+b.delta+' pp'])tr.append(elem('td',value));
   $('reportBrands').append(tr);
  }
 }
 for(const field of ['reportDay','alertKind','onlyUnread'])$(field).onchange=draw;
 $('ackAll').onclick=()=>{visible().forEach(a=>read.add(id(a)));draw();save()};
 draw();refreshPublished();
 return ()=>[...(selected()?[selected()]:days).flatMap(d=>(d.visibility?.brands||[]).map(b=>({
  date:d.date,type:'Visibility',detail:b.name,rate:b.rate,change_pp:b.delta,pairs:d.visibility.pairs,url:'',read:''}))),
  ...visible().map(a=>({date:a.date,type:a.kind,detail:a.text,rate:'',change_pp:'',pairs:'',url:a.url,read:read.has(id(a))}))];
})();
