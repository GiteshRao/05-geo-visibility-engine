window.addEventListener('DOMContentLoaded',()=>{
 const button=$('run'), label=button.innerHTML;
 const notice=document.createElement('div');
 notice.setAttribute('role','status');
 notice.style.cssText='position:fixed;bottom:20px;right:20px;max-width:min(380px,85vw);z-index:9999;background:#173d39;color:white;padding:14px 20px;border-radius:14px;box-shadow:0 6px 24px #0002';
 notice.hidden=true;
 document.body.append(notice);
 function show(message,working=false){
  notice.hidden=false;
  notice.textContent=message;
  button.disabled=working;
  if(working){
   button.textContent='Running…';
   const bar=document.createElement('progress');
   bar.style.cssText='display:block;width:100%;height:6px;margin-top:8px;accent-color:#efc497';
   bar.setAttribute('aria-label',message);
   notice.append(bar);
  }else{
   button.innerHTML=label;
   const close=document.createElement('button');
   close.textContent='×';
   close.setAttribute('aria-label','Dismiss');
   close.style.cssText='margin-left:10px;padding:2px 8px';
   close.onclick=()=>notice.hidden=true;
   notice.append(close);
  }
 }
 const jobKey='geo.activeRun', summaryKey='geo.runSummary';
 async function follow(id,failures=0){
  try{
   const response=await fetch('/run/'+encodeURIComponent(id),{cache:'no-store',signal:AbortSignal.timeout(15000)});
   if(response.status===404){
    sessionStorage.removeItem(jobKey);
    return show('Run status expired. Check Monitoring before running again.');
   }
   if(!response.ok)throw Error();
   const job=await response.json();
   if(job.status==='running'){
    show(job.stage+'…',true);
    return setTimeout(()=>follow(id),3000);
   }
   sessionStorage.removeItem(jobKey);
   if(job.status!=='done')return show(job.stage);
   let summary='Complete · '+job.fresh+' of '+job.expected+' fresh answers · '+job.retained+' retained.';
   if(job.warning)summary+=' Some sources could not refresh.';
   show(summary);
   if(dirty()||busy)return show(summary+' Save your edits and refresh to see results.');
   sessionStorage.setItem(summaryKey,summary);
   location.reload();
  }catch{
   if(failures>=4)return show('Connection lost. Refresh to resume checking this run.');
   show('Reconnecting to the pipeline…',true);
   setTimeout(()=>follow(id,failures+1),5000);
  }
 }
 button.onclick=async()=>{
  const active=sessionStorage.getItem(jobKey);
  if(active)return follow(active);
  const headers={};
  if(data.studio.protected){
   const key=$('studioKey')?.value.trim();
   if(!key){
    location.hash='drafts';
    $('studioKey')?.focus();
    return show('Enter the owner service key in Content Studio, then select Run pipeline again.');
   }
   headers['X-API-Key']=key;
  }
  if(!confirm('Run all collectors and AI measurements? This uses API credits and updates today’s measurements and drafts.'))return;
  show('Starting pipeline…',true);
  try{
   const response=await fetch('/run?background=true',{method:'POST',headers,signal:AbortSignal.timeout(30000)});
   if(!response.ok)return show(response.status===409?'Another pipeline is running.':response.status===401?'Check the owner service key.':'Could not start · HTTP '+response.status);
   const {id}=await response.json();
   sessionStorage.setItem(jobKey,id);
   follow(id);
  }catch{show('Start could not be confirmed. Check Monitoring before retrying.')}
 };
 const summary=sessionStorage.getItem(summaryKey);
 if(summary){sessionStorage.removeItem(summaryKey);show(summary)}
 const active=sessionStorage.getItem(jobKey);
 if(active)follow(active);
});
