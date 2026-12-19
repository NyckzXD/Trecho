import os
import pathlib
import tempfile

_db = pathlib.Path(tempfile.mkdtemp()) / "teste.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_db.as_posix()}"

import pytest  # noqa: E402

EMAIL_TESTE = "teste@trecho.local"
SENHA_TESTE = "senha-de-teste-123"


@pytest.fixture
def usuario_teste():
    """Garante um usuário ativo com senha conhecida e zera o contador de tentativas."""
    from sqlalchemy import select

    from app.autenticacao import gerar_hash, limpar_tentativas
    from app.database import SessionLocal, migrar
    from app.models import Usuario

    migrar()
    limpar_tentativas()
    with SessionLocal() as db:
        u = db.scalar(select(Usuario).where(Usuario.email == EMAIL_TESTE))
        if u is None:
            db.add(Usuario(nome="Pessoa de Teste", email=EMAIL_TESTE, senha_hash=gerar_hash(SENHA_TESTE)))
        else:
            u.ativo = True
            u.senha_hash = gerar_hash(SENHA_TESTE)
        db.commit()
    return EMAIL_TESTE, SENHA_TESTE


@pytest.fixture
def dados(usuario_teste):
    """Abre o banco de dados do usuário de teste: `with dados() as db:`."""
    from sqlalchemy import select

    from app.database import SessionLocal, abrir_dados
    from app.models import Usuario

    with SessionLocal() as db:
        uid = db.scalar(select(Usuario.id).where(Usuario.email == EMAIL_TESTE))
    return lambda: abrir_dados(uid)
