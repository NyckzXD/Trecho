# Trecho — faturamento da frota a partir de CT-e e MDF-e

Importa os XMLs de CT-e, MDF-e e seus eventos e mostra o faturamento por placa, motorista, rota, cliente e período.
Não precisa de planilha: tudo vem dos XMLs.

**Stack:** React + Vite (frontend) · FastAPI + SQLAlchemy (backend) · PostgreSQL (SQLite em desenvolvimento).

## Jeito mais fácil de abrir

Dê dois cliques em **`iniciar.bat`**. Na primeira vez ele instala o que falta (leva alguns minutos e precisa de
internet, do Python 3.11+ e do Node.js) e depois abre o sistema no navegador em http://127.0.0.1:8765.
Deixe a janela preta aberta enquanto usa; fechá-la encerra o sistema. Se o sistema já estiver aberto, o .bat só
abre o navegador. Quando o código das telas muda, ele recompila sozinho.
Se ainda não houver nenhum usuário, ele pede nome, e-mail e senha do primeiro antes de abrir.

## Usuários e login

O sistema só abre depois do login (e-mail e senha). Não há tela de cadastro: quem administra cria as pessoas pelo
terminal, na pasta `backend`:

```powershell
.venv\Scripts\python -m app.usuarios criar
```

Outros comandos: `senha` (define uma senha nova e encerra as sessões abertas), `desativar`, `ativar`, `listar` e
`herdar` (veja abaixo).

Cada usuário tem o próprio banco de dados: o que um importa, os outros não veem, e "Limpar a base" só apaga a base
de quem clicou. Com SQLite, cada base é um arquivo em `backend/dados/usuario_<id>.db`; o `analisador.db` fica só
com os usuários e as sessões. Com PostgreSQL, cada usuário ganha um schema `usuario_<id>` no mesmo banco.

Documentos importados antes dessa separação continuam no `analisador.db` e não aparecem para ninguém até serem
passados a um usuário com `.venv\Scripts\python -m app.usuarios herdar` (pede o e-mail e confirmação).

- Senhas guardadas com scrypt. A sessão fica num cookie HttpOnly; no banco vai só o hash do token.
- "Manter conectado neste computador" deixa a sessão valer 30 dias; sem ele, 12 horas, e o cookie some ao fechar o navegador.
- Depois de 5 senhas erradas em 15 minutos (para o mesmo e-mail ou do mesmo endereço), o login espera 15 minutos.
- Limpar a base (Histórico) apaga os documentos de quem está conectado, não os usuários.

## Como rodar

Primeira vez (instala as dependências):

```powershell
cd backend; python -m venv .venv; .venv\Scripts\pip install -r requirements.txt; cd ..
```

```powershell
cd frontend; npm install; cd ..
```

Depois, em dois terminais:

```powershell
cd backend; .venv\Scripts\python -m uvicorn app.main:app --port 8000
```

```powershell
cd frontend; npm run dev
```

Crie um usuário (veja acima), abra http://localhost:5173, entre e clique em **Carregar dados de exemplo**, ou importe `exemplos\xmls_cte_mdfe.zip`
(gerado por `backend\scripts\gerar_exemplos.py`).

Sem `DATABASE_URL`, o backend usa `backend/analisador.db` (SQLite). Para PostgreSQL: `docker compose up -d` e
`$env:DATABASE_URL = "postgresql+psycopg://auditor:auditor@localhost:5432/auditoria"`.

Testes: `cd backend; .venv\Scripts\python -m pytest`

## Como o faturamento é calculado

- **Faturamento** = soma do `vTPrest` (valor total da prestação) dos CT-e válidos, pela data de emissão do CT-e.
- **CT-e válido**: autorizado (cStat 100/150), sem evento de cancelamento, não substituído (tpCTe 3) nem anulado
  (tpCTe 2). O próprio CT-e de anulação também não soma. Os que ficam de fora aparecem num aviso na Visão geral.
- **Viagem** = um MDF-e autorizado. A placa (veículo de tração), os reboques e o motorista vêm do MDF-e.
  O CT-e herda placa e motorista do MDF-e autorizado mais recente que o lista (se um MDF-e é cancelado e
  reemitido, vale o novo).
- **Motorista**: primeiro condutor do MDF-e, ou o último incluído pelo evento de inclusão de condutor (110114).
  É identificado pelo CPF.
