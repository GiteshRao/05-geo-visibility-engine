(()=>{
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const progress=$('readingProgress'),art=document.querySelector('.art');
 let frame=0;
 function scrollEffects(){
  frame=0;
  const y=Math.max(0,scrollY),height=document.documentElement.scrollHeight-innerHeight;
  progress.style.transform='scaleX('+(height>0?Math.min(1,y/height):0)+')';
  if(art)art.style.setProperty('--drift', (reduced.matches?0:Math.min(y*.12,38))+'px');
 }
 function schedule(){if(!frame)frame=requestAnimationFrame(scrollEffects)}
 addEventListener('scroll',schedule,{passive:true});
 addEventListener('resize',schedule);
 if('ResizeObserver' in window)new ResizeObserver(schedule).observe(document.body);
 const reveal='section,.card,.opportunity,.workItem,.hero,.ring,.track div';
 const seen=new WeakSet();
 const observer='IntersectionObserver' in window?new IntersectionObserver(entries=>{
  let order=0;
  for(const entry of entries){
   if(!entry.isIntersecting)continue;
   const el=entry.target;
   observer.unobserve(el);seen.add(el);
   if(reduced.matches||!el.animate)continue;
   const bar=el.matches('.track div'),ring=el.matches('.ring');
   const start=bar?'scaleX(0)':ring?'rotate(-38deg) scale(.85)':'translateY(16px)';
   el.animate([{opacity:bar?1:.15,transform:start,transformOrigin:bar?'left':'center'},
    {opacity:1,transform:'none',transformOrigin:bar?'left':'center'}],
    {duration:bar||ring?760:460,delay:Math.min(order++,6)*48,easing:'cubic-bezier(.2,.75,.25,1)',fill:'backwards'});
  }
 },{rootMargin:'0px 0px -10px 0px'}):null;
 function scan(root){
  if(!observer||!root?.querySelectorAll)return;
  if(root.matches(reveal)&&!seen.has(root))observer.observe(root);
  for(const el of root.querySelectorAll(reveal))if(!seen.has(el))observer.observe(el);
 }
 function enter(){
  const active=document.querySelector('nav a.active');
  if(active&&innerWidth<=960)active.parentElement.scrollLeft=active.offsetLeft-22;
  const page=document.querySelector('.page:not([hidden])');
  if(page&&page.animate&&!reduced.matches)page.animate([{opacity:.6},{opacity:1}],{duration:240});
  scan(page);schedule();
 }
 new MutationObserver(changes=>{
  for(const c of changes)for(const el of c.addedNodes)if(el.nodeType===1&&!el.closest('[hidden]'))scan(el);
 }).observe(document.querySelector('main'),{childList:true,subtree:true});
 addEventListener('hashchange',enter);
 reduced.addEventListener('change',()=>{if(reduced.matches)document.getAnimations().forEach(a=>a.cancel());schedule()});
 enter();
})();
