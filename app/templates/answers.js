const answers=data.answers, unique=xs=>[...new Set(xs)];
const elem=(tag,text,cls)=>{
 const el=document.createElement(tag);
 if(text!=null)el.textContent=text;
 if(cls)el.className=cls;
 return el;
};
const aliases=new Map();
for(const [brand,names] of Object.entries(data.aliases))
 for(const name of names)aliases.set(name.toLowerCase(),brand);
const names=[...aliases.keys()].sort((a,b)=>b.length-a.length).map(s=>s.replace(/[.*+?^$()|[\]\\]/g,'\\$&'));
const mentions=new RegExp('(?<![a-z0-9])('+names.join('|')+')(?![a-z0-9])','gi');
function inline(parent,text){
 text.split('**').forEach((part,i)=>{
  const target=i%2?elem('strong'):parent;
  if(target!==parent)parent.append(target);
  for(const token of part.split(mentions)){
   const brand=aliases.get(token.toLowerCase());
   if(!brand){target.append(token);continue;}
   const mark=elem('mark',token,brand==='Pilgrim'?'pilgrim':'');
   mark.title=brand;target.append(mark);
  }
 });
}
function body(text){
 const box=elem('div',null,'answerBody');
 let table;
 for(const line of text.split('\n')){
  if(/^\s*\|.*\|\s*$/.test(line)){
   if(/^[\s|:-]+$/.test(line))continue;
   if(!table){
    const wrap=elem('div',null,'scroll');table=elem('table');wrap.append(table);box.append(wrap);
   }
   const tr=table.insertRow();
   for(const cell of line.trim().slice(1,-1).split('|')){
    const td=elem(table.rows.length===1?'th':'td');inline(td,cell.trim());tr.append(td);
   }
  }else{
   table=null;inline(box,line+'\n');
  }
 }
 return box;
}
function answerCard(row){
 const card=elem('section'),head=elem('div',null,'title'),copy=elem('button','Copy answer');
 const [provider,...modelName]=row.model.split(':');
 const title=elem('div');
 title.append(elem('h2',provider[0].toUpperCase()+provider.slice(1)),elem('small',modelName.join(':')));
 copy.onclick=async()=>{
  try{await navigator.clipboard.writeText(row.answer);copy.textContent='Copied';}
  catch{copy.textContent='Select text to copy';const range=document.createRange();range.selectNodeContents(card.querySelector('.answerBody'));getSelection().removeAllRanges();getSelection().addRange(range);}
 };
 head.append(title,copy);
 const chips=elem('div',null,'flex');
 chips.append(elem('span',row.intent,'tag'));
 for(const brand of row.brands)chips.append(elem('mark',brand,brand==='Pilgrim'?'pilgrim':''));
 if(!row.brands.length)chips.append(elem('small','No tracked brand'));
 card.append(head,chips,body(row.answer));
 const links=row.citations.filter(url=>/^https?:\/\//i.test(url));
 card.append(elem('small',links.length?'Cited URLs · '+links.length:'No citation URLs captured'));
 for(const url of links){
  const a=elem('a',url);a.href=url;a.target='_blank';a.rel='noopener noreferrer';card.append(a);
 }
 return card;
}
function options(id,values){
 for(const v of unique(values))$(id).add(new Option(v,v));
}
options('answerDate',answers.map(r=>r.date));
options('answerModel',answers.map(r=>r.model));
options('answerBrand',sov.brands);
options('answerIntent',answers.map(r=>r.intent));
let mode='all';
const own=r=>r.brands.includes('Pilgrim');
const gap=r=>r.brands.length>0&&!own(r);
function baseAnswers(){
 const term=$('answerSearch').value.trim().toLowerCase();
 return answers.filter(r=>r.date===$('answerDate').value&&
  (!$('answerModel').value||r.model===$('answerModel').value)&&
  (!$('answerBrand').value||r.brands.includes($('answerBrand').value))&&
  (!$('answerIntent').value||r.intent===$('answerIntent').value)&&
  (!term||(r.question+' '+r.answer).toLowerCase().includes(term)));
}
function filteredAnswers(){
 const tests={all:()=>true,own,gap,none:r=>!r.brands.length,links:r=>r.citations.length>0};
 return baseAnswers().filter(tests[mode]);
}
const picker=$('questionPicker');
function compare(){
 const rows=filteredAnswers().filter(r=>r.question===picker.value);
 $('answerCards').replaceChildren(...rows.map(answerCard));
 $('position').textContent=(picker.selectedIndex+1)+' / '+picker.length;
 $('prevQ').disabled=picker.selectedIndex<=0;
 $('nextQ').disabled=picker.selectedIndex>=picker.length-1;
}
function refreshAnswers(){
 const rows=filteredAnswers(),questions=unique(rows.map(r=>r.question)),previous=picker.value;
 const stats=[['Buyer questions',questions.length],['Matching answers',rows.length],['Pilgrim mentions',rows.filter(own).length],['Competitor only',rows.filter(gap).length]];
 $('answerStats').replaceChildren(...stats.map(([label,n])=>{
  const tile=elem('div',null,'card');tile.append(elem('small',label),elem('b',n));return tile;
 }));
 for(const b of $('modes').children)b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
 picker.replaceChildren();options('questionPicker',questions);
 if(questions.includes(previous))picker.value=previous;
 $('answerCount').textContent=rows.length+' matching answers across '+questions.length+' questions';
 $('comparison').hidden=!rows.length;$('noAnswers').hidden=!!rows.length;
 $('emptyAdvice').textContent=!answers.length?'No live answers have been recorded yet.':'Try a different filter or reset the view.';
 compare();
}
function resetAnswers(){
 for(const id of ['answerSearch','answerModel','answerIntent','answerBrand'])$(id).value='';
 $('answerDate').selectedIndex=0;mode='all';picker.replaceChildren();refreshAnswers();
}
$('clearAnswers').onclick=resetAnswers;
$('inspect').onclick=()=>{
 resetAnswers();$('answerModel').value=$('model').value;$('answerDate').value=$('day').value;
 refreshAnswers();location.hash='answers';
};
for(const b of $('modes').children)b.onclick=()=>{mode=b.dataset.mode;refreshAnswers()};
for(const id of ['answerDate','answerModel','answerSearch','answerBrand','answerIntent'])$(id).oninput=refreshAnswers;
$('prevQ').onclick=()=>{picker.selectedIndex--;compare()};
$('nextQ').onclick=()=>{picker.selectedIndex++;compare()};
picker.onchange=compare;
refreshAnswers();
