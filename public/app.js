
'use strict'
const $=q=>document.querySelector(q), main=$('#main')
const labels={ib:'Interactive Brokers',tr:'Trade Republic',pea:'PEA BoursoBank',bourso:'Compte BoursoBank',lcl:'Compte de dépôts',a:'Livret A',youth:'Livret Jeune',life:'LCL Vie',loan:'Prêt étudiant LCL'}
const codes={ib:'IB',tr:'TR',pea:'B+',bourso:'B+'}, colors=['#1b7659','#88b598','#e3ac5e','#758cbe']
const icons={eye:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0',hide:'M3 3l18 18M10 5q7-1 12 7l-3 4m-3 2Q8 22 2 12l3-4m5 2a3 3 0 0 0 4 4',sync:'M3 11a9 9 0 0 1 15-6l3 3m0-5v5h-5m5 5a9 9 0 0 1-15 6l-3-3m0 5v-5h5',arrow:'M5 12h14m-6-6 6 6-6 6',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',up:'M5 19 19 5M6 5h13v13',down:'M5 5l14 14M6 19h13V6',lock:'M6 10V8a6 6 0 0 1 12 0v2M4 10h16v11H4zM12 14v3'}
const icon=(key,s=18)=>`<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[key]}"/></svg>`
const esc=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c])
let journalView='fills',data,accounts={},rows=[],groups=[],hidden=localStorage.getItem('mask')==='yes',period=180,mode='nav',filter='all',search='',sort='value',sign=-1,noticeTimer,chartPoints=[],busy=false
const num=(n,d=2)=>Number(n).toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d})
const money=(n,c='EUR')=>n==null?'—':hidden?'••••':num(n)+(c==='USD'?' $':' €')
const pct=(n,d=1)=>(n>0?'+':'')+num(n,d)+' %'
const cls=n=>n>0?'gain':n<0?'loss':''
const euro=k=>accounts[k]?accounts[k].total/accounts[k].fx:0
const sum=ks=>ks.reduce((n,k)=>n+euro(k),0)
const day=(d,year=false)=>new Date(d+'T12:00:00').toLocaleDateString('fr-FR',{day:'numeric',month:'short',...(year?{year:'numeric'}:{})})
const time=t=>new Date(t*1000).toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Paris'})
const stamp=s=>s?`${day(s.date)} · ${time(s.at)}`:'En attente'
const tile=k=>`<span class="tile ${k}">${codes[k]||'LCL'}</span>`
const tab=(items,current,kind)=>`<div class="tab ${kind}">${items.map(([v,t])=>`<button data-${kind}="${v}" class="${v==current?'on':''}" aria-pressed="${v==current}">${t}</button>`).join('')}</div>`
const line=(key,val)=>`<div class="line"><span>${key}</span><b>${val}</b></div>`
const link=(text,hash)=>`<a class="more" href="#${hash}">${text} ${icon('arrow',15)}</a>`
const msg=text=>{clearTimeout(noticeTimer);$('#toast').textContent=text;$('#toast').hidden=false;noticeTimer=setTimeout(()=>$('#toast').hidden=true,4800)}
let displayNames={}

