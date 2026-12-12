import io
from collections import Counter
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.exemplos import gerar, montar_chave, gerar_cnpj, xml_cte, EMBARCADORES, CLIENTES
from app.main import app
from app.parsers.planilha import ler_planilha
from app.parsers.xml_fiscal import XmlNaoReconhecido, ler_xml
from app.validacao import chave_valida, cnpj_valido, para_decimal


@pytest.fixture
def cliente():
    c = TestClient(app)
    c.delete("/api/dados")
    return c


def test_validacoes_basicas():
    assert cnpj_valido("11.222.333/0001-81")
    assert not cnpj_valido("11.222.333/0001-82")
    assert cnpj_valido("12.ABC.345/01DE-35")  # CNPJ alfanumérico (exemplo oficial da Receita)
    assert para_decimal("R$ 1.234,56") == Decimal("1234.56")
    assert para_decimal("1,234.56") == Decimal("1234.56")
    from datetime import date
    chave = montar_chave("41", date(2026, 11, 3), gerar_cnpj("123456780001"), "57", 1, 1001, 1)
    assert chave_valida(chave)
    assert not chave_valida(chave[:43] + str((int(chave[43]) + 1) % 10))


def test_leitura_cte():
    from datetime import date
    nfe = montar_chave("41", date(2026, 11, 3), EMBARCADORES[0][0], "55", 1, 10, 1)
    chave = montar_chave("41", date(2026, 11, 3), gerar_cnpj("123456780001"), "57", 1, 77, 2)
    xml = xml_cte(chave, 77, date(2026, 11, 3), EMBARCADORES[0], CLIENTES[0],
                  [("FRETE", Decimal("900")), ("PEDAGIO", Decimal("100"))], Decimal("1000"),
                  [nfe], "ABC1D23", Decimal("8500"))
    d = ler_xml(xml)
    assert (d.tipo, d.chave, d.numero, d.placa) == ("CTe", chave, "77", "ABC1D23")
    assert d.valor_total == Decimal("1000.00") and d.valor_itens == Decimal("1000.00")
    assert d.peso_kg == Decimal("8500.0000") and d.chaves_referenciadas == [nfe]
    assert d.status_sefaz == "100"


def test_xml_invalido_e_entidade_externa():
    with pytest.raises(XmlNaoReconhecido):
        ler_xml(b"<qualquer/>")
    with pytest.raises(XmlNaoReconhecido):
        ler_xml(b"<nfe")
    xxe = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><infCte Id="CTe&e;"/>'
    try:
        d = ler_xml(xxe)
        assert "root" not in (d.chave or "")
    except XmlNaoReconhecido:
        pass


def test_planilha_csv_formato_brasileiro():
    csv = "Nº CT-e;Valor Frete;Placa;Data Emissão\n00123;R$ 1.500,50;abc-1d23;05/11/2026\n".encode("cp1252")
    lida = ler_planilha("controle.csv", csv)
    assert len(lida.linhas) == 1
    campos = lida.linhas[0].campos
    assert campos["numero"] == "123" and campos["valor"] == Decimal("1500.50") and campos["placa"] == "ABC1D23"


