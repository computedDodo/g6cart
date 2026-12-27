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
