"""Execute no Azure Cloud Shell Bash com python3 publicar.py."""
import sys, time, uuid
import base64
import json
from pathlib import Path
import subprocess
import tempfile

import os
GRUPO = os.environ["AZURE_RESOURCE_GROUP"]
DESTINO = os.environ["WHATSAPP_GROUP"].strip()
if not DESTINO: raise SystemExit("Defina WHATSAPP_GROUP.")
CONTA = os.environ["AZURE_STORAGE_ACCOUNT"]
CONTAINER = "fabinho-sessao"
JOB = "fabinho-publicar"
BASE = Path(__file__).resolve().parent
JS = (BASE / "whatsapp" / "publicar.cjs").read_text(encoding="utf-8")
def az(*args, quiet=False):
    result = subprocess.run(["az", *args], text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL if quiet else None, check=True)
    return result.stdout.strip()

FILES = {name: (BASE / "coleta" / name).read_text(encoding="utf-8")
         for name in ("function_app.py", "seletor.py", "host.json", "requirements.txt")}
APP=os.environ["FABINHO_FUNCTION_APP"]
def timer():
    rows=json.loads(az('functionapp','function','list','-g',GRUPO,'-n',APP,'-o','json'))
    if not rows: return None
    if len(rows)!=1 or rows[0]['name'].split('/')[-1]!='OfertasDiarias':
        raise SystemExit('Não encontrei exclusivamente OfertasDiarias. Confira o aplicativo antes de atualizar.')
    return next((' '.join((b.get('schedule') or '').split()) for b in rows[0]['config']['bindings'] if b['type'].lower()=='timertrigger'),None)

ALVO='0 30 9 * * *'
ANTIGO='0 30 10 * * *'
def sincronizar(tentativas):
    app_id=az('functionapp','show','-g',GRUPO,'-n',APP,'--query','id','-o','tsv')
    if not app_id.lower().endswith('/sites/'+APP.lower()): raise SystemExit('Aplicativo não confirmado.')
    url='https://management.azure.com'+app_id+'/syncfunctiontriggers?api-version=2016-08-01'
    for n in range(tentativas):
        if n in (0,5,12):
            try: az('rest','--method','post','--url',url,'-o','none')
            except subprocess.CalledProcessError: print('Sincronização pendente. Consultando horário...')
        try:
            atual=timer()
            print('Coleta UTC:',atual,flush=True)
            if atual==ALVO: return True
            if atual not in (ANTIGO,None): raise SystemExit('Horário inesperado. Envios preservados.')
        except subprocess.CalledProcessError: pass
        time.sleep(8)
    return False

