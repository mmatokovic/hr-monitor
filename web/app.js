const $ = s => document.querySelector(s);
const [source, statusFilter, scheduleFilter] = document.querySelectorAll('select');
const notes = {
  letovi: 'Ponude iz Zagreba, Zadra i Splita. Datum označava objavu. Cijene su iz naslova i mogu uključivati smještaj. Provjeri dostupnost na izvoru.',
  poticaji: 'Pozivi FZOEU-a i mjere HZZ-a. Prikaz uključuje zatvorene pozive.',
  fus: 'Prvo vikend i termini nakon 15 h. „Za dogovor“ ostaje bez obavijesti. Zahtjevnost je procjena, datum približan. Provjeri termin i cijenu na portalu. eMajstor otvara popis projekata.',
  promet: 'Zatvaranja prometnica u Zagrebu. Poveznice otvaraju kartu. Vrijeme je lokalno, a podaci nisu ažurirani u stvarnom vremenu.',
  carina: 'Javne prodaje Carinske uprave. Rok i uvjete provjeri u pojedinom pozivu.'
};
const keys = Object.keys(notes), data = {}, buttons = {};
const fold = s => s.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replaceAll('đ','d');
const date = v => v.slice(0,10).split('-').reverse().join('.')+'.'+(v.length>10?' '+v.slice(11,16):'');
const el = (type,text) => {const e=document.createElement(type); e.textContent=text; return e;};
let selected = 'letovi';
function render(){
  const d=data[selected],terms=fold($('input').value).split(/\s+/);
  const items=$('#items');
  items.replaceChildren();
  if(!d){$('[role=status]').textContent='Izvor nije dostupan.';return;}
  const rows=d.items.filter(i=>(!source.value||source.value===i.source)&&
    (!statusFilter.value||statusFilter.value===i.status)&&
    (selected!=='fus'||!scheduleFilter.value||scheduleFilter.value===i.window)&&
    terms.every(t=>fold([i.source,i.title,i.status,i.detail].join(' ')).includes(t)));
  $('[role=status]').textContent=rows.length+' rezultata · Zadnja promjena '+date(d.changed);
  for(const i of rows){
    const row=el('article',''), body=el('div',''), link=el('a',i.title+' ↗'), badge=el('span',i.status);
    if(i.url.startsWith('https://')) link.href=i.url;
    if(i.status.includes('zatvoren')) badge.className='closed';
    body.append(el('small',i.source+(i.date?' · '+date(i.date):'')),link);
    if(i.detail) body.append(el('small',i.detail));
    row.append(body,badge); items.append(row);
  }
  if(!rows.length) items.append(el('article','Nema objava za odabrane filtre.'));
}
function choose(){
  selected=keys.includes(location.hash.slice(1))?location.hash.slice(1):keys[0];
  for(const key of keys) buttons[key].setAttribute('aria-pressed',String(key===selected));
  $('#note').textContent=notes[selected];
  $('#history').href='https://github.com/mmatokovic/hr-monitor/commits/main/data/'+selected+'.json';
  scheduleFilter.hidden=selected!=='fus';
  scheduleFilter.selectedIndex=0;
  $('input').value='';
  for(const [menu,field] of [[source,'source'],[statusFilter,'status']]){
    menu.length=1;
    for(const v of new Set((data[selected]?.items||[]).map(i=>i[field]))) menu.add(new Option(v,v));
    menu.selectedIndex=0;
  }
  render();
}
async function start(){
  await Promise.all(keys.map(async key=>{
    try{
      const r=await fetch((location.pathname.includes('/web/')?'../data/':'data/')+key+'.json');
      if(r.ok) data[key]=await r.json();
    }catch{ /* Isolate unavailable sources. */ }
  }));
  for(const key of keys){
    const b=el('button',data[key]?.name||key);
    b.append(el('b',data[key]?.items.length??'—')); b.onclick=()=>location.hash=key;
    $('nav').append(b);buttons[key]=b;
  }
  $('input').oninput=source.onchange=statusFilter.onchange=scheduleFilter.onchange=render;
  window.onhashchange=choose;choose();
}
start();