- **CT-e sem MDF-e** entram no total. Placa e motorista vêm do que o próprio CT-e informar, nesta ordem:
  campos `<veic>`/`<moto>` do leiaute 3.00; campos de observação identificados (`ObsCont` com `xCampo` como
  "PLACA", "MOTORISTA", "CPF_MOTORISTA"); e texto livre em `xObs` ("PLACA: ABC1D23 MOTORISTA: NOME CPF: ...").
  No leiaute 4.00 o CT-e não tem mais campos de veículo, por isso a leitura do texto. Se nada for encontrado, o
  CT-e aparece como "Placa não identificada". Quando há MDF-e, ele tem prioridade; se o CT-e informar outra
  placa, o detalhe do CT-e mostra a divergência.
- **Viagem** = o MDF-e. CT-e sem MDF-e que trazem o número de romaneio (`ObsCont` com `xCampo` "Romaneio") são
  agrupados numa viagem por romaneio, que aparece em Viagens e conta nas médias por viagem. Romaneio não traz
  placa: ela só aparece se o próprio CT-e informar ou quando o MDF-e for importado (aí o MDF-e passa a valer).
- Motorista que vem só com o nome é ligado ao CPF quando esse nome já apareceu com CPF (num MDF-e, num CT-e ou no
  cadastro de motoristas).
- **Atribuição manual**: no detalhe da viagem dá para escolher o conjunto (uma placa de tração e até 4 reboques, na
  ordem) e/ou o motorista entre os cadastrados em "Motoristas e placas". Só placas cadastradas como tração entram
  como tração, e só reboques como reboque; as análises por placa seguem pela tração. Ela vale mais que tudo (ordem: manual → MDF-e → CT-e), muda a viagem e todos os CT-e dela e
  entra em todas as análises, filtros e no Excel. Fica guardada pela chave do MDF-e (ou pelo número do romaneio), por
  isso continua valendo ao reimportar ou excluir e importar de novo os mesmos XMLs. O detalhe mostra o que o XML
  informava. "Limpar a base" apaga as atribuições, mas mantém o cadastro.
- **Viagem criada à mão** (botão "Nova viagem"): data, rota (uma já usada ou outra, digitando as cidades), placa, reboques,
  motorista e frete. O **frete informado** aparece na viagem e no Excel, mas não entra no faturamento, que continua sendo a
  soma dos CT-e. "Limpar a base" mantém essas viagens, sem os CT-e.
- **CT-e atribuído à mão**: no detalhe de uma viagem criada à mão ou de um MDF-e, "Atribuir CT-e" coloca nela CT-e já
  importados ou XMLs enviados na hora. Vale mais que o MDF-e que lista o CT-e e que o romaneio; o CT-e herda a placa e o
  motorista da viagem. Fica guardado pela chave do CT-e, então continua valendo ao reimportar. "Tirar da viagem" desfaz.
- **Reimportar** os mesmos XMLs relê os arquivos com a versão atual do leitor, sem duplicar nada.
- **Rota** = município/UF de início → município/UF de fim do CT-e. **Cliente** = tomador do serviço.

## Como a média de consumo é calculada

- **Média (km/L)** = por placa, com os abastecimentos do período filtrado: (último km − primeiro km) ÷ litros de diesel
  colocados depois do primeiro abastecimento. Os do primeiro repõem o que foi gasto antes do período: somam no total de
  litros e no gasto, mas não na média nem no diesel por km. Filtrando outubro, a média é a de outubro.
- A placa precisa de dois km diferentes no período. Sem isso, fica sem média e fora da média da frota.
- **Várias placas**: soma dos km ÷ soma dos litros, não a média das médias.
- **Por mês**: a mesma conta, só com os abastecimentos de cada mês.
- **Por viagem**: vale a média do caminhão no mês da saída. Com os km de saída e chegada (informados no detalhe da viagem),
  ela também tem os litros e o custo do diesel.
- **Arla e diesel do aparelho de refrigeração** somam no gasto, mas não no km/L.
- **Alertas** (não impedem salvar): km menor que o anterior e litros acima da capacidade do tanque cadastrada na placa.
  "A conferir" marca as placas com km fora de ordem ou média fora de 0,5 a 15 km/L.
- **Filtro de motorista**: contam só os trechos entre abastecimentos seguidos dele na mesma placa.
- "Limpar a base" mantém os abastecimentos e apaga os km das viagens, junto com as atribuições.

