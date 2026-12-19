"""Cada usuário tem o próprio banco: o que um importa, apaga ou baixa não aparece para o outro."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from app.autenticacao import gerar_hash
from app.database import SessionLocal, engine, engine_do_usuario, pasta_dados
from app.main import app
from app.models import Base, Usuario
from app.usuarios import ctes_antigos, herdar


def _cliente(email: str) -> tuple[TestClient, int]:
    with SessionLocal() as db:
        u = db.scalar(select(Usuario).where(Usuario.email == email))
        if u is None:
            u = Usuario(nome=email.split("@")[0], email=email, senha_hash=gerar_hash("senha-1234"))
            db.add(u)
            db.commit()
        uid = u.id
    c = TestClient(app)
    assert c.post("/api/auth/entrar", json={"email": email, "senha": "senha-1234"}).status_code == 200
    c.delete("/api/dados")
    return c, uid


def test_um_usuario_nao_ve_os_documentos_do_outro(usuario_teste):
    ana, _ = _cliente("ana@trecho.local")
    beto, _ = _cliente("beto@trecho.local")

    assert ana.post("/api/exemplos").status_code == 200
    resumo_ana = ana.get("/api/resumo").json()
    assert resumo_ana["ctes"] > 0

    assert beto.get("/api/resumo").json()["ctes"] == 0
    assert beto.get("/api/ctes").json()["itens"] == []
    assert beto.get("/api/viagens").json()["itens"] == []
    assert beto.get("/api/importacoes").json() == []

    # pelo id não dá para pegar o XML nem apagar a importação de outra pessoa
    cte_id = ana.get("/api/ctes").json()["itens"][0]["id"]
    imp_id = ana.get("/api/importacoes").json()[0]["id"]
    assert beto.get(f"/api/ctes/{cte_id}/xml").status_code == 404
    assert beto.delete(f"/api/importacoes/{imp_id}").status_code == 404

    # limpar a base de um não mexe na do outro
    assert beto.delete("/api/dados").status_code == 200
    assert ana.get("/api/resumo").json() == resumo_ana


def test_bancos_separados_no_disco(usuario_teste):
    _, a = _cliente("ana@trecho.local")
    _, b = _cliente("beto@trecho.local")
    assert (pasta_dados() / f"usuario_{a}.db").exists()
    assert (pasta_dados() / f"usuario_{b}.db").exists()


def test_herdar_documentos_de_antes_da_separacao(usuario_teste):
    # monta um banco "antigo": os documentos de exemplo copiados para o banco central, como era antes
    exemplo, exemplo_id = _cliente("exemplo@trecho.local")
    assert exemplo.post("/api/exemplos").status_code == 200
    Base.metadata.create_all(engine)
    with engine_do_usuario(exemplo_id).connect() as de, engine.begin() as para:
        for t in Base.metadata.sorted_tables:
            linhas = [dict(r) for r in de.execute(select(*t.columns)).mappings()]
            if linhas:
                para.execute(insert(t), linhas)
    total = ctes_antigos()
    assert total > 0
    try:
        herdeira, herdeira_id = _cliente("herdeira@trecho.local")
        copiados = herdar(herdeira_id)
        assert copiados["ctes"] == total
        assert ctes_antigos() == 0  # saíram do banco central
        assert herdeira.get("/api/resumo").json() == exemplo.get("/api/resumo").json()
        with pytest.raises(SystemExit):  # já tem documentos: não mistura duas bases
            herdar(herdeira_id)
    finally:
        with engine.begin() as con:
            for t in reversed(Base.metadata.sorted_tables):
                con.execute(t.delete())
