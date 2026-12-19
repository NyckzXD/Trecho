"""Login por e-mail e senha, com sessão num cookie HttpOnly.

- Senha guardada com scrypt (biblioteca padrão do Python, sem dependência nova).
- O cookie leva um token aleatório; no banco fica só o SHA-256 dele, então um vazamento do banco não abre sessões.
- "Manter conectado" deixa a sessão valer 30 dias; sem ele, 12 horas e o cookie some ao fechar o navegador.
- Depois de 5 senhas erradas para o mesmo e-mail (ou do mesmo endereço) em 15 minutos, novas tentativas esperam.
"""

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .database import abrir_dados, get_contas
from .models import Sessao, Usuario

COOKIE = "trecho_sessao"
DURACAO_LEMBRAR = timedelta(days=30)
DURACAO_PADRAO = timedelta(hours=12)
MAX_FALHAS = 5
JANELA_FALHAS = 15 * 60  # segundos

# rotas que funcionam sem login (todas as outras de /api exigem)
LIVRES = {"/api/auth/entrar", "/api/auth/eu", "/api/auth/sair", "/api/saude"}

_SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)


# ---------- senha ----------

def gerar_hash(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, **_SCRYPT)
    b64 = lambda b: base64.b64encode(b).decode()
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${b64(sal)}${b64(h)}"


def conferir_senha(senha: str, guardado: str) -> bool:
    try:
        _, n, r, p, sal, h = guardado.split("$")
        esperado = base64.b64decode(h)
        calc = hashlib.scrypt(senha.encode(), salt=base64.b64decode(sal), n=int(n), r=int(r), p=int(p), dklen=len(esperado))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc, esperado)


# usado quando o e-mail não existe, para a resposta demorar o mesmo e não revelar quais e-mails estão cadastrados
_HASH_FALSO = gerar_hash(secrets.token_hex(8))


def normalizar_email(email: str) -> str:
    return email.strip().lower()


# ---------- tentativas ----------

_falhas: dict[str, deque] = defaultdict(deque)


def _recentes(chave: str) -> deque:
    fila = _falhas[chave]
    limite = time.monotonic() - JANELA_FALHAS
    while fila and fila[0] < limite:
        fila.popleft()
    return fila


def _bloqueado(*chaves: str) -> bool:
    return any(len(_recentes(c)) >= MAX_FALHAS for c in chaves)


def _registrar_falha(*chaves: str) -> None:
    agora = time.monotonic()
    for c in chaves:
        _recentes(c).append(agora)


def limpar_tentativas() -> None:
    _falhas.clear()


# ---------- sessão ----------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def usuario_da_sessao(request: Request, db: Session) -> Usuario | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    s = db.get(Sessao, _hash_token(token))
    if not s or s.expira_em < datetime.now():
        return None
    u = db.get(Usuario, s.usuario_id)
    return u if u and u.ativo else None


def exigir_login(request: Request, contas: Session = Depends(get_contas)) -> None:
    """Dependência global: barra qualquer rota /api sem sessão válida."""
    if not request.url.path.startswith("/api/") or request.url.path in LIVRES:
        return
    usuario_atual(request, contas)


def usuario_atual(request: Request, contas: Session = Depends(get_contas)) -> Usuario:
    u = usuario_da_sessao(request, contas)
    if u is None:
        raise HTTPException(401, "Sua sessão terminou. Entre de novo.")
    return u


def get_db(u: Usuario = Depends(usuario_atual)):
    """Sessão no banco de dados de quem está conectado. Cada usuário só enxerga os próprios documentos."""
    db = abrir_dados(u.id)
    try:
        yield db
    finally:
        db.close()


def _publico(u: Usuario) -> dict:
    return {"id": u.id, "nome": u.nome, "email": u.email}


# ---------- rotas ----------

router = APIRouter(prefix="/api/auth")


class Credenciais(BaseModel):
    email: str
    senha: str
    lembrar: bool = False


@router.post("/entrar")
def entrar(dados: Credenciais, request: Request, response: Response, db: Session = Depends(get_contas)):
    email = normalizar_email(dados.email)
    ip = f"ip:{request.client.host if request.client else '-'}"
    if _bloqueado(f"email:{email}", ip):
        raise HTTPException(429, "Muitas tentativas seguidas. Espere 15 minutos e tente de novo.")

    u = db.scalar(select(Usuario).where(Usuario.email == email))
    ok = conferir_senha(dados.senha, u.senha_hash if u else _HASH_FALSO) and u is not None and u.ativo
    if not ok:
        _registrar_falha(f"email:{email}", ip)
        raise HTTPException(401, "E-mail ou senha incorretos. Confira os dois e tente de novo.")

    agora = datetime.now()
    duracao = DURACAO_LEMBRAR if dados.lembrar else DURACAO_PADRAO
    token = secrets.token_urlsafe(32)
    db.execute(delete(Sessao).where(Sessao.expira_em < agora))  # faxina das sessões vencidas
    db.add(Sessao(token_hash=_hash_token(token), usuario_id=u.id, expira_em=agora + duracao))
    u.ultimo_acesso = agora
    db.commit()
    response.set_cookie(
        COOKIE, token, httponly=True, samesite="lax", path="/",
        secure=request.url.scheme == "https",
        max_age=int(duracao.total_seconds()) if dados.lembrar else None,
    )
    return _publico(u)


@router.get("/eu")
def eu(request: Request, db: Session = Depends(get_contas)):
    u = usuario_da_sessao(request, db)
    if u is None:
        raise HTTPException(401, "Ninguém conectado.")
    return _publico(u)


@router.post("/sair")
def sair(request: Request, response: Response, db: Session = Depends(get_contas)):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(Sessao).where(Sessao.token_hash == _hash_token(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}