## Como o gasto é comparado ao faturamento (Resumos)

- **Gasto** = todos os abastecimentos lançados (diesel, Arla e refrigeração). **Sobra** = faturamento − gasto (o card principal da tela). Pedágio, manutenção
  e outros custos não entram, porque não são lançados.
- O abastecimento só tem data, placa e motorista. Nas abas Rota, Cliente, UF de destino e Viagem, e com filtro de cliente, rota,
  UF ou filial, a tela mostra só o faturamento.
- Clicar numa linha da tabela filtra os cards, os gráficos e o Excel por ela; a tabela continua inteira. Clicar de novo desfaz.
  As linhas da aba Viagem não são clicáveis.
- O gasto sobre faturamento é sempre por mês: por dia não diz nada, porque o caminhão abastece num dia e fatura em outro.

## Telas

| Tela         | O que mostra                                                                                                                                                                                |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Visão geral  | Totais (faturamento, viagens, ticket médio, peso, R$/tonelada), gráfico de evolução por dia ou mês, minigráficos por placa, motorista, cliente ou rota no tempo, e os principais de cada um |
| Resumos      | Gasto com abastecimento x faturamento: cards, gráficos por mês ou dia e por caminhão, e tabela por placa, motorista, rota, cliente, UF de destino, mês, dia ou viagem, ordenável |
| Viagens      | Uma linha por MDF-e, romaneio ou viagem criada à mão, com faturamento, peso e CT-e. "Nova viagem" cria uma; no detalhe, atribuição manual de placa, motorista e CT-e                                                                              |
| Abastecimentos | Lançamento manual (placa, data, km, litros, preço por litro, posto, motorista...; o total é calculado), alertas e média por mês, placa e viagem                                                                             |
| CT-e         | Lista de CT-e com filtro por situação (válidos, cancelados, substituídos)                                                                                                                   |
| Motoristas e placas | Cadastro de motoristas (nome, CPF opcional) e placas (tração ou reboque), com "Trazer dos documentos" para começar com o que já aparece nos XMLs. Mostra em quantas viagens cada um está, pelos documentos ou à mão. Quem está atribuído à mão a viagens não é excluído, só desativado |
| Importar XML | Envio de .xml ou .zip (zip dentro de zip funciona). Arquivos repetidos são ignorados                                                                                                        |
| Histórico    | Importações feitas, com opção de excluir uma ou limpar tudo                                                                                                                                 |

Os filtros (período, placa, motorista, cliente, UF de destino, rota) ficam no topo e valem para todas as telas
de análise. Na Visão geral, clicar numa linha aplica aquele filtro. Na tela Viagens, o período usa a data do MDF-e.

**Exportar Excel** gera um arquivo com resumo, abas por placa, motorista, rota, cliente, mês e dia, e as listas
de viagens e CT-e, sempre respeitando os filtros aplicados.

Quando há abastecimentos, o Excel ganha as abas deles, do consumo por mês e por placa (que seguem só os filtros de período,
placa e motorista) e, na aba Viagens, km, média e custo do diesel.

**Baixar XML**: cada CT-e tem um botão para baixar o XML original (na lista e no detalhe), e cada viagem baixa um
.zip com o XML do MDF-e e de todos os CT-e dela. O sistema guarda os XMLs na importação (compactados). Arquivos
importados antes dessa função não têm o XML guardado: importe-os de novo (não duplica nada) para poder baixar.

## API

