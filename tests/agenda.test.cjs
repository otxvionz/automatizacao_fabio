const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname,'../whatsapp/publicar.cjs'),'utf8');
// Isola as funções puras sem iniciar a sessão ou carregar os clientes externos.
const rules = source.slice(source.indexOf('function anuncio('),source.indexOf('async function atualizar('));
const clock = source.slice(source.indexOf('function slot()'),source.indexOf('const [day,index,late]'));
const sandbox = {};
vm.runInNewContext(rules+clock,sandbox);

test('64 horários em Brasília, inclusive após a virada UTC',()=>{
  const slots=[];
  for(let m=0;m<1440;m++){
    sandbox.Date=class extends Date {static now(){return Date.UTC(2026,11,14,3,m)}};
    const [day,index,delay]=sandbox.slot();
    assert.equal(day,'2026-12-14');
    if(index>=0 && index<64 && !delay) slots.push(m);
  }
  assert.deepEqual(slots,Array.from({length:64},(_,i)=>420+15*i));
});

test('preço único, desconto mínimo e identificação do afiliado',()=>{
  const p={productName:'Panela com tampa',priceMin:42,priceMax:42,priceDiscountRate:10,offerLink:'https://s.shopee.com.br/exemplo'};
  assert.match(sandbox.anuncio(p,''),/Link de afiliado/);
  for (const patch of [{priceMax:60},{priceDiscountRate:9},{offerLink:'https://example.org'}])
    assert.equal(sandbox.anuncio({...p,...patch},''),undefined);
});
