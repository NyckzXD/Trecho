"""Cadastro de usuários pelo terminal (não há tela de administração ainda).

Na pasta backend:
    .venv\\Scripts\\python -m app.usuarios criar        cria um usuário (pergunta nome, e-mail e senha)
    .venv\\Scripts\\python -m app.usuarios senha        define uma senha nova para um e-mail
    .venv\\Scripts\\python -m app.usuarios desativar    impede um e-mail de entrar (e encerra as sessões dele)
    .venv\\Scripts\\python -m app.usuarios ativar       libera de novo
    .venv\\Scripts\\python -m app.usuarios listar
    .venv\\Scripts\\python -m app.usuarios existe       sai com código 0 se há algum usuário ativo (usado pelo iniciar.bat)
"""

import getpass
import sys

from sqlalchemy import delete, select

from .autenticacao import gerar_hash, normalizar_email
from .database import SessionLocal, migrar
from .models import Sessao, Usuario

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
        elif cmd == "listar":
            for u in db.scalars(select(Usuario).order_by(Usuario.nome)):
                acesso = u.ultimo_acesso.strftime("%d/%m/%Y %H:%M") if u.ultimo_acesso else "nunca entrou"
                print(f"{u.nome:<30} {u.email:<35} {'ativo' if u.ativo else 'DESATIVADO':<11} {acesso}")
        else:
            print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