| Método | Rota                                |                                                                                                                           |
| ------ | ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| POST   | `/api/auth/entrar`                  | `{email, senha, lembrar}`: abre a sessão (cookie)                                                                          |
| GET    | `/api/auth/eu`                      | quem está conectado (401 se ninguém)                                                                                      |
| POST   | `/api/auth/sair`                    | encerra a sessão                                                                                                          |
| GET    | `/api/saude`                        | responde `{ok: true}` sem login (usado pelo `iniciar.bat`)                                                                |
| GET    | `/api/comparativo`                  | faturamento e gasto do filtro: totais, série (`escala=dia\|mes`) e por placa                                              |
| GET    | `/api/comparativo/{dimensao}`       | tabela da tela Resumos; com gasto em placa, motorista, mes e dia                                                          |
| POST   | `/api/importacoes`                  | envia XMLs/zip (campo `arquivos`)                                                                                         |
| GET    | `/api/resumo`                       | totais                                                                                                                    |
| GET    | `/api/agrupado/{dimensao}`          | `placa`, `motorista`, `rota`, `tomador`, `uf_destino`, `uf_origem`, `emitente`, `dia`, `mes`, `viagem`                    |
| GET    | `/api/serie/{dimensao}`             | `placa`, `motorista`, `tomador`, `rota`... ao longo do tempo (`escala=dia\|mes`, `top=8`; o resto vem somado em "Outros") |
| GET    | `/api/viagens`, `/api/viagens/{id}` | viagens (MDF-e) e detalhe com os CT-e                                                                                     |
| GET    | `/api/ctes`                         | CT-e (`situacao=valido` por padrão)                                                                                       |
| GET    | `/api/ctes/{id}/xml`                | XML original do CT-e                                                                                                      |
| GET    | `/api/viagens/{ref}/xml.zip`        | .zip com os XMLs do MDF-e e dos CT-e da viagem (`ref`: `M<id>`, `R<romaneio>` ou `V<id>`)                                          |
| GET/POST | `/api/motoristas`, `/api/veiculos` | cadastro (`PUT`/`DELETE` em `/{id}`; excluir quem está atribuído à mão responde 409)                                       |
| POST   | `/api/cadastros/trazer-dos-documentos` | cadastra as placas e motoristas dos XMLs que ainda não estão no cadastro                                               |
| PUT    | `/api/viagens/{ref}/atribuicao`     | `{veiculo_id, reboque_ids, motorista_id, observacao}`: atribui à mão (`DELETE` remove e volta ao XML)                                 |
| POST   | `/api/viagens`                      | cria uma viagem à mão: `{data, mun_inicio, uf_inicio, mun_fim, uf_fim, frete, veiculo_id, reboque_ids, motorista_id, observacao}` (`PUT`/`DELETE` em `/{ref}`, `ref` = `V<id>`) |
| PUT    | `/api/viagens/{ref}/ctes`           | `{chaves}`: coloca CT-e importados na viagem (`DELETE` em `/{cte_id}` tira)                                                |
| GET/POST | `/api/abastecimentos`             | lista com totais por mês e por placa (`inicio`, `fim`, `placa`, `motorista`, `so_alertas`); `PUT`/`DELETE` em `/{id}`      |
| PUT    | `/api/viagens/{ref}/km`             | `{km_saida, km_chegada}`: hodômetro da viagem (`DELETE` remove)                                                           |
| GET    | `/api/opcoes`                       | valores para os filtros                                                                                                   |
| GET    | `/api/relatorios/faturamento.xlsx`  | relatório Excel                                                                                                           |

Fora `/api/auth/*` e `/api/saude`, todas as rotas exigem login e respondem 401 sem sessão. Todas as consultas aceitam `inicio`, `fim` (AAAA-MM-DD), `placa`, `motorista` (CPF), `tomador` (CNPJ), `rota`,
`uf_origem`, `uf_destino`, `emitente`. Use `placa=-` para "sem placa".

## Estrutura

```
backend/app/
  parsers/xml_fiscal.py  leitura de CT-e, MDF-e e eventos
  vinculo.py             situação de cada CT-e e ligação CT-e → viagem (placa, motorista)
  analise.py             totais, agrupamentos e filtros
  database.py            banco central (contas) e o banco de cada usuário
  autenticacao.py        login, sessões, a proteção das rotas e o banco de quem está conectado
  usuarios.py            cadastro de usuários pelo terminal
  cadastros.py           motoristas, placas e a atribuição manual deles às viagens
  viagens_manuais.py     viagens criadas à mão e CT-e colocados à mão nas viagens
  abastecimentos.py      lançamento de abastecimentos e dos km das viagens
  consumo.py             média e custo do diesel por intervalo, mês, placa e viagem
  exportacao.py          relatório Excel
  exemplos.py            dois meses de XMLs fictícios com cancelamentos, substituição e troca de motorista
frontend/src/
  filtros.tsx            barra de filtros
  paginas/               Entrar, Visão geral, Resumos, Viagens, Abastecimentos, CT-e, Motoristas e placas, Importar, Histórico
```

## Próximo passo

Dashboards e gráficos sobre estes mesmos dados (evolução diária/mensal, ranking de placas e motoristas, mapa de
rotas). Os endpoints `/api/agrupado/*` já entregam as séries prontas para os gráficos.
