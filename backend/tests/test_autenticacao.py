from fastapi.testclient import TestClient
from sqlalchemy import select

from app.autenticacao import COOKIE, MAX_FALHAS, conferir_senha, gerar_hash
from app.database import SessionLocal
from app.main import app
from app.models import Usuario


def test_hash_de_senha():
    h = gerar_hash("abacaxi-azul")
    assert h.startswith("scrypt$") and "abacaxi" not in h
    assert conferir_senha("abacaxi-azul", h)
    assert not conferir_senha("abacaxi-Azul", h)
    assert not conferir_senha("x", "lixo")


def test_api_exige_login(usuario_teste):
    c = TestClient(app)
    for metodo, url in [("get", "/api/resumo"), ("get", "/api/opcoes"), ("delete", "/api/dados"), ("post", "/api/exemplos")]:
        r = getattr(c, metodo)(url)
        assert r.status_code == 401, url
    assert c.get("/api/auth/eu").status_code == 401


def test_entrar_usar_e_sair(usuario_teste):
    email, senha = usuario_teste
    c = TestClient(app)
    r = c.post("/api/auth/entrar", json={"email": "  " + email.upper() + " ", "senha": senha})
    assert r.status_code == 200
    assert r.json()["email"] == email
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert "Max-Age" not in cookie  # sem "manter conectado" o cookie some ao fechar o navegador
    assert c.get("/api/auth/eu").json()["nome"] == "Pessoa de Teste"
    assert c.get("/api/resumo").status_code == 200

    assert c.post("/api/auth/sair").status_code == 200
    assert c.get("/api/resumo").status_code == 401


def test_manter_conectado_grava_cookie_de_30_dias(usuario_teste):
    email, senha = usuario_teste
    r = TestClient(app).post("/api/auth/entrar", json={"email": email, "senha": senha, "lembrar": True})
    assert "Max-Age=2592000" in r.headers["set-cookie"]


def test_senha_errada_e_email_desconhecido_dao_a_mesma_resposta(usuario_teste):
    c = TestClient(app)
    a = c.post("/api/auth/entrar", json={"email": usuario_teste[0], "senha": "errada"})
    b = c.post("/api/auth/entrar", json={"email": "ninguem@trecho.local", "senha": "errada"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()
    assert COOKIE not in c.cookies


def test_cookie_inventado_nao_entra(usuario_teste):
    c = TestClient(app)
    c.cookies.set(COOKIE, "token-inventado")
    assert c.get("/api/resumo").status_code == 401


def test_muitas_tentativas_bloqueiam(usuario_teste):
    email, senha = usuario_teste
    c = TestClient(app)
    for _ in range(MAX_FALHAS):
        assert c.post("/api/auth/entrar", json={"email": email, "senha": "errada"}).status_code == 401
    r = c.post("/api/auth/entrar", json={"email": email, "senha": senha})
    assert r.status_code == 429  # nem a senha certa passa durante o bloqueio


def test_usuario_desativado_perde_acesso(usuario_teste):
    email, senha = usuario_teste
    c = TestClient(app)
    assert c.post("/api/auth/entrar", json={"email": email, "senha": senha}).status_code == 200
    with SessionLocal() as db:
        db.scalar(select(Usuario).where(Usuario.email == email)).ativo = False
        db.commit()
    assert c.get("/api/resumo").status_code == 401
    assert TestClient(app).post("/api/auth/entrar", json={"email": email, "senha": senha}).status_code == 401
