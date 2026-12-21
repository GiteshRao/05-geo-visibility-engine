const opportunityCards=[...document.querySelectorAll('.opportunity')];
function filterOpportunities(){
 const term=$('oppSearch').value.toLowerCase().trim();
 let count=0;
 opportunityCards.forEach((card,i)=>{
  const r=data.opportunities[i];
  card.hidden=!!(($('priority').value&&r.priority!==$('priority').value)||
   ($('oppFormat').value&&r.format!==$('oppFormat').value)||
   ![r.topic,...r.questions].join(' ').toLowerCase().includes(term));
  if(!card.hidden)count++;
 });
 $('oppCount').textContent=count+' of '+opportunityCards.length+' topics · Expand a row to review its evidence';
}
for(const id of ['oppSearch','priority','oppFormat'])$(id).oninput=filterOpportunities;
$('oppReset').onclick=()=>{
 for(const id of ['oppSearch','priority','oppFormat'])$(id).value='';
 filterOpportunities();
};
for(const btn of document.querySelectorAll('.openAnswer'))btn.onclick=()=>{
 resetAnswers();$('answerDate').value=btn.dataset.date;refreshAnswers();
 picker.value=btn.dataset.question;compare();location.hash='answers';
};
filterOpportunities();
