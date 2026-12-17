"""Gera dois meses de XMLs de uma transportadora fictícia: CT-e 4.00, MDF-e 3.00 e eventos.

Casos especiais incluídos de propósito:
- CT-e cancelados (evento 110111) que não devem somar no faturamento;
- um MDF-e cancelado e reemitido: os CT-e passam para o novo manifesto;
- um CT-e substituído por outro (tpCTe 3): só o substituto conta;
- CT-e sem MDF-e (faturamento sem placa/motorista);
- troca de motorista no meio da viagem (evento 110114);
- romaneio (ObsCont "Romaneio") nos CT-e de ~70% das cargas, inclusive nas sem MDF-e;
- placa/motorista no próprio CT-e em formatos variados (xObs, ObsCont), inclusive em CT-e sem MDF-e e um caso
  em que o CT-e informa placa diferente da do MDF-e.
"""

import io
import random
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal

from .validacao import dv_chave

NS_CTE = "http://www.portalfiscal.inf.br/cte"
NS_MDFE = "http://www.portalfiscal.inf.br/mdfe"


def _dv_cnpj(base12: str) -> str:
    def dv(p: str) -> str:
        pesos = list(range(len(p) - 7, 1, -1)) + list(range(9, 1, -1))
        r = sum(int(c) * w for c, w in zip(p, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    c = base12 + dv(base12)
    return c + dv(c)


def _dv_cpf(base9: str) -> str:
    def dv(p: str) -> str:
        return str((sum(int(c) * w for c, w in zip(p, range(len(p) + 1, 1, -1))) * 10) % 11 % 10)
    c = base9 + dv(base9)
    return c + dv(c)


TRANSP = (_dv_cnpj("123456780001"), "TRANSPORTES ROTA SUL LTDA", "Curitiba", "PR", "4106902")
PLACAS = [("ABC1D23", "REB1A11"), ("QWE4R56", "REB2B22"), ("RTY7U89", "REB3C33"),
          ("BRA2E19", "REB4D44"), ("KLM3N45", "REB5E55"), ("PQR6S78", None)]
MOTORISTAS = [("JOAO PEREIRA DA SILVA", _dv_cpf("123456789")), ("MARIA APARECIDA SOUZA", _dv_cpf("234567891")),
              ("CARLOS EDUARDO LIMA", _dv_cpf("345678912")), ("ANA PAULA FERREIRA", _dv_cpf("456789123")),
              ("PEDRO HENRIQUE ROCHA", _dv_cpf("567891234")), ("LUCAS MARTINS COSTA", _dv_cpf("678912345")),
              ("RAFAEL GOMES TEIXEIRA", _dv_cpf("789123456"))]  # o último cobre folgas
CLIENTES = [(_dv_cnpj("987654320001"), "INDUSTRIA ALFA ALIMENTOS SA", "Ponta Grossa", "PR", "4119905"),
            (_dv_cnpj("456789010001"), "METALURGICA BETA LTDA", "Curitiba", "PR", "4106902"),
            (_dv_cnpj("112233440001"), "DISTRIBUIDORA GAMA LTDA", "Araucaria", "PR", "4101804"),
            (_dv_cnpj("223344550001"), "PAPEL E CELULOSE DELTA SA", "Sao Jose dos Pinhais", "PR", "4125506"),
            (_dv_cnpj("334455660001"), "QUIMICA EPSILON LTDA", "Curitiba", "PR", "4106902")]
DESTINOS = [("Sao Paulo", "SP", "3550308", 3.10), ("Campinas", "SP", "3509502", 3.40),
            ("Joinville", "SC", "4209102", 1.40), ("Florianopolis", "SC", "4205407", 2.00),
            ("Porto Alegre", "RS", "4314902", 3.60), ("Londrina", "PR", "4113700", 2.30)]
DESTINATARIOS = [(_dv_cnpj("556677880001"), "ATACADO OMEGA LTDA"), (_dv_cnpj("998877660001"), "SUPERMERCADOS SIGMA SA"),
                 (_dv_cnpj("776655440001"), "CONSTRUTORA KAPPA LTDA"), (_dv_cnpj("665544330001"), "COMERCIAL LAMBDA LTDA")]
PRODUTOS = ["ALIMENTOS", "BOBINAS DE ACO", "PAPEL", "PRODUTOS QUIMICOS", "DIVERSOS"]
INICIO = datetime(2026, 10, 1, 7, 0)


def chave(modelo: str, data: datetime, serie: int, numero: int, codigo: int) -> str:
    base = f"41{data:%y%m}{TRANSP[0]}{modelo}{serie:03d}{numero:09d}1{codigo:08d}"
    return base + str(dv_chave(base))


def _dh(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%S-03:00")


def xml_cte(ch, numero, data, cliente, dest_mun, destinatario, valor, peso, produto, nfe, tipo="0", ref=None, toma4=None,
            obs=None, obs_cont=None):
    pedagio = Decimal("85.00") if dest_mun[1] != "PR" else Decimal("42.00")
    comps = [("FRETE PESO", valor - pedagio - Decimal("35.00")), ("PEDAGIO", pedagio), ("GRIS", Decimal("35.00"))]
    comp = "".join(f"<Comp><xNome>{n}</xNome><vComp>{v:.2f}</vComp></Comp>" for n, v in comps)
    tom = (f"<toma4><toma>4</toma><CNPJ>{toma4[0]}</CNPJ><xNome>{toma4[1]}</xNome>"
           f"<enderToma><xMun>{toma4[2]}</xMun><UF>{toma4[3]}</UF></enderToma></toma4>") if toma4 else "<toma3><toma>0</toma></toma3>"
    sub = f"<infCteSub><chCte>{ref}</chCte></infCteSub>" if tipo == "3" and ref else ""
    campos = "".join(f'<ObsCont xCampo="{k}"><xTexto>{v}</xTexto></ObsCont>' for k, v in (obs_cont or {}).items())
    compl = f"<compl>{f'<xObs>{obs}</xObs>' if obs else ''}{campos}</compl>" if (obs or campos) else ""
    inf = (
        f'<infCte Id="CTe{ch}" versao="4.00"><ide><cUF>41</cUF><cCT>{numero:08d}</cCT><CFOP>{"5353" if dest_mun[1] == "PR" else "6353"}</CFOP>'
        f"<natOp>PRESTACAO DE SERVICO DE TRANSPORTE</natOp><mod>57</mod><serie>1</serie><nCT>{numero}</nCT>"
        f"<dhEmi>{_dh(data)}</dhEmi><tpCTe>{tipo}</tpCTe><modal>01</modal><tpServ>0</tpServ>"
        f"<cMunIni>{cliente[4]}</cMunIni><xMunIni>{cliente[2]}</xMunIni><UFIni>{cliente[3]}</UFIni>"
        f"<cMunFim>{dest_mun[2]}</cMunFim><xMunFim>{dest_mun[0]}</xMunFim><UFFim>{dest_mun[1]}</UFFim>{tom}</ide>{compl}"
        f"<emit><CNPJ>{TRANSP[0]}</CNPJ><xNome>{TRANSP[1]}</xNome><enderEmit><xMun>{TRANSP[2]}</xMun><UF>{TRANSP[3]}</UF></enderEmit></emit>"
        f"<rem><CNPJ>{cliente[0]}</CNPJ><xNome>{cliente[1]}</xNome><enderReme><xMun>{cliente[2]}</xMun><UF>{cliente[3]}</UF></enderReme></rem>"
        f"<dest><CNPJ>{destinatario[0]}</CNPJ><xNome>{destinatario[1]}</xNome><enderDest><xMun>{dest_mun[0]}</xMun><UF>{dest_mun[1]}</UF></enderDest></dest>"
        f"<vPrest><vTPrest>{valor:.2f}</vTPrest><vRec>{valor:.2f}</vRec>{comp}</vPrest>"
        f"<imp><ICMS><ICMS00><CST>00</CST><vBC>{valor:.2f}</vBC><pICMS>12.00</pICMS><vICMS>{valor * Decimal('0.12'):.2f}</vICMS></ICMS00></ICMS></imp>"
        f"<infCTeNorm><infCarga><vCarga>{peso * Decimal('6.5'):.2f}</vCarga><proPred>{produto}</proPred>"
        f"<infQ><cUnid>01</cUnid><tpMed>PESO BRUTO</tpMed><qCarga>{peso:.4f}</qCarga></infQ></infCarga>"
        f"<infDoc><infNFe><chave>{nfe}</chave></infNFe></infDoc>{sub}"
        f'<infModal versaoModal="4.00"><rodo><RNTRC>12345678</RNTRC></rodo></infModal></infCTeNorm></infCte>'
    )
    prot = f"<protCTe versao=\"4.00\"><infProt><chCTe>{ch}</chCTe><cStat>100</cStat><nProt>3412600{numero:08d}</nProt></infProt></protCTe>"
    return f'<?xml version="1.0" encoding="UTF-8"?><cteProc xmlns="{NS_CTE}" versao="4.00"><CTe>{inf}</CTe>{prot}</cteProc>'.encode()


def xml_mdfe(ch, numero, data, placa, reboque, motorista, dest_mun, ctes: list[tuple[str, Decimal, Decimal]]):
    peso = sum(p for _, _, p in ctes)
    carga = sum(p * Decimal("6.5") for _, _, p in ctes)
    percurso = "<infPercurso><UFPer>SC</UFPer></infPercurso>" if dest_mun[1] == "RS" else ""
    reb = (f"<veicReboque><placa>{reboque}</placa><tara>7000</tara><capKG>30000</capKG><tpCar>02</tpCar><UF>PR</UF></veicReboque>"
           if reboque else "")
    docs = "".join(f"<infCTe><chCTe>{c}</chCTe></infCTe>" for c, _, _ in ctes)
    inf = (
        f'<infMDFe Id="MDFe{ch}" versao="3.00"><ide><cUF>41</cUF><tpAmb>1</tpAmb><tpEmit>1</tpEmit><mod>58</mod>'
        f"<serie>1</serie><nMDF>{numero}</nMDF><cMDF>{numero:08d}</cMDF><modal>1</modal><dhEmi>{_dh(data)}</dhEmi>"
        f"<UFIni>PR</UFIni><UFFim>{dest_mun[1]}</UFFim><infMunCarrega><cMunCarrega>{TRANSP[4]}</cMunCarrega>"
        f"<xMunCarrega>{TRANSP[2]}</xMunCarrega></infMunCarrega>{percurso}<dhIniViagem>{_dh(data + timedelta(hours=1))}</dhIniViagem></ide>"
        f"<emit><CNPJ>{TRANSP[0]}</CNPJ><xNome>{TRANSP[1]}</xNome><enderEmit><xMun>{TRANSP[2]}</xMun><UF>{TRANSP[3]}</UF></enderEmit></emit>"
        f'<infModal versaoModal="3.00"><rodo><infANTT><RNTRC>12345678</RNTRC></infANTT>'
        f"<veicTracao><placa>{placa}</placa><tara>9000</tara><condutor><xNome>{motorista[0]}</xNome><CPF>{motorista[1]}</CPF></condutor>"
        f"<tpRod>03</tpRod><tpCar>02</tpCar><UF>PR</UF></veicTracao>{reb}</rodo></infModal>"
        f"<infDoc><infMunDescarga><cMunDescarga>{dest_mun[2]}</cMunDescarga><xMunDescarga>{dest_mun[0]}</xMunDescarga>{docs}</infMunDescarga></infDoc>"
        f"<tot><qCTe>{len(ctes)}</qCTe><vCarga>{carga:.2f}</vCarga><cUnid>01</cUnid><qCarga>{peso:.4f}</qCarga></tot></infMDFe>"
    )
    prot = f"<protMDFe versao=\"3.00\"><infProt><chMDFe>{ch}</chMDFe><cStat>100</cStat><nProt>9412600{numero:08d}</nProt></infProt></protMDFe>"
    return f'<?xml version="1.0" encoding="UTF-8"?><mdfeProc xmlns="{NS_MDFE}" versao="3.00"><MDFe>{inf}</MDFe>{prot}</mdfeProc>'.encode()


def xml_evento(tipo_doc: str, ch: str, tp: str, data: datetime, det: str = "") -> bytes:
    ns, tag, raiz = (NS_CTE, "chCTe", "procEventoCTe") if tipo_doc == "CTe" else (NS_MDFE, "chMDFe", "procEventoMDFe")
    return (f'<?xml version="1.0" encoding="UTF-8"?><{raiz} xmlns="{ns}" versao="4.00"><evento{tipo_doc}><infEvento Id="ID{tp}{ch}01">'
            f"<cOrgao>41</cOrgao><tpAmb>1</tpAmb><CNPJ>{TRANSP[0]}</CNPJ><{tag}>{ch}</{tag}><dhEvento>{_dh(data)}</dhEvento>"
            f"<tpEvento>{tp}</tpEvento><nSeqEvento>1</nSeqEvento><detEvento>{det}</detEvento></infEvento></evento{tipo_doc}>"
            f"<retEvento{tipo_doc}><infEvento><cStat>135</cStat></infEvento></retEvento{tipo_doc}></{raiz}>").encode()


def _obs_veiculo(rnd: random.Random, placa: str, motorista: tuple[str, str], sem_manifesto: bool, numero: int):
    """Como transportadoras costumam informar veículo e motorista no CT-e (cada uma de um jeito)."""
    if numero == 3020:  # CT-e com placa digitada diferente da do MDF-e
        return f"PLACA: {PLACAS[(PLACAS.index(next(p for p in PLACAS if p[0] == placa)) + 1) % len(PLACAS)][0]}", None
    chance = 0.75 if sem_manifesto else 0.5
    if rnd.random() > chance:
        return None, None
    nome, cpf = motorista
    cpf_fmt = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    estilo = rnd.randrange(3)
    if estilo == 0:
        return f"PLACA: {placa[:3]}-{placa[3:]} MOTORISTA: {nome} CPF: {cpf_fmt}. FRETE CIF.", None
    if estilo == 1:
        return f"Veiculo {placa} / Motorista: {nome.title()}", None
    return None, {"PLACA": placa, "MOTORISTA": nome, "CPF_MOTORISTA": cpf}


def gerar() -> dict[str, bytes]:
    rnd = random.Random(2026)
    arquivos: dict[str, bytes] = {}
    n_cte, n_mdfe, n_nfe = 3001, 801, 1
    # cada veículo tem um motorista titular; o reserva (último da lista) cobre folgas
    titular = {p[0]: MOTORISTAS[i] for i, p in enumerate(PLACAS)}
    cancelar_cte = {3010, 3077, 3150}
    substituir_cte = 3042
    mdfe_reemitir = 815
    troca_motorista = 830

    dia = INICIO
    while dia < datetime(2026, 12, 1):
        if dia.weekday() == 6:
            dia += timedelta(days=1)
            continue
        for placa, reboque in PLACAS:
            if rnd.random() < 0.45:
                continue  # veículo parado ou em viagem longa
            destino = rnd.choice(DESTINOS)
            motorista = titular[placa] if rnd.random() > 0.12 else MOTORISTAS[-1]
            saida = dia + timedelta(hours=rnd.randint(0, 6))
            sem_manifesto = rnd.random() < 0.06  # carga fracionada sem MDF-e
            romaneio = f"{70000 + n_mdfe:08d}{rnd.randint(100, 999)}" if rnd.random() < 0.7 else None
            ctes = []
            for _ in range(rnd.randint(1, 4)):
                cliente = rnd.choice(CLIENTES)
                peso = Decimal(rnd.randint(2500, 9000))
                valor = (peso / 1000 * Decimal(str(destino[3])) * Decimal(rnd.randint(90, 115))).quantize(Decimal("0.01"))
                nfe = f"41{saida:%y%m}{cliente[0]}55001{n_nfe:09d}1{n_nfe:08d}"
                nfe += str(dv_chave(nfe))
                n_nfe += 1
                ch = chave("57", saida, 1, n_cte, 10000 + n_cte)
                toma4 = CLIENTES[3] if cliente is CLIENTES[1] and rnd.random() < 0.3 else None
                obs, obs_cont = _obs_veiculo(rnd, placa, motorista, sem_manifesto, n_cte)
                if romaneio:
                    obs_cont = {**(obs_cont or {}), "Romaneio": romaneio}
                arquivos[f"CTe{ch}.xml"] = xml_cte(ch, n_cte, saida, cliente, destino, rnd.choice(DESTINATARIOS),
                                                  valor, peso, rnd.choice(PRODUTOS), nfe, toma4=toma4,
                                                  obs=obs, obs_cont=obs_cont)
                if n_cte in cancelar_cte:
                    arquivos[f"CTe{ch}_canc.xml"] = xml_evento("CTe", ch, "110111", saida + timedelta(hours=2),
                                                              "<evCancCTe><descEvento>Cancelamento</descEvento></evCancCTe>")
                elif n_cte == substituir_cte:
                    n_cte += 1
                    ch_sub = chave("57", saida + timedelta(days=2), 1, n_cte, 10000 + n_cte)
                    valor_sub = valor - Decimal("150.00")
                    arquivos[f"CTe{ch_sub}.xml"] = xml_cte(ch_sub, n_cte, saida + timedelta(days=2), cliente, destino,
                                                          DESTINATARIOS[0], valor_sub, peso, "DIVERSOS", nfe, tipo="3", ref=ch)
                    ch, valor = ch_sub, valor_sub  # o manifesto não muda; o substituto herda a viagem
                    ctes.append((chave("57", saida, 1, n_cte - 1, 10000 + n_cte - 1), valor, peso))
                if n_cte not in cancelar_cte:
                    ctes.append((ch, valor, peso))
                n_cte += 1
            if not ctes:
                continue
            if sem_manifesto:
                continue
            ch_m = chave("58", saida, 1, n_mdfe, 50000 + n_mdfe)
            arquivos[f"MDFe{ch_m}.xml"] = xml_mdfe(ch_m, n_mdfe, saida, placa, reboque, motorista, destino, ctes)
            if n_mdfe == mdfe_reemitir:
                arquivos[f"MDFe{ch_m}_canc.xml"] = xml_evento("MDFe", ch_m, "110111", saida + timedelta(minutes=40),
                                                             "<evCancMDFe><descEvento>Cancelamento</descEvento></evCancMDFe>")
                n_mdfe += 1
                ch_m = chave("58", saida + timedelta(hours=1), 1, n_mdfe, 50000 + n_mdfe)
                arquivos[f"MDFe{ch_m}.xml"] = xml_mdfe(ch_m, n_mdfe, saida + timedelta(hours=1), placa, reboque,
                                                      motorista, destino, ctes)
            if n_mdfe == troca_motorista:
                novo = MOTORISTAS[-1] if motorista != MOTORISTAS[-1] else MOTORISTAS[0]
                arquivos[f"MDFe{ch_m}_condutor.xml"] = xml_evento(
                    "MDFe", ch_m, "110114", saida + timedelta(hours=5),
                    f"<evIncCondutorMDFe><descEvento>Inclusao Condutor</descEvento><condutor><xNome>{novo[0]}</xNome>"
                    f"<CPF>{novo[1]}</CPF></condutor></evIncCondutorMDFe>")
            if saida < datetime(2026, 11, 28):
                arquivos[f"MDFe{ch_m}_enc.xml"] = xml_evento(
                    "MDFe", ch_m, "110112", saida + timedelta(days=1),
                    f"<evEncMDFe><descEvento>Encerramento</descEvento><dtEnc>{(saida + timedelta(days=1)):%Y-%m-%d}</dtEnc></evEncMDFe>")
            n_mdfe += 1
        dia += timedelta(days=1)
    return arquivos


def zip_xmls(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            pasta = "eventos" if "_" in nome else ("mdfe" if nome.startswith("MDFe") else "cte")
            zf.writestr(f"xmls/{pasta}/{nome}", conteudo)
    return buf.getvalue()