def instalar_coleta():
    import zipfile
    atual=timer()
    if atual==ALVO: return
    if atual!=ANTIGO: raise SystemExit('Horário inesperado. Envios preservados.')
    print('Sincronizando a coleta já enviada...',flush=True)
    if sincronizar(4): return
    print('Reiniciando somente o aplicativo de coleta...',flush=True)
    az('functionapp','restart','-g',GRUPO,'-n',APP,'-o','none')
    time.sleep(20)
    if sincronizar(6): return
    if timer()!=ANTIGO: raise SystemExit('Confira a coleta antes de prosseguir. Envios preservados.')
    with tempfile.TemporaryDirectory() as tmp:
        pacote=Path(tmp)/'coleta.zip'
        with zipfile.ZipFile(pacote,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in FILES.items(): z.writestr(k,v)
        print('Atualizando a coleta. Aguarde a confirmação no Azure.',flush=True)
        az('functionapp','deployment','source','config-zip','-g',GRUPO,'-n',APP,'--src',str(pacote),'--build-remote','true','--timeout','900','-o','none')
    if not sincronizar(18):
        raise SystemExit('Coleta das 06h30 sem confirmação. Agenda de publicação preservada. Consulte o histórico de implantação no Azure.')

def verificar():
    raw=az("containerapp","job","show","-g",GRUPO,"-n",JOB,"--query","{cron:properties.configuration.scheduleTriggerConfig.cronExpression,code:properties.template.containers[0].env[?name=='PROGRAMA'].value | [0]}","-o","json")
    job=json.loads(raw)
    source=base64.b64decode(job.get("code") or "").decode()
    import re
    match=re.search(r"const version=['\"]([a-z0-9-]+)",source)
    rev=match[1] if match else "desconhecida"
    print("Versão no Azure",rev,"| Cron UTC",job.get("cron"))
    print("Envio com foto detectado" if "sendMessage(id,media," in source else "Envio com foto não confirmado")
    return source,job.get("cron")

def main():
    if sys.argv[1:]==["parar"]:
        az("containerapp","job","delete","-g",GRUPO,"-n",JOB,"--yes")
        print("Agendamento fabinho-publicar removido.")
        return
    if sys.argv[1:]==["status"]:
        verificar()
        print("Coleta UTC",timer())
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"status.txt"
            az("storage","blob","download","--account-name",CONTA,"--auth-mode","key","-c",CONTAINER,"-n","envios/status/tela.txt","-f",str(f),"--only-show-errors","-o","none")
            print(f.read_text())
        return
    if len(sys.argv)>1: raise SystemExit("Use publicar.py, publicar.py status ou publicar.py parar")
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/"grupos.json"
        az("storage","blob","download","--account-name",CONTA,"--auth-mode","key","-c",CONTAINER,"-n","whatsapp/grupos-candidatos.json","-f",str(f),"--only-show-errors","-o","none")
        groups=json.loads(f.read_text())
        if len([g for g in groups if g.get("nome","").strip()==DESTINO and g.get("id","").endswith("@g.us")])!=1:
            raise SystemExit("O grupo não apareceu uma única vez com o nome esperado. Nada agendado.")
    import hashlib,urllib.request
    print("Verificando a API da Shopee com os produtos de hoje. Nenhum envio nesta etapa.")
    raw=az('functionapp','config','appsettings','list','-g',GRUPO,'-n',APP,'--query',"[?name=='SHOPEE_APP_ID' || name=='SHOPEE_SECRET']",'-o','json',quiet=True)
    creds={v['name']:v['value'] for v in json.loads(raw)}
    app=creds.get('SHOPEE_APP_ID')
    secret=creds.get('SHOPEE_SECRET')
    if not app or not secret: raise SystemExit('Credenciais indisponíveis. Agenda preservada.')
    import types
    with tempfile.TemporaryDirectory() as tmp:
        bot=types.ModuleType('seletor')
        bot.__file__=str(Path(tmp)/'seletor.py')
        exec(FILES['seletor.py'],bot.__dict__)
        amostra=bot.pagina(app,secret,1)['nodes']
        itens=[{'id':p['itemId']} for p in amostra if p.get('itemId') and p.get('imageUrl')]
    for item in itens[:6]:
        ident=str(int(item['id']))
        query='{productOfferV2(itemId:'+ident+',limit:1){nodes{itemId productName priceMin priceMax priceDiscountRate ratingStar sales offerLink imageUrl}}}'
        body=json.dumps({'query':query}).encode()
        ts=str(int(time.time()))
        sig=hashlib.sha256((app+ts).encode()+body+secret.encode()).hexdigest()
        req=urllib.request.Request('https://open-api.affiliate.shopee.com.br/graphql',body,{'Content-Type':'application/json','Authorization':f'SHA256 Credential={app}, Timestamp={ts}, Signature={sig}'})
        try:
            with urllib.request.urlopen(req,timeout=15) as res: data=json.load(res)
        except Exception: raise SystemExit('Consulta à Shopee falhou. Agendamento preservado.')
        if data.get('errors'): raise SystemExit('Shopee recusou a consulta por item ou desconto. Agendamento preservado.')
        nodes=data['data']['productOfferV2']['nodes']
        if nodes and str(nodes[0]['itemId'])==ident and nodes[0].get('imageUrl') and nodes[0].get('priceDiscountRate') is not None:
            print('Consulta por produto aceita. Desconto informado na amostra:',nodes[0]['priceDiscountRate'],'%')
            break
    else: raise SystemExit('Sem resposta válida na amostra. Agendamento preservado.')
    prefix = "envios/status"
    def resource(kind, name, field):
        return az(*kind.split(), "show", "-g", GRUPO, "-n", name, "--query", field, "-o", "tsv")
    identity = resource("identity", "fabinho-envio", "id")
    client_id = resource("identity", "fabinho-envio", "clientId")
    env = resource("containerapp env", "fabinho-env", "id")
    print(f"Destino exclusivo: {DESTINO}. Até 64 anúncios por dia, 07h às 22h45 a cada 15 minutos (Brasília).")
    print("Só preços únicos com 10% ou mais de desconto. Copia as duas credenciais Shopee para segredos do job.")
    print("Foto do produto e anúncio juntos. Até 8 opções por horário, sem reenviar anúncios antigos.")
    print("Próximo envio real no horário regular. Não repete anúncios já reservados. Usa créditos Azure.")
    print("Sincroniza OfertasDiarias. Se necessário, reinicia o aplicativo de coleta e republica o código. Próxima coleta às 06h30, meta de 80 ofertas. A lista atual fica intacta.")
    if input("Digite ATIVAR para agendar os envios reais: ").strip()!="ATIVAR": return
    instalar_coleta()
    print("Coleta confirmada às 06h30 de Brasília.")
    script = """set -eu
mkdir -p /tmp/parear
cd /tmp/parear
export PUPPETEER_SKIP_DOWNLOAD=true
env -u SHOPEE_SECRET -u SHOPEE_APP_ID npm install sql.js@1.13.0 adm-zip@0.5.16 --no-audit --no-fund whatsapp-web.js@1.34.8 playwright-core@1.66.0 @azure/identity@4 @azure/storage-blob@12
printf '%s' "$PROGRAMA" | base64 -d > parear.cjs
exec node parear.cjs
"""
    rev="v91-"+uuid.uuid4().hex[:8]
    code=JS.replace("__REV__",rev)
    values = {"CONTA":CONTA, "CLIENT_ID":client_id, "PREFIXO":prefix,
              "WHATSAPP_GROUP":DESTINO, "PROGRAMA":base64.b64encode(code.encode()).decode()}
    spec = {"location":"brazilsouth","identity":{"type":"UserAssigned","userAssignedIdentities":{identity:{}}},
            "properties":{"environmentId":env,"configuration":{"triggerType":"Schedule","replicaTimeout":420,
              "replicaRetryLimit":0,"scheduleTriggerConfig":{"cronExpression":"0,15,30,45 0,1,10-23 * * *","parallelism":1,"replicaCompletionCount":1}},
              "template":{"containers":[{"name":"parear","image":"mcr.microsoft.com/playwright:v1.66.0-noble",
                  "resources":{"cpu":1,"memory":"2Gi"},"command":["/bin/bash","-ec"],"args":[script],
                  "env":[{"name":k,"value":v} for k,v in values.items()]}]}}}
    with tempfile.TemporaryDirectory() as folder:
        props=spec['properties']
        props['configuration']['secrets']=[{'name':'shopee-app','value':app},{'name':'shopee-secret','value':secret}]
        props['template']['containers'][0]['env'].extend([{'name':'SHOPEE_APP_ID','secretRef':'shopee-app'},{'name':'SHOPEE_SECRET','secretRef':'shopee-secret'}])
        template = Path(folder)/"job.yaml"
        template.write_text(json.dumps(spec))
        existing = az("containerapp","job","list","-g",GRUPO,"--query",
                      f"[?name=='{JOB}'].name","-o","tsv")
        verb = "update" if existing else "create"
        print("Configurando o agendamento...", flush=True)
        try:
            az("containerapp","job",verb,"-n",JOB,"-g",GRUPO,"--yaml",str(template),"-o","none",quiet=True)
        except subprocess.CalledProcessError:
            raise SystemExit("Coleta atualizada, mas houve erro ao atualizar os envios. Confira o agendamento antes de tentar novamente.")
        active,cron=verificar()
        if active!=code or cron!="0,15,30,45 0,1,10-23 * * *":
            raise SystemExit("ATENÇÃO: não foi possível confirmar a instalação da v9 e sua agenda.")
        print("Atualização confirmada.",rev,flush=True)
        print("Consulte 5 minutos após o próximo horário com python3 publicar.py status")
if __name__=="__main__": main()
