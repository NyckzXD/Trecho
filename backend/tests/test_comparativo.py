"""Tela Resumos: gasto com abastecimento x faturamento."""

import pytest

from tests.test_abastecimentos import _abastecer, _cli_base, cli  # noqa: F401
from tests.test_analisador import D, _cte, _enviar, _mdfe
from tests.test_cadastros import _motorista, _veiculo

MES = f"{D:%Y-%m}"


@pytest.fixture
def base(cli):  # noqa: F811
    """ABC1D23 fatura 3000 e gasta 1300; XYZ9A87 fatura 500 sem abastecer; SEM1F00 só abastece (600)."""
    cli.delete("/api/dados")
    c1, x1 = _cte(1, "1000.00")
    c2, x2 = _cte(2, "2000.00", cliente=1)
    c3, x3 = _cte(3, "500.00")
    _, m1 = _mdfe(1, "ABC1D23", 0, [c1, c2])
    _, m2 = _mdfe(2, "XYZ9A87", 1, [c3])
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "3.xml": x3, "m1.xml": m1, "m2.xml": m2})
    a, s = _veiculo(cli, "ABC1D23", descricao="Scania R450"), _veiculo(cli, "SEM1F00")
    quem = _motorista(cli)
    _abastecer(cli, a, f"{MES}-01", 1000, 100, motorista_id=quem["id"])
    _abastecer(cli, a, f"{MES}-02", 1400, 100)
    _abastecer(cli, a, f"{MES}-02", None, 20, 5, combustivel="arla")
    _abastecer(cli, s, f"{MES}-03", 500, 100)
    yield cli, quem
    cli.delete("/api/dados")


def _painel(cli, **f):  # noqa: F811
    r = cli.get("/api/comparativo", params=f)
    assert r.status_code == 200, r.text
    return r.json()


def _tabela(cli, dimensao, **f):  # noqa: F811
    r = cli.get(f"/api/comparativo/{dimensao}", params=f)
    assert r.status_code == 200, r.text
    d = r.json()
    return d["tem_gasto"], {g["chave"]: g for g in d["linhas"]}


def test_painel_soma_e_fecha_em_todos_os_recortes(base):
    cli, _ = base  # noqa: F811
    p = _painel(cli, escala="mes")
    assert p["tem_gasto"] and p["resumo"]["faturamento"] == 3500
    assert p["gasto"]["total"] == 1900 and p["gasto"]["abastecimentos"] == 4
    assert p["gasto"]["tipos"] == [{"combustivel": "diesel_s10", "valor": 1800}, {"combustivel": "arla", "valor": 100}]
    assert [(s["periodo"], s["faturamento"], s["gasto"]) for s in p["serie"]] == [(MES, 3500, 1900)]
    assert [(x["chave"], x["faturamento"], x["gasto"]) for x in p["placas"]] == [
        ("ABC1D23", 3000, 1300), ("XYZ9A87", 500, 0), ("SEM1F00", 0, 600)]
    assert p["placas"][0]["descricao"] == "Scania R450"


def test_painel_de_uma_placa_e_de_um_motorista(base):
    cli, quem = base  # noqa: F811
    p = _painel(cli, placa="ABC1D23")
    assert (p["resumo"]["faturamento"], p["gasto"]["total"], len(p["placas"])) == (3000, 1300, 1)
    assert (p["gasto"]["km"], p["gasto"]["custo_km"]) == (400, 1.5)
    assert _painel(cli, motorista=quem["chave"])["gasto"]["total"] == 600


def test_escala_automatica(base):
    cli, _ = base  # noqa: F811
    p = _painel(cli)
    assert [(m["periodo"], m["faturamento"], m["gasto"]) for m in p["meses"]] == [(MES, 3500, 1900)]
    assert p["escala"] == "dia" and p["serie"][0]["periodo"] == f"{MES}-01"
    assert sum(s["gasto"] for s in p["serie"]) == 1900 and sum(s["faturamento"] for s in p["serie"]) == 3500
    _abastecer(cli, next(v for v in cli.get("/api/veiculos").json() if v["placa"] == "SEM1F00"), "2025-01-10", 100, 10)
    p = _painel(cli)
    assert p["escala"] == "mes" and p["serie"][0]["periodo"] == "2025-01"
    assert cli.get("/api/comparativo", params={"escala": "ano"}).status_code == 422


def test_filtro_de_documento_deixa_o_gasto_de_fora(base):
    cli, _ = base  # noqa: F811
    _, clientes = _tabela(cli, "tomador")
    chave = next(k for k, g in clientes.items() if g["faturamento"] == 2000)
    p = _painel(cli, tomador=chave)
    assert (p["tem_gasto"], p["gasto"], p["resumo"]["faturamento"]) == (False, None, 2000)
    assert all(s["gasto"] is None for s in p["serie"]) and [x["chave"] for x in p["placas"]] == ["ABC1D23"]
    assert _tabela(cli, "placa", tomador=chave)[0] is False


def test_tabela(base):
    cli, quem = base  # noqa: F811
    tem, placas = _tabela(cli, "placa")
    assert tem and {k: (g["faturamento"], g["gasto"]) for k, g in placas.items()} == {
        "ABC1D23": (3000, 1300), "XYZ9A87": (500, 0), "SEM1F00": (0, 600)}
    _, motoristas = _tabela(cli, "motorista")
    assert motoristas[quem["chave"]]["gasto"] == 600 and motoristas["-"]["gasto"] == 1300
    assert motoristas["-"]["rotulo"] == "Motorista não identificado"
    for d in ("mes", "dia"):
        tem, linhas = _tabela(cli, d)
        assert tem and sum(g["gasto"] for g in linhas.values()) == 1900
        assert list(linhas) == sorted(linhas)
    for d in ("rota", "tomador", "uf_destino", "viagem"):
        tem, linhas = _tabela(cli, d)
        assert not tem and all("gasto" not in g for g in linhas.values())
    assert cli.get("/api/comparativo/nada").status_code == 400


def test_sem_dados(cli):  # noqa: F811
    cli.delete("/api/dados")
    p = _painel(cli)
    assert (p["serie"], p["placas"], p["gasto"]["total"]) == ([], [], 0)
