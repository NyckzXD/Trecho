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
def cli(usuario_teste):
    c = TestClient(app)
    r = c.post("/api/auth/entrar", json={"email": usuario_teste[0], "senha": usuario_teste[1]})
    assert r.status_code == 200, r.text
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


def _cte_obs(n, obs=None, obs_cont=None, valor="800.00"):
    ch = chave("57", D, 1, n, n)
    return ch, xml_cte(ch, n, D, CLIENTES[0], DESTINOS[0], DESTINATARIOS[0], Decimal(valor), Decimal("4000"),
                       "DIVERSOS", chave("55", D, 1, n, n), obs=obs, obs_cont=obs_cont)


def test_leitura_placa_motorista_no_cte():
    nome, cpf = MOTORISTAS[1]
    d = ler_xml(_cte_obs(1, obs=f"PLACA: ABC-1D23 MOTORISTA: {nome} CPF: {cpf}")[1]).documento
    assert (d.placa, d.motorista_nome, d.motorista_cpf, d.fonte_veiculo) == ("ABC1D23", nome, cpf, "xobs")
    d = ler_xml(_cte_obs(2, obs_cont={"PLACA_CAVALO": "qwe4r56", "Motorista": nome.title(), "CPF MOTORISTA": cpf})[1]).documento
    assert (d.placa, d.motorista_nome, d.motorista_cpf, d.fonte_veiculo) == ("QWE4R56", nome, cpf, "obscont")
    d = ler_xml(_cte_obs(3, obs="Tomador CPF 12345678909. Pedido 4589")[1]).documento
    assert (d.placa, d.motorista_nome, d.motorista_cpf) == (None, None, None)
    # leiaute 3.00: <veic> (tração tpVeic 0) e <moto>
    ch, xml = _cte_obs(4)
    xml30 = xml.replace(b'<rodo><RNTRC>12345678</RNTRC></rodo>',
                        b'<rodo><RNTRC>12345678</RNTRC><veic><placa>REB1A11</placa><tpVeic>1</tpVeic></veic>'
                        b'<veic><placa>BRA2E19</placa><tpVeic>0</tpVeic></veic><moto><xNome>' + nome.encode()
                        + b'</xNome><CPF>' + cpf.encode() + b'</CPF></moto></rodo>')
    d = ler_xml(xml30).documento
    assert (d.placa, d.motorista_nome, d.motorista_cpf, d.fonte_veiculo) == ("BRA2E19", nome, cpf, "rodo")


def test_placa_do_cte_quando_nao_ha_mdfe(cli):
    nome, cpf = MOTORISTAS[3]
    ch1, x1 = _cte_obs(1, obs=f"Veiculo KLM3N45 Motorista: {nome}", valor="900.00")      # sem MDF-e
    ch2, x2 = _cte_obs(2, obs="PLACA: PQR6S78", valor="500.00")                          # no MDF-e, placa divergente
    ch3, x3 = _cte_obs(3, valor="300.00")                                                # sem nada
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "3.xml": x3, "m.xml": _mdfe(1, "ABC1D23", 0, [ch2])[1]})
    placas = {l["chave"]: l["faturamento"] for l in cli.get("/api/agrupado/placa").json()}
    assert placas == {"KLM3N45": 900, "ABC1D23": 500, "-": 300}  # MDF-e tem prioridade sobre o CT-e
    motoristas = {l["rotulo"]: l["faturamento"] for l in cli.get("/api/agrupado/motorista").json()}
    assert motoristas[nome] == 900 and motoristas["Motorista não identificado"] == 300

    r = cli.get("/api/resumo").json()
    assert r["placa_pelo_cte"] == {"ctes": 1, "faturamento": 900}
    assert r["sem_placa"] == {"ctes": 1, "faturamento": 300} and r["sem_viagem"]["ctes"] == 2
    itens = {c["numero"]: c for c in cli.get("/api/ctes").json()["itens"]}
    assert itens["1"]["origem_veiculo"] == "cte" and itens["2"]["origem_veiculo"] == "mdfe"
    assert itens["2"]["placa_xml"] == "PQR6S78" and itens["3"]["origem_veiculo"] is None


