const test=require('node:test')
const assert=require('node:assert/strict')
const capture=require('../extension/read.js')
test('French IBKR cash and securities, comma and narrow spaces',()=>{
 const d=capture('www.interactivebrokers.co.uk','/portal/#/dashboard/positions',
   'Vos placements\n1\u202f125,00USD\n\tEUR\t100,00\n\tUSD (devise de base)\t15,00\nTotal des espèces (in USD)\t125,00\t',
   [['','ABC\nABC Corp','4','250,00','0 %','980,00\nUSD','1 000,00\nUSD','245,00\nUSD','2 %']],{},[])
 assert.equal(d.ib.total,1125)
 assert.equal(d.ib.cash,125)
 assert.equal(d.ib.cashDetail.EUR,100)
 assert.deepEqual(d.ib.rows[0],['ABC',4,250,1000,245,20,'USD'])
})
test('LCL summary credit is never used as debt',()=>{
 assert.equal(capture('monespace.lcl.fr','/synthese/credit','PRÊT PERSONNEL ETUDES\nSolde :\n10 000,00 €'),undefined)
 const d=capture('monespace.lcl.fr','/synthese/credit/detail','PRÊT PERSONNEL ETUDES\n5 000,00 €\nCapital restant dû au 01/01/2025\nProchaine échéance\n50,00 €\nDate de fin de prêt\n01/01/2030\nMontant emprunté\n10 000,00 €')
 assert.equal(d.loan.total,-5000)
})
test('BoursoBank PEA summary',()=>{
 const d=capture('clients.boursobank.com','/compte/pea/test/','Évaluation titres\nTotal Portefeuille (titres + espèces)\n22,00 €\nSolde Espèces disponible\n2,00 €',
 [['A\nV','Fonds\nFR0000000000','4','6,00 €','5,00 €\n0 %','20,00 €','-4,00 €','-16 %']],{BoursoBank:'8,00 €'},[])
 assert.equal(d.pea.rows[0][5],-4)
 assert.equal(d.bourso,8)
})
test('TR cash, holdings and fractional display',()=>{
 const d=capture('app.traderepublic.com','/boards/test','Actions & ETFs',[],{'Épargne':'1\n0\n,\n0\n0\n€\n0%','Espèces':'2,27 €'},[['Test','10,00 €','0%']])
 assert.equal(d.tr.total,12.27)
 assert.equal(d.tr.rows[0][1],10)
})
test('LCL savings',()=>{
 const d=capture('monespace.lcl.fr','/synthese/epargne','Total épargne : 13,00 €\nLivret A\nSolde :\n4,00 €\nLivret Jeune\nSolde :\n6,00 €\nLCL VIE\nSolde :\n3,00 €')
 assert.deepEqual(d,{a:4,youth:6,life:3})
})
