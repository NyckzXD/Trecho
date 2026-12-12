"""Geração dos relatórios em Excel."""

import io
from collections import Counter
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .auditoria import CATALOGO
from .models import Documento, Inconsistencia, Registro

_CAB = PatternFill("solid", fgColor="1F3A5F")
_SEV = {"alta": "F8D7DA", "media": "FFF3CD", "baixa": "E2E3E5"}
_SEV_LABEL = {"alta": "Alta", "media": "Média", "baixa": "Baixa"}
_CAT_LABEL = {"duplicidade": "Duplicidade", "documento": "Documento", "conciliacao": "Conciliação"}


def _tabela(ws, cabecalho: list[str], linhas: list[list], larguras: list[int]):
    ws.append(cabecalho)
    for cel in ws[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = _CAB
        cel.alignment = Alignment(vertical="center", wrap_text=True)
    for linha in linhas:
        ws.append(linha)
    for i, w in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    if linhas:
        ws.auto_filter.ref = ws.dimensions


def _xlsx(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def relatorio_inconsistencias(itens: list[Inconsistencia]) -> bytes:
    wb = Workbook()
    resumo = wb.active
    resumo.title = "Resumo"
    resumo.append(["Relatório de inconsistências"])
    resumo["A1"].font = Font(bold=True, size=14)
    resumo.append([f"Gerado em {datetime.now():%d/%m/%Y %H:%M}"])
    resumo.append([])
    por_codigo = Counter(i.codigo for i in itens)
    linhas = []
    for codigo, (cat, sev, titulo, acao) in CATALOGO.items():
        if por_codigo.get(codigo):
            linhas.append([_SEV_LABEL[sev], _CAT_LABEL[cat], codigo, titulo, por_codigo[codigo], acao])
    linhas.sort(key=lambda l: (["Alta", "Média", "Baixa"].index(l[0]), -l[4]))
    resumo.append(["Severidade", "Categoria", "Código", "Problema", "Ocorrências", "O que fazer"])
    for cel in resumo[4]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = _CAB
    for l in linhas:
        resumo.append(l)
        resumo.cell(resumo.max_row, 1).fill = PatternFill("solid", fgColor=_SEV[{"Alta": "alta", "Média": "media", "Baixa": "baixa"}[l[0]]])
    resumo.append([])
    resumo.append(["Total", "", "", "", len(itens)])
    resumo.cell(resumo.max_row, 1).font = Font(bold=True)
    for col, w in zip("ABCDEF", (12, 14, 26, 50, 12, 70)):
        resumo.column_dimensions[col].width = w

    ws = wb.create_sheet("Inconsistências")
    linhas = []
    ordem = {"alta": 0, "media": 1, "baixa": 2}
    for i in sorted(itens, key=lambda x: (ordem[x.severidade], x.codigo, x.id)):
        d, r = i.documento, i.registro
        linhas.append([
            _SEV_LABEL[i.severidade], _CAT_LABEL[i.categoria], i.codigo, CATALOGO[i.codigo][2], i.descricao,
            d.tipo if d else None, d.numero if d else (r.numero if r else None),
            d.chave if d else (r.chave if r else None),
            d.emitente_nome if d else None, d.data_emissao if d else (r.data if r else None),
            i.valor_documento, i.valor_registro,
            d.arquivo_nome if d else None, f"{r.planilha} / {r.aba or ''} L{r.linha}" if r else None,
        ])
    _tabela(ws, ["Severidade", "Categoria", "Código", "Problema", "Detalhe", "Tipo", "Número", "Chave",
                 "Emitente", "Data", "Valor no documento", "Valor na planilha", "Arquivo XML", "Origem planilha"],
            linhas, [11, 13, 22, 38, 70, 7, 10, 48, 30, 12, 18, 18, 30, 30])
    for n in range(2, ws.max_row + 1):
        sev = ws.cell(n, 1).value
        ws.cell(n, 1).fill = PatternFill("solid", fgColor=_SEV[{"Alta": "alta", "Média": "media", "Baixa": "baixa"}[sev]])
        ws.cell(n, 10).number_format = "DD/MM/YYYY"
    return _xlsx(wb)


def relatorio_documentos(docs: list[Documento], pendencias: Counter) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Documentos"
    linhas = [[
        d.tipo, d.numero, d.serie, d.chave, d.data_emissao, d.emitente_cnpj, d.emitente_nome,
        d.destinatario_cnpj, d.destinatario_nome, d.cfop, float(d.valor_total) if d.valor_total is not None else None,
        float(d.valor_icms) if d.valor_icms is not None else None, d.placa,
        float(d.peso_kg) if d.peso_kg is not None else None, d.municipio_origem, d.municipio_destino,
        d.status_sefaz, ", ".join(d.chaves_referenciadas or []), pendencias.get(d.id, 0), d.arquivo_nome,
    ] for d in docs]
    _tabela(ws, ["Tipo", "Número", "Série", "Chave", "Emissão", "CNPJ emitente", "Emitente", "CNPJ destinatário",
                 "Destinatário", "CFOP", "Valor total", "ICMS", "Placa", "Peso (kg)", "Origem", "Destino",
                 "Status SEFAZ", "NF-e transportadas", "Inconsistências", "Arquivo"],
            linhas, [6, 10, 6, 48, 12, 17, 30, 17, 30, 7, 14, 12, 10, 11, 18, 18, 8, 48, 8, 30])
    for n in range(2, ws.max_row + 1):
        ws.cell(n, 5).number_format = "DD/MM/YYYY"
        ws.cell(n, 11).number_format = ws.cell(n, 12).number_format = '"R$" #,##0.00'
    return _xlsx(wb)


def relatorio_registros(regs: list[Registro], pendencias: Counter) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Planilha conferida"
    linhas = [[r.planilha, r.aba, r.linha, r.chave, r.numero, r.serie, r.data, r.emitente_cnpj,
               float(r.valor) if r.valor is not None else None, r.placa,
               float(r.peso_kg) if r.peso_kg is not None else None, pendencias.get(r.id, 0)] for r in regs]
    _tabela(ws, ["Planilha", "Aba", "Linha", "Chave", "Número", "Série", "Data", "CNPJ", "Valor", "Placa",
                 "Peso (kg)", "Inconsistências"], linhas, [25, 14, 7, 48, 10, 6, 12, 17, 14, 10, 11, 8])
    for n in range(2, ws.max_row + 1):
        ws.cell(n, 7).number_format = "DD/MM/YYYY"
        ws.cell(n, 9).number_format = '"R$" #,##0.00'
    return _xlsx(wb)
