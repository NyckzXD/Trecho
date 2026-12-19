"""Cadastro de usuários pelo terminal (não há tela de administração ainda).

Na pasta backend:
    .venv\\Scripts\\python -m app.usuarios criar        cria um usuário (pergunta nome, e-mail e senha)
    .venv\\Scripts\\python -m app.usuarios senha        define uma senha nova para um e-mail
    .venv\\Scripts\\python -m app.usuarios desativar    impede um e-mail de entrar (e encerra as sessões dele)
    .venv\\Scripts\\python -m app.usuarios ativar       libera de novo
    .venv\\Scripts\\python -m app.usuarios listar
    .venv\\Scripts\\python -m app.usuarios existe       sai com código 0 se há algum usuário ativo (usado pelo iniciar.bat)
    .venv\\Scripts\\python -m app.usuarios herdar       passa os documentos de antes da separação por usuário para um e-mail

Cada usuário tem o próprio banco de dados: o que um importa, os outros não veem.
"""

import getpass
import sys

from sqlalchemy import delete, func, inspect, insert, select

from .autenticacao import gerar_hash, normalizar_email
from .database import Base, SessionLocal, engine, engine_do_usuario, migrar
from .models import Cte, Sessao, Usuario

MIN_SENHA = 8


def _pedir_senha() -> str:
    while True:
        s = getpass.getpass(f"Senha (mínimo {MIN_SENHA} caracteres): ")
        if len(s) < MIN_SENHA:
            print(f"A senha precisa ter pelo menos {MIN_SENHA} caracteres.")
        elif s != getpass.getpass("Repita a senha: "):
            print("As duas senhas não são iguais.")
        else:
            return s


def _buscar(db, email: str) -> Usuario:
    u = db.scalar(select(Usuario).where(Usuario.email == normalizar_email(email)))
    if u is None:
        sys.exit(f"Nenhum usuário com o e-mail {email}.")
    return u


def _tabelas_antigas() -> list:
    """Tabelas de documentos que ainda estão no banco central (de antes da separação por usuário)."""
    existentes = set(inspect(engine).get_table_names())
    return [t for t in Base.metadata.sorted_tables if t.name in existentes]


def ctes_antigos() -> int:
    if "ctes" not in inspect(engine).get_table_names():
        return 0
    with engine.connect() as con:
        return con.scalar(select(func.count()).select_from(Cte.__table__))


def herdar(usuario_id: int) -> dict[str, int]:
    """Copia os documentos do banco central para o banco do usuário e apaga do central.

    Recusa se o banco do usuário já tiver documentos, para não misturar duas bases.
    """
    tabelas = _tabelas_antigas()
    destino = engine_do_usuario(usuario_id)
    with destino.connect() as con:
        if con.scalar(select(func.count()).select_from(Base.metadata.tables["importacoes"])):
            raise SystemExit("Este usuário já tem documentos importados. Limpe a base dele antes de herdar.")
    copiados: dict[str, int] = {}
    with engine.begin() as origem, destino.begin() as alvo:
        for t in tabelas:
            n = 0
            res = origem.execute(select(*t.columns)).mappings()
            while lote := res.fetchmany(500):
                alvo.execute(insert(t), [dict(r) for r in lote])
                n += len(lote)
            copiados[t.name] = n
        for t in reversed(tabelas):
            origem.execute(delete(t))
    return copiados


def main(args: list[str]) -> None:
    migrar()
    cmd = args[0] if args else ""
    with SessionLocal() as db:
        if cmd == "criar":
            nome = input("Nome: ").strip()
            email = normalizar_email(input("E-mail: "))
            if not nome or "@" not in email:
                sys.exit("Informe um nome e um e-mail válido.")
            if db.scalar(select(Usuario).where(Usuario.email == email)):
                sys.exit(f"Já existe um usuário com o e-mail {email}.")
            db.add(Usuario(nome=nome, email=email, senha_hash=gerar_hash(_pedir_senha())))
            db.commit()
            print(f"Pronto: {nome} ({email}) já pode entrar no Trecho.")
            if n := ctes_antigos():
                print(f"Há {n} CT-e importados antes da separação por usuário. Para passá-los a alguém:")
                print("  .venv\\Scripts\\python -m app.usuarios herdar   (na pasta backend)")
        elif cmd == "senha":
            u = _buscar(db, input("E-mail: "))
            u.senha_hash = gerar_hash(_pedir_senha())
            db.execute(delete(Sessao).where(Sessao.usuario_id == u.id))
            db.commit()
            print(f"Senha de {u.email} trocada. Sessões abertas foram encerradas.")
        elif cmd in ("desativar", "ativar"):
            u = _buscar(db, input("E-mail: "))
            u.ativo = cmd == "ativar"
            if not u.ativo:
                db.execute(delete(Sessao).where(Sessao.usuario_id == u.id))
            db.commit()
            print(f"{u.email} {'ativado' if u.ativo else 'desativado'}.")
        elif cmd == "existe":
            sys.exit(0 if db.scalar(select(Usuario.id).where(Usuario.ativo).limit(1)) else 1)
        elif cmd == "herdar":
            n = ctes_antigos()
            if not n:
                sys.exit("Não há documentos de antes da separação por usuário.")
            print(f"Há {n} CT-e (e os MDF-e, eventos e XMLs junto) de antes da separação por usuário.")
            u = _buscar(db, input("E-mail de quem fica com eles: "))
            if input(f"Passar tudo para {u.nome} ({u.email})? Os outros usuários deixam de ver. [s/N] ").strip().lower() != "s":
                sys.exit("Nada foi alterado.")
            copiados = herdar(u.id)
            print("Pronto: " + ", ".join(f"{v} em {k}" for k, v in copiados.items()) + f" agora são de {u.email}.")
        elif cmd == "listar":
            for u in db.scalars(select(Usuario).order_by(Usuario.nome)):
                acesso = u.ultimo_acesso.strftime("%d/%m/%Y %H:%M") if u.ultimo_acesso else "nunca entrou"
                print(f"{u.nome:<30} {u.email:<35} {'ativo' if u.ativo else 'DESATIVADO':<11} {acesso}")
        else:
            print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
