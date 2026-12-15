const { Client, LocalAuth } = require('whatsapp-web.js');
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
const status = text => screen.uploadData(Buffer.from(text));
async function main() {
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
    let etapa = 'listar conversas';
    try {
      await status('Sessão restaurada. Consultando grupos...');
      const encontrados = new Map();
      const alvo = nome => nome.trim() === process.env.WHATSAPP_GROUP;
      let info = '';
      for (let i=0; i<5; i++) {
        if (i) await new Promise(r=>setTimeout(r,8000));
        etapa = 'ler grupos';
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
                    const id = item.id?._serialized || String(item.id);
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
        info = leitura.fontes.join(', ') || 'coleções indisponíveis';
        for (const g of leitura.grupos) encontrados.set(g.id,g);
        if ([...encontrados.values()].some(g=>alvo(g.nome))) break;
        if (i===4) {
          try {
            for (const chat of await client.getChats()) {
              const id=chat.id?._serialized, nome=String(chat.name||'').trim();
              if (id?.endsWith('@g.us') && nome) encontrados.set(id,{id,nome});
            }
          } catch(e) { info += ' | getChats falhou ('+String(e?.name||'Erro').replace(/[^a-z]/gi,'').slice(0,25)+')'; }
        }
      }
      const candidatos = [...encontrados.values()].filter(g=>alvo(g.nome));
      if (!candidatos.length) {
        await status('GRUPO_NAO_LOCALIZADO | '+encontrados.size+' grupos com nome | '+info);
        return;
      }
      etapa = 'salvar candidatos';
      await bucket.getBlockBlobClient('whatsapp/grupos-candidatos.json')
        .uploadData(Buffer.from(JSON.stringify(candidatos)));
      const nomes = candidatos.map(chat => JSON.stringify(chat.nome)).join(', ');
      await status(nomes ? 'GRUPOS_ENCONTRADOS: ' + nomes : 'GRUPO_NAO_LOCALIZADO');
    } catch (erro) {
      const msg = String(erro.message || '').split('\n')[0]
        .replace(/https?:\/\/\S+/gi,'[endereço]').replace(/[\w+/=-]{28,}/g,'[omitido]')
        .replace(/\d{6,}/g,'[omitido]').slice(0,220);
      await status('FALHA em ' + etapa + ': ' + msg);
      process.exitCode = 1;
    } finally {
      try { await client.destroy(); } finally { process.exit(process.exitCode || 0); }
    }
  });
  await client.initialize();
}
main().catch(async () => {
  try { await status('FALHA_AO_RESTAURAR'); } finally { process.exit(1); }
});
