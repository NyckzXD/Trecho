"""Validações de identificadores fiscais (chave de acesso, CNPJ, CPF) e normalizações."""

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def _valor_char(c: str) -> int:
    # CNPJ alfanumérico (a partir de jul/2026): cada caractere vale ASCII - 48.
    return ord(c) - 48


def apenas_alfanum(texto) -> str:
    if texto is None:
        return ""
    return re.sub(r"[^0-9A-Za-z]", "", str(texto)).upper()


def dv_chave(chave43: str) -> int:
    soma, peso = 0, 2
    for c in reversed(chave43):
        soma += _valor_char(c) * peso
        peso = 2 if peso == 9 else peso + 1
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def chave_valida(chave: str | None) -> bool:
    if not chave or not re.fullmatch(r"[0-9A-Z]{44}", chave):
        return False
    return dv_chave(chave[:43]) == int(chave[43]) if chave[43].isdigit() else False


def decompor_chave(chave: str) -> dict:
    """cUF(2) AAMM(4) CNPJ(14) modelo(2) série(3) número(9) tpEmis(1) código(8) DV(1)."""
    return {
        "uf": chave[0:2],
        "aamm": chave[2:6],
        "cnpj": chave[6:20],
        "modelo": chave[20:22],
        "serie": chave[22:25],
        "numero": chave[25:34],
    }


def cnpj_valido(cnpj: str | None) -> bool:
    cnpj = apenas_alfanum(cnpj)
    if not re.fullmatch(r"[0-9A-Z]{12}[0-9]{2}", cnpj) or len(set(cnpj)) == 1:
        return False
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(_valor_char(c) * p for c, p in zip(cnpj[:tamanho], pesos))
        resto = soma % 11
        dv = 0 if resto < 2 else 11 - resto
        if dv != int(cnpj[tamanho]):
            return False
    return True


def cpf_valido(cpf: str | None) -> bool:
    cpf = apenas_alfanum(cpf)
    if not re.fullmatch(r"\d{11}", cpf) or len(set(cpf)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(c) * p for c, p in zip(cpf[:tamanho], range(tamanho + 1, 1, -1)))
        dv = (soma * 10) % 11 % 10
        if dv != int(cpf[tamanho]):
            return False
    return True


def documento_valido(doc: str | None) -> bool:
    doc = apenas_alfanum(doc)
    return cpf_valido(doc) if len(doc) == 11 else cnpj_valido(doc)


def normalizar_numero(numero) -> str | None:
    """Número de documento sem zeros à esquerda ('000123' -> '123')."""
    if numero is None:
        return None
    if isinstance(numero, float) and numero.is_integer():
        numero = int(numero)
    digitos = re.sub(r"\D", "", str(numero))
    return digitos.lstrip("0") or ("0" if digitos else None)


def normalizar_placa(placa) -> str | None:
    p = apenas_alfanum(placa)
    return p or None


def para_decimal(valor) -> Decimal | None:
    """Aceita números do Excel e textos em formato brasileiro ('R$ 1.234,56') ou americano."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float, Decimal)):
        return Decimal(str(valor))
    texto = re.sub(r"[^\d,.\-]", "", str(valor))
    if not texto:
        return None
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation:
        return None


def para_data(valor) -> date | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(texto[:10] if fmt != "%d/%m/%y" else texto[:8], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(texto).date()
    except ValueError:
        return None


_PALAVRAS_VAZIAS = {"de", "do", "da", "dos", "das", "o", "a", "n", "no", "nro", "em"}


def normalizar_cabecalho(texto) -> str:
    """'Nº do CT-e' -> 'cte'; 'Valor do Frete (R$)' -> 'valorfrete' sem acentos e preposições."""
    texto = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    texto = texto.replace("(r$)", " ").replace("r$", " ")
    palavras = [p for p in re.split(r"[^a-z0-9]+", texto) if p and p not in _PALAVRAS_VAZIAS]
    return "".join(palavras)
