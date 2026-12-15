import os, tempfile, logging, time
from pathlib import Path
import azure.functions as func
from azure.storage.blob import BlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
import seletor

app = func.FunctionApp()

def gerar(container):
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        seletor.BASE = pasta
        arquivo = pasta/'historico_v2.sqlite'
        try:
            arquivo.write_bytes(container.download_blob(arquivo.name).readall())
        except ResourceNotFoundError:
            pass
        if not all(os.getenv(k) for k in ('SHOPEE_APP_ID','SHOPEE_SECRET')):
            raise RuntimeError('Credenciais da Shopee ausentes')
        seletor.main()
        ofertas = next(pasta.glob('ofertas-v2-*.zip'), None)
        if ofertas is None:
            raise RuntimeError('Nenhuma oferta elegível')
        container.upload_blob('ofertas/'+ofertas.name, ofertas.read_bytes(), overwrite=True)
        container.upload_blob(arquivo.name,arquivo.read_bytes(),overwrite=True)
        logging.info('Gravado %s', ofertas.name)

@app.timer_trigger(schedule="0 30 9 * * *", arg_name="timer", run_on_startup=False, use_monitor=True)
def OfertasDiarias(timer: func.TimerRequest):
    container = BlobServiceClient.from_connection_string(os.environ['AzureWebJobsStorage']).get_container_client('fabinho-ofertas')
    for tentativa in range(3):
        try:
            gerar(container)
            return
        except Exception:
            if tentativa==2: raise
            time.sleep(30)
