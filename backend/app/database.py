"""Bancos do Trecho.

- Banco central (DATABASE_URL, ou backend/analisador.db): só contas e sessões de login.
- Um banco de dados por usuário com as importações, MDF-e, CT-e, eventos e XMLs dele.
  * SQLite: um arquivo por usuário em backend/dados/usuario_<id>.db (ao lado do banco central).
  * PostgreSQL: um schema por usuário (usuario_<id>) no mesmo banco.
  Assim nenhuma consulta precisa lembrar de filtrar por usuário: cada sessão só enxerga o banco de quem entrou.
"""

import os
import threading
from pathlib import Path

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# PostgreSQL em produção (ex.: postgresql+psycopg://usuario:senha@localhost:5432/analisador).
# Sem DATABASE_URL, usa SQLite local para facilitar o desenvolvimento.
_SQLITE_PADRAO = Path(__file__).resolve().parents[1] / "analisador.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{_SQLITE_PADRAO.as_posix()}")
SQLITE = DATABASE_URL.startswith("sqlite")


def _criar_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


engine = _criar_engine(DATABASE_URL)  # banco central
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class BaseContas(DeclarativeBase):
    """Tabelas do banco central (usuários e sessões)."""


class Base(DeclarativeBase):
    """Tabelas que existem uma vez por usuário (os documentos fiscais)."""


def get_contas():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------- banco de cada usuário ----------

def pasta_dados() -> Path:
    """Onde ficam os arquivos SQLite dos usuários: a pasta 'dados' ao lado do banco central."""
    return Path(engine.url.database).resolve().parent / "dados"


def _schema(usuario_id: int) -> str:
    return f"usuario_{int(usuario_id)}"


_engines: dict[int, Engine] = {}
_trava = threading.Lock()


def engine_do_usuario(usuario_id: int) -> Engine:
    """Engine já migrada do banco do usuário. Criada (com as tabelas) no primeiro uso."""
    usuario_id = int(usuario_id)
    with _trava:
        eng = _engines.get(usuario_id)
        if eng is None:
            if SQLITE:
                pasta = pasta_dados()
                pasta.mkdir(parents=True, exist_ok=True)
                eng = _criar_engine(f"sqlite:///{(pasta / f'usuario_{usuario_id}.db').as_posix()}")
            else:
                schema = _schema(usuario_id)
                with engine.begin() as con:
                    con.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
                eng = engine.execution_options(schema_translate_map={None: schema})
            _migrar_dados(eng, None if SQLITE else _schema(usuario_id))
            _engines[usuario_id] = eng
        return eng


def abrir_dados(usuario_id: int) -> Session:
    """Sessão no banco do usuário. Use com `with abrir_dados(id) as db:`."""
    return Session(bind=engine_do_usuario(usuario_id), autoflush=False, expire_on_commit=False)


def esquecer_engines() -> None:
    """Fecha as conexões abertas dos bancos de usuário (testes e comandos de manutenção)."""
    with _trava:
        for eng in _engines.values():
            eng.dispose()
        _engines.clear()


# ---------- migrações ----------

# Colunas adicionadas depois da primeira versão: (tabela, coluna, tipo SQL).
_COLUNAS_NOVAS = [
    ("ctes", "fonte_veiculo_xml", "VARCHAR(10)"),
    ("ctes", "origem_veiculo", "VARCHAR(10)"),
    ("ctes", "romaneio", "VARCHAR(60)"),
    ("ctes", "viagem_chave", "VARCHAR(64)"),
    ("mdfes", "placa_viagem", "VARCHAR(10)"),
    ("mdfes", "origem_manual", "BOOLEAN DEFAULT FALSE"),
    ("atribuicoes", "reboque_ids", "JSON"),
    ("mdfes", "reboques_viagem", "JSON"),
    ("veiculos", "capacidade_tanque", "INTEGER"),
    ("abastecimentos", "preco_litro", "NUMERIC(9, 4)"),
]

# Colunas que o sistema deixou de usar e que, por serem obrigatórias, impediriam gravar linhas novas.
_COLUNAS_REMOVIDAS = [("abastecimentos", "tanque_cheio"), ("abastecimentos", "falta_anterior")]


def _acrescentar_colunas(eng: Engine, schema: str | None) -> None:
    insp = inspect(eng)
    tabelas = insp.get_table_names(schema=schema)
    prefixo = f'"{schema}".' if schema else ""
    with eng.begin() as con:
        for tabela, coluna, tipo in _COLUNAS_NOVAS:
            if tabela in tabelas and coluna not in {c["name"] for c in insp.get_columns(tabela, schema=schema)}:
                con.execute(text(f"ALTER TABLE {prefixo}{tabela} ADD COLUMN {coluna} {tipo}"))


def _remover_colunas(eng: Engine, schema: str | None) -> None:
    insp = inspect(eng)
    prefixo = f'"{schema}".' if schema else ""
    with eng.begin() as con:
        for tabela, coluna in _COLUNAS_REMOVIDAS:
            if coluna in {c["name"] for c in insp.get_columns(tabela, schema=schema)}:
                con.execute(text(f"ALTER TABLE {prefixo}{tabela} DROP COLUMN {coluna}"))


def _migrar_dados(eng: Engine, schema: str | None) -> None:
    Base.metadata.create_all(eng)
    _acrescentar_colunas(eng, schema)
    _remover_colunas(eng, schema)


def migrar() -> None:
    """Cria as tabelas do banco central (sem apagar dados).

    Os bancos de cada usuário são criados e migrados quando ele entra pela primeira vez depois de cada início.
    Bancos de antes da separação por usuário guardam os documentos no banco central; eles continuam lá até o
    comando `python -m app.usuarios herdar` passá-los para alguém. Por isso as colunas novas também são
    acrescentadas nessas tabelas antigas, se existirem.
    """
    from . import models  # noqa: F401  registra as tabelas

    BaseContas.metadata.create_all(engine)
    _acrescentar_colunas(engine, None)
