"""Abastecimentos, médias do período e km das viagens."""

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


def test_media_do_primeiro_ao_ultimo_km_sem_os_litros_do_primeiro(cli):
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-10-01", 100_000, 400)
    r = _lista(cli)["resumo"]
    assert (r["media"], r["km"], r["custo_km"], r["placas_sem_media"]) == (None, 0, None, 1)  # um km só
    _abastecer(cli, v, "2026-10-31", 103_300, 500)
    _abastecer(cli, v, "2026-10-15", 101_800, 200)  # lançado fora de ordem
    # Arla e refrigeração somam no gasto, não na média, e não precisam de km
    _abastecer(cli, v, "2026-10-05", None, 40, 5, combustivel="arla")
    _abastecer(cli, v, "2026-10-04", None, 60, 6, combustivel="refrigeracao")
    r = _lista(cli)["resumo"]
    assert r["km"] == 3300 and r["litros"] == 1100 and r["media"] == pytest.approx(3300 / 700) and r["outros_valor"] == 560
    assert r["custo_km"] == pytest.approx(4200 / 3300) and (r["abastecimentos"], r["placas_sem_media"], r["a_conferir"]) == (5, 0, 0)
    # os abastecimentos de outro mês não mudam a média de outubro
    _abastecer(cli, v, "2026-11-10", 110_000, 1000)
    assert _lista(cli, inicio="2026-10-01", fim="2026-10-31")["resumo"] == r
    assert _lista(cli)["resumo"]["media"] == pytest.approx(10_000 / 1700)


