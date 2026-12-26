"""Viagens criadas à mão e CT-e colocados à mão nas viagens."""

import io

import pytest
from openpyxl import load_workbook

from tests.test_analisador import D, _cte, _cte_obs, _enviar, _mdfe, cli  # noqa: F401  (cli é fixture)
from tests.test_cadastros import CPF_NOVO, _limpar_cadastros, _motorista, _veiculo
from app.exemplos import xml_evento

BASE = {"data": "2026-11-05", "mun_inicio": "Resende", "uf_inicio": "rj", "mun_fim": " São  Paulo ", "uf_fim": "SP"}


def _apagar_criadas(cli):
    for v in cli.get("/api/viagens", params={"limite": 1000}).json()["itens"]:
        if v["tipo"] == "manual":
            assert cli.delete(f"/api/viagens/{v['ref']}").status_code == 200


@pytest.fixture
def limpo(cli):  # noqa: F811
    _apagar_criadas(cli)
    _limpar_cadastros(cli)
    yield cli
    _apagar_criadas(cli)  # limpar a base não apaga as viagens criadas à mão


def _criar(cli, **extra):  # noqa: F811
    r = cli.post("/api/viagens", json={**BASE, **extra})
    assert r.status_code == 201, r.text
    return r.json()["ref"]


def _viagens(cli, **params):  # noqa: F811
    return cli.get("/api/viagens", params=params).json()


def test_criar_sem_cte(limpo):
    mot, vei, reb = _motorista(limpo), _veiculo(limpo), _veiculo(limpo, placa="REB1A11", tipo="reboque")
    ref = _criar(limpo, frete=3500.5, veiculo_id=vei["id"], reboque_ids=[reb["id"]], motorista_id=mot["id"], observacao="retorno")
    v = limpo.get(f"/api/viagens/{ref}").json()
    assert (v["tipo"], v["rota"], v["frete"], v["faturamento"], v["ctes"]) == ("manual", "Resende/RJ → São Paulo/SP", 3500.5, 0, 0)
    assert (v["placa"], v["reboques"], v["motorista_nome"], v["observacao"]) == ("XYZ9A87", ["REB1A11"], "CARLOS DE TESTE", "retorno")
    lista = _viagens(limpo)
    assert (lista["total"], lista["faturamento"], lista["frete_sem_cte"]) == (1, 0, 3500.5)
    assert limpo.get("/api/resumo").json()["faturamento"] == 0  # o frete informado não é faturamento
    assert limpo.get("/api/opcoes").json()["rotas_manuais"] == ["Resende/RJ → São Paulo/SP"]
    assert limpo.get(f"/api/viagens/{ref}/xml.zip").status_code == 404

    for sim in ({"placa": "XYZ9A87"}, {"placa": "REB1A11"}, {"motorista": CPF_NOVO}, {"rota": v["rota"]}, {"uf_destino": "SP"},
                {"inicio": "2026-11-05", "fim": "2026-11-05"}, {"busca": "carlos"}, {"busca": "xyz9"}, {"busca": "são paulo"}):
        assert _viagens(limpo, **sim)["total"] == 1, sim
    for nao in ({"placa": "AAA1A11"}, {"placa": "-"}, {"motorista": "1"}, {"motorista": "-"}, {"rota": "x"}, {"uf_origem": "SP"},
                {"fim": "2026-11-04"}, {"tomador": "1"}, {"busca": "zzz"}, {"situacao": "cancelado"}):
        assert _viagens(limpo, **nao)["total"] == 0, nao

    # conta no cadastro e impede excluir
    assert limpo.get("/api/motoristas").json()[0]["viagens"] == 1
    assert {x["placa"]: x["viagens"] for x in limpo.get("/api/veiculos").json()} == {"XYZ9A87": 1, "REB1A11": 1}
    assert limpo.delete(f"/api/veiculos/{reb['id']}").status_code == 409


