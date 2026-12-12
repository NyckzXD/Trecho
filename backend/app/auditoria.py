"""Motor de auditoria: recalcula todas as inconsistências a partir dos documentos e registros."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import Documento, Inconsistencia, Registro
from .validacao import chave_valida, decompor_chave, documento_valido, normalizar_numero

# código -> (categoria, severidade, título, como resolver)
CATALOGO: dict[str, tuple[str, str, str, str]] = {
    "DUP_CHAVE": ("duplicidade", "alta", "Chave de acesso repetida com conteúdo diferente",
                  "Dois XMLs diferentes dizem ser o mesmo documento. Confira qual é o arquivo oficial na SEFAZ."),
    "DUP_NUMERO": ("duplicidade", "alta", "Mesmo número/série/emitente com chaves diferentes",
                   "Possível documento emitido duas vezes ou substituído. Verifique se um deles foi cancelado."),
    "DUP_FRETE": ("duplicidade", "alta", "NF-e transportada em mais de um CT-e",
                  "Risco de frete pago em dobro. Confirme se não é CT-e complementar, substituto ou redespacho."),
    "DUP_REGISTRO": ("duplicidade", "media", "Documento lançado mais de uma vez na planilha",
                     "Remova o lançamento repetido ou confirme se são parcelas distintas."),
    "CHAVE_INVALIDA": ("documento", "alta", "Chave de acesso com formato ou dígito verificador inválido",
                       "O XML pode ter sido alterado ou gerado com erro. Consulte a chave no portal da SEFAZ."),
    "CHAVE_DIVERGENTE": ("documento", "alta", "Dados da chave não batem com o conteúdo do XML",
                         "Número, série, modelo ou CNPJ da chave diferem do XML: sinal de arquivo editado."),
    "CNPJ_INVALIDO": ("documento", "media", "CNPJ/CPF com dígito verificador inválido",
                      "Corrija o cadastro do emitente ou destinatário."),
    "SEM_AUTORIZACAO": ("documento", "alta", "XML sem protocolo de autorização válido",
                        "Arquivo sem protocolo ou com status diferente de 100/150. Baixe o XML autorizado (procNFe/procCTe)."),
    "TOTAL_DIVERGENTE": ("documento", "media", "Soma dos itens/componentes difere do total",
                         "Confira descontos, frete e outras despesas na composição do total."),
    "VALOR_ZERADO": ("documento", "media", "Documento com valor total zerado ou ausente",
                     "Verifique se é remessa sem valor ou erro de emissão."),
    "DATA_FUTURA": ("documento", "baixa", "Data de emissão no futuro",
                    "Possível erro de relógio do emissor ou digitação."),
    "REGISTRO_SEM_DOC": ("conciliacao", "alta", "Lançamento na planilha sem XML correspondente",
                         "Solicite o XML ao emissor antes de pagar ou contabilizar."),
    "DOC_SEM_REGISTRO": ("conciliacao", "media", "XML sem lançamento na planilha",
                         "Documento recebido que não entrou no controle: inclua ou justifique."),
    "VALOR_DIVERGENTE": ("conciliacao", "alta", "Valor da planilha diferente do documento",
                         "Corrija o lançamento ou peça carta de correção/complemento ao emissor."),
    "PLACA_DIVERGENTE": ("conciliacao", "media", "Placa da planilha diferente do documento",
                         "Confirme qual veículo fez a viagem para não distorcer custos por veículo."),
    "DATA_DIVERGENTE": ("conciliacao", "baixa", "Data da planilha diferente da emissão",
                        "Verifique se a planilha registra a data da viagem ou do lançamento."),
    "PESO_DIVERGENTE": ("conciliacao", "baixa", "Peso da planilha diferente do documento",
                        "Diferença de peso pode afetar o cálculo do frete."),
    "CHAVE_REGISTRO_INVALIDA": ("conciliacao", "media", "Chave digitada na planilha é inválida",
                                "Provável erro de digitação: confira a chave no XML."),
}

TOLERANCIA_VALOR = Decimal("0.01")
STATUS_AUTORIZADO = {"100", "150"}


def brl(v: Decimal | None) -> str | None:
    if v is None:
        return None
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def _fmt_data(d: date | None) -> str | None:
    return d.strftime("%d/%m/%Y") if d else None


def _ident(doc: Documento) -> str:
    return f"{'NF-e' if doc.tipo == 'NFe' else 'CT-e'} {normalizar_numero(doc.numero) or '?'}/{doc.serie or '?'}"


class _Coletor:
    def __init__(self):
        self.itens: list[Inconsistencia] = []

    def add(self, codigo: str, descricao: str, doc: Documento | None = None, reg: Registro | None = None,
            valor_documento: str | None = None, valor_registro: str | None = None):
        categoria, severidade, _, _ = CATALOGO[codigo]
        self.itens.append(Inconsistencia(
            codigo=codigo, categoria=categoria, severidade=severidade, descricao=descricao,
            documento_id=doc.id if doc else None, registro_id=reg.id if reg else None,
            valor_documento=valor_documento, valor_registro=valor_registro,
        ))


def _checar_documentos(docs: list[Documento], c: _Coletor) -> None:
    hoje = date.today()
    for d in docs:
        if not chave_valida(d.chave):
            c.add("CHAVE_INVALIDA", f"{_ident(d)}: chave '{d.chave}' não passa na validação.", d)
        else:
            partes = decompor_chave(d.chave)
            difs = []
            if d.emitente_cnpj and partes["cnpj"] != d.emitente_cnpj.zfill(14):
                difs.append(f"CNPJ {partes['cnpj']} ≠ {d.emitente_cnpj}")
            if d.modelo and partes["modelo"] != d.modelo.zfill(2):
                difs.append(f"modelo {partes['modelo']} ≠ {d.modelo}")
            if d.numero and normalizar_numero(partes["numero"]) != normalizar_numero(d.numero):
                difs.append(f"número {normalizar_numero(partes['numero'])} ≠ {normalizar_numero(d.numero)}")
            if d.serie and normalizar_numero(partes["serie"]) != normalizar_numero(d.serie):
                difs.append(f"série {normalizar_numero(partes['serie'])} ≠ {normalizar_numero(d.serie)}")
            if difs:
                c.add("CHAVE_DIVERGENTE", f"{_ident(d)}: chave diverge do XML ({'; '.join(difs)}).", d)
        for papel, doc_id in (("emitente", d.emitente_cnpj), ("destinatário", d.destinatario_cnpj)):
            if doc_id and not documento_valido(doc_id):
                c.add("CNPJ_INVALIDO", f"{_ident(d)}: CNPJ/CPF do {papel} ({doc_id}) é inválido.", d,
                      valor_documento=doc_id)
        if d.status_sefaz not in STATUS_AUTORIZADO:
            motivo = "sem protocolo de autorização" if not d.status_sefaz else f"status SEFAZ {d.status_sefaz}"
            c.add("SEM_AUTORIZACAO", f"{_ident(d)}: {motivo}.", d, valor_documento=d.status_sefaz)
        if d.valor_total is None or d.valor_total == 0:
            c.add("VALOR_ZERADO", f"{_ident(d)}: valor total {brl(d.valor_total) or 'ausente'}.", d,
                  valor_documento=brl(d.valor_total))
        elif d.tipo == "CTe" and d.valor_itens is not None \
                and abs(d.valor_itens - d.valor_total) > TOLERANCIA_VALOR:
            c.add("TOTAL_DIVERGENTE",
                  f"{_ident(d)}: componentes somam {brl(d.valor_itens)}, mas o total da prestação é "
                  f"{brl(d.valor_total)}.", d, valor_documento=brl(d.valor_total))
        elif d.tipo == "NFe" and d.valor_itens is not None and d.valor_produtos is not None \
                and abs(d.valor_itens - d.valor_produtos) > TOLERANCIA_VALOR:
            c.add("TOTAL_DIVERGENTE",
                  f"{_ident(d)}: itens somam {brl(d.valor_itens)}, mas o total de produtos declarado é "
                  f"{brl(d.valor_produtos)}.", d, valor_documento=brl(d.valor_produtos))
        if d.data_emissao and d.data_emissao > hoje:
            c.add("DATA_FUTURA", f"{_ident(d)}: emitido em {_fmt_data(d.data_emissao)}.", d,
                  valor_documento=_fmt_data(d.data_emissao))


def _checar_duplicidades(docs: list[Documento], regs: list[Registro], c: _Coletor) -> None:
    por_chave: dict[str, list[Documento]] = defaultdict(list)
    for d in docs:
        por_chave[d.chave].append(d)
    for chave, grupo in por_chave.items():
        if len(grupo) > 1:
            arquivos = ", ".join(g.arquivo_nome for g in grupo)
            for d in grupo[1:]:
                c.add("DUP_CHAVE", f"{_ident(d)}: chave {chave} aparece em {len(grupo)} arquivos ({arquivos}).", d)

    por_numero: dict[tuple, dict[str, Documento]] = defaultdict(dict)
    for d in docs:
        if d.numero and d.emitente_cnpj:
            k = (d.tipo, d.emitente_cnpj, normalizar_numero(d.serie), normalizar_numero(d.numero))
            por_numero[k].setdefault(d.chave, d)
    for (_, cnpj, serie, numero), chaves in por_numero.items():
        if len(chaves) > 1:
            lista = list(chaves.values())
            for d in lista[1:]:
                c.add("DUP_NUMERO",
                      f"{_ident(d)} do emitente {cnpj} existe com {len(lista)} chaves diferentes: "
                      f"{', '.join(chaves)}.", d)

    ctes_por_nfe: dict[str, dict[str, Documento]] = defaultdict(dict)
    for d in docs:
        if d.tipo == "CTe":
            for ref in d.chaves_referenciadas or []:
                ctes_por_nfe[ref].setdefault(d.chave, d)
    for nfe, ctes in ctes_por_nfe.items():
        if len(ctes) > 1:
            lista = list(ctes.values())
            nums = ", ".join(_ident(x) for x in lista)
            for d in lista[1:]:
                c.add("DUP_FRETE", f"NF-e {nfe} aparece em {len(lista)} CT-e ({nums}).", d,
                      valor_documento=brl(d.valor_total))

    por_lanc: dict[tuple, list[Registro]] = defaultdict(list)
    for r in regs:
        if r.chave:
            k = ("chave", r.chave)
        elif r.numero:
            k = ("numero", r.numero, r.serie, r.emitente_cnpj)
        else:
            continue
        por_lanc[k].append(r)
    for grupo in por_lanc.values():
        if len(grupo) > 1:
            linhas = ", ".join(f"{g.aba + ' ' if g.aba else ''}L{g.linha}" for g in grupo)
            for r in grupo[1:]:
                c.add("DUP_REGISTRO",
                      f"Documento {r.chave or r.numero} lançado {len(grupo)} vezes na planilha ({linhas}).",
                      reg=r, valor_registro=brl(r.valor))


def _localizar(r: Registro, por_chave: dict[str, Documento], por_numero: dict[str, list[Documento]]):
    if r.chave and r.chave in por_chave:
        return por_chave[r.chave]
    if r.chave and len(r.chave) == 44:
        return None  # chave informada e não encontrada: não adivinhar pelo número
    candidatos = por_numero.get(r.numero or "", [])
    if r.emitente_cnpj:
        candidatos = [d for d in candidatos if (d.emitente_cnpj or "").zfill(14) == r.emitente_cnpj]
    if r.serie:
        candidatos = [d for d in candidatos if normalizar_numero(d.serie) == r.serie]
    if not candidatos:
        return None
    if len(candidatos) > 1 and r.valor is not None:
        exatos = [d for d in candidatos if d.valor_total is not None and abs(d.valor_total - r.valor) <= TOLERANCIA_VALOR]
        if exatos:
            return exatos[0]
    return candidatos[0]


def _conciliar(docs: list[Documento], regs: list[Registro], c: _Coletor) -> None:
    por_chave = {d.chave: d for d in docs}
    por_numero: dict[str, list[Documento]] = defaultdict(list)
    for d in docs:
        por_numero[normalizar_numero(d.numero) or ""].append(d)

    conciliados: set[int] = set()
    for r in regs:
        ref = f"{r.aba + ' ' if r.aba else ''}linha {r.linha}"
        if r.chave and len(r.chave) == 44 and not chave_valida(r.chave):
            c.add("CHAVE_REGISTRO_INVALIDA", f"Planilha {ref}: chave {r.chave} com dígito verificador inválido.",
                  reg=r)
        d = _localizar(r, por_chave, por_numero)
        if d is None:
            c.add("REGISTRO_SEM_DOC",
                  f"Planilha {ref}: documento {r.chave or r.numero} ({brl(r.valor) or 'sem valor'}) não tem XML importado.",
                  reg=r, valor_registro=brl(r.valor))
            continue
        conciliados.add(d.id)
        if r.valor is not None and d.valor_total is not None and abs(r.valor - d.valor_total) > TOLERANCIA_VALOR:
            dif = r.valor - d.valor_total
            c.add("VALOR_DIVERGENTE",
                  f"{_ident(d)}: planilha {brl(r.valor)} × XML {brl(d.valor_total)} (diferença {brl(dif)}).",
                  d, r, brl(d.valor_total), brl(r.valor))
        if r.placa and d.placa and r.placa != d.placa:
            c.add("PLACA_DIVERGENTE", f"{_ident(d)}: placa na planilha {r.placa} × XML {d.placa}.",
                  d, r, d.placa, r.placa)
        if r.data and d.data_emissao and r.data != d.data_emissao:
            c.add("DATA_DIVERGENTE",
                  f"{_ident(d)}: data na planilha {_fmt_data(r.data)} × emissão {_fmt_data(d.data_emissao)}.",
                  d, r, _fmt_data(d.data_emissao), _fmt_data(r.data))
        if r.peso_kg is not None and d.peso_kg is not None:
            tol = max(Decimal("1"), d.peso_kg * Decimal("0.005"))
            if abs(r.peso_kg - d.peso_kg) > tol:
                c.add("PESO_DIVERGENTE", f"{_ident(d)}: peso na planilha {r.peso_kg} kg × XML {d.peso_kg} kg.",
                      d, r, f"{d.peso_kg} kg", f"{r.peso_kg} kg")

    # Só cobra lançamento de tipos que a planilha controla (planilha de fretes não lista NF-e de compra).
    tipos_controlados = {d.tipo for d in docs if d.id in conciliados}
    vistos: set[str] = set()
    for d in docs:
        if d.tipo in tipos_controlados and d.id not in conciliados and d.chave not in vistos:
            c.add("DOC_SEM_REGISTRO",
                  f"{_ident(d)} de {d.emitente_nome or d.emitente_cnpj} ({brl(d.valor_total)}) não está na planilha.",
                  d, valor_documento=brl(d.valor_total))
        vistos.add(d.chave)


def executar_auditoria(db: Session) -> int:
    docs = list(db.scalars(select(Documento).order_by(Documento.id)))
    regs = list(db.scalars(select(Registro).order_by(Registro.id)))
    c = _Coletor()
    _checar_documentos(docs, c)
    _checar_duplicidades(docs, regs, c)
    if docs and regs:  # conciliação só faz sentido com os dois lados importados
        _conciliar(docs, regs, c)
    db.execute(delete(Inconsistencia))
    db.add_all(c.itens)
    db.commit()
    return len(c.itens)
