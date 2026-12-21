function rankedBrands(rows){
 const brands=new Map();
 for(const r of rows){
  const seen=new Set();
  r.picks.forEach((p,i)=>{
   const key=p.brand.toLowerCase();
   if(seen.has(key))return;
   seen.add(key);
   if(!brands.has(key))brands.set(key,{brand:p.brand,count:0,first:0,sum:0});
   const b=brands.get(key);b.count++;b.sum+=i+1;if(i===0)b.first++;
  });
 }
 return [...brands.values()].sort((a,b)=>b.count-a.count||b.first-a.first||a.brand.localeCompare(b.brand));
}
const advancedExport=(()=>{
 const {catalog,rows,models}=data.advanced;
 const seen=new Set();
 const key=(q,m,mode)=>JSON.stringify([q,m,mode]);
 const firstPass=rows.filter(r=>{
  const id=key(r.question,r.model,r.mode);
  if(seen.has(id))return false;
  seen.add(id);return true;
 });
 const pilot=unique(rows.map(r=>r.model).filter(m=>/^(gemini|groq):/.test(m))).slice(0,2);
 const complete=catalog.filter(r=>pilot.length===2&&pilot.every(m=>
  ['Unaided','Web-assisted'].every(mode=>seen.has(key(r.question,m,mode)))));
 $('advProgress').textContent=complete.length+' / '+catalog.length+' questions complete across both pilot models and modes. First pass uses the earliest saved result per question, model and mode.'+({{ offline|default(false)|tojson }}?' This snapshot updates on release.':' Refresh to see newly saved results.');
 const categories=unique(catalog.map(r=>r.category));
 options('advDate',rows.map(r=>r.date).sort().reverse());
 options('advModel',models.concat(rows.map(r=>r.model)));
 options('advCategory',categories);
 const value=id=>$('adv'+id).value;
 const inCategory=r=>!value('Category')||r.category===value('Category');
 function products(){
  $('advProduct').replaceChildren(new Option('All product types',''));
  options('advProduct',catalog.filter(inCategory).map(r=>r.product));
 }
 function table(id,values){
  const tr=elem('tr');
  for(const v of values)tr.append(elem('td',v));
  $(id).append(tr);
 }
 const share=(n,d)=>d?+(100*n/d).toFixed(1)+'%':'—';
 const ownPick=r=>r.picks.find(p=>p.brand==='Pilgrim');
 let filtered=[],limit=12;
 function evidence(){
  const q=value('Find').trim().toLowerCase();
  const hits=filtered.filter(r=>[r.question,...r.picks.map(p=>p.brand+' '+p.product)].join(' ').toLowerCase().includes(q));
  $('advCount').textContent=hits.length+' matching answers · Text search only filters this list. CSV includes the full selection above.';
  const list=$('advEvidence');list.replaceChildren();
  $('advMore').hidden=hits.length<=limit;
  for(const r of hits.slice(0,limit)){
   const d=elem('details');d.append(elem('summary',r.question+' · '+r.model),elem('small',r.category+' / '+r.intent));
   if(!r.picks.length)d.append(elem('p','No products ranked.'));
   r.picks.forEach((p,i)=>{
    const line=elem('p');
    line.append(elem('strong',(i+1)+'. '+p.brand+' · '+p.product+' '),elem('span',p.tone,'tag'),elem('div',p.reason));
    if(p.url)line.append(sourceLink(new URL(p.url).hostname+' ↗',p.url));
    d.append(line);
   });
   list.append(d);
  }
 }
 function draw(){
  const match=r=>r.segment===value('Segment')&&inCategory(r)&&(!value('Product')||r.product===value('Product'));
  const pool=catalog.filter(match);
  filtered=(value('Date')?rows:firstPass).filter(r=>match(r)&&(!value('Date')||r.date===value('Date'))&&r.mode===value('Mode')&&(!value('Model')||r.model===value('Model')));
  const covered=new Set(filtered.map(r=>r.question));
  const providers=value('Model')?[value('Model')]:unique([...models,...filtered.map(r=>r.model)]);
  $('advCoverage').textContent=covered.size+' of '+pool.length+' questions measured · '+providers.map(m=>m+' '+filtered.filter(r=>r.model===m).length+'/'+pool.length).join(' · ')+
   (value('Segment')==='Branded'?' · Pilgrim is named in every prompt.':'');
  $('advCatalog').textContent='Question bank · '+pool.length+' matching prompts';
  $('advQuestions').replaceChildren(...pool.map(r=>elem('li',r.question+' · '+r.intent)));
  const brands=rankedBrands(filtered),p=brands.find(b=>b.brand==='Pilgrim')||{brand:'Pilgrim',count:0,first:0,sum:0};
  const mean=b=>b.count?(b.sum/b.count).toFixed(2):'—';
  const stats=[['Pilgrim ranked',share(p.count,filtered.length)],['Ranked first',share(p.first,filtered.length)],['Mean position',mean(p)],['Completed answers',filtered.length]];
  $('advStats').replaceChildren(...stats.map(([label,n])=>{
   const tile=elem('div',null,'card');tile.append(elem('small',label),elem('b',n));return tile;
  }));
  $('advBrands').replaceChildren();$('advGroups').replaceChildren();
  const top=brands.slice(0,10);
  if(!top.includes(p))top.push(p);
  for(const b of top)table('advBrands',[b.brand,share(b.count,filtered.length),filtered.length?b.first:'—',mean(b)]);
  for(const c of categories.filter(c=>!value('Category')||value('Category')===c)){
   const group=filtered.filter(r=>r.category===c),hits=group.filter(ownPick).length;
   table('advGroups',[c,group.length?hits+'/'+group.length:'—',share(hits,group.length)]);
  }
  const tones=filtered.map(ownPick).filter(Boolean).map(p=>p.tone);
  $('advTone').textContent=tones.length?['positive','neutral','mixed','negative'].map(t=>tones.filter(x=>x===t).length+' '+t).join(' · '):
   filtered.length?'Pilgrim did not appear in these rankings.':'No measured answers in this selection.';
  limit=12;evidence();
 }
 for(const id of ['Date','Model','Mode','Product','Segment'])$('adv'+id).onchange=draw;
 $('advCategory').onchange=()=>{products();draw()};
 $('advFind').oninput=()=>{limit=12;evidence()};
 $('advMore').onclick=()=>{limit+=12;evidence()};
 $('advReset').onclick=()=>{
  for(const id of ['Date','Model','Mode','Category','Segment'])$('adv'+id).selectedIndex=0;
  $('advFind').value='';products();draw();
 };
 products();draw();
 return ()=>filtered.flatMap(r=>(r.picks.length?r.picks:[{}]).map((p,i)=>({
  date:r.date,mode:r.mode,segment:r.segment,category:r.category,product_type:r.product,intent:r.intent,
  model:r.model,question:r.question,rank:p.brand?i+1:'',brand:p.brand,product:p.product,
  tone:p.tone,reason:p.reason,source:p.url,candidates:r.sources
 })));
})();
