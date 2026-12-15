"""FabinhoDicas | Python 3.9+ | Gere com python3 seletor.py.
Guarde historico_v2.sqlite na pasta do script ou em FABINHO_DIR persistente.
Para execução agendada, forneça SHOPEE_APP_ID e SHOPEE_SECRET no ambiente.
Nenhuma mensagem é enviada. Todos os horários são de São Paulo."""
import getpass, hashlib, html, json, os, sqlite3, sys, time, zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

BASE = Path(os.getenv('FABINHO_DIR') or Path(__file__).resolve().parent)
ZONA = ZoneInfo('America/Sao_Paulo')
META = 80
API = 'https://open-api.affiliate.shopee.com.br/graphql'

def pagina(app, secret, n):
    query = '''{ productOfferV2(page: %d, limit: 50) {
      nodes { itemId productName productCatIds priceMin priceMax commissionRate
              sales ratingStar offerLink imageUrl priceDiscountRate }
      pageInfo { hasNextPage }
    }}''' % n
    body = json.dumps({'query': query}).encode()
    for tentativa in range(3):
        stamp = str(int(time.time()))
        sig = hashlib.sha256((app+stamp).encode()+body+secret.encode()).hexdigest()
        headers = {'Content-Type':'application/json',
                   'Authorization':f'SHA256 Credential={app}, Timestamp={stamp}, Signature={sig}'}
        try:
            with urlopen(Request(API,body,headers),timeout=20) as resp:
                result = json.load(resp)
            if not result.get('errors'):
                return result['data']['productOfferV2']
            e = result['errors'][0]
            code = str((e.get('extensions') or {}).get('code') or e.get('code','?'))
            if code != '10000':
                raise RuntimeError('Shopee '+code+' – '+str(e.get('message',''))[:180].replace(secret,'***').replace(app,'***'))
            erro = 'Shopee 10000'
        except HTTPError as e:
            erro = 'HTTP '+str(e.code)
            if e.code < 500 and e.code != 429: raise RuntimeError(erro)
        except (OSError, json.JSONDecodeError):
            erro = 'Falha de conexão ou resposta inválida'
        if tentativa < 2: time.sleep(3*(tentativa+1))
    raise RuntimeError(erro+' após 3 tentativas')

import re, unicodedata
from functools import lru_cache

@lru_cache(maxsize=5000)
def termos(nome):
    texto = unicodedata.normalize('NFKD',nome.casefold()).encode('ascii','ignore').decode()
    return frozenset(re.findall(r'[a-z0-9]+',texto))-set('de em a o e com da do das dos para por um uma'.split())

def semelhante(nome, outros):
    a = termos(nome)
    for b in outros:
        if min(len(a),len(b))>=5 and 2*len(a & b) >= .85*(len(a)+len(b)):
            return True
    return False

def incompleto(nome):
    return bool(re.search(r'(?i)(?:\b(?:e|com|para|de|ou|sem)|[+…]|\.\.\.)$',nome))

def filtrar(p):
    try:
        preco, nota, taxa = map(float,(p['priceMin'],p['ratingStar'],p['commissionRate']))
        vendas = int(p['sales'])
        if not (10 <= preco <= 200 and 4.6 <= nota <= 5 and .08 <= taxa <= 1 and vendas >= 100): return
        if not p.get('imageUrl') or float(p['priceMax'])!=preco or not 10<=float(p['priceDiscountRate'])<100: return
        link = p['offerLink']
        u = urlsplit(link)
        if u.scheme!='https' or not (u.hostname=='shopee.com.br' or (u.hostname or '').endswith('.shopee.com.br')): return
        nome = ' '.join(p['productName'].split())
        if not nome or incompleto(nome) or not p['itemId']: return
        cat = str((p.get('productCatIds') or ['?'])[0])
        valor = ('A partir de ' if float(p.get('priceMax') or 0)!=preco else '')+'R$ '+f'{preco:.2f}'.replace('.',',')
        msg = f'🔥 *{nome}*\n\n💰 *{valor}*\n🛒 {link}\n\nPublicidade • Link de afiliado'
        return dict(id=str(p['itemId']),nome=nome.casefold(),cat=cat,nota=nota,taxa=taxa,
                    vendas=vendas,msg=msg,foto=p.get('imageUrl') or '')
    except (ValueError,TypeError,KeyError,AttributeError,IndexError): return

def escolher(pool, anteriores, hoje):
    ids = {p['id'] for p in anteriores}
    nomes = {p['nome'] for p in anteriores}
    contagem = defaultdict(int)
    for p in hoje: contagem[p['cat']]+=1
    novos = []
    anteriores_termos = [termos(n) for n in nomes]
    pool = [p for p in pool if p['id'] not in ids and p['nome'] not in nomes and not semelhante(p['nome'],anteriores_termos)]
    while len(hoje)+len(novos)<META:
        candidatos = [p for p in pool if p['id'] not in ids and p['nome'] not in nomes]
        if not candidatos: break
        p = max(candidatos,key=lambda x:(-contagem[x['cat']], x['nota'], x['vendas'], x['taxa']))
        novos.append(p)
        pool = [q for q in pool if not semelhante(q['nome'],[termos(p['nome'])])]
        contagem[p['cat']]+=1
        ids.add(p['id'])
        nomes.add(p['nome'])
    return novos

