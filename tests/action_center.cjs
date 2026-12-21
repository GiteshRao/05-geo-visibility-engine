// Run after python -m scripts.dashboard_snapshot
const fs=require('node:fs'),assert=require('node:assert/strict');
const script=fs.readFileSync('output/dashboard.html','utf8').split('<script>')[1].split('</script>')[0];
new Function(script);
const data=JSON.parse(script.split('const data=')[1].split(', $=id')[0]);
const elem=(tag,text)=>({tag,text,value:'',children:[],append(...xs){this.children.push(...xs)},
 replaceChildren(...xs){this.children=xs},add(){},setAttribute(){}});
const nodes={},$=id=>nodes[id]??=elem(id),Option=class{},sourceLink=elem;
const saved={},localStorage={getItem:k=>saved[k],setItem:(k,v)=>saved[k]=v};
const nav=[{hash:'#monitor',childNodes:[{},{}]}],online=false;
const options=()=>{};
const code=script.slice(script.indexOf('function refreshPublished('));
function load(){
 return eval(code+'\n;({actionExport,buildWork})');
}
const {actionExport,buildWork}=load();
const rows=actionExport();
assert.equal(rows.length,data.opportunities.length);
console.log(rows.length,'actions,',rows.filter(r=>r.page).length,'pages,',rows.filter(r=>r.assisted_answers).length,'with assisted data');
if(rows.length){
 const select=$('workList').children[0].children.at(-1).children[0];
 select.value='In progress';select.onchange();
 $('workStage').value='In progress';
 assert.equal(load().actionExport().length,1);
 $('workReset').onclick();
 assert.equal(actionExport().length,rows.length);
 const o=data.opportunities[0],record={question:o.questions[0],model:'a',brands:[],date:'2000-01-01'};
 const answers=[record,{...record,date:o.run_date,brands:['Pilgrim']},{...record,model:'b',date:o.run_date}];
 assert.match(buildWork({...data,answers})[0].trend,/0 → 1 across 1 identical/);
 assert.equal(buildWork({...data,opportunities:[]}).length,0);
}
