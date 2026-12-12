"""Leitura de XMLs de NF-e (modelo 55) e CT-e (modelo 57), com ou sem protocolo de autorização."""

import hashlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from lxml import etree

from ..validacao import apenas_alfanum, normalizar_placa, para_data, para_decimal

# Parser endurecido: sem entidades externas, sem rede, sem DTD.
_PARSER = etree.XMLParser(
    resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_comments=True
)


class XmlNaoReconhecido(ValueError):
    pass


@dataclass
class DocumentoLido:
    tipo: str
    chave: str
    modelo: str | None = None
    numero: str | None = None
    serie: str | None = None
    data_emissao: date | None = None
    emitente_cnpj: str | None = None
    emitente_nome: str | None = None
    destinatario_cnpj: str | None = None
    destinatario_nome: str | None = None
    cfop: str | None = None
    valor_total: Decimal | None = None
    valor_itens: Decimal | None = None
    valor_produtos: Decimal | None = None
    valor_icms: Decimal | None = None
    placa: str | None = None
    peso_kg: Decimal | None = None
    municipio_origem: str | None = None
    municipio_destino: str | None = None
    status_sefaz: str | None = None
    protocolo: str | None = None
    chaves_referenciadas: list[str] = field(default_factory=list)
    arquivo_hash: str = ""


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


def _doc_pessoa(el) -> str | None:
    return apenas_alfanum(_txt(el, "CNPJ") or _txt(el, "CPF")) or None


def ler_xml(conteudo: bytes) -> DocumentoLido:
    try:
        raiz = etree.fromstring(conteudo, parser=_PARSER)
    except etree.XMLSyntaxError as e:
        raise XmlNaoReconhecido(f"XML malformado: {e}") from e
    raiz = _sem_namespace(raiz)
    hash_ = hashlib.sha256(conteudo).hexdigest()

    inf_nfe = raiz if raiz.tag == "infNFe" else raiz.find(".//infNFe")
    if inf_nfe is not None and raiz.find(".//infCte") is None:
        doc = _ler_nfe(raiz, inf_nfe)
    else:
        inf_cte = raiz if raiz.tag == "infCte" else raiz.find(".//infCte")
        if inf_cte is None:
            raise XmlNaoReconhecido(f"Não é NF-e nem CT-e (raiz <{raiz.tag}>)")
        doc = _ler_cte(raiz, inf_cte)
    doc.arquivo_hash = hash_
    return doc


def _chave_do_id(inf, prefixo: str, raiz, tag_prot: str) -> str:
    id_ = (inf.get("Id") or "").strip()
    chave = id_[len(prefixo):] if id_.upper().startswith(prefixo.upper()) else id_
    if not chave:
        chave = _txt(raiz, f".//{tag_prot}") or ""
    return apenas_alfanum(chave)


def _protocolo(raiz, tag: str):
    inf_prot = raiz.find(f".//{tag}/infProt")
    return _txt(inf_prot, "cStat"), _txt(inf_prot, "nProt")


def _ler_nfe(raiz, inf) -> DocumentoLido:
    ide, emit, dest = inf.find("ide"), inf.find("emit"), inf.find("dest")
    tot = inf.find("total/ICMSTot")
    itens = inf.findall("det")
    soma_itens = sum((para_decimal(_txt(d, "prod/vProd")) or Decimal(0) for d in itens), Decimal(0))
    cfops = [c for c in (_txt(d, "prod/CFOP") for d in itens) if c]
    status, protocolo = _protocolo(raiz, "protNFe")
    pesos = [para_decimal(_txt(v, "pesoB")) for v in inf.findall("transp/vol")]
    pesos = [p for p in pesos if p is not None]
    placa = _txt(inf, "transp/veicTransp/placa") or _txt(inf, "transp/reboque/placa")
    return DocumentoLido(
        tipo="NFe",
        chave=_chave_do_id(inf, "NFe", raiz, "chNFe"),
        modelo=_txt(ide, "mod"),
        numero=_txt(ide, "nNF"),
        serie=_txt(ide, "serie"),
        data_emissao=para_data(_txt(ide, "dhEmi") or _txt(ide, "dEmi")),
        emitente_cnpj=_doc_pessoa(emit),
        emitente_nome=_txt(emit, "xNome"),
        destinatario_cnpj=_doc_pessoa(dest),
        destinatario_nome=_txt(dest, "xNome"),
        cfop=cfops[0] if cfops else None,
        valor_total=para_decimal(_txt(tot, "vNF")),
        valor_itens=soma_itens if itens else None,
        valor_produtos=para_decimal(_txt(tot, "vProd")),
        valor_icms=para_decimal(_txt(tot, "vICMS")),
        placa=normalizar_placa(placa),
        peso_kg=sum(pesos, Decimal(0)) if pesos else None,
        municipio_origem=_txt(emit, "enderEmit/xMun"),
        municipio_destino=_txt(dest, "enderDest/xMun"),
        status_sefaz=status,
        protocolo=protocolo,
    )


def _ler_cte(raiz, inf) -> DocumentoLido:
    ide, emit, dest = inf.find("ide"), inf.find("emit"), inf.find("dest")
    comps = inf.findall("vPrest/Comp")
    soma_comp = sum((para_decimal(_txt(c, "vComp")) or Decimal(0) for c in comps), Decimal(0))
    status, protocolo = _protocolo(raiz, "protCTe")
    norm = inf.find("infCTeNorm")
    peso = None
    if norm is not None:
        for q in norm.findall("infCarga/infQ"):
            unid, medida = _txt(q, "cUnid"), (_txt(q, "tpMed") or "").upper()
            if unid == "01" or "PESO" in medida:  # 01 = KG
                peso = para_decimal(_txt(q, "qCarga"))
                break
        refs = [apenas_alfanum(c.text) for c in norm.findall("infDoc/infNFe/chave") if c.text]
    else:
        refs = []
    icms = None
    for v in inf.iterfind("imp/ICMS//vICMS"):
        icms = para_decimal(v.text)
        break
    placa = None
    if norm is not None:
        placa = _txt(norm, "infModal/rodo/veic/placa") or _txt(norm, ".//veicTracao/placa")
    if placa is None:  # muitas transportadoras informam a placa em observação livre
        for obs in inf.findall("compl/ObsCont"):
            if (obs.get("xCampo") or "").strip().upper() in ("PLACA", "PLACAVEICULO", "VEICULO"):
                placa = _txt(obs, "xTexto")
                break
    return DocumentoLido(
        tipo="CTe",
        chave=_chave_do_id(inf, "CTe", raiz, "chCTe"),
        modelo=_txt(ide, "mod"),
        numero=_txt(ide, "nCT"),
        serie=_txt(ide, "serie"),
        data_emissao=para_data(_txt(ide, "dhEmi") or _txt(ide, "dEmi")),
        emitente_cnpj=_doc_pessoa(emit),
        emitente_nome=_txt(emit, "xNome"),
        destinatario_cnpj=_doc_pessoa(dest),
        destinatario_nome=_txt(dest, "xNome"),
        cfop=_txt(ide, "CFOP"),
        valor_total=para_decimal(_txt(inf, "vPrest/vTPrest")),
        valor_itens=soma_comp if comps else None,
        valor_icms=icms,
        placa=normalizar_placa(placa),
        peso_kg=peso,
        municipio_origem=_txt(ide, "xMunIni"),
        municipio_destino=_txt(ide, "xMunFim"),
        status_sefaz=status,
        protocolo=protocolo,
        chaves_referenciadas=refs,
    )