def test_banco_com_as_colunas_antigas_aceita_lancamentos(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.database import _migrar_dados

    eng = create_engine(f"sqlite:///{(tmp_path / 'u.db').as_posix()}")
    _migrar_dados(eng, None)
    with eng.begin() as con:
        for coluna in ("tanque_cheio", "falta_anterior"):
            con.execute(text(f"ALTER TABLE abastecimentos ADD COLUMN {coluna} BOOLEAN NOT NULL DEFAULT 1"))
        con.execute(text("INSERT INTO veiculos (id, placa, tipo, ativo) VALUES (1, 'ABC1D23', 'tracao', 1)"))
        con.execute(text("INSERT INTO abastecimentos (veiculo_id, data, km, combustivel, litros, valor_total)"
                         " VALUES (1, '2026-10-01', 1000, 'diesel_s10', 100, 600)"))
    _migrar_dados(eng, None)
    _migrar_dados(eng, None)  # repetir não falha
    assert not {"tanque_cheio", "falta_anterior"} & {x["name"] for x in inspect(eng).get_columns("abastecimentos")}
    with eng.connect() as con:
        assert con.execute(text("SELECT km, valor_total FROM abastecimentos")).all() == [(1000, 600)]
    eng.dispose()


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


def test_alertas(cli):
    v = _veiculo(cli, "ABC1D23", capacidade_tanque=600)
    _abastecer(cli, v, "2026-11-01", 10_000, 300)
    errado = _abastecer(cli, v, "2026-11-02", 9_000, 700)
    assert "Km menor" in errado["alertas"][0] and "não cabem" in errado["alertas"][1]
    r = _lista(cli)["resumo"]
    assert (r["media"], r["a_conferir"], r["com_alerta"]) == (None, 1, 1)  # o último km é menor que o primeiro
    _abastecer(cli, v, "2026-11-03", 12_000, 200)
    r = _lista(cli)["resumo"]  # um km errado no meio não muda a média, mas continua a conferir
    assert r["media"] == pytest.approx(2000 / 900) and r["a_conferir"] == 1
    assert _lista(cli, so_alertas=True)["total"] == 1
    # quem edita sem mandar a capacidade não a apaga
    assert cli.put(f"/api/veiculos/{v['id']}", json={"placa": "ABC1D23"}).json()["capacidade_tanque"] == 600
    corpo = {"placa": "ABC1D23", "capacidade_tanque": None}
    assert cli.put(f"/api/veiculos/{v['id']}", json=corpo).json()["capacidade_tanque"] is None


def test_duas_bombas_na_primeira_parada_ficam_fora_da_media(cli):
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-11-01", 1000, 300)
    _abastecer(cli, v, "2026-11-01", 1000, 100)
    assert _lista(cli)["resumo"]["media"] is None
    _abastecer(cli, v, "2026-11-05", 2000, 250)
    r = _lista(cli)["resumo"]
    assert (r["media"], r["litros"]) == (4.0, 650)


def test_media_impossivel_fica_a_conferir(cli):
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-11-01", 10_000, 300)
    _abastecer(cli, v, "2026-11-02", 110_000, 300)  # um dígito a mais
    assert _lista(cli)["resumo"]["a_conferir"] == 1


def test_por_mes_e_por_placa(cli):
    a, b = _veiculo(cli, "ABC1D23"), _veiculo(cli, "XYZ9A87")
    _abastecer(cli, a, "2026-10-28", 1000, 400)  # só um em outubro
    _abastecer(cli, a, "2026-11-02", 2000, 400)
    _abastecer(cli, a, "2026-11-22", 4000, 400)
    _abastecer(cli, b, "2026-11-01", 5000, 100)
    _abastecer(cli, b, "2026-11-20", 8000, 900)
    nov, out = _lista(cli)["por_mes"]
    assert (nov["mes"], out["mes"], out["media"], out["litros"]) == ("2026-11", "2026-10", None, 400)
    assert [(p["placa"], p["media"]) for p in nov["placas"]] == [("ABC1D23", 5.0), ("XYZ9A87", pytest.approx(3000 / 900))]
    assert nov["media"] == pytest.approx(5000 / 1300)  # ponderada pelos litros, não a média das médias
    assert [(p["placa"], p["media"]) for p in _lista(cli)["por_placa"]] == [("ABC1D23", 3.75), ("XYZ9A87", pytest.approx(3000 / 900))]
    # placa com um só km no período não entra na média da frota, só nos litros
    r = _lista(cli, inicio="2026-10-28", fim="2026-11-01")["resumo"]
    assert (r["litros"], r["media"], r["placas_sem_media"]) == (500, None, 2)
    r = _lista(cli, inicio="2026-11-02")["resumo"]
    assert (r["litros"], r["media"], r["placas_sem_media"]) == (1700, 5.0, 1)


def test_filtro_de_motorista(cli):
    v, m = _veiculo(cli, "ABC1D23"), _motorista(cli)
    for dia, km, quem in ((1, 1000, m), (2, 2000, m), (3, 5000, None), (4, 9000, m), (5, 10_000, m)):
        _abastecer(cli, v, f"2026-11-0{dia}", km, 250, motorista_id=quem and quem["id"])
    r = _lista(cli, motorista=m["chave"])
    # 1000→2000 e 9000→10000: os km em que outra pessoa abasteceu não contam
    assert (r["total"], r["resumo"]["km"], r["resumo"]["media"]) == (4, 2000, 4.0)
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
    assert consumo() is None  # um abastecimento só: ainda sem média
    _abastecer(cli, v, "2026-11-25", 102_200, 1100)
    _abastecer(cli, v, "2026-12-01", 109_000, 100)  # outro mês: não entra
    c = consumo()
    assert (c["situacao"], c["mes"], c["media"], c["custo"]) == ("sem_km", "2026-11", 2.0, None)

    assert cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_200, "km_chegada": 100_100}).status_code == 400
    assert cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_200}).status_code == 200
    assert consumo()["situacao"] == "sem_km" and consumo()["km_saida"] == 100_200
    cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100_200, "km_chegada": 101_200})
    c = consumo()
    assert (c["situacao"], c["km"], c["litros"]) == ("calculada", 1000, 500)
    assert c["custo"] == pytest.approx(3000) and c["custo_km"] == pytest.approx(3) and c["custo_faturamento"] == pytest.approx(0.3)
    assert cli.get("/api/viagens").json()["itens"][0]["consumo"] == c

    wb = load_workbook(BytesIO(cli.get("/api/relatorios/faturamento.xlsx").content))
    assert {"Abastecimentos", "Consumo por mês", "Consumo por placa"} <= set(wb.sheetnames)
    assert wb["Abastecimentos"].max_row == 4 and wb["Viagens"]["L2"].value == 1000

    # limpar a base leva os km (eram da viagem) e deixa os abastecimentos; reimportar volta só com a média do mês
    cli.delete("/api/dados")
    assert _lista(cli)["total"] == 3
    ref = _viagem(cli)["ref"]
    assert consumo()["situacao"] == "sem_km"
    assert cli.delete(f"/api/viagens/{ref}/km").status_code == 200


def test_viagem_com_km_e_placa_sem_media_no_mes(cli):
    _veiculo(cli, "ABC1D23")
    ref = _viagem(cli)["ref"]
    cli.put(f"/api/viagens/{ref}/km", json={"km_saida": 100, "km_chegada": 600})
    c = cli.get(f"/api/viagens/{ref}").json()["consumo"]
    assert (c["situacao"], c["km"], c["media"], c["custo"]) == ("sem_media", 500, None, None)


def test_km_em_viagem_de_romaneio(cli):
    _, x = _cte_obs(1, obs_cont={"Romaneio": "777", "PLACA": "ABC1D23"})
    _enviar(cli, {"1.xml": x})
    v = _veiculo(cli, "ABC1D23")
    _abastecer(cli, v, "2026-11-01", 1000, 400)
    _abastecer(cli, v, "2026-11-05", 2000, 400)
    assert cli.put("/api/viagens/R777/km", json={"km_saida": 1100, "km_chegada": 1900}).status_code == 200
    assert cli.get("/api/viagens/R777").json()["consumo"]["situacao"] == "calculada"
    assert cli.put("/api/viagens/R999/km", json={"km_saida": 1}).status_code == 404
