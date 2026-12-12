from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.exemplos import CLIENTES, DESTINATARIOS, DESTINOS, MOTORISTAS, chave, gerar, xml_cte, xml_evento, xml_mdfe
from app.main import app
from app.parsers.xml_fiscal import XmlNaoReconhecido, ler_xml
from app.validacao import chave_valida, cnpj_valido

D = datetime(2026, 11, 3, 8, 0)


@pytest.fixture
def cli():
    c = TestClient(app)
    c.delete("/api/dados")
    return c


def _cte(n, valor="1000.00", peso="5000", cliente=0, destino=0):
    ch = chave("57", D, 1, n, n)
    nfe = chave("55", D, 1, n, n)
    return ch, xml_cte(ch, n, D, CLIENTES[cliente], DESTINOS[destino], DESTINATARIOS[0], Decimal(valor),
                       Decimal(peso), "DIVERSOS", nfe)


def _mdfe(n, placa, motorista, ctes, data=D):
    ch = chave("58", data, 1, n, n)
    return ch, xml_mdfe(ch, n, data, placa, "REB0X00", MOTORISTAS[motorista], DESTINOS[0],
                        [(c, Decimal("1"), Decimal("5000")) for c in ctes])


def _enviar(cli, docs: dict[str, bytes]):
    r = cli.post("/api/importacoes", files=[("arquivos", (n, x, "text/xml")) for n, x in docs.items()])
    assert r.status_code == 200, r.text
    return r.json()


def test_validacoes_dos_exemplos():
    assert all(cnpj_valido(c[0]) for c in CLIENTES)
    assert chave_valida(chave("57", D, 1, 1, 1)) and chave_valida(chave("58", D, 1, 1, 1))


def test_leitura_cte_mdfe_evento():
    ch, xml = _cte(10, "1234.56", "7500")
    c = ler_xml(xml)
    assert c.tipo == "CTe"
    d = c.documento
    assert (d.chave, d.numero, d.valor_prestacao, d.peso_kg) == (ch, "10", Decimal("1234.56"), Decimal("7500.0000"))
    assert d.tomador.nome == CLIENTES[0][1] and d.uf_fim == DESTINOS[0][1] and d.status_sefaz == "100"

    chm, xmlm = _mdfe(5, "ABC1D23", 1, [ch])
    m = ler_xml(xmlm).documento
    assert (m.chave, m.placa, m.reboques, m.chaves_cte) == (chm, "ABC1D23", ["REB0X00"], [ch])
    assert m.condutores == [{"nome": MOTORISTAS[1][0], "cpf": MOTORISTAS[1][1]}]

    ev = ler_xml(xml_evento("CTe", ch, "110111", D)).documento
    assert (ev.chave_documento, ev.tipo_documento, ev.tipo_evento, ev.status_sefaz) == (ch, "CTe", "110111", "135")

    with pytest.raises(XmlNaoReconhecido):
        ler_xml(b"<nfeProc><NFe><infNFe Id='NFe1'/></NFe></nfeProc>")


def test_cte_herda_placa_e_motorista_do_mdfe(cli):
    ch1, x1 = _cte(1, "1000.00")
    ch2, x2 = _cte(2, "500.00", destino=2)
    ch3, x3 = _cte(3, "300.00")  # sem MDF-e
    chm, xm = _mdfe(1, "ABC1D23", 0, [ch1, ch2])
    _enviar(cli, {"a.xml": x1, "b.xml": x2, "c.xml": x3, "m.xml": xm})

    placas = {l["chave"]: l for l in cli.get("/api/agrupado/placa").json()}
    assert placas["ABC1D23"]["faturamento"] == 1500 and placas["ABC1D23"]["viagens"] == 1
    assert placas["-"]["faturamento"] == 300
    mot = cli.get("/api/agrupado/motorista").json()
    assert next(l for l in mot if l["chave"] == MOTORISTAS[0][1])["rotulo"] == MOTORISTAS[0][0]

    r = cli.get("/api/resumo").json()
    assert r["faturamento"] == 1800 and r["ctes"] == 3 and r["viagens"] == 1
    assert r["sem_viagem"] == {"ctes": 1, "faturamento": 300}
    assert r["media_por_viagem"] == 1500

    v = cli.get("/api/viagens").json()
    assert v["itens"][0]["faturamento"] == 1500 and v["itens"][0]["motorista_nome"] == MOTORISTAS[0][0]


