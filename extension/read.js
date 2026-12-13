// Visible French account views only. No cookies, network interception or form fields.
function capture(host, path, text, table, labels, options) {
  const num = raw => {
    const value = String(raw ?? '').split('\n')[0].replace(/[−–]/g,'-').replace(/USD|EUR|€|\s/g,'').replace(',','.')
    if (!/^[+-]?\d+(\.\d+)?$/.test(value)) throw Error('format')
    return Number(value)
  }
  const lines = text.split('\n').map(l=>l.trim()).filter(Boolean)
  const next = (label,offset=1) => {
    const i=lines.findIndex(l=>l.startsWith(label))
    if(i<0) throw Error('label')
    return lines[i+offset]
  }
  if (host==='www.interactivebrokers.co.uk' && path.includes('/dashboard/positions') && text.includes('Vos placements')) {
    const nav=lines.find(l=>/^[\d\s,.-]+USD$/.test(l))
    const rows=table.filter(c=>c.length>=9 && c[6].includes('USD') && c[5].includes('USD')).map(c=>{
      const value=num(c[6])
      return [c[1].split('\n')[0].trim(),num(c[2]),num(c[3]),value,num(c[7]),+(value-num(c[5])).toFixed(2),'USD']
    })
    const cashLine=lines.find(l=>l.startsWith('Total des espèces (in USD)'))
    const cash=num(cashLine.split(')').at(-1))
    const cashDetail={}
    for(const l of lines) {
      const match=l.match(/^(EUR|USD)(?: \(devise de base\))?\s+([\d,\s-]+)$/)
      if(match) cashDetail[match[1]]=num(match[2])
    }
    return {ib:{total:num(nav),cash,rows,cashDetail}}
  }
  if(host==='clients.boursobank.com' && path.includes('/compte/pea/') && text.includes('Évaluation titres')) {
    const rows=table.filter(c=>c.length>=8 && /\b[A-Z]{2}[A-Z0-9]{9}\d\b/.test(c[1])).map(c=>{
      const [name,isin]=c[1].split('\n').map(l=>l.trim())
      return [name,num(c[2]),num(c[4]),num(c[5]),num(c[3]),num(c[6]),'EUR',isin]
    })
    const data={pea:{total:num(next('Total Portefeuille')),cash:num(next('Solde Espèces disponible')),rows}}
    if(labels.BoursoBank) data.bourso=num(labels.BoursoBank)
    // Aggregated accounts have their own distinct provider. Never add them twice.
    if(labels['Compte de dépôts'] && labels['Livret A'] && labels['Livret Jeune'] && labels['LCL VIE'] && labels['PRÊT PERSONNEL ETUDES']) {
      data.external=['Compte de dépôts','Livret A','Livret Jeune','LCL VIE','PRÊT PERSONNEL ETUDES'].map(k=>num(labels[k]))
    }
    return data
  }
  if(host==='app.traderepublic.com' && path.startsWith('/boards/') && text.includes('Actions & ETFs')) {
    const eur=k=>num(labels[k].split('€')[0].replace(/\s/g,''))
    const rows=options.map(l=>[l[0],num(l[1])])
    const cash=eur('Espèces')
    return {tr:{total:+(eur('Épargne')+cash).toFixed(2),cash,rows}}
  }
  if(host==='monespace.lcl.fr' && path.startsWith('/synthese/')) {
    if(text.includes('Capital restant dû au') && text.includes('PRÊT PERSONNEL ETUDES')) {
      const date=lines.find(l=>l.startsWith('Capital restant dû au')).match(/\d\d\/\d\d\/\d{4}/)[0]
      return {loan:{total:-num(next('Capital restant dû au',-1)),asOf:date.split('/').reverse().join('-'),payment:num(next('Prochaine échéance')),end:next('Date de fin de prêt'),initial:num(next('Montant emprunté'))}}
    }
    const balances=lines.map((l,i)=>l==='Solde :'?num(lines[i+1]):null).filter(n=>n!==null)
    if(text.includes('MES COMPTES') && text.includes('Compte de dépôts') && balances.length===1)return {lcl:balances[0]}
    if(text.includes('Total épargne') && text.includes('Livret Jeune') && text.includes('LCL VIE') && balances.length===3){
      const total=num(lines.find(l=>l.startsWith('Total épargne')).split(':')[1])
      if(Math.abs(balances.reduce((a,b)=>a+b,0)-total)<.02)return {a:balances[0],youth:balances[1],life:balances[2]}
    }
  }
}
function observe() {
  let last='', sent=0, busy=false
  async function read() {
    if(busy||!document.body||document.querySelector('input[type=password]:not([hidden])')?.offsetWidth) return
    try {
      const labels={}
      for(const a of document.querySelectorAll('a[aria-label^="Détails du compte "]')){
        const match=a.getAttribute('aria-label').match(/^Détails du compte (.+) - Solde : (.+)$/)
        if(match)labels[match[1]]=match[2]
      }
      for(const k of ['Épargne','Espèces']) labels[k]=document.querySelector('button[aria-label="'+k+'"]')?.innerText
      const table=Array.from(document.querySelectorAll('tr'),r=>Array.from(r.cells,c=>c.innerText.trim()))
      const options=Array.from(document.querySelectorAll('[role=option]'),e=>e.innerText.split('\n'))
      const data=capture(location.hostname,location.pathname+location.hash,document.body.innerText,table,labels,options)
      if(!data)return
      const digest=JSON.stringify(data)
      if(last===digest && Date.now()-sent<120000)return
      busy=true
      if(await chrome.runtime.sendMessage(data)){last=digest;sent=Date.now()}
    }catch{}finally{busy=false}
  }
  read()
  setInterval(read,15000)
  document.addEventListener('visibilitychange',read)
}
if(typeof document!=='undefined')observe()
if(typeof module!=='undefined')module.exports=capture