def test_validacoes(limpo):
    reb = _veiculo(limpo, placa="REB1A11", tipo="reboque")
    for ruim in ({"mun_inicio": " "}, {"uf_fim": "XX"}, {"frete": -1}, {"data": "0026-11-05"}, {"veiculo_id": 9999},
                 {"veiculo_id": reb["id"]}):
        assert limpo.post("/api/viagens", json={**BASE, **ruim}).status_code == 400, ruim
    assert _viagens(limpo)["total"] == 0  # nada ficou gravado pela metade
    for ref in ("V999", "Vx", "V"):
        assert limpo.get(f"/api/viagens/{ref}").status_code == 404
        assert limpo.delete(f"/api/viagens/{ref}").status_code == 404


def test_colocar_e_tirar_ctes_da_viagem_criada(limpo):
    ch1, x1 = _cte(1, "1000.00")
    ch2, x2 = _cte(2, "500.00")
    r = _enviar(limpo, {"1.xml": x1, "2.xml": x2, "m.xml": _mdfe(1, "ABC1D23", 0, [ch2])[1]})
    assert r["chaves_cte"] == [ch1, ch2]
    mot, vei = _motorista(limpo), _veiculo(limpo)
    ref = _criar(limpo, frete=2000, veiculo_id=vei["id"], motorista_id=mot["id"])
    livres = limpo.get("/api/ctes", params={"sem_viagem": True}).json()["itens"]
    assert [c["chave"] for c in livres] == [ch1]
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": []}).status_code == 400
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": ["0" * 44]}).status_code == 400
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": [ch1, ch2]}).json() == {"colocados": 2, "ja_estavam": 0}
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": [ch1]}).json() == {"colocados": 0, "ja_estavam": 1}

    v = limpo.get(f"/api/viagens/{ref}").json()
    assert (v["ctes"], v["faturamento"], v["frete"]) == (2, 1500, 2000)
    assert {(c["placa"], c["motorista_nome"]) for c in v["lista_ctes"]} == {("XYZ9A87", "CARLOS DE TESTE")}
    lista = _viagens(limpo)
    assert (lista["total"], lista["faturamento"], lista["frete_sem_cte"]) == (2, 1500, 0)
    m = next(x for x in lista["itens"] if x["tipo"] == "mdfe")
    m = limpo.get(f"/api/viagens/{m['ref']}").json()
    assert (m["ctes"], m["ctes_nao_importados"]) == (0, [])  # foi para outra viagem, mas está importado
    r = limpo.get("/api/resumo").json()
    assert (r["faturamento"], r["viagens"], r["por_viagem_manual"]["ctes"]) == (1500, 1, 2)
    assert limpo.get("/api/agrupado/viagem").json()[0]["rotulo"] == f"Viagem manual {ref[1:]}"
    assert limpo.get("/api/ctes", params={"fora_de": ref}).json()["total"] == 0
    assert limpo.get("/api/ctes").json()["itens"][0]["viagem_nome"] == f"Viagem manual {ref[1:]}"
    assert limpo.get(f"/api/viagens/{ref}/xml.zip").status_code == 200

    # reimportar mantém; tirar devolve ao MDF-e; excluir a viagem solta o resto
    limpo.delete(f"/api/importacoes/{limpo.get('/api/importacoes').json()[0]['id']}")
    assert limpo.get(f"/api/viagens/{ref}").json()["ctes"] == 0
    _enviar(limpo, {"1.xml": x1, "2.xml": x2, "m.xml": _mdfe(1, "ABC1D23", 0, [ch2])[1]})
    ids = {c["chave"]: c["id"] for c in limpo.get(f"/api/viagens/{ref}").json()["lista_ctes"]}
    assert set(ids) == {ch1, ch2}
    assert limpo.delete(f"/api/viagens/{ref}/ctes/{ids[ch2]}").status_code == 200
    assert limpo.delete(f"/api/viagens/{ref}/ctes/{ids[ch2]}").status_code == 404
    assert next(c for c in limpo.get("/api/ctes").json()["itens"] if c["chave"] == ch2)["placa"] == "ABC1D23"
    assert limpo.delete(f"/api/viagens/{ref}").status_code == 200
    assert limpo.get("/api/resumo").json()["sem_viagem"] == {"ctes": 1, "faturamento": 1000}
    assert limpo.delete(f"/api/motoristas/{mot['id']}").status_code == 200  # a atribuição saiu junto


