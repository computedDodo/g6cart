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
