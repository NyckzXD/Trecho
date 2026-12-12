"""Leitura de XMLs de CT-e (57), MDF-e (58) e seus eventos (cancelamento, encerramento, inclusão de condutor)."""

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from lxml import etree

from ..validacao import apenas_alfanum, normalizar_placa, para_decimal

# Parser endurecido: sem entidades externas, sem rede, sem DTD.
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False,
                          remove_comments=True)

TOMADOR_PAPEL = {"0": "rem", "1": "exped", "2": "receb", "3": "dest"}


class XmlNaoReconhecido(ValueError):
    pass


@dataclass
class Pessoa:
    doc: str | None = None
    nome: str | None = None
    municipio: str | None = None
    uf: str | None = None


@dataclass
class CteLido:
    chave: str
    numero: str | None = None
    serie: str | None = None
    emissao: datetime | None = None
    tipo_cte: str | None = None  # 0 normal, 1 complementar, 2 anulação, 3 substituto
    modal: str | None = None
    cfop: str | None = None
    natureza: str | None = None
    emitente: Pessoa = field(default_factory=Pessoa)
    remetente: Pessoa = field(default_factory=Pessoa)
    destinatario: Pessoa = field(default_factory=Pessoa)
    tomador: Pessoa = field(default_factory=Pessoa)
    mun_inicio: str | None = None
    uf_inicio: str | None = None
    mun_fim: str | None = None
    uf_fim: str | None = None
    valor_prestacao: Decimal | None = None
    valor_receber: Decimal | None = None
    valor_icms: Decimal | None = None
    valor_carga: Decimal | None = None
    peso_kg: Decimal | None = None
    produto: str | None = None
    placa: str | None = None          # só existe no CT-e 3.0 ou em observação livre
    motorista_nome: str | None = None
    motorista_cpf: str | None = None
    componentes: dict[str, str] = field(default_factory=dict)
    chaves_nfe: list[str] = field(default_factory=list)
    chave_referenciada: str | None = None  # CT-e substituído / anulado / complementado
    status_sefaz: str | None = None
    protocolo: str | None = None


@dataclass
class MdfeLido:
    chave: str
    numero: str | None = None
    serie: str | None = None
    emissao: datetime | None = None
    inicio_viagem: datetime | None = None
    uf_inicio: str | None = None
    uf_fim: str | None = None
    emitente: Pessoa = field(default_factory=Pessoa)
    municipios_carregamento: list[str] = field(default_factory=list)
    municipios_descarga: list[str] = field(default_factory=list)
    ufs_percurso: list[str] = field(default_factory=list)
    placa: str | None = None
    reboques: list[str] = field(default_factory=list)
    condutores: list[dict] = field(default_factory=list)  # [{"nome":..., "cpf":...}]
    chaves_cte: list[str] = field(default_factory=list)
    qtd_cte: int | None = None
    qtd_nfe: int | None = None
    valor_carga: Decimal | None = None
    peso_kg: Decimal | None = None
    status_sefaz: str | None = None
    protocolo: str | None = None


@dataclass
class EventoLido:
    chave_documento: str
    tipo_documento: str      # CTe | MDFe
    tipo_evento: str         # 110111 cancelamento, 110112 encerramento, 110114 inclusão de condutor
    data: datetime | None = None
    detalhes: dict = field(default_factory=dict)
    status_sefaz: str | None = None


@dataclass
class Leitura:
    tipo: str  # CTe | MDFe | Evento
    documento: CteLido | MdfeLido | EventoLido
    hash: str


def _sem_namespace(raiz):
    for el in raiz.iter():
        if isinstance(el.tag, str):
            el.tag = etree.QName(el).localname
    return raiz


def _txt(el, caminho: str) -> str | None:
    if el is None:
        return None
    alvo = el.find(caminho)
    if alvo is None or alvo.text is None:
        return None
    return alvo.text.strip() or None


