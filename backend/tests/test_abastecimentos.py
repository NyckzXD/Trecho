"""Abastecimentos, médias entre tanques cheios e km das viagens."""

from datetime import date, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.models import Abastecimento
from tests.test_analisador import _cte, _cte_obs, _enviar, _mdfe, cli as _cli_base  # noqa: F401
from tests.test_cadastros import _limpar_cadastros, _motorista, _veiculo


def _apagar(cli):
    for a in cli.get("/api/abastecimentos", params={"limite": 1000}).json()["itens"]:
        cli.delete(f"/api/abastecimentos/{a['id']}")


@pytest.fixture
def cli(_cli_base):  # noqa: F811
    _apagar(_cli_base)
    _limpar_cadastros(_cli_base)
    yield _cli_base
    _apagar(_cli_base)  # "limpar a base" não os apaga, e eles impedem excluir placas nos outros testes
    _limpar_cadastros(_cli_base)


def _abastecer(cli, veiculo, dia, km, litros, preco=6, status=201, **extra):
    r = cli.post("/api/abastecimentos", json={"veiculo_id": veiculo["id"], "data": dia, "km": km, "litros": litros,
                                              "preco_litro": preco, **extra})
    assert r.status_code == status, r.text
    return r.json()


def _lista(cli, **filtros):
    return cli.get("/api/abastecimentos", params=filtros).json()


def test_media_entre_tanques_cheios_soma_os_parciais(cli):
    v = _veiculo(cli, "ABC1D23")
    base = _abastecer(cli, v, "2026-11-01", 100_000, 400)
    assert (base["situacao"], base["media"]) == ("base", None)
    parcial = _abastecer(cli, v, "2026-11-03", 100_900, 200, tanque_cheio=False)
    assert (parcial["situacao"], parcial["media"]) == ("parcial", None)
    fim = _abastecer(cli, v, "2026-11-05", 101_800, 500)
    assert fim["situacao"] == "fecha" and fim["km_intervalo"] == 1800
    assert fim["media"] == pytest.approx(1800 / 700)
    # Arla e refrigeração somam no gasto, não na média, e não precisam de km
    _abastecer(cli, v, "2026-11-05", None, 40, 5, combustivel="arla")
    _abastecer(cli, v, "2026-11-04", None, 60, 6, combustivel="refrigeracao")
    r = _lista(cli)["resumo"]
    assert r["media"] == pytest.approx(1800 / 700) and r["litros"] == 1100 and r["outros_valor"] == 560
    assert r["custo_km"] == pytest.approx(4200 / 1800) and r["abastecimentos"] == 5


def test_valor_total_e_calculado_pelo_preco(cli):
    v = _veiculo(cli, "ABC1D23")
    a = _abastecer(cli, v, "2026-11-01", 1000, 412.35, 6.099)
    assert (a["preco_litro"], a["valor_total"]) == (6.099, 2514.92)
    assert _abastecer(cli, v, "2026-11-02", 2000, 0.5, 0.25)["valor_total"] == 0.13  # meio centavo sobe
    # um total enviado por fora não vale
    assert _abastecer(cli, v, "2026-11-03", 3000, 100, 6, valor_total=1)["valor_total"] == 600


def test_abastecimento_de_antes_do_preco_por_litro(cli, dados):  # noqa: F811
    v = _veiculo(cli, "ABC1D23")
    a = _abastecer(cli, v, "2026-11-01", 1000, 200)
    with dados() as db:
        db.get(Abastecimento, a["id"]).preco_litro = None
        db.commit()
    item = _lista(cli)["itens"][0]
    assert (item["preco_litro"], item["valor_total"]) == (6, 1200)


def test_segunda_bomba_na_mesma_parada_entra_no_intervalo_que_fechou(cli):
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-11-01", 1000, 300)
    _abastecer(cli, v, "2026-11-02", 2000, 300)
    assert _abastecer(cli, v, "2026-11-02", 2000, 100)["situacao"] == "complemento"
    assert _lista(cli)["resumo"]["media"] == pytest.approx(1000 / 400)


def test_km_menor_ou_abastecimento_faltando_interrompe_a_conta(cli):
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-11-01", 10_000, 300)
    errado = _abastecer(cli, v, "2026-11-02", 9_000, 300)
    assert errado["situacao"] == "recomeca" and "Km menor" in errado["alertas"][0]
    assert _abastecer(cli, v, "2026-11-03", 10_000, 400)["media"] == pytest.approx(2.5)
    falta = _abastecer(cli, v, "2026-11-04", 13_000, 400, falta_anterior=True)
    assert (falta["situacao"], falta["media"], falta["alertas"]) == ("recomeca", None, [])
    assert _lista(cli, so_alertas=True)["total"] == 1