def test_fluxo_completo_com_exemplos(cliente):
    r = cliente.post("/api/exemplos")
    assert r.status_code == 200, r.text

    imps = cliente.get("/api/importacoes").json()
    lote_xml = next(i for i in imps if i["tipo"] == "xml")
    assert lote_xml["ignorados"] == 1  # arquivo idêntico reenviado dentro do zip
    assert lote_xml["importados"] == 41

    itens = cliente.get("/api/inconsistencias", params={"limite": 1000}).json()["itens"]
    por_codigo = Counter(i["codigo"] for i in itens)
    esperado = {
        "DUP_CHAVE": 1, "DUP_FRETE": 1, "DUP_REGISTRO": 1, "CHAVE_INVALIDA": 1, "CHAVE_DIVERGENTE": 1,
        "SEM_AUTORIZACAO": 1, "TOTAL_DIVERGENTE": 1, "VALOR_DIVERGENTE": 1, "PLACA_DIVERGENTE": 1,
        "DATA_DIVERGENTE": 1, "PESO_DIVERGENTE": 1, "CHAVE_REGISTRO_INVALIDA": 1,
    }
    for codigo, n in esperado.items():
        assert por_codigo[codigo] == n, (codigo, por_codigo)
    # 1099 (não existe) + 1013 (chave digitada errada)
    assert por_codigo["REGISTRO_SEM_DOC"] == 2
    # 1015 (não lançado) + 1013 (lançamento com chave errada); NF-e não entram: a planilha é de fretes
    sem_registro = [i for i in itens if i["codigo"] == "DOC_SEM_REGISTRO"]
    assert sorted(i["documento"]["numero"] for i in sem_registro) == ["1013", "1015"]
    valor = next(i for i in itens if i["codigo"] == "VALOR_DIVERGENTE")
    assert valor["documento"]["numero"] == "1003" and "350,00" in valor["descricao"]

    resumo = cliente.get("/api/resumo").json()
    assert resumo["por_tipo"] == {"CTe": 20, "NFe": 21} and resumo["inconsistencias"] == len(itens)

    doc_id = valor["documento"]["id"]
    det = cliente.get(f"/api/documentos/{doc_id}").json()
    assert det["registros_vinculados"] and det["lista_inconsistencias"]


def test_reimportar_nao_duplica(cliente):
    arquivos, _ = gerar()
    nome, xml = next(iter(arquivos.items()))
    r1 = cliente.post("/api/importacoes/xml", files=[("arquivos", (nome, xml, "text/xml"))]).json()
    r2 = cliente.post("/api/importacoes/xml", files=[("arquivos", (nome, xml, "text/xml"))]).json()
    assert r1["importacao"]["importados"] == 1
    assert r2["importacao"]["importados"] == 0 and r2["importacao"]["ignorados"] == 1


def test_exportacoes_geram_excel_valido(cliente):
    cliente.post("/api/exemplos")
    for url, aba in (("/api/relatorios/inconsistencias.xlsx", "Inconsistências"),
                     ("/api/relatorios/documentos.xlsx", "Documentos"),
                     ("/api/relatorios/planilha.xlsx", "Planilha conferida")):
        r = cliente.get(url)
        assert r.status_code == 200
        wb = load_workbook(io.BytesIO(r.content))
        assert aba in wb.sheetnames
        assert wb[aba].max_row > 1


def test_excluir_importacao_recalcula(cliente):
    cliente.post("/api/exemplos")
    plan = next(i for i in cliente.get("/api/importacoes").json() if i["tipo"] == "planilha")
    cliente.delete(f"/api/importacoes/{plan['id']}")
    codigos = {i["codigo"] for i in cliente.get("/api/inconsistencias", params={"limite": 1000}).json()["itens"]}
    assert not codigos & {"VALOR_DIVERGENTE", "REGISTRO_SEM_DOC", "DOC_SEM_REGISTRO", "DUP_REGISTRO"}
    assert "DUP_FRETE" in codigos


def test_upload_planilha_multipart(cliente):
    arquivos, planilha = gerar()
    xmls = [("arquivos", (n, x, "text/xml")) for n, x in arquivos.items()]
    assert cliente.post("/api/importacoes/xml", files=xmls).status_code == 200
    r = cliente.post("/api/importacoes/planilha", files={"arquivo": ("fretes.xlsx", planilha, "application/octet-stream")})
    assert r.status_code == 200, r.text
    assert set(r.json()["colunas"]) >= {"chave", "numero", "valor", "placa", "data", "peso_kg"}
    reg = cliente.get("/api/registros", params={"limite": 1}).json()["itens"][0]
    assert reg["dados_originais"]["Data"] == "03/11/2026"
    ruim = cliente.post("/api/importacoes/planilha", files={"arquivo": ("x.txt", b"oi", "text/plain")})
    assert ruim.status_code == 400