let scopeChoice='',scopeUnit='EUR',carry=[]
const allNames={...labels}
const scopes={held:'Titres · relevés réels',held_pea:'Titres PEA · relevés',held_tr:'Titres TR · relevés',net:'Tous les comptes · net',gross:'Tous les avoirs · brut',invested:'Portefeuilles et espèces',bank:'Comptes courants et livrets'}
const definitions=[
 ['Interactive Brokers',['ib'],'Compte-titres · USD'],
 ['BoursoBank',['pea','bourso'],'PEA et compte courant'],
 ['LCL',['lcl','a','youth','life'],'Dépôt, livrets et assurance-vie'],
 ['Trade Republic',['tr'],'Titres et espèces']
]
function derive(){
  displayNames=data.labels||{}
  accounts=data.accounts
  for(const key of Object.keys(allNames)){
    if(data.enabled.includes(key))labels[key]=allNames[key]
    else delete labels[key]
  }
  groups=definitions.map(([name,all,desc],i)=>{
    const keys=all.filter(k=>data.enabled.includes(k))
    const part=keys.length===all.length?desc:keys.map(k=>labels[k]).join(' · ')
    return {name,keys,desc:part,amount:sum(keys),color:colors[i],s:keys.map(k=>accounts[k]).filter(Boolean).sort((a,b)=>a.at-b.at)[0]}
  }).filter(g=>g.keys.length)
  rows=Object.values(accounts).flatMap(a=>a.rows.map(r=>{
    const ticker=a.key==='ib'?r.name:a.key==='tr'?data.trMap?.[r.name]?.[0]:data.map[r.isin]
    const reference=data.quotes[ticker]
    const direct=a.key==='ib'?data.ibPrices?.[r.name]:null
    const usable=direct&&data.now-direct.time<5*86400
    const quote=usable&&(!reference||direct.time>=reference.time)?direct:reference
    const srcCurrency=quote?.currency
    const fx=srcCurrency==='USD'?data.quotes['EURUSD=X']?.price:1
    const value=r.value/a.fx
    const refreshed=!!(quote&&fx&&r.qty!=null)
    return {...r,account:a.key,title:displayNames[r.isin]||displayNames[r.name]||r.name,unit:a.currency,value,original:r.value,
      pnl:r.pnl==null?null:r.pnl/a.fx,quote,direct,refreshed,ticker,estimate:refreshed?r.qty*quote.price/fx:value}
  }))
}
function liquidityCard(){
  const cash=data.liquid
  const lines=[['Comptes courants',cash.checking,['bourso','lcl']],['Livrets',cash.savings,['a','youth']],['Espèces des courtiers',cash.broker,['ib','pea','tr']]]
  return `<section class="card liquidity"><div class="split tabletop"><h2>Cash et livrets</h2><button class="more" data-info="cash">Voir le détail ${icon('arrow',15)}</button></div>
  <div class="cash-blocks"><div><small>En banque, hors portefeuilles</small><strong>${money(cash.bank)}</strong></div>${lines.filter(l=>l[2].some(k=>k in accounts)).map(([label,v])=>`<div><small>${label}</small><strong>${money(v)}</strong></div>`).join('')}</div>
  <p class="sub">Total avec les espèces des courtiers <b>${money(cash.total)}</b> · Hors assurance-vie. Les espèces d’un PEA ou d’un courtier ne sont pas forcément retirables immédiatement.</p></section>`
}
function cashDetail(){
  const keys=['bourso','lcl','a','youth','ib','pea','tr'].filter(k=>k in accounts)
  const detail=keys.map(k=>line(labels[k]+(['ib','pea','tr'].includes(k)?' · espèces':''),money(accounts[k].cash==null?null:accounts[k].cash/accounts[k].fx))).join('')
  return detail+line('En banque et sur livrets',money(data.liquid.bank))+line('Total avec espèces des courtiers',money(data.liquid.total))+'<p>Ces montants sont déjà inclus dans les avoirs bruts.</p>'
}
function chart(){
  const available={...scopes,...labels}
  const keys=Object.keys(available).filter(k=>data.tracks[k]?.length||(k==='ib'&&data.history.length))
  if(!scopeChoice||!keys.includes(scopeChoice))scopeChoice=data.history.length&&keys.includes('ib')?'ib':keys[0]
  if(!keys.length){chartPoints=[];return `<section class="card chart"><h2>Évolution</h2><p class="notice">En attente du premier relevé.</p>${link('Voir les connexions','sources')}</section>`}
  const ib=scopeChoice==='ib'&&data.history.length
  if(!ib&&mode==='ret')mode='nav'
  const all=ib?data.history:data.tracks[scopeChoice]
  scopeUnit=ib?'USD':'EUR'
  const endDay=new Date(all.at(-1)[0])
  const cutoffDay=new Date(endDay)
  if(period===7)cutoffDay.setUTCDate(endDay.getUTCDate()-7)
  else {
    cutoffDay.setUTCDate(1)
    cutoffDay.setUTCMonth(endDay.getUTCMonth()-({30:1,90:3,180:6,365:12}[period]))
    const monthEnd=new Date(Date.UTC(cutoffDay.getUTCFullYear(),cutoffDay.getUTCMonth()+1,0))
    cutoffDay.setUTCDate(Math.min(endDay.getUTCDate(),monthEnd.getUTCDate()))
  }
  const i=ib?Math.max(0,all.findLastIndex(r=>Date.parse(r[0])<=cutoffDay)):Math.max(0,all.findIndex(r=>Date.parse(r[0])>=cutoffDay))
  const base=all[i]?.[2]
  if(mode==='ret'&&(base==null||base===-1))mode='nav'
  const displayed=all.slice(i).filter(r=>mode!=='ret'||r[2]!=null)
  carry=displayed.map(r=>!ib&&r[2]?r[2]:0)
  chartPoints=displayed.map(r=>[r[0],mode!=='ret'?r[1]:((1+r[2])/(1+base)-1)*100])
  const latest=chartPoints.at(-1),start=chartPoints[0],diff=latest[1]-start[1],one=chartPoints.length===1
  const dateRange=(one?'':day(start[0],start[0].slice(0,4)!==latest[0].slice(0,4))+' – ')+day(latest[0],true)
  const help=scopeChoice.startsWith('held')?'Relevés disponibles · titres seuls, apports et retraits inclus':ib?(mode==='ret'?'Rendement pondéré dans le temps':'Valeur du compte, apports et retraits inclus'):carry.some(Boolean)?'Certains soldes sont reportés du dernier relevé connu.':'Valeurs des comptes à la dernière lecture du jour'
  return `<section class="card chart"><div class="split chart-top"><h2>Évolution</h2><select id="scope" aria-label="Périmètre du graphique">${keys.map(k=>`<option value="${k}" ${k===scopeChoice?'selected':''}>${available[k]}</option>`).join('')}</select></div>
  <div class="split"><div><div class="flex"><div class="chartval">${mode!=='ret'?money(latest[1],scopeUnit):pct(latest[1],2)}</div>${!one&&mode!=='ret'&&!hidden?`<span class="chip ${diff<0?'neg':'pos'}" style="margin-top:12px">${diff>0?'+':''}${money(diff,scopeUnit)}</span>`:''}</div>
  <div class="meta">${ib?'IBKR · PortfolioAnalyst · ':''}${dateRange}</div></div>${ib?tab([['nav','Valeur'],['ret','Perf.']],mode,'mode'):''}</div>
  ${one?`<div class="first-day"><div class="baseline"><i></i><span>${day(latest[0])}</span></div><div><h3>Premier point enregistré</h3><p class="sub">La courbe apparaîtra au deuxième jour de données.</p>${scopeChoice!=='ib'&&labels.ib&&data.history.length?'<button class="more" data-graph="ib">Explorer l’historique IBKR →</button>':''}</div></div>`:
  `<div class="plot"><canvas aria-label="Historique · ${available[scopeChoice]}" role="img"></canvas><div class="tip" hidden></div></div>`}
  <div class="split"><span class="sub">${help}</span>${tab([[7,'7 J'],[30,'1 M'],[90,'3 M'],[180,'6 M'],[365,'1 A']],period,'period')}</div></section>`
}
function marketCard(){
  const selected=['ib','pea','tr'].filter(k=>accounts[k])
  const by=selected.map(k=>{
    const items=rows.filter(r=>r.account===k)
    const value=items.reduce((tot,r)=>tot+r.estimate,0)
    return {k,items,value,n:items.filter(r=>r.refreshed).length}
  })
  if(!by.length)return ''
  const total=by.reduce((s,b)=>s+b.value,0)
  const delta=total-rows.reduce((s,r)=>s+r.value,0)
  const quoted=rows.filter(r=>r.refreshed)
  const times=quoted.map(r=>r.quote.time)
  if(quoted.some(r=>r.quote.currency==='USD'))times.push(data.quotes['EURUSD=X'].time)
  const oldest=Math.min(...times)
  return `<section class="card indicative"><div class="split tabletop"><div><h2>Valorisation indicative</h2><p class="sub">Titres hors espèces · ${quoted.length} sur ${rows.length} réévalués</p></div><div class="right"><strong>${money(total)}</strong> <span class="${cls(delta)}">${delta>0&&!hidden?'+':''}${money(delta)}</span></div></div>
    <div class="market-split">${by.map(({k,items,value,n})=>`<button data-info="${k}" class="estimate"><small>${labels[k]}</small><b>${money(value)}</b><small>${n} / ${items.length} cours · ${items.some(r=>r.refreshed&&r.quote.provider==='IBKR')?'IBKR'+(items.some(r=>r.refreshed&&r.quote.provider!=='IBKR')?' et Yahoo':''):n?'Yahoo Finance':'Dernier relevé'}</small></button>`).join('')}</div>
    <p class="sub">Écart avec les titres aux valeurs de compte. ${times.length?`Cours le plus ancien du ${day(parisDay(oldest))} à ${time(oldest)}.`:''} ${quoted.length<rows.length?'Les lignes sans quantité ou cotation fiable restent à leur dernière valeur de compte.':''} Prix potentiellement différés. Le patrimoine net conserve les valorisations des établissements.</p></section>`
}