def test_alertas_de_tanque_e_de_media(cli):
    v = _veiculo(cli, "ABC1D23", capacidade_tanque=600)
    for n in range(5):
        _abastecer(cli, v, f"2026-11-0{n + 1}", 1000 * n, 400)
    estranho = _abastecer(cli, v, "2026-11-06", 5000, 700)
    assert any("não cabem" in t for t in estranho["alertas"]) and any("abaixo do normal" in t for t in estranho["alertas"])
    assert "confira o km" in _abastecer(cli, v, "2026-11-07", 50_000, 400)["alertas"][0]
    # quem edita sem mandar a capacidade não a apaga
    r = cli.put(f"/api/veiculos/{v['id']}", json={"placa": "ABC1D23"})
    assert r.json()["capacidade_tanque"] == 600
    assert cli.put(f"/api/veiculos/{v['id']}", json={"placa": "ABC1D23", "capacidade_tanque": None}).json()["capacidade_tanque"] is None
    assert _lista(cli)["resumo"]["a_conferir"] == 2  # e a média do conjunto avisa que os inclui


def test_mes_conta_onde_o_intervalo_fechou_e_soma_as_placas(cli):
    a, b = _veiculo(cli, "ABC1D23"), _veiculo(cli, "XYZ9A87")
    _abastecer(cli, a, "2026-10-28", 1000, 400)
    _abastecer(cli, a, "2026-11-02", 2000, 400)
    _abastecer(cli, b, "2026-11-01", 5000, 100)
    _abastecer(cli, b, "2026-11-20", 8000, 1000)
    nov, out = _lista(cli)["por_mes"]
    assert (nov["mes"], out["mes"], out["media"]) == ("2026-11", "2026-10", None)
    assert [(p["placa"], p["media"]) for p in nov["placas"]] == [("ABC1D23", 2.5), ("XYZ9A87", 3.0)]
    assert nov["media"] == pytest.approx(4000 / 1400)  # ponderada pelos litros, não a média das médias
    assert [p["placa"] for p in _lista(cli)["por_placa"]] == ["ABC1D23", "XYZ9A87"]
    # o filtro de período não perde a base que ficou antes dele
    f = _lista(cli, inicio="2026-11-01", placa="ABC1D23")
    assert (f["total"], f["resumo"]["media"]) == (1, 2.5)


def test_filtro_de_motorista(cli):
    v, m = _veiculo(cli, "ABC1D23"), _motorista(cli)
    _abastecer(cli, v, "2026-11-01", 1000, 400)
    _abastecer(cli, v, "2026-11-02", 2000, 400, motorista_id=m["id"])
    _abastecer(cli, v, "2026-11-03", 3000, 200, tanque_cheio=False)
    _abastecer(cli, v, "2026-11-04", 4000, 400, motorista_id=m["id"])
    r = _lista(cli, motorista=m["chave"])
    assert r["total"] == 2 and r["resumo"]["km"] == 1000  # o segundo intervalo teve abastecimento de outra pessoa
    assert r["opcoes"]["motoristas"] == [{"chave": m["chave"], "nome": m["nome"]}]


def test_conferencias_ao_lancar(cli):
    v, reb = _veiculo(cli, "ABC1D23"), _veiculo(cli, "REB0X00", tipo="reboque")
    amanha = (date.today() + timedelta(days=2)).isoformat()
    _abastecer(cli, reb, "2026-11-01", 1000, 100, status=400)
    _abastecer(cli, {"id": 99999}, "2026-11-01", 1000, 100, status=400)
    _abastecer(cli, v, amanha, 1000, 100, status=400)
    _abastecer(cli, v, "2026-11-01", None, 100, status=400)
    _abastecer(cli, v, "2026-11-01", 1000, 0, 10, status=400)
    _abastecer(cli, v, "2026-11-01", 1000, 100, -5, status=400)
    _abastecer(cli, v, "2026-11-01", 1000, 100, combustivel="agua", status=400)
    _abastecer(cli, v, "2026-11-01", 1000, 100, uf="XX", status=400)
    a = _abastecer(cli, v, "2026-11-01", 1000, 100, posto="  Posto   Bom ", uf="sp")
    assert (a["posto"], a["uf"], a["preco_litro"]) == ("Posto Bom", "SP", 6)
    _abastecer(cli, v, "2026-11-01", 1000, 100, status=409)  # repetido

    corpo = {"veiculo_id": v["id"], "data": "2026-11-01", "km": 1100, "litros": 100, "preco_litro": 6}
    assert cli.put(f"/api/abastecimentos/{a['id']}", json=corpo).json()["km"] == 1100
    assert cli.put(f"/api/abastecimentos/{a['id']}", json=corpo).status_code == 200  # ele mesmo não é repetido
    assert cli.put("/api/abastecimentos/99999", json=corpo).status_code == 404
    # placa com abastecimento não é excluída nem vira reboque
    assert cli.delete(f"/api/veiculos/{v['id']}").status_code == 409
    assert cli.put(f"/api/veiculos/{v['id']}", json={"placa": "ABC1D23", "tipo": "reboque"}).status_code == 409


