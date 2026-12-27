const byId = id => document.getElementById(id);
function get(key){try{return localStorage.getItem('g6cart-'+key)}catch{return null}}
function save(key,value){try{localStorage.setItem('g6cart-'+key,value)}catch{}}
function theme(dark){
  document.documentElement.classList.toggle('dark',dark);
  document.querySelectorAll('.theme').forEach(b=>b.setAttribute('aria-pressed',String(dark)));
}
theme(get('theme')==='dark');
document.querySelectorAll('.theme').forEach(b=>b.onclick=()=>{
  const dark=!document.documentElement.classList.contains('dark');
  theme(dark);save('theme',dark?'dark':'light');
});
const drawer=byId('drawer'),toggle=byId('toggle');
if(drawer){
  toggle.onclick=()=>{drawer.showModal();toggle.setAttribute('aria-expanded','true')};
  byId('close').onclick=()=>drawer.close();
  drawer.onclick=e=>{if(e.clientX>drawer.getBoundingClientRect().right)drawer.close()};
  drawer.onclose=()=>{toggle.setAttribute('aria-expanded','false');toggle.focus()};
  window.addEventListener('pageshow',()=>drawer.close());
}
const layout=byId('layout');
if(layout){
  function view(list){
    byId('tiles').classList.toggle('list',list);
    layout.querySelector('span').textContent=list?'Grid view':'List view';
    layout.querySelector('use').setAttribute('href','/static/icons.svg#'+(list?'grid':'list'));
  }
  view(get('layout')==='list');
  layout.onclick=()=>{const list=!byId('tiles').classList.contains('list');view(list);save('layout',list?'list':'grid')};
}
if(byId('rule')){
  const rule=byId('rule'),amount=document.querySelector('[name=amount]');
  function estimate(){
    const fixed=rule.value==='default';
    amount.disabled=fixed;
    amount.required=!fixed;
    const cost=Number(byId('source').selectedOptions[0].dataset.cost);
    const value=Number(fixed?rule.selectedOptions[0].dataset.rate:amount.value);
    const sale=rule.value==='override'?value:rule.value==='fixed'?cost+value:cost*(1+value/100);
    byId('estimate').textContent=(!fixed&&!amount.value)?'Enter a value to preview the price.':'Estimated selling price · ₦'+sale.toFixed(2);
  }
  rule.form.addEventListener('input',estimate);
  estimate();
}
if(byId('upload')){
  const input=byId('upload'),output=byId('photo'),note=byId('photoStatus');
  input.onchange=async()=>{
    output.value='';
    const file=input.files[0];
    if(!file)return;
    input.disabled=true;
    input.form.querySelector('button').disabled=true;
    try{
      const image=await createImageBitmap(file);
      const side=Math.min(image.width,image.height);
      const canvas=document.createElement('canvas');
      canvas.width=canvas.height=128;
      const ctx=canvas.getContext('2d');
      ctx.fillStyle='white';ctx.fillRect(0,0,128,128);
      ctx.drawImage(image,(image.width-side)/2,(image.height-side)/2,side,side,0,0,128,128);
      image.close();
      const rgba=ctx.getImageData(0,0,128,128).data;
      let rgb='';
      for(let i=0;i<rgba.length;i+=4)rgb+=String.fromCharCode(rgba[i],rgba[i+1],rgba[i+2]);
      output.value=btoa(rgb);
      note.textContent='Square thumbnail ready.';
    }catch{
      input.value='';
      note.textContent='Could not read this photo. Choose a different one.';
    }finally{
      input.disabled=false;
      input.form.querySelector('button').disabled=false;
    }
  };
}

// Action notifications stay visible until explicitly dismissed.
const feedback = byId('feedback');
if(feedback){
  const styles={
    success:['good','All done','Done'],
    registered:['good','Registration successful','Done'],
    pending:['wait','Account under review','Got it'],
    rejected:['danger','Registration declined','Close'],
    suspended:['danger','Account suspended','Close'],
    error:['danger','Please try again','Retry'],
    invalid:['danger','Check your details','Retry'],
    failure:['danger','Request interrupted','Close']
  };
  const queue=[];
  let focusAfter=null;
  function showNext(){
    if(feedback.open || !queue.length)return;
    const {kind,text,field}=queue.shift();
    const [tone,title,action]=styles[kind]||styles.error;
    feedback.dataset.tone=tone;
    byId('feedback-title').textContent=title;
    byId('feedback-text').textContent=text;
    byId('feedback-action').textContent=action;
    focusAfter=field;
    feedback.showModal();
    feedback.scrollTop=0;
  }
  function notify(kind,text,field=null){
    queue.push({kind,text,field});
    showNext();
  }
  feedback.addEventListener('click',e=>{
    const retry=e.target.closest('#feedback-action') && byId('feedback-action').textContent==='Retry';
    if(!retry)focusAfter=null;
    feedback.close();
  });
  feedback.addEventListener('cancel',()=>{focusAfter=null});
  feedback.addEventListener('close',()=>{
    if(focusAfter){
      const detail=focusAfter.closest('details');
      if(detail)detail.open=true;
      focusAfter.focus();
    }
    focusAfter=null;
    showNext();
  });
  for(const node of byId('feedback-data').children){
    const kind=node.dataset.kind;
    const field=kind==='error'?document.querySelector('main input[name=reason],main input[name=email],main input:not([type=hidden])'):null;
    notify(kind,node.textContent,field);
  }
  document.addEventListener('invalid',e=>{
    e.preventDefault();
    if(feedback.open)return;
    const el=e.target;
    const label=el.labels?.[0]?.firstChild?.textContent.trim()||el.placeholder||'Required field';
    notify('invalid',label+'\n'+el.validationMessage,el);
  },true);
  if(byId('upload')){
    new MutationObserver(()=>{
      const msg=byId('photoStatus').textContent;
      if(msg.startsWith('Could not'))notify('error',msg,byId('upload'));
    }).observe(byId('photoStatus'),{childList:true});
  }
}

const checkout=byId('checkout');
if(checkout){
  function totals(){
    const delivery=checkout.elements.method?.value==='delivery';
    const fee=delivery?Math.round(Number(checkout.dataset.fee)*100):0;
    const cents=Math.round(Number(checkout.dataset.subtotal)*100);
    byId('delivery-cost').textContent='₦'+(fee/100).toFixed(2);
    byId('grand-total').textContent='₦'+((fee+cents)/100).toFixed(2);
    if(byId('location')){
      byId('location').hidden=!delivery;
      byId('location').querySelectorAll('input').forEach(el=>el.required=delivery);
    }
  }
  checkout.addEventListener('change',totals);
  window.addEventListener('pageshow',totals);
  totals();
}
const timing=document.querySelector('.timing');
if(timing){
  const start=Date.now(),server=Date.parse(timing.dataset.now);
  const target=Date.parse(timing.dataset.cutoff||timing.dataset.next);
  const end=Date.parse(timing.dataset.end);
  function count(){
    if(!Number.isFinite(target))return;
    const now=server+Date.now()-start;
    const remaining=Math.ceil((target-now)/1000);
    if(remaining<=0){
      if(byId('place'))byId('place').disabled=true;
      byId('countdown').textContent=now<end?'Checkout closed':'Refresh to update';
      if(now<end)timing.querySelector('strong').textContent='Finalization buffer';
      else timing.querySelector('strong').textContent='Schedule changed';
      return;
    }
    byId('countdown').textContent=[Math.floor(remaining/3600),Math.floor(remaining/60)%60,remaining%60].map(n=>String(n).padStart(2,'0')).join(':');
  }
  count();setInterval(count,1000);
}
