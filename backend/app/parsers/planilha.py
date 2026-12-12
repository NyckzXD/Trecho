"""Importação de planilhas de controle (.xlsx / .csv) com detecção automática de colunas."""

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook

from ..validacao import (
    apenas_alfanum,
    normalizar_cabecalho,
    normalizar_numero,
    normalizar_placa,
    para_data,
    para_decimal,
)

# Nome de coluna normalizado (minúsculo, sem acento/espaço) -> campo interno.
ALIASES: dict[str, list[str]] = {
    "chave": ["chave", "chaveacesso", "chavedeacesso", "chavenfe", "chavecte", "chavedocumento", "chavexml"],
    "numero": ["numero", "num", "nf", "nfe", "numnf", "numeronf", "numeronfe", "cte", "numcte", "numerocte",
               "ndoc", "numerodocumento", "documento", "doc", "nota", "notafiscal", "conhecimento"],
    "serie": ["serie", "ser"],
    "data": ["data", "dataemissao", "dtemissao", "emissao", "datadoc", "datadocumento", "dataviagem"],
    "emitente_cnpj": ["cnpj", "cnpjemitente", "emitentecnpj", "cnpjemissor", "cnpjtransportadora", "cnpjfornecedor"],
    "valor": ["valor", "valortotal", "vlrtotal", "vltotal", "total", "valordocumento", "valornf", "valornota",
              "valorfrete", "vlrfrete", "vlfrete", "frete", "valorcte", "valorprestacao"],
    "placa": ["placa", "placaveiculo", "veiculo", "placacavalo", "cavalo"],
    "peso_kg": ["peso", "pesokg", "pesobruto", "pesototal", "pesocarga"],
}
_MAPA = {alias: campo for campo, lista in ALIASES.items() for alias in lista}
LINHAS_PROCURA_CABECALHO = 15


@dataclass
class LinhaLida:
    aba: str | None
    linha: int
    campos: dict
    originais: dict


@dataclass
class PlanilhaLida:
    linhas: list[LinhaLida] = field(default_factory=list)
    colunas: dict[str, str] = field(default_factory=dict)  # campo -> cabeçalho original
    avisos: list[str] = field(default_factory=list)


def _mapear_cabecalho(valores) -> dict[int, str]:
    mapa: dict[int, str] = {}
    for i, v in enumerate(valores):
        campo = _MAPA.get(normalizar_cabecalho(v))
        if campo and campo not in mapa.values():
            mapa[i] = campo
    return mapa


def _chave_de_celula(valor, avisos: list[str], ref: str) -> str | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, float):
        avisos.append(f"{ref}: chave gravada como número no Excel (perde dígitos). Formate a coluna como texto.")
        return None
    chave = apenas_alfanum(valor)
    if len(chave) != 44:
        avisos.append(f"{ref}: chave com {len(chave)} caracteres (esperado 44).")
    return chave or None


def _converter(mapa: dict[int, str], valores, avisos, ref) -> tuple[dict, bool]:
    campos: dict = {}
    for i, campo in mapa.items():
        bruto = valores[i] if i < len(valores) else None
        if campo == "chave":
            campos[campo] = _chave_de_celula(bruto, avisos, ref)
        elif campo == "numero":
            campos[campo] = normalizar_numero(bruto)
        elif campo == "serie":
            campos[campo] = normalizar_numero(bruto)
        elif campo == "data":
            campos[campo] = para_data(bruto)
        elif campo == "emitente_cnpj":
            campos[campo] = apenas_alfanum(bruto).zfill(14) if apenas_alfanum(bruto) else None
        elif campo in ("valor", "peso_kg"):
            campos[campo] = para_decimal(bruto)
        elif campo == "placa":
            campos[campo] = normalizar_placa(bruto)
    vazia = all(v in (None, "") for v in campos.values())
    return campos, vazia


def _serializavel(v):
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y" if (v.hour, v.minute, v.second) == (0, 0, 0) else "%d/%m/%Y %H:%M")
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    return str(v)


def _processar_linhas(linhas_iter, aba: str | None, resultado: PlanilhaLida) -> None:
    linhas = list(linhas_iter)
    mapa, idx_cabecalho = {}, None
    for i, valores in enumerate(linhas[:LINHAS_PROCURA_CABECALHO]):
        candidato = _mapear_cabecalho(valores)
        if ("chave" in candidato.values() or "numero" in candidato.values()) and len(candidato) > len(mapa):
            mapa, idx_cabecalho = candidato, i
    if idx_cabecalho is None:
        resultado.avisos.append(
            f"Aba '{aba or 'CSV'}': cabeçalho não encontrado (é preciso ao menos uma coluna de chave ou número)."
        )
        return
    cabecalho = linhas[idx_cabecalho]
    for i, campo in mapa.items():
        resultado.colunas.setdefault(campo, str(cabecalho[i]))
    for n, valores in enumerate(linhas[idx_cabecalho + 1:], start=idx_cabecalho + 2):
        ref = f"{aba + ' ' if aba else ''}linha {n}"
        campos, vazia = _converter(mapa, valores, resultado.avisos, ref)
        if vazia:
            continue
        originais = {
            str(cabecalho[i]) if i < len(cabecalho) and cabecalho[i] not in (None, "") else f"col{i + 1}": _serializavel(v)
            for i, v in enumerate(valores)
            if v not in (None, "")
        }
        resultado.linhas.append(LinhaLida(aba=aba, linha=n, campos=campos, originais=originais))


def ler_planilha(nome: str, conteudo: bytes) -> PlanilhaLida:
    resultado = PlanilhaLida()
    if nome.lower().endswith(".csv"):
        texto = None
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texto = conteudo.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        dialeto = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t") if texto.strip() else csv.excel
        _processar_linhas(csv.reader(io.StringIO(texto), dialeto), None, resultado)
        return resultado

    wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            _processar_linhas(ws.iter_rows(values_only=True), ws.title, resultado)
    finally:
        wb.close()
    return resultado