def test_reimportar_rele_arquivos(cli):
    ch, x = _cte_obs(1, obs="PLACA: ABC1D23")
    _enviar(cli, {"a.xml": x})
    from app.database import SessionLocal
    from app.models import Cte
    with SessionLocal() as db:  # simula um registro lido por uma versão antiga do leitor
        c = db.query(Cte).one()
        c.placa_xml = None
        db.commit()
    r = _enviar(cli, {"a.xml": x})
    assert r["ctes"] == 0 and any("relidos" in m for m in r["mensagens"])
    assert cli.get("/api/ctes").json()["itens"][0]["placa"] == "ABC1D23"


def test_motorista_so_com_nome_no_cte_e_unificado_pelo_cpf(cli):
    nome, cpf = MOTORISTAS[2]
    ch1, x1 = _cte_obs(1, valor="1000.00")
    ch2, x2 = _cte_obs(2, obs=f"Veiculo KLM3N45 / Motorista: {nome.title()}", valor="400.00")  # sem CPF, sem MDF-e
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "m.xml": _mdfe(1, "ABC1D23", 2, [ch1])[1]})
    linhas = cli.get("/api/agrupado/motorista").json()
    assert [(l["chave"], l["faturamento"]) for l in linhas] == [(cpf, 1400)]


def test_romaneio_agrupa_viagens_sem_mdfe(cli):
    rom = {"Romaneio": "00012345678"}
    ch1, x1 = _cte_obs(1, obs_cont=rom, valor="100.00")
    ch2, x2 = _cte_obs(2, obs_cont=rom, valor="200.00")
    ch3, x3 = _cte_obs(3, obs_cont={"Romaneio": "999"}, valor="50.00")
    ch4, x4 = _cte_obs(4, obs_cont=rom, valor="400.00")                     # está no MDF-e: vale o MDF-e
    ch5, x5 = _cte_obs(5, valor="25.00")                                    # sem nada
    assert ler_xml(x1).documento.romaneio == "00012345678"
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "3.xml": x3, "4.xml": x4, "5.xml": x5,
                  "m.xml": _mdfe(1, "ABC1D23", 0, [ch4])[1]})
    r = cli.get("/api/resumo").json()
    assert r["viagens"] == 3 and r["sem_viagem"] == {"ctes": 1, "faturamento": 25}
    assert r["por_romaneio"] == {"ctes": 3, "faturamento": 350, "viagens": 2}
    assert r["sem_mdfe"]["ctes"] == 4 and r["media_por_viagem"] == 250
    v = cli.get("/api/viagens").json()
    assert v["total"] == 3 and abs(v["faturamento"] + r["sem_viagem"]["faturamento"] - r["faturamento"]) < 0.01
    rom_linha = next(i for i in v["itens"] if i["romaneio"] == "00012345678")
    assert (rom_linha["tipo"], rom_linha["ctes"], rom_linha["faturamento"]) == ("romaneio", 2, 300)
    det = cli.get(f"/api/viagens/{rom_linha['ref']}").json()
    assert sorted(c["numero"] for c in det["lista_ctes"]) == ["1", "2"]
    mdfe_linha = next(i for i in v["itens"] if i["tipo"] == "mdfe")
    assert cli.get(f"/api/viagens/{mdfe_linha['ref']}").json()["numero"] == "1"
    assert cli.get(f"/api/viagens/{mdfe_linha['id']}").status_code == 200          # formato antigo
    grupos = {l["rotulo"]: l["faturamento"] for l in cli.get("/api/agrupado/viagem").json()}
    assert grupos["Romaneio 00012345678 (sem MDF-e)"] == 300 and grupos["Sem MDF-e nem romaneio"] == 25
    assert cli.get("/api/ctes", params={"busca": "0001234"}).json()["total"] == 3
    assert cli.get("/api/relatorios/faturamento.xlsx").status_code == 200


