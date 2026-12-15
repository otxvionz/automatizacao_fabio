"""Execute no Azure Cloud Shell Bash com python3 buscar.py."""
import base64
import json
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

import os
GRUPO = os.environ["AZURE_RESOURCE_GROUP"]
DESTINO = os.environ["WHATSAPP_GROUP"].strip()
if not DESTINO: raise SystemExit("Defina WHATSAPP_GROUP.")
CONTA = os.environ["AZURE_STORAGE_ACCOUNT"]
CONTAINER = "fabinho-sessao"
JOB = "fabinho-localizar"
BASE = Path(__file__).resolve().parent
JS = (BASE / "whatsapp" / "buscar.cjs").read_text(encoding="utf-8")
def az(*args, quiet=False):
    result = subprocess.run(["az", *args], text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL if quiet else None, check=True)
    return result.stdout.strip()

def main():
    prefix = "buscas/" + uuid.uuid4().hex
    def resource(kind, name, field):
        return az(*kind.split(), "show", "-g", GRUPO, "-n", name, "--query", field, "-o", "tsv")
    identity = resource("identity", "fabinho-envio", "id")
    client_id = resource("identity", "fabinho-envio", "clientId")
    env = resource("containerapp env", "fabinho-env", "id")
    # O Cloud Shell lê a tela privada com a chave em memória, sem exibi-la.
    key = az("storage","account","keys","list","-g",GRUPO,"-n",CONTA,
             "--query","[0].value","-o","tsv")
    if not key:
        raise SystemExit("O Cloud Shell não conseguiu abrir o armazenamento da sessão.")
    script = """set -eu
mkdir -p /tmp/parear
cd /tmp/parear
export PUPPETEER_SKIP_DOWNLOAD=true
npm install --no-audit --no-fund whatsapp-web.js@1.34.7 playwright-core@1.66.0 @azure/identity@4 @azure/storage-blob@12
printf '%s' "$PROGRAMA" | base64 -d > parear.cjs
exec node parear.cjs
"""
    values = {"CONTA":CONTA, "CLIENT_ID":client_id, "PREFIXO":prefix,
              "WHATSAPP_GROUP":DESTINO, "PROGRAMA":base64.b64encode(JS.encode()).decode()}
    spec = {"location":"brazilsouth","identity":{"type":"UserAssigned","userAssignedIdentities":{identity:{}}},
            "properties":{"environmentId":env,"configuration":{"triggerType":"Manual","replicaTimeout":420,
              "replicaRetryLimit":0,"manualTriggerConfig":{"parallelism":1,"replicaCompletionCount":1}},
              "template":{"containers":[{"name":"parear","image":"mcr.microsoft.com/playwright:v1.66.0-noble",
                  "resources":{"cpu":1,"memory":"2Gi"},"command":["/bin/bash","-ec"],"args":[script],
                  "env":[{"name":k,"value":v} for k,v in values.items()]}]}}}
    with tempfile.TemporaryDirectory() as folder:
        template = Path(folder)/"job.yaml"
        template.write_text(json.dumps(spec))
        existing = az("containerapp","job","list","-g",GRUPO,"--query",
                      f"[?name=='{JOB}'].name","-o","tsv")
        verb = "update" if existing else "create"
        print("Preparando a consulta dos grupos...", flush=True)
        az("containerapp","job",verb,"-n",JOB,"-g",GRUPO,"--yaml",str(template),"-o","none")
        execution = az("containerapp","job","start","-g",GRUPO,"-n",JOB,"--query","name","-o","tsv")
        print("Aguardando o resultado. Deixe este terminal aberto.", flush=True)
        end = time.monotonic()+460
        previous = ""
        lastcheck = 0
        while time.monotonic()<end:
            path = Path(folder)/"tela.txt"
            result = subprocess.run(["az","storage","blob","download","--account-name",CONTA,
                "--auth-mode","key","-c",CONTAINER,"-n",prefix+"/tela.txt","-f",str(path),
                "--overwrite","--only-show-errors","-o","none"],stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,env={**os.environ,"AZURE_STORAGE_KEY":key})
            if result.returncode==0:
                screen = path.read_text()
                if screen != previous:
                    print(screen,flush=True)
                    previous = screen
                if screen.startswith(("GRUPOS_ENCONTRADOS:", "GRUPO_NAO_LOCALIZADO", "FALHA")):
                    break
            if time.monotonic()-lastcheck>35:
                state = resource_state(execution)
                if state in ("Failed","Stopped","Degraded"):
                    print("Estado da execução:",state)
                    break
                lastcheck=time.monotonic()
            time.sleep(4)
        else:
            print("Tempo esgotado. Verifique a execução antes de tentar novamente.")
        subprocess.run(["az","storage","blob","delete","--account-name",CONTA,"--auth-mode","key",
            "-c",CONTAINER,"-n",prefix+"/tela.txt","--only-show-errors","-o","none"],
            env={**os.environ,"AZURE_STORAGE_KEY":key},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def resource_state(execution):
    return az("containerapp","job","execution","list","-n",JOB,"-g",GRUPO,
              "--query",f"[?name=='{execution}'].properties.status | [0]","-o","tsv")

if __name__ == "__main__":
    main()
