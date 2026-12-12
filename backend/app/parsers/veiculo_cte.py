"""Placa e motorista informados no próprio CT-e.

No leiaute 4.00 o modal rodoviário não tem mais campos de veículo/motorista (eles ficam no MDF-e). Mesmo assim,
muitas transportadoras informam esses dados no CT-e. Fontes lidas, em ordem de confiança:

1. Leiaute 3.00: infModal/rodo/veic (placa; prefere o veículo de tração) e infModal/rodo/moto (nome, CPF);
2. compl/ObsCont com xCampo identificando o dado (ex.: xCampo="PLACA", "MOTORISTA", "CPF_MOTORISTA");
3. Texto livre em compl/xObs e compl/ObsCont/xTexto, por palavra-chave ("PLACA: ABC1D23 MOTORISTA: JOAO ...").
"""

import re
import unicodedata
from dataclasses import dataclass

from ..validacao import apenas_alfanum, cpf_valido

PLACA = r"[A-Z]{3}[\s-]?\d[A-Z0-9]\d{2}"  # antiga (ABC1234) e Mercosul (ABC1D23)
_RE_PLACA_TEXTO = re.compile(
    r"\b(?:PLACAS?(?:\s+D[OA]\s+(?:VEICULO|CAVALO|CAMINHAO))?|PL\.?|VEICULO|VEIC\.?|CAVALO|TRACAO|CAMINHAO)"
    r"\s*(?:N[O.]?\s*)?[:=\-.]?\s*(" + PLACA + r")\b")
_RE_MOTORISTA_TEXTO = re.compile(
    r"\b(?:MOTORISTA|CONDUTOR|MOT\.)\s*[:=\-.]?\s*"
    r"([A-Z][A-Z' ]{3,60}?)"
    r"(?=\s*(?:[-,;|/()]|\bCPF\b|\bRG\b|\bCNH\b|\bPLACA|\bVEIC|\bCAVALO|\bTEL|\d|$))")
_RE_CPF = re.compile(r"\bCPF\s*(?:D[OA]\s+(?:MOTORISTA|CONDUTOR)\s*)?[:=\-.]?\s*(\d{3}\.?\d{3}\.?\d{3}[-.]?\d{2})")
_NOMES_INVALIDOS = {"NAO INFORMADO", "NAO", "SEM", "NENHUM", "PROPRIO", "TERCEIRO", "AGREGADO", "DA FROTA"}


@dataclass
class VeiculoCte:
    placa: str | None = None
    motorista_nome: str | None = None
    motorista_cpf: str | None = None
    fonte: str | None = None  # rodo | obscont | xobs


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", texto)


def _placa(valor: str | None) -> str | None:
    if not valor:
        return None
    m = re.search(PLACA, _normalizar(valor))
    return apenas_alfanum(m.group(0)) if m else None


def _nome(valor: str | None) -> str | None:
    if not valor:
        return None
    nome = re.sub(r"[^A-Z' ]", " ", _normalizar(valor))
    nome = re.sub(r"\s+", " ", nome).strip()
    if len(nome) < 4 or nome in _NOMES_INVALIDOS or " " not in nome:
        return None  # exige nome e sobrenome para não confundir com siglas
    return nome


def _cpf(valor: str | None) -> str | None:
    digitos = apenas_alfanum(valor or "")
    return digitos if len(digitos) == 11 and cpf_valido(digitos) else None


def do_texto(texto: str | None) -> VeiculoCte:
    """Procura placa, motorista e CPF do motorista num texto livre de observação."""
    r = VeiculoCte()
    if not texto:
        return r
    t = _normalizar(texto)
    m = _RE_PLACA_TEXTO.search(t)
    if m:
        r.placa = apenas_alfanum(m.group(1))
    m = _RE_MOTORISTA_TEXTO.search(t)
    if m:
        r.motorista_nome = _nome(m.group(1))
        # CPF só vale se aparecer logo depois do nome do motorista (evita pegar CPF do tomador)
        perto = _RE_CPF.search(t[m.end(): m.end() + 40])
        if perto:
            r.motorista_cpf = _cpf(perto.group(1))
    if r.motorista_cpf is None:
        m = re.search(r"\bCPF\s+D[OA]\s+(?:MOTORISTA|CONDUTOR)\s*[:=\-.]?\s*(\d{3}\.?\d{3}\.?\d{3}[-.]?\d{2})", t)
        if m:
            r.motorista_cpf = _cpf(m.group(1))
    return r


def _campo(xcampo: str | None) -> str | None:
    c = apenas_alfanum(_normalizar(xcampo or ""))
    if "CPF" in c and ("MOT" in c or "COND" in c):
        return "cpf"
    if "PLACA" in c or c in ("VEICULO", "VEIC", "CAVALO", "TRACAO", "CAMINHAO"):
        return "placa"
    if "MOTORISTA" in c or "CONDUTOR" in c or c in ("MOT", "NOMEMOT"):
        return "motorista"
    return None


def extrair(inf, txt) -> VeiculoCte:
    """inf: elemento infCte (sem namespace); txt: função auxiliar (el, caminho) -> texto."""
    r = VeiculoCte()

    # 1) leiaute 3.00
    rodo = inf.find("infCTeNorm/infModal/rodo")
    if rodo is not None:
        veics = rodo.findall("veic")
        tracao = next((v for v in veics if txt(v, "tpVeic") == "0"), veics[0] if veics else None)
        r.placa = _placa(txt(tracao, "placa"))
        moto = rodo.find("moto")
        r.motorista_nome = _nome(txt(moto, "xNome"))
        r.motorista_cpf = _cpf(txt(moto, "CPF"))
        if r.placa or r.motorista_nome:
            r.fonte = "rodo"

    # 2) campos identificados
    obs_livres = []
    for obs in inf.findall("compl/ObsCont"):
        tipo, valor = _campo(obs.get("xCampo")), txt(obs, "xTexto")
        if tipo == "placa" and not r.placa:
            r.placa, r.fonte = _placa(valor), r.fonte or "obscont"
        elif tipo == "motorista" and not r.motorista_nome:
            achado = do_texto(f"MOTORISTA: {valor}")  # o texto pode trazer "NOME - CPF 000..."
            r.motorista_nome, r.fonte = achado.motorista_nome or _nome(valor), r.fonte or "obscont"
            r.motorista_cpf = r.motorista_cpf or achado.motorista_cpf
        elif tipo == "cpf" and not r.motorista_cpf:
            r.motorista_cpf = _cpf(valor)
        elif valor:
            obs_livres.append(valor)

    # 3) texto livre
    if not (r.placa and r.motorista_nome):
        for texto in [txt(inf, "compl/xObs"), *obs_livres]:
            achado = do_texto(texto)
            if achado.placa and not r.placa:
                r.placa, r.fonte = achado.placa, r.fonte or "xobs"
            if achado.motorista_nome and not r.motorista_nome:
                r.motorista_nome, r.fonte = achado.motorista_nome, r.fonte or "xobs"
                r.motorista_cpf = r.motorista_cpf or achado.motorista_cpf
    return r