function assetCard(){
  const total=rows.reduce((n,r)=>n+r.value,0)
  const estimate=rows.reduce((n,r)=>n+r.estimate,0)
  return `<section class="card net"><div class="split"><h2>Valeur des titres</h2><a href="#comptes" class="chip">Patrimoine ${icon('up',12)}</a></div>
  <div class="big">${money(total)}</div><p style="color:#d5e6db;margin-bottom:16px">${rows.length} lignes · hors espèces</p>
  ${['ib','pea','tr'].filter(k=>accounts[k]).map(k=>`<button style="width:100%;border-top:1px solid #ffffff30;padding:12px 0" class="split" data-info="${k}"><span>${labels[k]}</span><b>${money(rows.filter(r=>r.account===k).reduce((s,r)=>s+r.value,0))}</b></button>`).join('')}
  <div class="split" style="color:#bcf47c;margin-top:12px">Estimation de marché <b>${money(estimate)}</b></div></section>`
}

function headline(brut,debt){
  const net=brut-debt
  return `<section class="card net"><svg class="curve" viewBox="0 0 400 240" preserveAspectRatio="none" aria-hidden="true">${Array.from({length:29},(_,i)=>`<path d="M${-10+i*7} 280 C 320 ${190+i*4},${120+i*7} ${88-i*3},445 ${-80+i*7}" fill="none" stroke="#baf898" stroke-width=".85"/>`).join('')}</svg>
    <div class="split"><h2>Patrimoine net${Object.keys(accounts).length<data.enabled.length?' partiel':''}</h2><button class="chip" data-info="net">Voir le calcul ${icon('up',13)}</button></div>
    <div class="big">${hidden?'••••••':num(net)+' <em>€</em>'}</div>
    <div class="stats"><div><small>${icon('up',14)} Avoirs bruts</small><strong>${money(brut)}</strong></div><div><small>${icon('down',14)} Capital restant dû</small><strong>${money(accounts.loan?debt:labels.loan?null:0)}</strong></div></div></section>`
}
function allocation(brut){
  let edge=0
  return `<section class="card breakdown"><div class="split"><h2>Répartition des avoirs</h2><span class="sub">Brut</span></div>
    <div class="allocation"><div class="circle"><svg viewBox="0 0 120 120" aria-hidden="true">${groups.map(g=>{const amount=brut>0?100*g.amount/brut:0,offset=edge;edge+=amount;return `<circle cx="60" cy="60" r="52" pathLength="100" fill="none" stroke="${g.color}" stroke-width="13" stroke-dasharray="${Math.max(0,amount-.7)} 100" stroke-dashoffset="${-offset}"/>`}).join('')}</svg><div class="center"><b>${groups.filter(g=>g.s).length}</b>établissements</div></div>
    <div>${groups.map(g=>`<button class="legend" data-group="${groups.indexOf(g)}"><i class="dot" style="background:${g.color}"></i>${g.name}<b>${g.s&&brut?num(100*g.amount/brut,1)+' %':'—'}</b></button>`).join('')}</div></div></section>`
}
function draw(pointer){
  const c=$('canvas');if(!c||!chartPoints.length)return
  const w=c.clientWidth,h=c.clientHeight,scale=window.devicePixelRatio||1
  c.width=w*scale;c.height=h*scale
  const ctx=c.getContext('2d');ctx.scale(scale,scale)
  const adj=mode==='nav'?74:52,end=w-adj,bottom=h-27
  const pts=chartPoints,values=pts.map(r=>r[1])
  const min=Math.min(...values),max=Math.max(...values),gap=(max-min||1)*.09
  const y=v=>9+(max+gap-v)/(max-min+2*gap)*(bottom-9)
  const x=i=>5+(end-10)*(Date.parse(pts[i][0])-Date.parse(pts[0][0]))/(Date.parse(pts.at(-1)[0])-Date.parse(pts[0][0])||1)
  ctx.font='11px Segoe UI, sans-serif';ctx.fillStyle='#637670';ctx.strokeStyle='#e3eae5';ctx.textAlign='right'
  for(let n=0;n<(max===min?1:4);n++){
    const v=max-(max-min)*n/3,py=y(v)
    ctx.beginPath();ctx.setLineDash([4,4]);ctx.moveTo(0,py);ctx.lineTo(end,py);ctx.stroke()
    ctx.fillText(mode!=='ret'?(hidden?'•••':num(v,0)+(scopeUnit==='USD'?' $':' €')):num(v,1)+' %',w-1,py+4)
  }
  ctx.textAlign='center'
  const count=Math.min(w<440?4:6,pts.length)
  for(let n=0;n<count;n++){
    const j=Math.round(n*(pts.length-1)/(count-1||1))
    ctx.fillText(day(pts[j][0]),Math.max(23,Math.min(w-25,x(j))),h-3)
  }
  ctx.setLineDash([]);ctx.beginPath()
  values.forEach((v,i)=>i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v)))
  ctx.strokeStyle='#187457';ctx.lineWidth=2.2;ctx.lineJoin='round';ctx.stroke()
  const gradient=ctx.createLinearGradient(0,0,0,bottom);gradient.addColorStop(0,'#81c9a060');gradient.addColorStop(1,'#81c9a003')
  ctx.lineTo(x(values.length-1),bottom);ctx.lineTo(5,bottom);ctx.fillStyle=gradient;ctx.fill()
  const t=$('.tip')
  let j=values.length-1
  if(pointer!=null){
    j=values.reduce((best,v,i)=>Math.abs(x(i)-pointer)<Math.abs(x(best)-pointer)?i:best,0)
    ctx.beginPath();ctx.lineWidth=1;ctx.moveTo(x(j),0);ctx.lineTo(x(j),bottom);ctx.stroke()
    t.textContent=`${day(pts[j][0])} · ${mode!=='ret'?money(values[j],scopeUnit):pct(values[j],2)}`
    if(carry[j])t.textContent+=' · '+carry[j]+' report(s)'
    t.hidden=false;t.style.left=Math.max(0,Math.min(w-t.offsetWidth,x(j)+7))+'px'
  }else t.hidden=true
  ctx.beginPath();ctx.arc(x(j),y(values[j]),4.5,0,2*Math.PI);ctx.fillStyle='#187457';ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=2;ctx.stroke()
  c.onpointermove=e=>draw(e.clientX-c.getBoundingClientRect().left);c.onpointerleave=()=>draw()
}
function bankRow(k,title,sub,amount,info){
  return `<button class="row" data-info="${info}">${tile(k)}<span><strong>${title}</strong><small>${sub}</small></span><span class="right"><strong class="${amount<0?'loss':''}">${money(amount)}</strong><small>${stamp(accounts[k])}</small></span></button>`
}
function accountsCard(){
  return `<section class="card accounts"><div class="split"><h2>Mes établissements</h2>${link('Détail','comptes')}</div>${groups.map((g,i)=>bankRow(g.s?.key||g.keys[0],g.name,g.desc,g.s?g.amount:null,'g'+i)).join('')}</section>`
}
function latentRate(r){
  if(r.pnl==null||r.value==null)return null
  const basis=Math.abs(r.value-r.pnl)
  return basis>1e-8?100*r.pnl/basis:null
}
function showRate(r){
  const rate=latentRate(r)
  return rate==null?'—':hidden?'•••':pct(rate,2)
}
function positions(full){
  return `<section class="card"><div class="split tabletop"><h2>${full?'Liste des actifs':'Principales positions'}</h2>${full?`<div class="filters"><input aria-label="Rechercher un titre" class="search" placeholder="Rechercher un titre" value="${esc(search)}"><select aria-label="Compte" id="filter">${[['all','Tous les comptes'],...['ib','pea','tr'].filter(k=>labels[k]).map(k=>[k,labels[k]])].map(([k,t])=>`<option value="${k}" ${filter===k?'selected':''}>${t}</option>`).join('')}</select></div>`:link('Tout voir ('+rows.length+')','positions')}</div><div class="table" id="table"></div></section>`
}
function table(){
  if(!$('#table'))return
  const full=true
  for(const r of rows)r.rate=latentRate(r)
  const visible=rows.filter(r=>!full||((filter==='all'||filter===r.account)&&[r.name,r.title,r.isin].join(' ').toLowerCase().includes(search.toLowerCase())))
    .sort((a,b)=>!full?b.value-a.value:a[sort]==null?1:b[sort]==null?-1:sign*(a[sort]-b[sort])).slice(0,full?Infinity:5)
  const th=(col,t)=>full?`<button data-sort="${col}">${t}${sort===col?(sign===1?' ↑':' ↓'):''}</button>`:t
  $('#table').innerHTML=`<table><thead><tr><th>Instrument</th><th class="optional">Quantité</th><th class="optional">PRU</th><th class="optional">Cours du compte</th><th>${th('value','Valeur')}</th><th>${th('pnl','+/- latente')} · ${th('rate','%')}</th></tr></thead><tbody>${visible.map(r=>`<tr data-row="${rows.indexOf(r)}"><td><button class="name" data-row="${rows.indexOf(r)}"><strong>${esc(r.title)}</strong><small>${r.account==='ib'?'IBKR':r.account==='pea'?'PEA':labels[r.account]}</small></button></td><td class="optional">${r.qty==null?'—':hidden?'•••':r.qty.toLocaleString('fr-FR',{maximumFractionDigits:6})}</td><td class="optional">${money(r.cost,r.unit)}</td><td class="optional">${money(r.price,r.currency)}</td><td><b>${money(r.value)}</b></td><td class="${cls(r.pnl)}">${money(r.pnl)}<small style="color:inherit;font-weight:600">${showRate(r)}</small></td></tr>`).join('')}</tbody></table>`+(visible.length?'':'<p class="notice" style="padding-left:26px">Aucun titre correspondant.</p>')
}