def _data(texto: str | None) -> datetime | None:
    if not texto:
        return None
    try:
        dt = datetime.fromisoformat(texto.strip())
    except ValueError:
        try:
            dt = datetime.strptime(texto.strip()[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return dt.replace(tzinfo=None)  # horário local do emissor


def _pessoa(el, tag_end: str | None = None) -> Pessoa:
    if el is None:
        return Pessoa()
    end = el.find(tag_end) if tag_end else None
    return Pessoa(
        doc=apenas_alfanum(_txt(el, "CNPJ") or _txt(el, "CPF")) or None,
        nome=_txt(el, "xNome"),
        municipio=_txt(end, "xMun") if end is not None else None,
        uf=_txt(end, "UF") if end is not None else None,
    )


def _chave(inf, prefixo: str) -> str:
    id_ = (inf.get("Id") or "").strip()
    return apenas_alfanum(id_[len(prefixo):] if id_.upper().startswith(prefixo.upper()) else id_)


def _protocolo(raiz, tag: str):
    inf = raiz.find(f".//{tag}/infProt")
    return _txt(inf, "cStat"), _txt(inf, "nProt")


def _peso(valor: Decimal | None, unidade: str | None) -> Decimal | None:
    if valor is None:
        return None
    return valor * 1000 if unidade == "02" else valor  # 01 = KG, 02 = TON


def ler_xml(conteudo: bytes) -> Leitura:
    try:
        raiz = etree.fromstring(conteudo, parser=_PARSER)
    except etree.XMLSyntaxError as e:
        raise XmlNaoReconhecido(f"XML malformado: {e}") from e
    raiz = _sem_namespace(raiz)
    h = hashlib.sha256(conteudo).hexdigest()

    inf = raiz if raiz.tag == "infCte" else raiz.find(".//infCte")
    if inf is not None:
        return Leitura("CTe", _ler_cte(raiz, inf), h)
    inf = raiz if raiz.tag == "infMDFe" else raiz.find(".//infMDFe")
    if inf is not None:
        return Leitura("MDFe", _ler_mdfe(raiz, inf), h)
    inf_evento = raiz if raiz.tag == "infEvento" else raiz.find(".//infEvento")
    if inf_evento is not None:
        return Leitura("Evento", _ler_evento(raiz, inf_evento), h)
    if raiz.find(".//infNFe") is not None or raiz.tag == "infNFe":
        raise XmlNaoReconhecido("É uma NF-e: o sistema analisa apenas CT-e e MDF-e")
    raise XmlNaoReconhecido(f"Não é CT-e nem MDF-e (raiz <{raiz.tag}>)")


def _ler_cte(raiz, inf) -> CteLido:
    ide = inf.find("ide")
    emit, rem, dest = inf.find("emit"), inf.find("rem"), inf.find("dest")
    exped, receb = inf.find("exped"), inf.find("receb")
    partes = {
        "rem": _pessoa(rem, "enderReme"), "dest": _pessoa(dest, "enderDest"),
        "exped": _pessoa(exped, "enderExped"), "receb": _pessoa(receb, "enderReceb"),
    }
    toma4 = ide.find("toma4") if ide is not None else None
    if toma4 is not None:
        tomador = _pessoa(toma4, "enderToma")
    else:
        papel = _txt(ide, "toma3/toma") or _txt(ide, "toma03/toma")
        tomador = partes.get(TOMADOR_PAPEL.get(papel or "", ""), Pessoa())

    norm = inf.find("infCTeNorm")
    peso = carga = produto = None
    nfes: list[str] = []
    placa = mot_nome = mot_cpf = None
    if norm is not None:
        carga = para_decimal(_txt(norm, "infCarga/vCarga"))
        produto = _txt(norm, "infCarga/proPred")
        for q in norm.findall("infCarga/infQ"):
            unid, medida = _txt(q, "cUnid"), (_txt(q, "tpMed") or "").upper()
            if unid in ("01", "02") and ("PESO" in medida or peso is None):
                peso = _peso(para_decimal(_txt(q, "qCarga")), unid)
                if "PESO" in medida:
                    break
        nfes = [apenas_alfanum(c.text) for c in norm.findall("infDoc/infNFe/chave") if c.text]
        rodo = norm.find("infModal/rodo")
        if rodo is not None:  # leiaute 3.0 (lotação)
            placa = _txt(rodo, "veic/placa")
            mot_nome, mot_cpf = _txt(rodo, "moto/xNome"), _txt(rodo, "moto/CPF")
    if placa is None:
        for obs in inf.findall("compl/ObsCont"):
            campo = apenas_alfanum(obs.get("xCampo"))
            if campo in ("PLACA", "PLACAVEICULO", "VEICULO", "PLACACAVALO"):
                placa = _txt(obs, "xTexto")
            elif campo in ("MOTORISTA", "CONDUTOR", "NOMEMOTORISTA") and not mot_nome:
                mot_nome = _txt(obs, "xTexto")

    ref = (_txt(inf, "infCteComp/chCTe") or _txt(inf, "infCteComp/chave") or _txt(inf, "infCteAnu/chCte")
           or _txt(inf, "infCTeNorm/infCteSub/chCte"))
    icms = None
    for v in inf.iterfind("imp/ICMS//vICMS"):
        icms = para_decimal(v.text)
        break
    status, protocolo = _protocolo(raiz, "protCTe")
    return CteLido(
        chave=_chave(inf, "CTe"),
        numero=_txt(ide, "nCT"), serie=_txt(ide, "serie"),
        emissao=_data(_txt(ide, "dhEmi") or _txt(ide, "dEmi")),
        tipo_cte=_txt(ide, "tpCTe"), modal=_txt(ide, "modal"), cfop=_txt(ide, "CFOP"), natureza=_txt(ide, "natOp"),
        emitente=_pessoa(emit, "enderEmit"), remetente=partes["rem"], destinatario=partes["dest"], tomador=tomador,
        mun_inicio=_txt(ide, "xMunIni"), uf_inicio=_txt(ide, "UFIni"),
        mun_fim=_txt(ide, "xMunFim"), uf_fim=_txt(ide, "UFFim"),
        valor_prestacao=para_decimal(_txt(inf, "vPrest/vTPrest")),
        valor_receber=para_decimal(_txt(inf, "vPrest/vRec")),
        valor_icms=icms, valor_carga=carga, peso_kg=peso, produto=produto,
        placa=normalizar_placa(placa), motorista_nome=mot_nome,
        motorista_cpf=apenas_alfanum(mot_cpf) or None,
        componentes={(_txt(c, "xNome") or "?"): _txt(c, "vComp") for c in inf.findall("vPrest/Comp")},
        chaves_nfe=nfes, chave_referenciada=apenas_alfanum(ref) or None,
        status_sefaz=status, protocolo=protocolo,
    )


def _ler_mdfe(raiz, inf) -> MdfeLido:
    ide = inf.find("ide")
    rodo = inf.find("infModal/rodo")
    tracao = rodo.find("veicTracao") if rodo is not None else None
    condutores = []
    if tracao is not None:
        for c in tracao.findall("condutor"):
            condutores.append({"nome": _txt(c, "xNome"), "cpf": apenas_alfanum(_txt(c, "CPF")) or None})
    reboques = [normalizar_placa(_txt(r, "placa")) for r in (rodo.findall("veicReboque") if rodo is not None else [])]
    descargas, ctes = [], []
    for d in inf.findall("infDoc/infMunDescarga"):
        if _txt(d, "xMunDescarga"):
            descargas.append(_txt(d, "xMunDescarga"))
        ctes += [apenas_alfanum(c.text) for c in d.findall("infCTe/chCTe") if c.text]
    tot = inf.find("tot")
    status, protocolo = _protocolo(raiz, "protMDFe")
    qtd, qtd_nfe = _txt(tot, "qCTe"), _txt(tot, "qNFe")
    carregamento = [m for m in (_txt(x, "xMunCarrega") for x in ide.findall("infMunCarrega")) if m] if ide is not None else []
    percurso = [u for u in (_txt(x, "UFPer") for x in ide.findall("infPercurso")) if u] if ide is not None else []
    return MdfeLido(
        chave=_chave(inf, "MDFe"),
        numero=_txt(ide, "nMDF"), serie=_txt(ide, "serie"),
        emissao=_data(_txt(ide, "dhEmi")), inicio_viagem=_data(_txt(ide, "dhIniViagem")),
        uf_inicio=_txt(ide, "UFIni"), uf_fim=_txt(ide, "UFFim"),
        emitente=_pessoa(inf.find("emit"), "enderEmit"),
        municipios_carregamento=carregamento, municipios_descarga=descargas, ufs_percurso=percurso,
        placa=normalizar_placa(_txt(tracao, "placa")), reboques=[r for r in reboques if r],
        condutores=condutores, chaves_cte=ctes,
        qtd_cte=int(qtd) if qtd and qtd.isdigit() else None,
        qtd_nfe=int(qtd_nfe) if qtd_nfe and qtd_nfe.isdigit() else None,
        valor_carga=para_decimal(_txt(tot, "vCarga")),
        peso_kg=_peso(para_decimal(_txt(tot, "qCarga")), _txt(tot, "cUnid")),
        status_sefaz=status, protocolo=protocolo,
    )


def _ler_evento(raiz, inf) -> EventoLido:
    chave = _txt(inf, "chCTe") or _txt(inf, "chMDFe")
    if not chave:
        raise XmlNaoReconhecido("Evento sem chave de CT-e ou MDF-e (eventos de NF-e não são analisados)")
    tipo_doc = "CTe" if _txt(inf, "chCTe") else "MDFe"
    tp = _txt(inf, "tpEvento") or ""
    detalhes: dict = {}
    if tp == "110114":
        c = inf.find(".//evIncCondutorMDFe/condutor")
        detalhes = {"nome": _txt(c, "xNome"), "cpf": apenas_alfanum(_txt(c, "CPF")) or None}
    elif tp == "110112":
        detalhes = {"data_encerramento": _txt(inf, ".//evEncMDFe/dtEnc")}
    # retorno da SEFAZ: retEventoCTe/retEventoMDFe > infEvento > cStat (135 = registrado)
    status = None
    for ret in raiz.iter():
        if isinstance(ret.tag, str) and ret.tag.startswith("retEvento"):
            status = _txt(ret, "infEvento/cStat")
            break
    return EventoLido(
        chave_documento=apenas_alfanum(chave), tipo_documento=tipo_doc, tipo_evento=tp,
        data=_data(_txt(inf, "dhEvento")), detalhes=detalhes, status_sefaz=status,
    )
