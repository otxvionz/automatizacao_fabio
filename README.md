# FabinhoDicas

Automação de ofertas da Shopee para um grupo de WhatsApp. O sistema seleciona produtos pela API de afiliados, confere preço e desconto novamente antes do envio e publica a foto com uma legenda que identifica o link de afiliado.

**Python · Node.js · Azure Functions · Container Apps Jobs · Blob Storage · SQLite**

## Da coleta à publicação

| Etapa | O que acontece |
| --- | --- |
| 06h30 | A função `OfertasDiarias` consulta a Shopee e compara candidatos com o histórico dos últimos sete dias. |
| Seleção | Até 80 ofertas ficam disponíveis em armazenamento privado, incluindo até 16 reservas para um dia completo. |
| 07h às 22h45 | A cada 15 minutos, o publicador confere o grupo e procura uma oferta válida entre até oito candidatos. |
| Envio | O bot reserva o horário e o produto, envia a foto com legenda e registra o retorno do WhatsApp. |

Os horários seguem Brasília. São **64 oportunidades de envio** por dia. Se não houver uma oferta válida com imagem, o bot pula o horário. A reserva ocorre antes do envio para evitar duplicações, então uma falha pode deixar um horário sem publicação.

A versão 9.1 foi testada localmente com dados fictícios. A confirmação do agendamento no Azure e a entrega de fotos no grupo dependem do ambiente de produção.

## Critérios de seleção

- Preço único entre R$ 10 e R$ 200 e desconto de pelo menos 10%.
- Nota mínima de 4,6, pelo menos 100 vendas e comissão mínima de 8% na coleta.
- Foto disponível, link da Shopee e verificação de produtos semelhantes.

## Estrutura

| Caminho | Responsabilidade |
| --- | --- |
| [coleta/](coleta/) | Função agendada, consulta à API, seleção e histórico SQLite |
| [whatsapp/](whatsapp/) | Pareamento, identificação do grupo e envio de mídia com whatsapp-web.js |
| [publicar.py](publicar.py) | Configuração do job, sincronização do horário e consulta de status |
| [tests/](tests/) | Testes de seleção, agenda e legenda sem acesso a serviços externos |

## Testes locais

Na raiz do repositório, use Python 3.10+ e Node.js 20+. Os testes não exigem credenciais.

```bash
python3 -m unittest discover -s tests
node --test tests/*.test.cjs
```

## Configuração no Azure

Os scripts pressupõem infraestrutura existente em Brazil South. Use Bash e a Azure CLI autenticada, com suporte a Container Apps.

1. Prepare uma Function App Python dedicada a `OfertasDiarias`. Configure `SHOPEE_APP_ID`, `SHOPEE_SECRET` e `AzureWebJobsStorage` nas configurações do aplicativo. A conexão deve apontar para a conta de armazenamento usada pelos jobs.
2. Prepare os contêineres privados `fabinho-sessao` e `fabinho-ofertas`, o ambiente `fabinho-env` e a identidade gerenciada `fabinho-envio` com acesso aos blobs necessários. O operador precisa de acesso às chaves de armazenamento, configurações da função e gerenciamento dos jobs.
3. Em uma instalação nova, publique o conteúdo de [coleta/](coleta/) na raiz da Function App com build remoto e aguarde a primeira coleta. O atualizador espera encontrar apenas a função OfertasDiarias, programada para 06h30 ou 07h30.
4. Copie o modelo, preencha os valores localmente e carregue as variáveis no Bash. Use o nome exato de um único grupo autorizado.

```bash
cp .env.example .env
# Edite .env antes de continuar
set -a
source .env
set +a
```

### Operação

Execute os comandos na raiz do projeto, mantendo as pastas ao lado dos scripts.

| Comando | Efeito |
| --- | --- |
| `python3 parear.py` | Inicia o pareamento se ainda não existir sessão salva. |
| `python3 buscar.py` | Localiza o grupo configurado e salva o resultado no armazenamento privado. |
| `python3 publicar.py` | Após digitar ATIVAR, pode reiniciar a coleta, substituir o código da função e agendar envios reais. |
| `python3 publicar.py status` | Consulta a versão, a agenda e o registro mais recente do publicador. |
| `python3 publicar.py parar` | Exclui o job de publicação. A coleta diária continua ativa. |

Se a coleta já estiver às 06h30, o instalador preserva o código existente da função. Para atualizar o seletor nesse caso, publique a pasta de coleta separadamente.

## Privacidade e custos

Mantenha o QR de pareamento, o perfil do navegador, as credenciais e os arquivos de ofertas fora do Git. A integração com WhatsApp Web é não oficial e pode exigir manutenção. Use apenas em grupos que autorizaram os anúncios. O Azure pode cobrar pelo processamento, armazenamento e logs. Este repositório não dispara implantação automática.