function accountsPage(){
  return `<div class="grid"><section class="card list"><h2>Avoirs par compte</h2><p class="notice">Espèces des courtiers incluses dans chaque enveloppe.</p>${Object.keys(labels).filter(k=>k!=='loan').map(k=>bankRow(k,labels[k],accounts[k]?.origin||'En attente',accounts[k]?euro(k):null,k)).join('')}</section><section class="card">${labels.loan?'<h2>Crédit LCL</h2>'+loanDetails()+'<div class="divider"></div>':''}<h2>Patrimoine net</h2>${calculation()}</section></div>`
}
function loanDetails(){
  const s=accounts.loan
  return s?`<p class="notice">Prêt personnel études${s.asOf?' · au '+day(s.asOf,true):''}</p>`+line('Capital emprunté',money(s.initial))+line('Capital restant dû',money(-s.total))+line('Prochaine échéance',money(s.payment))+line('Fin du prêt',s.end||'—'):'<p class="notice">En attente du détail du prêt.</p>'
}
function calculation(){
  const gross=groups.reduce((a,g)=>a+g.amount,0)
  return groups.map(g=>line(g.name,money(g.s?g.amount:null))).join('')+line('Total brut',money(gross))+(labels.loan?line('Prêt LCL',money(accounts.loan?.total)):'')+line('Patrimoine net',money(gross+euro('loan')))+`<p class="notice">Le capital restant dû est déduit une seule fois. Les soldes déjà présents dans un autre établissement ne sont pas ajoutés une deuxième fois.</p>`+fx()
}
function fx(){
  const s=accounts.ib
  return s?`<p class="notice">Conversion IBKR du ${day(s.fxDate||s.date,true)} · 1 € = ${num(s.fx,6)} $. Les montants sont arrondis après conversion.</p>`:''
}

