# Auditor Fiscal — Fase 1 (MVP)

Recebe XMLs de NF-e e CT-e e planilhas de controle, organiza os dados e aponta problemas que costumam passar
despercebidos em processos manuais: documentos duplicados, fretes cobrados duas vezes, XMLs adulterados ou sem
autorização, e divergências entre a planilha e os documentos.

**Stack:** React + Vite (frontend) · FastAPI + SQLAlchemy (backend) · PostgreSQL (SQLite em desenvolvimento).

## Como rodar

```powershell
# backend
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

```powershell
# frontend (outro terminal)
cd frontend
npm install
npm run dev
```

Abra http://localhost:5173 e clique em **Carregar dados de exemplo**, ou importe os arquivos da pasta `exemplos/`.

Sem `DATABASE_URL`, o backend usa `backend/auditoria.db` (SQLite). Para PostgreSQL:

```powershell
docker compose up -d
$env:DATABASE_URL = "postgresql+psycopg://auditor:auditor@localhost:5432/auditoria"
```

Testes: `cd backend; .venv\Scripts\python -m pytest`

## O que a Fase 1 faz

| Requisito | Onde |
|---|---|
| Upload de XML em lote (.xml soltos ou .zip) | `POST /api/importacoes/xml` · tela *Importar arquivos* |
| Leitura de NF-e (55) e CT-e (57), com ou sem protocolo | `app/parsers/xml_fiscal.py` |
| Importação de planilha Excel/CSV com reconhecimento automático de colunas | `app/parsers/planilha.py` |
| Identificação de duplicidades | `app/auditoria.py` |
| Comparação documentos × planilha | `app/auditoria.py` (`_conciliar`) |
| Relatório de inconsistências com ação sugerida | tela *Inconsistências* |
| Exportação para Excel | `/api/relatorios/inconsistencias.xlsx`, `documentos.xlsx`, `planilha.xlsx` |

### Verificações

**Duplicidade**
- `DUP_CHAVE` mesma chave de acesso em arquivos com conteúdo diferente (arquivo idêntico é só ignorado na importação)
- `DUP_NUMERO` mesmo número/série/emitente com chaves diferentes
- `DUP_FRETE` a mesma NF-e transportada por mais de um CT-e (risco de frete pago em dobro)
- `DUP_REGISTRO` documento lançado mais de uma vez na planilha

**Documento**
- `CHAVE_INVALIDA` dígito verificador da chave (aceita CNPJ alfanumérico)
- `CHAVE_DIVERGENTE` CNPJ, modelo, série ou número da chave diferentes do conteúdo do XML (sinal de edição)
- `CNPJ_INVALIDO`, `SEM_AUTORIZACAO` (sem protocolo ou cStat ≠ 100/150), `TOTAL_DIVERGENTE` (itens/componentes ≠ total),
  `VALOR_ZERADO`, `DATA_FUTURA`

**Conciliação** (só roda quando há XML e planilha; casa por chave, ou por número + série/CNPJ)
- `REGISTRO_SEM_DOC` lançamento sem XML · `DOC_SEM_REGISTRO` XML sem lançamento (só para o tipo de documento que a planilha controla)
- `VALOR_DIVERGENTE`, `PLACA_DIVERGENTE`, `DATA_DIVERGENTE`, `PESO_DIVERGENTE`, `CHAVE_REGISTRO_INVALIDA`

A auditoria é recalculada inteira a cada importação ou exclusão, então o resultado sempre reflete a base atual.

### Planilha: nomes de coluna reconhecidos

Sem acento, maiúsculas ou preposições ("Nº do CT-e" vira `cte`). Precisa de pelo menos chave **ou** número.
`chave`/`chave de acesso` · `número`/`nf`/`nf-e`/`ct-e`/`documento` · `série` · `data`/`emissão` · `cnpj` ·
`valor`/`valor total`/`valor do frete`/`frete` · `placa`/`veículo` · `peso`/`peso bruto`. A lista fica em `ALIASES`.

> Dica: formate a coluna de chave como **texto** no Excel. Como número, o Excel arredonda os 44 dígitos (o sistema avisa).

## Estrutura

```
backend/app/
  main.py            API (importação, consulta, exportação)
  models.py          Importacao, Documento, Registro, Inconsistencia
  auditoria.py       motor de regras + catálogo com gravidade e ação sugerida
  parsers/           leitura de XML fiscal e de planilhas
  validacao.py       chave de acesso, CNPJ/CPF, números e datas em formato brasileiro
  exemplos.py        gera o lote de demonstração (CT-e/NF-e com problemas plantados)
frontend/src/
  paginas/           Painel, Importar, Inconsistências, Documentos, Planilha, Histórico
```

## Próximos passos (Fase 2)

Usuários e permissões, múltiplas empresas (coluna `empresa_id` nas tabelas e filtro por tenant), status das
pendências (aberta/justificada/resolvida, com histórico), indicadores por veículo e período, e migrações com Alembic.