def test_serie_por_placa_no_tempo(cli):
    placas = ["AAA1A11", "BBB2B22", "CCC3C33"]
    docs = {}
    for i, placa in enumerate(placas):
        ch, x = _cte(10 + i, valor=str(100 * (i + 1)))
        docs[f"c{i}.xml"] = x
        docs[f"m{i}.xml"] = _mdfe(10 + i, placa, 0, [ch])[1]
    _, solto = _cte(20, valor="250.00")                                         # sem MDF-e nem placa
    docs["solto.xml"] = solto
    _enviar(cli, docs)
    s = cli.get("/api/serie/placa", params={"escala": "dia"}).json()
    assert s["periodos"] == ["2026-11-03"]
    por = {g["chave"]: g["valores"][0]["faturamento"] for g in s["grupos"]}
    assert por == {"CCC3C33": 300, "BBB2B22": 200, "AAA1A11": 100, "-": 250}
    # top 2: "sem placa" fica entre os principais; as outras duas placas vão para "Outros"
    s = cli.get("/api/serie/placa", params={"top": 2}).json()
    assert [g["chave"] for g in s["grupos"]] == ["CCC3C33", "-", "*"]
    assert s["grupos"][-1]["outros"] == 2 and s["grupos"][-1]["valores"][0]["faturamento"] == 300
    assert sum(g["valores"][0]["faturamento"] for g in s["grupos"]) == cli.get("/api/resumo").json()["faturamento"]
    # top 1: "sem placa" vai para "Outros" junto com as outras placas
    s = cli.get("/api/serie/placa", params={"top": 1}).json()
    assert {g["chave"]: g["valores"][0]["faturamento"] for g in s["grupos"]} == {"CCC3C33": 300, "*": 550}
    s = cli.get("/api/serie/placa", params={"top": 2, "escala": "mes"}).json()
    assert s["periodos"] == ["2026-11"]
    assert cli.get("/api/serie/dia").status_code == 400


def test_download_xml_cte_e_viagem(cli):
    import io
    import zipfile
    ch1, x1 = _cte(1)
    ch2, x2 = _cte(2)
    chm, xm = _mdfe(1, "ABC1D23", 0, [ch1, ch2])
    _enviar(cli, {"1.xml": x1, "2.xml": x2, "m.xml": xm})
    c = next(i for i in cli.get("/api/ctes").json()["itens"] if i["chave"] == ch1)
    r = cli.get(f"/api/ctes/{c['id']}/xml")
    assert r.status_code == 200 and r.content == x1
    assert f'{ch1}-cte.xml' in r.headers["content-disposition"]
    assert cli.get("/api/ctes/999999/xml").status_code == 404

    v = cli.get("/api/viagens").json()["itens"][0]
    r = cli.get(f"/api/viagens/{v['ref']}/xml.zip")
    assert r.status_code == 200 and "viagem-mdfe-1.zip" in r.headers["content-disposition"]
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(zf.namelist()) == sorted([f"{chm}-mdfe.xml", f"{ch1}-cte.xml", f"{ch2}-cte.xml"])
    assert zf.read(f"{ch2}-cte.xml") == x2
    assert cli.get("/api/viagens/M999999/xml.zip").status_code == 404


def test_download_xml_romaneio_e_xml_nao_guardado(cli):
    import io
    import zipfile
    from app.database import SessionLocal
    from app.models import XmlArquivo
    rom = {"Romaneio": "777"}
    ch1, x1 = _cte_obs(1, obs_cont=rom)
    ch2, x2 = _cte_obs(2, obs_cont=rom)
    _enviar(cli, {"1.xml": x1, "2.xml": x2})
    zf = zipfile.ZipFile(io.BytesIO(cli.get("/api/viagens/R777/xml.zip").content))
    assert sorted(zf.namelist()) == sorted([f"{ch1}-cte.xml", f"{ch2}-cte.xml"])

    with SessionLocal() as db:  # simula CT-e importado antes de o XML ser guardado
        db.query(XmlArquivo).delete()
        db.commit()
    ids = {i["chave"]: i["id"] for i in cli.get("/api/ctes").json()["itens"]}
    r = cli.get(f"/api/ctes/{ids[ch1]}/xml")
    assert r.status_code == 404 and "Importe" in r.json()["detail"]
    assert cli.get("/api/viagens/R777/xml.zip").status_code == 404
    _enviar(cli, {"1.xml": x1})  # reimportar guarda o XML
    zf = zipfile.ZipFile(io.BytesIO(cli.get("/api/viagens/R777/xml.zip").content))
    assert sorted(zf.namelist()) == sorted([f"{ch1}-cte.xml", "LEIA-ME.txt"])
    assert b"CT-e 2" in zf.read("LEIA-ME.txt")


def test_xmls_orfaos_sao_apagados(cli):
    from app.database import SessionLocal
    from app.models import XmlArquivo
    imp = _enviar(cli, {"1.xml": _cte(1)[1]})
    with SessionLocal() as db:
        assert db.query(XmlArquivo).count() == 1
    cli.delete(f"/api/importacoes/{imp['id']}")
    with SessionLocal() as db:
        assert db.query(XmlArquivo).count() == 0