def exportar(dia, itens):
    esc = html.escape
    pagina_html = f'''<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>FabinhoDicas</title>
<style>body{{background:#f4f5ef;color:#153d36;max-width:940px;margin:auto;padding:26px;font:16px system-ui}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:18px}}
article{{background:white;padding:18px;border-radius:18px}}img{{display:block;width:100%;height:220px;object-fit:contain}}
textarea{{box-sizing:border-box;width:100%;height:190px;font:15px/1.4 system-ui;margin:12px 0;padding:10px;border:1px solid #abb;border-radius:8px}}
button{{background:#165748;color:white;border:0;padding:12px 20px;border-radius:20px;cursor:pointer}}</style>
<h1>FabinhoDicas · {len(itens)} ofertas</h1><p>{dia:%d/%m/%Y} · Horários sugeridos em São Paulo. Confira a variação e o preço antes de enviar.</p><main>'''
    textos = []
    for i,p in enumerate(itens):
        minutos = 420+15*i
        hora = f'{minutos//60:02d}:{minutos%60:02d}'
        if i>=64: hora='Reserva'
        textos.append(hora+' | Sugestão de horário\n\n'+p['msg'])
        foto = p['foto']
        imagem = f'<img loading="lazy" referrerpolicy="no-referrer" src="{esc(foto)}" alt="Foto do produto">' if foto.startswith('https://') else ''
        pagina_html += f"""<article><b>{hora}</b> · ★ {p['nota']} · {p['vendas']} vendas · {p['taxa']:.1%} comissão
        {imagem}<textarea aria-label="Anúncio">{esc(p['msg'])}</textarea><button onclick="copiar(this)">Copiar anúncio</button></article>"""
    pagina_html += """</main><script>async function copiar(b){let t=b.previousElementSibling;try{await navigator.clipboard.writeText(t.value);b.innerText='Copiado ✓'}catch{t.focus();t.select();b.innerText='Pressione Ctrl+C'}}</script></html>"""
    destino = BASE/f'ofertas-v2-{dia}.zip'
    with zipfile.ZipFile(destino,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('Painel.html',pagina_html)
        z.writestr('Anuncios.txt','\n\n----------------\n\n'.join(textos))
        z.write(BASE/'historico_v2.sqlite','historico_v2.sqlite')
    print(f'{len(itens)}/{META} ofertas preparadas. Nenhuma enviada.\nArquivo: {destino}')

def main():
    BASE.mkdir(parents=True,exist_ok=True)
    dia = datetime.now(ZONA).date()
    arquivo = BASE/'historico_v2.sqlite'
    if not arquivo.exists() and (BASE/'historico.sqlite').exists():
        origem = sqlite3.connect(BASE/'historico.sqlite')
        copia = sqlite3.connect(arquivo)
        origem.backup(copia)
        copia.close()
        origem.close()
        print('Histórico anterior copiado. O original foi preservado.')
    elif not arquivo.exists():
        print('Sem histórico anterior. Seleção nova.')
    db = sqlite3.connect(arquivo)
    db.execute('CREATE TABLE IF NOT EXISTS ofertas (dia TEXT, dados TEXT)')
    db.execute('BEGIN IMMEDIATE')
    linhas = [(d,json.loads(s)) for d,s in db.execute('SELECT dia,dados FROM ofertas WHERE dia>? ORDER BY rowid',((dia-timedelta(days=7)).isoformat(),))]
    anteriores = [p for d,p in linhas]
    hoje = []
    for d,p in linhas:
        if d!=dia.isoformat(): continue
        if incompleto(p['nome']) or semelhante(p['nome'],[termos(x['nome']) for x in hoje]):
            print('Substituição solicitada:',p['nome'][:65])
            continue
        hoje.append(p)
    if len(hoje)<META:
        app = (os.getenv('SHOPEE_APP_ID') or getpass.getpass('App ID (oculto): ')).strip()
        secret = (os.getenv('SHOPEE_SECRET') or getpass.getpass('Secret (oculto): ')).strip()
        if not app or not secret: raise RuntimeError('Preencha as duas credenciais.')
        pool = {}
        for n in range(1,41):
            try: dados = pagina(app,secret,n)
            except RuntimeError as e:
                if not pool: raise
                print('Consulta interrompida:',e)
                break
            for node in dados['nodes'] or []:
                p = filtrar(node)
                if p: pool[p['id']] = p
            novos = escolher(pool.values(),anteriores,hoje)
            print(f'Página {n} · {len(hoje)+len(novos)}/{META} selecionados')
            if not (dados.get('pageInfo') or {}).get('hasNextPage') or (n>=5 and len(hoje)+len(novos)>=META): break
            time.sleep(1)
        for p in escolher(pool.values(),anteriores,hoje):

            hoje.append(p)
    db.execute('DELETE FROM ofertas WHERE dia=?',(dia.isoformat(),))
    db.executemany('INSERT INTO ofertas VALUES (?,?)',[(dia.isoformat(),json.dumps(p)) for p in hoje])
    db.commit()
    db.close()
    if hoje: exportar(dia,hoje)
    else: print('Nenhuma oferta nova passou nos filtros. Nenhum ZIP gerado.')

if __name__=='__main__':
    try: main()
    except (RuntimeError,OSError,sqlite3.Error) as e: sys.exit(str(e))
    except (KeyError,TypeError,AttributeError): sys.exit('Resposta inesperada da Shopee. Verifique os campos de productOfferV2.')
