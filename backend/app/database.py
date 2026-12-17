import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# PostgreSQL em produção (ex.: postgresql+psycopg://usuario:senha@localhost:5432/analisador).
# Sem DATABASE_URL, usa SQLite local para facilitar o desenvolvimento.
_SQLITE_PADRAO = Path(__file__).resolve().parents[1] / "analisador.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{_SQLITE_PADRAO.as_posix()}")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Colunas adicionadas depois da primeira versão: (tabela, coluna, tipo SQL).
_COLUNAS_NOVAS = [
    ("ctes", "fonte_veiculo_xml", "VARCHAR(10)"),
    ("ctes", "origem_veiculo", "VARCHAR(10)"),
    ("ctes", "romaneio", "VARCHAR(60)"),
    ("ctes", "viagem_chave", "VARCHAR(64)"),
]


def migrar() -> None:
    """Cria tabelas e acrescenta colunas novas em bancos já existentes (sem apagar dados)."""
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    with engine.begin() as con:
        for tabela, coluna, tipo in _COLUNAS_NOVAS:
            if tabela in insp.get_table_names() and coluna not in {c["name"] for c in insp.get_columns(tabela)}:
                con.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}"))
