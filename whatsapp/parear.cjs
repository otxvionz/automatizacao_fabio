const { Client, LocalAuth } = require('whatsapp-web.js');
const { ManagedIdentityCredential } = require('@azure/identity');
const { BlobServiceClient } = require('@azure/storage-blob');
const qr = require('qrcode');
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
  if (await session.exists()) {
    await status('JA_EXISTE');
    return;
  }
  const client = new Client({
    authStrategy: new LocalAuth({clientId: 'fabinho', dataPath: '/tmp/wa'}),
    puppeteer: {headless: true, executablePath: chromium.executablePath(),
      args: ['--no-sandbox','--disable-dev-shm-usage']}
  });
  let pending = Promise.resolve();
  let saving = false;
  client.on('qr', value => {
    pending = pending.then(async () => {
      if (!saving) await status(await qr.toString(value, {type:'utf8', small:true}));
    });
    pending.catch(() => process.exit(1));
  });
  client.once('ready', async () => {
    saving = true;
    try {
      await pending;
      await status('CONECTADO: salvando a sessão. Aguarde.');
      await new Promise(resolve => setTimeout(resolve, 65000));
      await client.destroy();
      execFileSync('tar',['-czf','/tmp/perfil.tar.gz','-C','/tmp/wa','session-fabinho']);
      await session.uploadFile('/tmp/perfil.tar.gz',{conditions:{ifNoneMatch:'*'}});
      await status('SESSAO_SALVA');
      process.exit(0);
    } catch { await status('FALHA_AO_SALVAR'); process.exit(1); }
  });
  await client.initialize();
}
main().catch(async () => {
  try { await status('FALHA_NO_PAREAMENTO'); } finally { process.exit(1); }
});
