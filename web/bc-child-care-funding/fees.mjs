import {split} from './model.mjs';
const el=id=>document.getElementById(id);
const data=JSON.parse(el('rates').textContent);
const currency=new Intl.NumberFormat('en-CA',{style:'currency',currency:'CAD',minimumFractionDigits:0});
const money=cents=>currency.format(cents/100);
const show=(id,value)=>{el(id).textContent=value};
const {regions,caps}=data;
const region=el('region'),kind=el('kind'),age=el('age'),fee=el('fee'),count=el('count');
for(const name of Object.keys(regions))region.add(new Option(name,name));
data.ages.forEach((label,i)=>age.add(new Option(label,i)));
const requested=new URLSearchParams(location.search).get('region');
if(Object.hasOwn(regions,requested))region.value=requested;
fee.min=data.floor;
function receipt(){
  const cents=Math.round(fee.valueAsNumber*100);
  const n=count.valueAsNumber,cap=caps[kind.value][age.value]*100;
  const q=fee.validity.valid && count.validity.valid && split(cents,n,cap,data.floor*100);
  el('result').hidden=!q;
  show('error',q?'':('Use a fee of at least '+money(data.floor*100)+' with up to two decimals and a whole count from 1 to 100,000.'));
  show('quick',q?money(q.program)+' from the program + '+money(q.families)+' from families · See split ↓':'Check the fee and child count ↓');
  show('caption',region.value+' · '+kind.value+' care · One month');
  if(!q)return;
  show('total',money(q.total));
  show('equation',n.toLocaleString('en-CA')+' × '+money(cents)+' before reduction');
  show('public',money(q.program));
  show('parents',money(q.families));
  el('publicBar').style.width=(100*q.program/q.total)+'%';
  show('each','The program covers '+money(q.reduction)+' and the family covers '+money(q.due)+'.');
  show('floor',q.reduction<cap?'The '+money(data.floor*100)+' floor limits the reduction here. The category maximum is '+money(cap)+'.':'This fee leaves room for the full '+money(cap)+' monthly reduction.');
}
function change(custom){
  const type=kind.value,i=age.value;
  const [median,entry,increase]=regions[region.value][type][i];
  fee.value=custom??median;
  receipt();
  show('limit',region.value+' · Regional median '+money(median*100)+'. The usual annual limit adds up to '+money(increase*100)+' to a monthly fee, subject to approval. The entry benchmark is '+money(entry*100)+'. See the rules below.');
  show('comparison',data.ages[i]+' · '+type+' care. Each bar splits the region’s published median under the same assumptions.');
  const rows=Object.entries(regions).map(([name,row])=>[name,row[type][i][0]*100]).sort((a,b)=>b[1]-a[1]);
  const chart=el('chart');
  chart.replaceChildren();
  for(const [name,value] of rows){
    const q=split(value,1,caps[type][i]*100,data.floor*100);
    const button=document.createElement('button'),track=document.createElement('span');
    button.type='button';
    button.textContent=name+' · '+money(q.reduction)+' + '+money(q.due)+' = '+money(value);
    track.className='bar';
    track.style.width=(100*value/rows[0][1])+'%';
    const payment=document.createElement('i');
    payment.style.width=(100*q.reduction/value)+'%';
    track.append(payment);
    button.append(track);
    button.onclick=()=>{region.value=name;change();el('receipt').focus();el('receipt').scrollIntoView({block:'center'})};
    chart.append(button);
  }
}
for(const input of [region,kind,age])input.onchange=()=>change();
for(const input of [fee,count])input.oninput=receipt;
for(const button of document.querySelectorAll('[data-demo]'))button.onclick=()=>{
  const demo=button.dataset.demo;
  region.value=demo==='floor'?'Fraser Valley':demo;
  kind.value='Group';age.value='0';count.value=demo==='floor'?1:12;
  change(demo==='floor'?950:undefined);
};
change();
el('lab').hidden=false;