def _viagem(cli):
    ch, x = _cte(1, "10000.00")  # MDF-e de 03/11/2026
    _enviar(cli, {"1.xml": x, "m.xml": _mdfe(1, "ABC1D23", 0, [ch])[1]})
    return cli.get("/api/viagens").json()["itens"][0]


def test_media_da_viagem(cli):
    v = _veiculo(cli, "ABC1D23")
    viagem = _viagem(cli)
    ref = viagem["ref"]
    assert viagem["consumo"] is None

    def consumo():
        return cli.get(f"/api/viagens/{ref}").json()["consumo"]

    _abastecer(cli, v, "2026-11-01", 100_000, 400)
    _abastecer(cli, v, "2026-11-05", 101_800, 700)
    c = consumo()  # sem os km da viagem: a média do caminhão naqueles dias
    assert c["situacao"] == "estimada" and c["media"] == pytest.approx(1800 / 700) and c["custo"] is None

    assert cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_200, "km_chegada": 100_100}).status_code == 400
    assert cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_200}).status_code == 200
    assert consumo()["situacao"] == "estimada" and consumo()["km_saida"] == 100_200
    cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_200, "km_chegada": 101_700})
    c = consumo()
    assert c["situacao"] == "fechada" and c["km"] == 1500 and c["litros"] == pytest.approx(1500 / 1800 * 700)
    assert c["custo"] == pytest.approx(3500) and c["custo_faturamento"] == pytest.approx(0.35)
    assert c["custo_km"] == pytest.approx(3500 / 1500)

    # chegada depois do último tanque cheio: parcial até o próximo, e aí mistura os dois intervalos
    cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_900, "km_chegada": 102_800})
    c = consumo()
    assert (c["situacao"], c["km_com_media"], c["custo_faturamento"]) == ("parcial", 900, None)
    _abastecer(cli, v, "2026-11-08", 102_800, 500)
    c = consumo()
    assert c["situacao"] == "fechada" and c["litros"] == pytest.approx(350 + 500)
    assert cli.get("/api/viagens").json()["itens"][0]["consumo"] == c

    wb = load_workbook(BytesIO(cli.get("/api/relatorios/faturamento.xlsx").content))
    assert {"Abastecimentos", "Consumo por mês", "Consumo por placa"} <= set(wb.sheetnames)
    assert wb["Abastecimentos"].max_row == 4 and wb["Viagens"]["L2"].value == 1900

    # limpar a base leva os km (eram da viagem) e deixa os abastecimentos; reimportar volta só com a estimativa
    cli.delete("/api/dados")
    assert _lista(cli)["total"] == 3
    ref = _viagem(cli)["ref"]
    assert consumo()["situacao"] == "estimada"
    assert cli.delete(f"/api/viagens/{ref}/km").status_code == 200


def test_hodometro_trocado_nao_mistura_intervalos_antigos(cli):
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2025-01-01", 100_000, 400)
    _abastecer(cli, v, "2025-01-05", 102_000, 2000)  # mesmos km, outro ano
    _abastecer(cli, v, "2026-11-01", 100_000, 400)
    _abastecer(cli, v, "2026-11-05", 102_000, 800)
    ref = _viagem(cli)["ref"]
    cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_500, "km_chegada": 101_500})
    assert cli.get(f"/api/viagens/{ref}").json()["consumo"]["media"] == pytest.approx(2.5)


def test_km_em_viagem_de_romaneio(cli):
    _, x = _cte_obs(1, obs_cont={"Romaneio": "777", "PLACA": "ABC1D23"})
    _enviar(cli, {"1.xml": x})
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-11-01", 1000, 400)
    _abastecer(cli, v, "2026-11-05", 2000, 400)
    assert cli.put("/api/viagens/R777/km", json={"km_saida": 1100, "km_chegada": 1900}).status_code == 200
    assert cli.get("/api/viagens/R777").json()["consumo"]["situacao"] == "fechada"
    assert cli.put("/api/viagens/R999/km", json={"km_saida": 1}).status_code == 404