const parisDay=t=>new Date(t*1000).toLocaleDateString('sv-SE',{timeZone:'Europe/Paris'})
function checkStamp(s){
  if(!s)return 'Aucun relevé'
  return day(parisDay(s.at),true)+' · '+time(s.at)
}
function journalSection(){
  const {checks,fills,changes,comparisons}=data.journal||{checks:{},fills:[],changes:[],comparisons:{}}
  const quantity=v=>hidden?'••••':v==null?'—':Number(v).toLocaleString('fr-FR',{maximumFractionDigits:8})
  const states={added:'Entrée',removed:'Sortie',increased:'Renforcement',reduced:'Réduction'}
  const status=checks.positions&&data.now-checks.positions.at>36*3600?'Dernière lecture IBKR il y a plus de 36 h. Vérifie le connecteur.':''
  const cmp=Object.entries(comparisons).map(([k,range])=>`${labels[k]} · ${day(range[0])} au ${day(range[1])}`)
  return `<section class="card journal" id="journal">
      <div class="split tabletop"><h2>Journal des positions</h2>${tab([['fills','Ordres exécutés'],['changes','Écarts par jour']],journalView,'activity')}</div>
      ${status?`<p class="note">${status}</p>`:''}
      ${journalView==='fills'?`<p class="notice">IBKR · Actions et ETF en dollars · Dernière vérification des exécutions le ${checkStamp(checks.fills)}</p>
      ${fills.length?`<div class="history-list">${fills.map(([ts,symbol,side,qty,price,currency])=>`<div class="trade"><div class="trade-symbol"><span class="chip ${side==='BUY'?'pos':'neg'}">${side==='BUY'?'Achat':'Vente'}</span><b>${esc(symbol)}</b></div><small>${day(parisDay(ts),true)} · ${time(ts)}</small><span class="trade-price">${quantity(qty)} × ${money(price,currency)}</span><strong>${money(qty*price,currency)}</strong></div>`).join('')}</div>
      <p class="sub">Montants bruts hors frais, par exécution. Les conversions de devises sont exclues.</p>`:'<p class="notice">Aucune exécution enregistrée.</p>'}`:
      `<p class="notice">Comparaison des dernières lectures de chaque journée, hors mouvements de cours. Un écart de quantité peut aussi provenir d’un transfert ou d’une division d’actions.</p>
       ${changes.length?`<div class="history-list">${changes.map(r=>`<div class="trade"><b>${esc(displayNames[r.symbol]||r.name)}</b><small>${labels[r.key]} · ${day(r.start)} au ${day(r.day)}</small><span class="trade-price">${states[r.state]}</span><strong>${r.key==='tr'?'—':quantity(r.before)+' → '+quantity(r.after)}</strong></div>`).join('')}</div>`:
       `<p class="notice">${cmp.length?'Aucun changement de position détecté sur les journées comparables.':'Première lecture enregistrée. Les écarts apparaîtront après une deuxième journée de données.'}</p>`}
       <p class="sub">${cmp.length?'Dernières comparaisons · '+cmp.join(' / ')+'. ':''}Pour Trade Republic, seules les entrées et sorties de lignes sont visibles.</p>`}
    </section>`
}

