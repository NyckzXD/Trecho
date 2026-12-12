"""Gera um conjunto de XMLs (NF-e/CT-e) e uma planilha de controle de fretes com problemas plantados."""

import io
import zipfile
from datetime import date, timedelta
from decimal import Decimal

from openpyxl import Workbook

from .validacao import chave_valida, dv_chave

NS_NFE = "http://www.portalfiscal.inf.br/nfe"
NS_CTE = "http://www.portalfiscal.inf.br/cte"


def gerar_cnpj(base12: str) -> str:
    def dv(parcial: str) -> str:
        pesos = list(range(len(parcial) - 7, 1, -1)) + list(range(9, 1, -1))
        r = sum(int(c) * p for c, p in zip(parcial, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    c = base12 + dv(base12)
    return c + dv(c)


TRANSPORTADORA = (gerar_cnpj("123456780001"), "TRANSPORTES ROTA SUL LTDA", "Curitiba")
EMBARCADORES = [
    (gerar_cnpj("987654320001"), "INDUSTRIA ALFA ALIMENTOS SA", "Ponta Grossa"),
    (gerar_cnpj("456789010001"), "METALURGICA BETA LTDA", "Joinville"),
    (gerar_cnpj("112233440001"), "DISTRIBUIDORA GAMA LTDA", "Londrina"),
]
CLIENTES = [
    (gerar_cnpj("556677880001"), "ATACADO DELTA LTDA", "Sao Paulo"),
    (gerar_cnpj("998877660001"), "SUPERMERCADOS EPSILON SA", "Campinas"),
]
PLACAS = ["ABC1D23", "QWE4R56", "RTY7U89", "BRA2E19"]
INICIO = date(2026, 11, 3)


def montar_chave(uf: str, data: date, cnpj: str, modelo: str, serie: int, numero: int, codigo: int) -> str:
    base = f"{uf}{data:%y%m}{cnpj}{modelo}{serie:03d}{numero:09d}1{codigo:08d}"
    return base + str(dv_chave(base))


def xml_nfe(chave, numero, data, emit, dest, itens, placa=None, peso=None, protocolo=True, numero_xml=None):
    v_prod = sum(q * v for _, q, v in itens)
    dets = "".join(
        f'<det nItem="{i}"><prod><cProd>{i:03d}</cProd><xProd>{nome}</xProd><CFOP>6102</CFOP><uCom>UN</uCom>'
        f"<qCom>{q}</qCom><vUnCom>{v:.2f}</vUnCom><vProd>{q * v:.2f}</vProd></prod></det>"
        for i, (nome, q, v) in enumerate(itens, start=1)
    )
    transp = "<transp><modFrete>0</modFrete>"
    if placa:
        transp += f"<veicTransp><placa>{placa}</placa><UF>PR</UF></veicTransp>"
    if peso:
        transp += f"<vol><qVol>1</qVol><pesoB>{peso:.3f}</pesoB></vol>"
    transp += "</transp>"
    inf = (
        f'<infNFe Id="NFe{chave}" versao="4.00"><ide><cUF>41</cUF><mod>55</mod><serie>1</serie>'
        f"<nNF>{numero_xml or numero}</nNF><dhEmi>{data.isoformat()}T09:30:00-03:00</dhEmi><tpNF>1</tpNF></ide>"
        f"<emit><CNPJ>{emit[0]}</CNPJ><xNome>{emit[1]}</xNome><enderEmit><xMun>{emit[2]}</xMun></enderEmit></emit>"
        f"<dest><CNPJ>{dest[0]}</CNPJ><xNome>{dest[1]}</xNome><enderDest><xMun>{dest[2]}</xMun></enderDest></dest>"
        f"{dets}<total><ICMSTot><vProd>{v_prod:.2f}</vProd><vICMS>{v_prod * Decimal('0.12'):.2f}</vICMS>"
        f"<vNF>{v_prod:.2f}</vNF></ICMSTot></total>{transp}</infNFe>"
    )
    prot = (f'<protNFe versao="4.00"><infProt><chNFe>{chave}</chNFe><cStat>100</cStat>'
            f"<nProt>141260000{numero:06d}</nProt></infProt></protNFe>") if protocolo else ""
    return f'<?xml version="1.0" encoding="UTF-8"?><nfeProc xmlns="{NS_NFE}" versao="4.00"><NFe>{inf}</NFe>{prot}</nfeProc>'.encode()


def xml_cte(chave, numero, data, rem, dest, comps, total, nfes, placa, peso, protocolo=True):
    comp_xml = "".join(f"<Comp><xNome>{n}</xNome><vComp>{v:.2f}</vComp></Comp>" for n, v in comps)
    docs = "".join(f"<infNFe><chave>{c}</chave></infNFe>" for c in nfes)
    inf = (
        f'<infCte Id="CTe{chave}" versao="4.00"><ide><cUF>41</cUF><CFOP>6353</CFOP><mod>57</mod><serie>1</serie>'
        f"<nCT>{numero}</nCT><dhEmi>{data.isoformat()}T14:00:00-03:00</dhEmi><xMunIni>{rem[2]}</xMunIni>"
        f"<xMunFim>{dest[2]}</xMunFim></ide>"
        f'<compl><ObsCont xCampo="PLACA"><xTexto>{placa}</xTexto></ObsCont></compl>'
        f"<emit><CNPJ>{TRANSPORTADORA[0]}</CNPJ><xNome>{TRANSPORTADORA[1]}</xNome></emit>"
        f"<rem><CNPJ>{rem[0]}</CNPJ><xNome>{rem[1]}</xNome></rem>"
        f"<dest><CNPJ>{dest[0]}</CNPJ><xNome>{dest[1]}</xNome></dest>"
        f"<vPrest><vTPrest>{total:.2f}</vTPrest><vRec>{total:.2f}</vRec>{comp_xml}</vPrest>"
        f"<imp><ICMS><ICMS00><CST>00</CST><vBC>{total:.2f}</vBC><pICMS>12.00</pICMS>"
        f"<vICMS>{total * Decimal('0.12'):.2f}</vICMS></ICMS00></ICMS></imp>"
        f"<infCTeNorm><infCarga><vCarga>50000.00</vCarga><proPred>DIVERSOS</proPred>"
        f"<infQ><cUnid>01</cUnid><tpMed>PESO BRUTO</tpMed><qCarga>{peso:.4f}</qCarga></infQ></infCarga>"
        f"<infDoc>{docs}</infDoc><infModal versaoModal=\"4.00\"><rodo><RNTRC>12345678</RNTRC></rodo></infModal>"
        f"</infCTeNorm></infCte>"
    )
    prot = (f'<protCTe versao="4.00"><infProt><chCTe>{chave}</chCTe><cStat>100</cStat>'
            f"<nProt>341260000{numero:06d}</nProt></infProt></protCTe>") if protocolo else ""
    return f'<?xml version="1.0" encoding="UTF-8"?><cteProc xmlns="{NS_CTE}" versao="4.00"><CTe>{inf}</CTe>{prot}</cteProc>'.encode()


def _digitos_trocados(chave: str) -> str:
    """Troca dois dígitos vizinhos, como num erro de digitação que o DV consegue detectar."""
    for p in range(26, 42):
        ch = chave[:p] + chave[p + 1] + chave[p] + chave[p + 2:]
        if ch != chave and not chave_valida(ch):
            return ch
    return chave


def gerar() -> tuple[dict[str, bytes], bytes]:
    """Retorna ({nome_arquivo: xml}, planilha_xlsx)."""
    arquivos: dict[str, bytes] = {}

    # --- NF-e dos embarcadores (cargas transportadas)
    nfes = []
    for i in range(20):
        emit, dest = EMBARCADORES[i % 3], CLIENTES[i % 2]
        numero, data = 5501 + i, INICIO + timedelta(days=i)
        chave = montar_chave("41", data, emit[0], "55", 1, numero, 10000 + i)
        itens = [("PRODUTO A", 10 + i, Decimal("152.40")), ("PRODUTO B", 4, Decimal("980.00"))]
        nfes.append(chave)
        numero_xml = None
        if i == 9:
            numero_xml = numero + 100  # XML editado: número não bate com a chave
        if i == 10:
            chave = chave[:43] + str((int(chave[43]) + 1) % 10)  # DV adulterado
        arquivos[f"NFe{chave}.xml"] = xml_nfe(chave, numero, data, emit, dest, itens, numero_xml=numero_xml,
                                             placa=PLACAS[i % 4], peso=Decimal(1200 + i * 35))
    # mesma chave, conteúdo diferente (valor alterado)
    original = arquivos[f"NFe{nfes[2]}.xml"]
    arquivos[f"NFe{nfes[2]}_copia_alterada.xml"] = original.replace(b"<vNF>", b"<vNF>1").replace(b"</vNF>", b"</vNF>")

    # --- CT-e da transportadora
    ctes = []
    for i in range(20):
        numero, data = 1001 + i, INICIO + timedelta(days=i // 2)
        rem, dest = EMBARCADORES[i % 3], CLIENTES[i % 2]
        chave = montar_chave("41", data, TRANSPORTADORA[0], "57", 1, numero, 20000 + i)
        frete = Decimal(1800 + i * 47)
        comps = [("FRETE PESO", frete - Decimal("180.00")), ("PEDAGIO", Decimal("120.00")), ("GRIS", Decimal("60.00"))]
        total = frete
        if numero == 1007:
            total = frete + Decimal("250.00")  # total maior que a soma dos componentes
        refs = [nfes[i]]
        if numero == 1019:
            refs = [nfes[i], nfes[1]]  # NF-e 5502 já transportada no CT-e 1002
        placa, peso = PLACAS[i % 4], Decimal(8000 + i * 150)
        ctes.append((numero, chave, data, total, placa, peso))
        arquivos[f"CTe{chave}.xml"] = xml_cte(chave, numero, data, rem, dest, comps, total, refs, placa, peso,
                                             protocolo=(numero != 1005))

    # --- planilha de controle de fretes (o "manual")
    wb = Workbook()
    ws = wb.active
    ws.title = "Fretes Nov"
    ws.append(["Controle de fretes - novembro/2026"])
    ws.append([])
    ws.append(["Data", "CT-e", "Série", "Chave de acesso", "Placa", "Peso (kg)", "Valor do frete", "Motorista"])
    motoristas = ["JOAO", "MARIA", "PEDRO", "ANA"]
    for k, (numero, chave, data, total, placa, peso) in enumerate(ctes):
        if numero == 1015:
            continue  # CT-e recebido e não lançado
        valor, pl, ps, dt, ch = total, placa, peso, data, chave
        if numero == 1003:
            valor = total + Decimal("350.00")  # pago a maior
        if numero == 1004:
            pl = "XYZ9A87"  # placa errada
        if numero == 1010:
            dt = data + timedelta(days=3)
        if numero == 1011:
            ps = peso + Decimal("900")
        if numero == 1013:
            ch = _digitos_trocados(chave)  # erro de digitação
        ws.append([dt, numero, 1, ch, pl, float(ps), float(valor), motoristas[k % 4]])
        if numero == 1008:
            ws.append([dt, numero, 1, ch, pl, float(ps), float(valor), motoristas[k % 4]])  # lançado 2x
    ws.append([INICIO + timedelta(days=12), 1099, 1, None, "RTY7U89", 9100.0, 2450.0, "PEDRO"])  # sem XML
    for row in ws.iter_rows(min_row=4, max_col=1):
        for c in row:
            c.number_format = "DD/MM/YYYY"
    buf = io.BytesIO()
    wb.save(buf)
    return arquivos, buf.getvalue()


def zip_xmls(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(f"xmls/{nome}", conteudo)
        primeiro = next(iter(arquivos))
        zf.writestr(f"xmls/reenviado/{primeiro}", arquivos[primeiro])  # arquivo idêntico enviado de novo
    return buf.getvalue()
