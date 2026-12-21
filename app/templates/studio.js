const studioConfig=data.studio||{}, online={{ (not offline)|tojson }};
let savedDrafts=[], currentDraft=null, busy=false;
const editor=$('editor'), briefTopic=$('briefTopic'), formatField=$('briefFormat');
const products=(data.websites||[]).filter(p=>p.brand==='Pilgrim'&&p.kind==='Product');
const report=msg=>$('studioStatus').textContent=msg;
const dirty=()=>editor.value!==(currentDraft?.markdown||'').replace(/\r\n?/g,'\n');
const abandon=()=>!dirty()||confirm('Discard unsaved edits?');
window.addEventListener('beforeunload',e=>{if(dirty()){e.preventDefault();e.returnValue=''}});
function sourceLink(label,url){
 if(!/^https:\/\//i.test(url))return elem('span',label);
 const a=elem('a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a;
}
function briefInfo(){
 const row=data.opportunities.find(r=>r.topic===briefTopic.value),box=$('briefInfo');
 box.replaceChildren();
 if(!row){box.textContent='No ranked topics yet.';return}
 const tags=studioConfig.tags[row.topic]||[];
 const match=p=>tags.some(t=>p.topics.includes(t)||p.title.toLowerCase().includes(t.toLowerCase()));
 const product=$('briefProduct');
 product.replaceChildren(new Option('No product · editorial only',''));
 for(const p of [...products].sort((a,b)=>Number(match(b))-Number(match(a))))
  product.add(new Option((match(p)?'★ ':'')+p.title,p.url));
 box.append(elem('b',row.score+' / 100 · '+row.priority+' priority'));
 for(const q of row.questions)box.append(elem('p',q));
 box.append(elem('p',row.threads+' forum threads · '+row.suggestions+' India suggestions'));
 if(row.terms.length)box.append(elem('p','Search examples · '+row.terms.slice(0,3).join(' · ')));
 const rivals=unique(data.websites.filter(p=>p.brand!=='Pilgrim'&&match(p)).map(p=>p.brand));
 if(rivals.length)box.append(elem('p','Related pages sampled · '+rivals.join(', ')));
 box.append(elem('p','★ Topic matches use page titles and URLs. Check the product label before making claims.'));
 const links=elem('div',null,'flex');
 row.urls.slice(0,5).forEach((url,i)=>links.append(sourceLink('Thread '+(i+1)+' ↗',url)));
 box.append(links);
 formatField.value=studioConfig.formats.includes(row.format)?row.format:row.format==='FAQ'?'FAQ':'Blog';
 productRequired();
}
function productRequired(){
 $('briefProduct').required=formatField.value==='Product copy';
 $('briefProduct').options[0].text=$('briefProduct').required?'Choose a product':'No product · editorial only';
}
formatField.onchange=productRequired;
options('briefTopic',data.opportunities.map(r=>r.topic));briefTopic.onchange=briefInfo;briefInfo();
for(const button of document.querySelectorAll('[data-compose]'))button.onclick=()=>{
 briefTopic.value=button.dataset.compose;briefInfo();location.hash='drafts';
 report('Brief updated. Generate a new draft when ready.');
};
function fullText(){
 const f=currentDraft?.evidence;
 let text=editor.value.trim();
 if(f){
  if(!text.includes(studioConfig.disclaimer))text+='\n\n'+studioConfig.disclaimer;
  if(f.threads.length)text+='\n\n## Reader discussions\n\n'+f.threads.map((url,i)=>'- [Thread '+(i+1)+']('+url+')').join('\n');
  if(f.product)text+='\n\n[Pilgrim product page]('+f.product.url+')';
 }
 return text+'\n';
}
function renderEditor(){
 const words=editor.value.trim().match(/\S+/g)||[];
 $('wordCount').textContent=words.length+' words';
 const flags=unique(editor.value.toLowerCase().match(/\b(?:cures?|guarantee\w*|clinically proven|regrow\w*|prescri\w*|diagnos\w*|most effective|after every wash|helps? (?:maintain|reduce|soothe|prevent)|(?:stops?|reverses?|prevents?|treats?) hair (?:loss|fall)|\d+%|https?:\/\/)/g)||[]);
 $('claimCheck').textContent=flags.length?'Review flagged wording or links · '+flags.join(', '):'Editorial review required · Check claims, product details and sources.';
 $('claimCheck').classList.toggle('flagged',!!flags.length);
 if($('version'))$('version').disabled=busy||!currentDraft?.id||!dirty()||!words.length;
 for(const key of ['copyDraft','downloadDraft'])$(key).disabled=!words.length;
 if(!$('reading').hidden){
  const box=$('reading');box.replaceChildren();
  for(const part of fullText().split(/\n(?=#)/)){
   const lines=part.split('\n');
   if(/^#{1,3} /.test(lines[0]))box.append(elem('h2',lines.shift().replace(/^#+ /,'')));
   box.append(body(lines.join('\n')));
  }
 }
}
function preview(on){
 editor.hidden=on;$('reading').hidden=!on;
 $('writeTab').setAttribute('aria-pressed',String(!on));$('previewTab').setAttribute('aria-pressed',String(on));
 renderEditor();
}
$('writeTab').onclick=()=>preview(false);$('previewTab').onclick=()=>preview(true);
editor.oninput=renderEditor;
function openDraft(d){
 currentDraft=d;editor.value=d?.markdown||'';
 $('origin').textContent=d?.id?'#'+d.id+' · '+d.model+' · '+d.evidence.tone+(d.parent_id?' · Edited from #'+d.parent_id:''):'Weekly draft · edit locally and download';
 const box=$('studioEvidence');box.replaceChildren();
 if(d?.evidence){
  const f=d.evidence;
  if(data.opportunities.some(r=>r.topic===d.topic)){
   briefTopic.value=d.topic;briefInfo();
   formatField.value=d.format;productRequired();
   $('briefTone').value=f.tone;
   if(studioConfig.models.includes(d.model))$('briefModel').value=d.model;
   if(f.product&&products.some(p=>p.url===f.product.url))$('briefProduct').value=f.product.url;
  }
  box.append(elem('b','Saved brief · '+d.topic+' · '+f.score+'/100'));
  for(const q of f.questions)box.append(elem('p',q));
  box.append(elem('p',f.threads.length?'Reader threads and any product link are appended on export.':'No matching reader threads. Verify sources before publishing.'));
  const links=elem('div',null,'flex');
  f.threads.forEach((url,i)=>links.append(sourceLink('Thread '+(i+1)+' ↗',url)));
  if(f.product)links.append(sourceLink('Product ↗',f.product.url));
  box.append(links);
  if(Object.keys(f.competitors).length){
   box.append(elem('p','Competitor references for review only'));
   for(const [brand,url] of Object.entries(f.competitors))box.append(sourceLink(brand+' ↗ ',url));
  }
 }
 report('');preview(false);
}
function library(){
 const list=$('library'),all=[...savedDrafts,...data.drafts];
 list.replaceChildren();
 all.forEach((d,i)=>list.add(new Option(d.id?'#'+d.id+' · '+d.format+' · '+d.topic:'Weekly · '+d.title,i)));
 list.onchange=()=>{if(abandon())openDraft(all[list.selectedIndex]);else list.selectedIndex=all.indexOf(currentDraft)};
 openDraft(all[0]);
}
async function request(path,payload){
 const headers={'Content-Type':'application/json'};
 if($('studioKey'))headers['X-API-Key']=$('studioKey').value;
 const r=await fetch('/api/studio'+path,{method:payload?'POST':'GET',headers,body:JSON.stringify(payload)});
 if(!r.ok){
  const err=await r.json().catch(()=>({}));
  throw Error(typeof err.detail==='string'?err.detail:'Could not complete request ('+r.status+').');
 }
 return r.json();
}
async function task(action){
 if(busy)return;
 busy=true;editor.readOnly=true;
 for(const el of document.querySelectorAll('#brief input,#brief select,#brief button,#library,#version'))el.disabled=true;
 try{await action()}catch(e){report(e.message)}finally{
  busy=false;editor.readOnly=false;
  for(const el of document.querySelectorAll('#brief input,#brief select,#brief button,#library'))el.disabled=false;
  if($('generate'))$('generate').disabled=!briefTopic.value||!$('briefModel').value;
  renderEditor();
 }
}
function loadLibrary(){
 if(!abandon())return;
 task(async()=>{savedDrafts=await request('');library()});
}
library();
if(online){
 if($('unlock'))$('unlock').onclick=loadLibrary;else loadLibrary();
 $('brief').onsubmit=e=>{
  e.preventDefault();if(!abandon())return;
  const payload={topic:briefTopic.value,format:formatField.value,model:$('briefModel').value,
                 product:$('briefProduct').value,tone:$('briefTone').value};
  task(async()=>{
   report('Generating a new draft…');
   const draft=await request('/generate',payload);
   savedDrafts.unshift(draft);library();report('Saved draft #'+draft.id+' for review.');
  });
 };
 $('version').onclick=()=>task(async()=>{
  const d=await request('/'+currentDraft.id+'/versions',{markdown:editor.value});
  savedDrafts=[d,...savedDrafts.filter(x=>x.id!==d.id)];library();report('Saved version #'+d.id);
 });
}else $('brief').onsubmit=e=>e.preventDefault();
$('downloadDraft').onclick=()=>{
 const link=elem('a');link.download='pilgrim-'+(currentDraft?.id||'weekly')+'.md';
 link.href=URL.createObjectURL(new Blob([fullText()],{type:'text/markdown;charset=utf-8'}));
 link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
$('copyDraft').onclick=async()=>{
 try{await navigator.clipboard.writeText(fullText());report('Copied Markdown.')}catch{report('Clipboard unavailable. Download the Markdown instead.')}
};
