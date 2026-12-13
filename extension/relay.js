const portal='__PORTAL__'
const allowed={
  'www.interactivebrokers.co.uk':['ib'],
  'clients.boursobank.com':['pea','bourso','external'],
  'monespace.lcl.fr':['lcl','a','youth','life','loan'],
  'app.traderepublic.com':['tr']
}
chrome.runtime.onMessage.addListener((data,sender,reply)=>{
  if(sender.id!==chrome.runtime.id || sender.frameId!==0 || !sender.tab || !sender.url) return
  const url=new URL(sender.url)
  if(url.protocol!=='https:' || !Object.keys(data).every(k=>allowed[url.hostname]?.includes(k)))return
  const tabId=sender.tab.id
  fetch(portal+'/api/capture',{method:'POST',credentials:'omit',redirect:'error',
    headers:{'Content-Type':'application/json','X-Stonks':'capture'},body:JSON.stringify(data)})
    .then(r=>r.ok,()=>false).then(ok=>{
      chrome.action.setBadgeText({tabId,text:ok?'OK':'!'})
      chrome.action.setBadgeBackgroundColor({tabId,color:ok?'#157555':'#b54525'})
      chrome.action.setTitle({tabId,title:ok?'Dernière lecture acceptée · '+new Date().toLocaleTimeString():'Lecture refusée · Vérifier Tailscale et les lignes visibles'})
      reply(ok)
    })
  return true
})
chrome.action.onClicked.addListener(()=>chrome.tabs.create({url:portal}))