def test_cancelamentos_e_substituicao(cli):
    ch1, x1 = _cte(1, "1000.00")
    ch2, x2 = _cte(2, "700.00")
    sub = chave("57", D, 1, 3, 3)
    xsub = xml_cte(sub, 3, D, CLIENTES[0], DESTINOS[0], DESTINATARIOS[0], Decimal("650.00"), Decimal("5000"),
                   "DIVERSOS", chave("55", D, 1, 3, 3), tipo="3", ref=ch2)
    chm, xm = _mdfe(1, "ABC1D23", 0, [ch1, ch2])
    chm2, xm2 = _mdfe(2, "QWE4R56", 1, [ch1, ch2], data=D.replace(hour=10))  # reemissão
    docs = {"1.xml": x1, "2.xml": x2, "s.xml": xsub, "m1.xml": xm, "m2.xml": xm2,
            "c1.xml": xml_evento("CTe", ch1, "110111", D),
            "cm.xml": xml_evento("MDFe", chm2, "110111", D)}
    _enviar(cli, docs)
    r = cli.get("/api/resumo").json()
    assert r["faturamento"] == 650 and r["ctes"] == 1  # só o substituto
    fora = {x["situacao"]: x["ctes"] for x in r["fora_do_faturamento"]}
    assert fora == {"cancelado": 1, "substituido": 1}
    # MDF-e 2 cancelado: CT-e volta para o MDF-e 1 (placa ABC1D23)
    ctes = cli.get("/api/ctes", params={"situacao": ""}).json()["itens"]
    assert {c["placa"] for c in ctes if c["chave"] in (ch1, ch2)} == {"ABC1D23"}


def test_inclusao_condutor_troca_motorista(cli):
    ch, x = _cte(1)
    chm, xm = _mdfe(1, "ABC1D23", 0, [ch])
    ev = xml_evento("MDFe", chm, "110114", D, f"<evIncCondutorMDFe><condutor><xNome>{MOTORISTAS[2][0]}</xNome>"
                                                f"<CPF>{MOTORISTAS[2][1]}</CPF></condutor></evIncCondutorMDFe>")
    _enviar(cli, {"c.xml": x, "m.xml": xm, "e.xml": ev})
    assert cli.get("/api/ctes").json()["itens"][0]["motorista_nome"] == MOTORISTAS[2][0]


def test_filtros(cli):
    ch1, x1 = _cte(1, "1000.00", destino=0)
    ch2, x2 = _cte(2, "400.00", destino=2)
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "m.xml": _mdfe(1, "ABC1D23", 0, [ch1])[1]})
    assert cli.get("/api/resumo", params={"uf_destino": "SC"}).json()["faturamento"] == 400
    assert cli.get("/api/resumo", params={"placa": "ABC1D23"}).json()["faturamento"] == 1000
    assert cli.get("/api/resumo", params={"placa": "-"}).json()["faturamento"] == 400
    assert cli.get("/api/resumo", params={"inicio": "2026-11-04"}).json()["faturamento"] == 0
    assert cli.get("/api/resumo", params={"inicio": "2026-11-03", "fim": "2026-11-03"}).json()["faturamento"] == 1400
    dias = cli.get("/api/agrupado/dia").json()
    assert dias == [d for d in dias] and dias[0]["chave"] == "2026-11-03"


def test_reimportar_e_exemplos_consistentes(cli):
    ch, x = _cte(1)
    assert _enviar(cli, {"a.xml": x})["ctes"] == 1
    assert _enviar(cli, {"a.xml": x})["ignorados"] == 1

    cli.delete("/api/dados")
    r = cli.post("/api/exemplos").json()
    assert r["erros"] == 0 and r["ctes"] > 300 and r["mdfes"] > 100
    res = cli.get("/api/resumo").json()
    for dim in ("placa", "motorista", "rota", "tomador", "mes", "dia", "uf_destino", "viagem"):
        linhas = cli.get(f"/api/agrupado/{dim}").json()
        assert abs(sum(l["faturamento"] for l in linhas) - res["faturamento"]) < 0.01, dim
    fora = {x["situacao"] for x in res["fora_do_faturamento"]}
    assert {"cancelado", "substituido"} <= fora
    viagens = cli.get("/api/viagens", params={"limite": 1000}).json()
    assert abs(viagens["faturamento"] + res["sem_viagem"]["faturamento"] - res["faturamento"]) < 0.01
    det = cli.get(f"/api/viagens/{viagens['itens'][0]['id']}").json()
    assert det["lista_ctes"]

    xlsx = cli.get("/api/relatorios/faturamento.xlsx", params={"placa": "ABC1D23"})
    assert xlsx.status_code == 200
    from io import BytesIO
    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(xlsx.content))
    assert {"Resumo", "Por placa", "Por motorista", "Por rota", "Viagens", "CT-e"} <= set(wb.sheetnames)
    assert wb["Por placa"].max_row == 2  # filtrado para uma placa