function sources(){
  const cards=[['ib','Interactive Brokers','Pour une lecture ponctuelle, affiche Positions et les liquidités en français. Le connecteur quotidien fonctionne indépendamment des onglets.','https://www.interactivebrokers.co.uk/portal/'],
  ['pea','BoursoBank','Ouvre le détail du PEA et son onglet Positions. Le solde courant et les éventuels comptes LCL agrégés sont lus dans le menu des comptes.','https://clients.boursobank.com/'],
  ['lcl','LCL','Consulte les synthèses Compte et Épargne. Ouvre le détail du prêt pour lire le capital restant dû. Le montant emprunté ne sert jamais de dette.','https://monespace.lcl.fr/synthese/compte'],
  ['tr','Trade Republic','Sur le tableau de bord, ouvre le volet Épargne et garde les titres visibles. La liste indique les valorisations, sans les quantités ni les prix de revient.','https://app.traderepublic.com/']]
  return `<section class="card"><div class="split tabletop"><h2>Relevé quotidien IBKR</h2><a href="#positions" class="linky">Journal des positions ↗</a></div>
    <p class="notice">Les lectures du connecteur ne nécessitent pas d’onglet ouvert. Les autres établissements dépendent des vues Chrome. Vérifie les heures de lecture ci-dessous si la synchronisation s’interrompt.</p>
    ${line('Dernier relevé des positions',checkStamp(data.journal?.checks?.positions))}
    ${line('Dernier relevé des exécutions',checkStamp(data.journal?.checks?.fills))}</section>
    <section class="card foot"><div class="split"><h2>Lecture des onglets Chrome</h2><span class="chip">${icon('lock',14)} Tailscale</span></div><p class="notice">L’extension vérifie toutes les 15 secondes les vues ouvertes sur le PC. Chrome peut ralentir les onglets en arrière-plan. Une lecture indique quand le montant était affiché, sans garantir l’heure de cotation. Après une déconnexion, reconnecte-toi sur le site concerné et recharge sa vue.</p>
    <details><summary class="linky">Installer ou réinstaller la liaison</summary><p class="notice">Décompresse <a class="linky" href="/reader.zip" download>l’extension de ce portail</a> dans un dossier permanent. Dans chrome://extensions, active le mode développeur puis choisis « Charger l’extension non empaquetée ». Sélectionne le dossier décompressé et recharge les onglets concernés. Le badge OK confirme l’envoi. La désactivation de l’extension arrête les lectures.</p></details></section>
    <div class="linkbox">${cards.filter(([k])=>labels[k]||(k==='pea'&&labels.bourso)||(k==='lcl'&&['a','life','youth','loan'].some(i=>labels[i]))).map(([k,t,d,url])=>`<section class="card"><div class="flex">${tile(k)}<div><h2>${t}</h2><p class="sub">${accounts[k]?.origin||'Aucune lecture'} · ${stamp(accounts[k])}</p></div></div><p class="notice">${d}</p><a class="linky" href="${url}" target="_blank" rel="noopener noreferrer">Ouvrir ${t} ↗</a></section>`).join('')}</div>
    <section class="card foot"><h2>Sur ton téléphone</h2><p class="notice">Active Tailscale. Sur iPhone, ouvre ce portail dans Safari puis choisis Partager et Sur l’écran d’accueil. Sur Android, utilise Installer l’application dans Chrome. Le portail ne garde aucun solde hors connexion.</p></section>`
}
function show(title,html){
  $('#info').innerHTML=`<h2>${esc(title)}</h2>${html}`
  $('#detail').showModal()
}
function details(key){
  if(key==='cash')return show('Cash et livrets',cashDetail())
  if(key==='net')return show('Calcul du patrimoine net',calculation())
  if(key.startsWith('g')){
    const g=groups[Number(key.slice(1))]
    return show(g.name,g.keys.map(k=>bankRow(k,labels[k],accounts[k]?.origin||'En attente',accounts[k]?euro(k):null,k)).join('')+line('Total des avoirs',money(g.s?g.amount:null))+(g.name==='LCL'?loanDetails():''))
  }
  const s=accounts[key]
  if(!s)return show(labels[key],'<p>En attente de connexion.</p>')
  show(labels[key],`<p>${s.origin} · ${stamp(s)}</p>`+(key==='loan'?loanDetails():line('Solde',money(s.total,s.currency))+(s.rows.length?line('Dont espèces',money(s.cash,s.currency))+s.rows.map(r=>line(esc(displayNames[r.name]||r.name),money(r.value,s.currency))).join(''):'')+(key==='ib'?line('Équivalent EUR',money(euro(key)))+fx():'')))
}
function render(){
  if(!data)return
  derive()
  const page=location.hash.slice(1)||'accueil'
  const pages={accueil:'Mes actifs',comptes:'Comptes et crédit',positions:'Positions',sources:'Connexions'}
  const gross=groups.reduce((a,g)=>a+g.amount,0),all=Object.values(accounts)
  const older=all.filter(a=>a.date<data.today)
  const missing=Object.keys(labels).filter(k=>!accounts[k])
  const active=all.filter(a=>a.origin==='Chrome'&&data.now-a.at<180)
  const warning=[older.length?'Dernières valeurs conservées pour '+older.map(s=>labels[s.key]).join(', ')+'.':'',missing.length?'Hors total · '+missing.map(k=>labels[k]).join(', '):''].filter(Boolean).join(' ')
  $('#privacy').innerHTML=icon(hidden?'hide':'eye',20)
  $('#privacy').title=hidden?'Afficher les montants':'Masquer les montants'
  $('#privacy').setAttribute('aria-label',$('#privacy').title)
  document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+page))
  const freshest=all.length?Math.max(...all.map(a=>a.at)):0
  main.innerHTML=`<div class="title"><h1>${pages[page]||pages.accueil}</h1><div class="meta">${icon('clock',15)} ${freshest?'Dernière lecture · '+day(new Date(freshest*1000).toLocaleDateString('sv-SE',{timeZone:'Europe/Paris'}))+' à '+time(freshest):'Aucune lecture'}</div></div>${warning?`<div class="note">${warning}</div>`:''}`+
    (page==='positions'?marketCard()+positions(true)+journalSection():page==='comptes'?'<div class="grid top">'+headline(gross,-euro('loan'))+allocation(gross)+'</div>'+liquidityCard()+accountsPage():page==='sources'?sources():
    `<div class="grid lower">${chart()}${assetCard()}</div>${positions(true)}${marketCard()}`)+
    `<footer class="foot"><p>${active.length?active.length+' comptes lus par Chrome depuis moins de 3 min.':'Derniers soldes enregistrés. Pas de liaison Chrome active depuis 3 min.'} <a class="linky" href="#sources">Gérer les connexions</a></p><p>Actualiser relit le serveur et vérifie les cours indicatifs Yahoo Finance, sans forcer une connexion bancaire. Les cours indicatifs sont visibles dans le détail des titres et exclus du total.</p>${page==='comptes'?'':fx()}</footer>`
  table();draw()
  if($('#scope'))$('#scope').onchange=e=>{scopeChoice=e.target.value;mode='nav';render()}
  if($('#filter'))$('#filter').onchange=e=>{filter=e.target.value;table()}
  if($('.search'))$('.search').oninput=e=>{search=e.target.value;table()}
}
document.addEventListener('click',e=>{
  const el=e.target.closest('button,[data-row]');if(!el)return
  const d=el.dataset
  if(d.graph){scopeChoice=d.graph;mode='nav';render();return}
  if(d.activity){journalView=d.activity;render();return}
  if(d.info)details(d.info)
  if(d.group)details('g'+d.group)
  if(d.mode||d.period){if(d.period)period=Number(d.period);if(d.mode)mode=d.mode;render()}
  if(d.sort){sign=sort===d.sort?-sign:-1;sort=d.sort;table()}
  if(d.row){
    const r=rows[Number(d.row)]
    show(r.title,`<p>${labels[r.account]} · ${esc(r.isin||r.name)}</p>`+line('Valeur',money(r.value))+line('Quantité',r.qty==null?'—':hidden?'•••':num(r.qty,6))+line('Prix de revient',money(r.cost,r.unit))+line('Cours du compte',money(r.price,r.currency))+line('Plus ou moins-value',money(r.pnl)+' · '+showRate(r))+(r.direct?line('Dernier cours IBKR',money(r.direct.price,'USD'))+line('Variation IBKR',r.direct.change==null?'—':pct(r.direct.change,2))+'<p class="notice">'+day(parisDay(r.direct.time),true)+' · '+time(r.direct.time)+'</p>':'')+(r.refreshed?line('Estimation',money(r.estimate))+line('Cours indicatif',money(r.quote.price,r.quote.currency))+`<p class="notice">${r.quote.provider} · ${day(parisDay(r.quote.time))} à ${time(r.quote.time)}. Prix éventuellement différé, hors calcul du patrimoine.</p>`:'')+(r.account==='tr'?'<p class="notice">'+(r.qty==null?'Seule la valorisation est disponible pour cette ligne.':'Quantité et prix moyen lus dans le détail le '+day(r.detailDay||accounts.tr.date,true)+'. Le cours du compte et la plus-value sont estimés à partir de la valorisation arrondie.')+'</p>':''))
  }
})
$('#close').onclick=()=>$('#detail').close()
$('#detail').onclick=e=>{if(e.target===$('#detail'))$('#detail').close()}
$('#privacy').onclick=()=>{hidden=!hidden;localStorage.setItem('mask',hidden?'yes':'no');render()}
async function load(force=false){
  if(busy)return
  busy=true
  try{
    if(force){
      $('#refresh').disabled=true
      const r=await fetch('/api/refresh',{method:'POST',headers:{'Content-Type':'application/json','X-Stonks':'portal'},body:'{}'})
      if(!r.ok)throw Error()
    }
    const response=await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(12000)})
    if(!response.ok)throw Error()
    const old=data
    data=await response.json()
    if(!old||force||JSON.stringify(old.journal?.checks)!==JSON.stringify(data.journal?.checks)||old.quoteCheck!==data.quoteCheck||$('#offline')||JSON.stringify(old.accounts)!==JSON.stringify(data.accounts)||old.today!==data.today||Math.floor(old.now/60)!==Math.floor(data.now/60)){
      if(!document.activeElement?.matches('input,select,summary')&&!$('details[open]'))render()
    }else derive()
    if(force)msg('Serveur relu. Les heures de lecture figurent sous chaque solde.')
  }catch{
    if(!data)main.innerHTML='<p class="note">Portail inaccessible. Vérifie la connexion Tailscale et ton profil.</p>'
    else if(!$('#offline'))main.insertAdjacentHTML('afterbegin','<div class="note" id="offline">Connexion interrompue. Les montants affichés datent de la dernière lecture.</div>')
  }finally{busy=false;$('#refresh').disabled=false}
}
$('#refresh').innerHTML=icon('sync',16)+' Actualiser'
$('#refresh').onclick=()=>load(true)
window.addEventListener('hashchange',()=>{render();window.scrollTo(0,0)})
window.addEventListener('resize',()=>draw())
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()})
setInterval(()=>{if(!document.hidden)load()},15000)
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{})
load()
