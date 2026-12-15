const { Client, LocalAuth, MessageMedia } = require('whatsapp-web.js');
const { ManagedIdentityCredential } = require('@azure/identity');
const { BlobServiceClient } = require('@azure/storage-blob');
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const { chromium } = require('playwright-core');
const service = new BlobServiceClient(
  'https://' + process.env.CONTA + '.blob.core.windows.net',
  new ManagedIdentityCredential({clientId: process.env.CLIENT_ID})
);
const bucket = service.getContainerClient('fabinho-sessao');
const screen = bucket.getBlockBlobClient(process.env.PREFIXO + '/tela.txt');
const session = bucket.getBlockBlobClient('whatsapp/perfil.tar.gz');
const AdmZip = require('adm-zip');
const target = process.env.WHATSAPP_GROUP;

const version='__REV__';
function reason(e){
 const m=String(e?.message||e?.name||'sem detalhe').split('\n')[0]
   .replace(/https?:\/\/\S+|\S+@\S+|\d{5,}|[\w+-]{32,}/g,'[omitido]').slice(0,135);
 const frames=String(e?.stack||'').split('\n').slice(1).map(l=>l.match(/at (?:async )?([a-zA-Z_.]{2,50})[ (]/)?.[1]).filter(Boolean).slice(0,3);
 return [m,...frames].join(' / ');
}
async function confirm(client,id){
 let detail='sem dados',direct='sem retorno';
 for(let n=0;n<7;n++){
   if(n) await new Promise(r=>setTimeout(r,6500));
   try{
        const leitura = await client.pupPage.evaluate(()=>{
          const grupos = [], fontes = [];
          let colecoes;
          try { colecoes = window.require('WAWebCollections'); } catch {}
          for (const fonte of [colecoes,window.Store]) {
            for (const chave of ['Chat','GroupMetadata']) {
              try {
                const c = fonte?.[chave];
                const itens = c?.getModelsArray?.() ?? c?.models ?? c?._models;
                if (!Array.isArray(itens)) continue;
                fontes.push(chave+'='+itens.length);
                for (const item of itens) {
                  try {
                    const id = item.id?._serialized || item.id?.$1 || String(item.id);
                    if (!/^[0-9-]+@g\.us$/.test(id)) continue;
                    const nome = String(item.name || item.subject || item.groupMetadata?.subject || item.formattedTitle || '').trim();
                    if (nome) grupos.push({id,nome});
                  } catch {}
                }
              } catch {}
            }
          }
          return {grupos,fontes};
        });

     const names=[...new Set(leitura.grupos.filter(g=>g.id===id).map(g=>g.nome))];
     if(names.length===1 && names[0]===target) return;
     if(names.length) {detail='nome divergente para o ID salvo';continue;}
     detail=leitura.grupos.some(g=>g.nome===target)?'nome encontrado com outro ID':'ID ausente em '+(leitura.fontes.join(', ')||'coleções indisponíveis');
   } catch(e){detail=reason(e);}
   if(n===0||n===6){
     try{
       const chat=await client.getChatById(id);
       if(chat?.isGroup && (chat.id?._serialized||chat.id?.$1)===id && chat.name?.trim()===target) return;
       direct=chat?'dados divergentes':'grupo não retornado';
     }catch(e){direct=reason(e)}
   }
 }
 throw new Error(detail+' / consulta direta '+direct);
}
function anuncio(p,original){
 const preco=Number(p.priceMin),off=Number(p.priceDiscountRate);
 if(!(preco>=10&&preco<=200&&preco===Number(p.priceMax)&&Number.isInteger(off)&&off>=10&&off<100))return;
 if(!/^https:\/\/s\.shopee\.com\.br\/[\w-]+$/.test(p.offerLink))return;
 const titulo=String(p.productName||'').replace(/[*_~|]/g,' ').replace(/\s+/g,' ').trim();
 if(!titulo||/https?:|R\$|\d\s*%|cupom|frete grátis/i.test(titulo))return;
 const money=v=>'R$ '+v.toFixed(2).replace('.',',');
 const antes=original.match(/💰\s*\*R\$\s*([\d]+,\d{2})\*/);
 const ref=antes?Number(antes[1].replace(',','.')):0;
 let nome=titulo.replace(/\b(kit completo|profissional|alta qualidade|pronta entrega|super oferta|original garantido)\b/gi,' ')
   .replace(/\s+/g,' ').replace(/^[\s,–-]+|[\s,–-]+$/g,'').trim();
 if(!nome)return;
 let principal=nome,descricao='';
 const kit=nome.match(/^Parafusadeira Furadeira 1X Bateria (\d+V) ([a-z]+) Sem Fio com Maleta$/i);
 if(kit){
   principal='Furadeira e parafusadeira '+kit[2]+' '+kit[1];
   descricao='Modelo sem fio com 1 bateria e maleta.';
 }else{
   const split=nome.search(/\s+(?:com|c\/|sem)\s+/i);
   if(split>12 && split<80){
     principal=nome.slice(0,split);
     descricao=nome.slice(split).trim().replace(/^c\/\s*/i,'Com ');
     descricao=descricao.charAt(0).toUpperCase()+descricao.slice(1);
   }
   if(principal.length>76){
     const cut=principal.lastIndexOf(' ',76);
     const tail=principal.slice(cut+1);
     principal=principal.slice(0,cut);
     descricao=tail+(descricao?' '+descricao:'');
   }
   if(descricao && !/[.!?]$/.test(descricao))descricao+='.';
 }
 const emoji=/grelha|churrasc/i.test(nome)?'🥩':
 /parafusadeira|furadeira|ferramenta/i.test(nome)?'🛠️':
 /fone|headphone/i.test(nome)?'🎧':
 /panela|cozinha|marmita/i.test(nome)?'🍳':
 /sérum|serum|facial|cabelo|capilar/i.test(nome)?'✨':'🛍️';
 const nota=Number(p.ratingStar),vendas=Number(p.sales);
 const prova=[];
 if(nota>0&&nota<=5)prova.push('⭐ Nota '+nota.toFixed(1).replace('.',',')+'/5');
 if(Number.isInteger(vendas)&&vendas>0)prova.push('🛒 '+vendas.toLocaleString('pt-BR')+' vendidos');
 // O percentual anunciado pela API não fornece o preço original.
 // Referência histórica é usada apenas quando era um preço único.
 const queda=ref>preco?Math.round((ref-preco)/ref*100):0;
 const precoLinha=queda>0?
   'De ~'+money(ref)+'~ por *'+money(preco)+'* 🔥 '+queda+'% abaixo da coleta de hoje':
   '*Por '+money(preco)+'* 🔥 '+off+'% OFF';
 return emoji+' *'+principal+'*\n\n'+(descricao?descricao+'\n\n':'')+
   precoLinha+'\n\n'+(prova.length?prova.join('\n')+'\n\n':'')+
   '👇 Garanta o seu na Shopee\n'+p.offerLink+'\n\n_Publicidade • Link de afiliado_';
}
async function atualizar(item){
 const app=process.env.SHOPEE_APP_ID,secret=process.env.SHOPEE_SECRET;
 if(!app||!secret||!/^\d+$/.test(item.id))throw Error('Configuração da consulta incompleta');
 const query='{productOfferV2(itemId:'+item.id+',limit:1){nodes{itemId productName priceMin priceMax priceDiscountRate ratingStar sales offerLink imageUrl}}}';
 const body=JSON.stringify({query}),ts=String(Math.floor(Date.now()/1000));
 const sig=require('node:crypto').createHash('sha256').update(app+ts+body+secret).digest('hex');
 const response=await fetch('https://open-api.affiliate.shopee.com.br/graphql',{method:'POST',body,redirect:'error',signal:AbortSignal.timeout(15000),headers:{'Content-Type':'application/json',Authorization:'SHA256 Credential='+app+', Timestamp='+ts+', Signature='+sig}});
 if(!response.ok)throw Error('Shopee HTTP '+response.status);
 const data=await response.json();
 if(data.errors?.length)throw Error('Shopee recusou a consulta');
 const p=data.data?.productOfferV2?.nodes?.[0];
 if(!p||!Number.isSafeInteger(Number(p.itemId))||String(p.itemId)!==item.id)return;
 const caption=anuncio(p,item.msg);
 if(!caption)return;
 return {caption,imageUrl:p.imageUrl};

}

async function foto(url,hops=0){
 let u;
 try{u=new URL(url)}catch{throw Error('Foto indisponível')}
 const allowed=h=>h==='susercontent.com'||h.endsWith('.susercontent.com')||h==='shopee.com.br'||h.endsWith('.shopee.com.br')||h==='shopeemobile.com'||h.endsWith('.shopeemobile.com');
 if(u.protocol!=='https:'||u.username||u.password||u.port||!allowed(u.hostname))throw Error('Endereço de foto não reconhecido');
 const res=await fetch(u,{redirect:'manual',signal:AbortSignal.timeout(10000)});
 if([301,302,303,307,308].includes(res.status)&&hops<2&&res.headers.get('location')){
   await res.body?.cancel();
   return foto(new URL(res.headers.get('location'),u),hops+1);
 }
 if(!res.ok)throw Error('Falha ao baixar a foto');
 const mime=(res.headers.get('content-type')||'').split(';')[0].trim();
 if(!['image/jpeg','image/png','image/webp'].includes(mime)){await res.body?.cancel();throw Error('Formato de foto inválido')}
 const max=8*1024*1024,chunks=[];let size=0;
 if(Number(res.headers.get('content-length'))>max){await res.body.cancel();throw Error('Foto muito grande')}
 for await(const chunk of res.body){
  size+=chunk.length;
  if(size>max)throw Error('Foto muito grande');
  chunks.push(Buffer.from(chunk));
 }
 if(!size)throw Error('Foto vazia');
 const bytes=Buffer.concat(chunks);
 const valid=mime==='image/jpeg'?bytes[0]===255&&bytes[1]===216:
 mime==='image/png'?bytes.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])):
 bytes.subarray(0,4).toString()==='RIFF'&&bytes.subarray(8,12).toString()==='WEBP';
 if(!valid)throw Error('Conteúdo da foto inválido');
 return new MessageMedia(mime,bytes.toString('base64'),'produto.'+({ 'image/jpeg':'jpg','image/png':'png','image/webp':'webp'}[mime]),size);
}
async function produto(zip){
 const SQL=await require('sql.js')();
 const db=new SQL.Database(zip.readFile('historico_v2.sqlite'));
 try{
  const rows=db.exec('SELECT dados FROM ofertas WHERE dia=? ORDER BY rowid',[day])[0]?.values||[];
  return rows.map(([r])=>JSON.parse(r));
 }finally{db.close()}
}
function slot(){
 const d=new Date(Date.now()-10800000);
 return [d.toISOString().slice(0,10),4*(d.getUTCHours()-7)+Math.floor(d.getUTCMinutes()/15),d.getUTCMinutes()%15];
}
const [day,index,late]=slot();
const status=async text=>{
 const line=Buffer.from(new Date().toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'})+' '+version+' '+text);
 console.log(line.toString());
 await screen.uploadData(line);
 await bucket.getBlockBlobClient('historico-v9/'+day+'/'+index+'.txt').uploadData(line).catch(()=>{});
};
async function main(){
 const limit=10;
 if(index<0||index>=64||late>=limit) return status('Fora do horário');
 const groups=JSON.parse((await bucket.getBlockBlobClient('whatsapp/grupos-candidatos.json').downloadToBuffer()).toString());
 const match=groups.filter(g=>g.nome.trim()===target);
 if(match.length!==1 || !/^[0-9-]+@g\.us$/.test(match[0].id)) return status('FALHA: grupo ausente ou ambíguo');
 const id=match[0].id;
 const zip=await service.getContainerClient('fabinho-ofertas').getBlockBlobClient('ofertas/ofertas-v2-'+day+'.zip').downloadToBuffer();
 const items=await produto(new AdmZip(zip));
 // Reuse legacy half-hour reservations during the upgrade.
 const legacy=index>=4&&index%2===0;
 const path=legacy?'envios/'+day+'/'+((index-4)/2):'envios-v9/'+day+'/'+index;
 const marker=bucket.getBlockBlobClient(path+'.txt');
 if(await marker.exists()) return status('Horário já reservado');
 const used=new Set();
 for await(const entry of bucket.listBlobsFlat({prefix:'envios/'+day+'/',includeMetadata:true})){
   const m=entry.name.split('/').pop().match(/^(\d+)\.txt$/);
   if(m && entry.metadata?.v8!=='yes' && items[Number(m[1])])used.add(String(items[Number(m[1])].id));
 }
 for await(const entry of bucket.listBlobsFlat({prefix:'produtos-v8/'+day+'/'}))
   used.add(entry.name.split('/').pop());
 const candidates=items.slice(index).concat(items.slice(0,index));
 let msg,media,claim,tries=0,last='sem oferta restante';
 await status('Consultando ofertas com foto');
 for(const item of candidates){
   const code=String(item.id);
   if(!/^\d+$/.test(code)||used.has(code))continue;
   used.add(code);
   if(++tries>8)break;
   try{
     const offer=await atualizar({...item,id:code});
     if(!offer){last='preço, desconto ou dados inválidos';continue}
     const photo=await foto(offer.imageUrl);
     msg=offer;media=photo;
     claim=bucket.getBlockBlobClient('produtos-v8/'+day+'/'+code);
     break;
   }catch(e){last=reason(e);console.log('Candidato ignorado',last)}
 }
 if(!media)return status('Sem foto e oferta válidas após '+Math.min(tries,8)+' consultas. Último motivo: '+last);
  await status('Restaurando a sessão do Azure...');
  fs.mkdirSync('/tmp/wa', {recursive:true});
  await session.downloadToFile('/tmp/perfil.tar.gz');
  execFileSync('tar',['-xzf','/tmp/perfil.tar.gz','-C','/tmp/wa']);
  const perfil = '/tmp/wa/session-fabinho';
  for (const lock of ['SingletonLock','SingletonCookie','SingletonSocket']) {
    fs.rmSync(perfil + '/' + lock, {force:true});
  }
  const client = new Client({
    authStrategy: new LocalAuth({clientId: 'fabinho', dataPath: '/tmp/wa'}),
    puppeteer: {headless: true, executablePath: chromium.executablePath(),
      args: ['--no-sandbox','--disable-dev-shm-usage']}
  });
  client.once('qr',async () => {
    try { await status('FALHA: o WhatsApp pediu novo pareamento.'); }
    finally { process.exit(1); }
  });
  client.once('ready', async () => {
    let etapa='confirmar grupo';
    try {
      await status('Conferindo grupo...');
      await confirm(client,id);
      const [today,i,delay]=slot();
      if(today!==day||i!==index||delay>=limit) return await status('Horário expirado');
      etapa='reservar anúncio';
      await marker.uploadData(Buffer.from('RESERVADO'),{metadata:{v8:'yes'},conditions:{ifNoneMatch:'*'}});
      await claim.uploadData(Buffer.from(String(index)),{conditions:{ifNoneMatch:'*'}});
      etapa='enviar';
      await status('Enviando anúncio '+(index+1));
      const acks=new Map();
      client.on('message_ack',(m,ack)=>{
        if(m?.id?.fromMe && m.id._serialized) acks.set(m.id._serialized,ack);
      });
      const result=await client.sendMessage(id,media,{caption:msg.caption,sendMediaAsDocument:false,sendSeen:false,waitUntilMsgSent:true});
      const key=result?.id?._serialized;
      if(!key) throw Error('WhatsApp não retornou ID. Confira o grupo antes de repetir.');
      etapa='aguardar confirmação do servidor';
      let ack=acks.get(key)??result.ack??0;
      for(let n=0;n<20 && ack===0;n++){
        await new Promise(r=>setTimeout(r,1000));
        ack=acks.get(key)??result.ack??0;
      }
      etapa='registrar resultado';
      const label=result.type!=='image'?'ALERTA tipo recebido: '+result.type:ack>=1?'FOTO ACEITA PELO SERVIDOR':ack<0?'ERRO DO WHATSAPP':'SEM CONFIRMAÇÃO';
      await marker.uploadData(Buffer.from(label+' '+new Date().toISOString()),{metadata:{v8:'yes'}});
      await status(label+' anúncio '+(index+1));
      if(ack<1||result.type!=='image') process.exitCode=1;
    } catch(e) {
      await status('FALHA ao '+etapa+' — '+(etapa==='confirmar grupo'?e.message:reason(e)));
      process.exitCode=1;
    } finally {
      try { await client.destroy(); } finally { process.exit(process.exitCode || 0); }
    }
  });
  await client.initialize();
}
main().catch(async e => {
  try { await status('FALHA ao ler grupo, ofertas ou sessão: '+(e.code||e.name)); } finally { process.exit(1); }
});