def test_mdfe_sem_cte_recebe_cte(limpo):
    ch1, x1 = _cte(1, "1000.00")
    fora = _cte(9)[0]
    chm, xm = _mdfe(1, "ABC1D23", 0, [fora])
    _enviar(limpo, {"1.xml": x1, "m.xml": xm})
    # uma viagem criada com o mesmo id do MDF-e não pode se misturar com ele
    _criar(limpo)
    ref = next(v["ref"] for v in _viagens(limpo)["itens"] if v["tipo"] == "mdfe")
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": [ch1]}).status_code == 200
    v = limpo.get(f"/api/viagens/{ref}").json()
    assert (v["tipo"], v["ctes"], v["faturamento"], v["ctes_nao_importados"]) == ("mdfe", 1, 1000, [fora])
    assert (v["lista_ctes"][0]["colocado_a_mao"], v["lista_ctes"][0]["placa"]) == (True, "ABC1D23")
    assert limpo.put(f"/api/viagens/{ref}", json=BASE).status_code == 400
    assert limpo.delete(f"/api/viagens/{ref}").status_code == 400
    # MDF-e cancelado: o CT-e volta a ficar sem viagem e não dá para colocar outro
    _enviar(limpo, {"c.xml": xml_evento("MDFe", chm, "110111", D)})
    assert limpo.get("/api/resumo").json()["sem_viagem"]["ctes"] == 1
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": [ch1]}).status_code == 400


def test_editar_km_e_limpar_base(limpo):
    vei = _veiculo(limpo)
    ref = _criar(limpo, frete=100, veiculo_id=vei["id"])
    assert limpo.put(f"/api/viagens/{ref}/km", json={"km_saida": 1000, "km_chegada": 1400}).status_code == 200
    assert limpo.get(f"/api/viagens/{ref}").json()["consumo"]["km"] == 400
    abas = load_workbook(io.BytesIO(limpo.get("/api/relatorios/faturamento.xlsx").content))
    linha = [c.value for c in abas["Viagens"][2]]
    assert (linha[0], linha[2], linha[16]) == (f"Viagem manual {ref[1:]}", "XYZ9A87", 100)
    limpo.delete("/api/dados")
    v = limpo.get(f"/api/viagens/{ref}").json()
    assert (v["placa"], v["consumo"]["km"]) == ("XYZ9A87", 400)
    assert limpo.put(f"/api/viagens/{ref}", json={**BASE, "mun_fim": "Campinas"}).status_code == 200
    v = limpo.get(f"/api/viagens/{ref}").json()
    assert (v["rota"], v["frete"], v["placa"], v["atribuicao"]) == ("Resende/RJ → Campinas/SP", None, None, None)


def test_cte_de_romaneio_vai_para_a_viagem_criada(limpo):
    docs = {f"{n}.xml": _cte_obs(n, obs_cont={"Romaneio": "777"}, valor="100.00")[1] for n in (1, 2)}
    _enviar(limpo, docs)
    ref = _criar(limpo)
    um = limpo.get("/api/viagens/R777").json()["lista_ctes"][0]
    assert limpo.put("/api/viagens/R777/ctes", json={"chaves": [um["chave"]]}).status_code == 400
    assert limpo.put(f"/api/viagens/{ref}/ctes", json={"chaves": [um["chave"]]}).status_code == 200
    assert [c["id"] == um["id"] for c in limpo.get("/api/viagens/R777").json()["lista_ctes"]] == [False]
    assert {v["ref"]: v["faturamento"] for v in _viagens(limpo)["itens"]} == {ref: 100, "R777": 100}
    r = limpo.get("/api/resumo").json()
    assert (r["por_romaneio"]["ctes"], r["por_viagem_manual"]["ctes"], r["viagens"]) == (1, 1, 2)
