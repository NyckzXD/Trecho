"""Relatório de faturamento em Excel, respeitando os filtros aplicados na tela."""

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from . import analise
from .analise import Filtros
from .consumo import COMBUSTIVEIS, Consumo, anexar_consumo

_CAB = PatternFill("solid", fgColor="1F3A5F")
MOEDA = '"R$" #,##0.00'
PCT = "0.0%"
KG = '#,##0" kg"'
KM = "#,##0"
LITROS = "#,##0.00"
MEDIA = "0.00"
_SITUACAO_CONSUMO = {"calculada": "média do caminhão no mês", "sem_km": "média do mês (sem km da viagem)",
                     "sem_media": "sem média no mês"}

_ABAS = [
    ("placa", "Por placa", "Placa"),
    ("motorista", "Por motorista", "Motorista"),
    ("rota", "Por rota", "Rota"),
    ("tomador", "Por cliente", "Cliente (tomador)"),
    ("mes", "Por mês", "Mês"),
    ("dia", "Por dia", "Dia"),
]


def _cabecalho(ws, colunas: list[tuple[str, int]]):
    ws.append([c for c, _ in colunas])
    for i, (_, w) in enumerate(colunas, start=1):
        cel = ws.cell(1, i)
        cel.font, cel.fill = Font(bold=True, color="FFFFFF"), _CAB
        cel.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def _formatar(ws, formatos: dict[int, str]):
    for linha in ws.iter_rows(min_row=2):
        for col, fmt in formatos.items():
            linha[col - 1].number_format = fmt
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def _descricao_filtros(f: Filtros) -> str:
    partes = []
    if f.inicio or f.fim:
        partes.append(f"período {f.inicio or '…'} a {f.fim or '…'}")
    for rotulo, v in (("placa", f.placa), ("motorista", f.motorista), ("cliente", f.tomador), ("rota", f.rota),
                      ("UF origem", f.uf_origem), ("UF destino", f.uf_destino), ("emitente", f.emitente)):
        if v:
            partes.append(f"{rotulo} {v}")
    return "; ".join(partes) or "nenhum (todos os CT-e válidos)"


def _abas_consumo(wb: Workbook, db: Session, f: Filtros) -> None:
    c = Consumo(db)
    if not c.lista:
        return
    itens = c.filtrar(f)
    colunas = [("Abastecimentos", 15), ("Litros", 12), ("Diesel", 15), ("Preço médio/L", 14), ("Km rodados", 12),
               ("Média km/L", 12), ("Diesel por km", 14), ("Arla e refrigeração", 19)]
    campos = ("abastecimentos", "litros", "valor", "preco_medio", "km", "media", "custo_km", "outros_valor")
    formatos = (KM, LITROS, MOEDA, MOEDA, KM, MEDIA, MOEDA, MOEDA)

    aba = wb.create_sheet("Consumo por mês")
    _cabecalho(aba, [("Mês", 10), ("Placa", 10), *colunas])
    for m in c.por_mes(itens):
        for p in m["placas"]:
            aba.append([m["mes"], p["placa"], *(p[k] for k in campos)])
    _formatar(aba, {i: x for i, x in enumerate(formatos, start=3)})

    aba = wb.create_sheet("Consumo por placa")
    _cabecalho(aba, [("Placa", 10), ("Descrição", 24), *colunas])
    for p in c.por_placa(itens):
        aba.append([p["placa"], p["descricao"], *(p[k] for k in campos)])
    _formatar(aba, {i: x for i, x in enumerate(formatos, start=3)})

    aba = wb.create_sheet("Abastecimentos")
    _cabecalho(aba, [("Data", 12), ("Placa", 10), ("Motorista", 28), ("Km", 11), ("Combustível", 22), ("Litros", 11),
                     ("Preço/L", 10), ("Valor", 14), ("Posto", 28), ("Cidade", 20),
                     ("UF", 5), ("Nota/cupom", 14), ("Observação", 30), ("Alertas", 50)])
    for a in itens:
        j = c.json(a)
        aba.append([a.data, j["placa"], j["motorista_nome"], j["km"], COMBUSTIVEIS[a.combustivel], j["litros"],
                    j["preco_litro"], j["valor_total"], a.posto, a.cidade,
                    a.uf, a.documento, a.observacao, " ".join(j["alertas"])])
    _formatar(aba, {1: "DD/MM/YYYY", 4: KM, 6: LITROS, 7: '"R$" 0.000', 8: MOEDA})


def relatorio(db: Session, f: Filtros) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    r = analise.resumo(db, f)
    ws.append(["Relatório de faturamento (CT-e / MDF-e)"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Gerado em {datetime.now():%d/%m/%Y %H:%M}"])
    ws.append([f"Filtros: {_descricao_filtros(f)}"])
    ws.append([])
    itens = [
        ("Faturamento (soma do vTPrest dos CT-e válidos)", r["faturamento"], MOEDA),
        ("CT-e válidos", r["ctes"], "0"),
        ("Viagens (MDF-e com CT-e no filtro)", r["viagens"], "0"),
        ("Ticket médio por CT-e", r["ticket_medio_cte"], MOEDA),
        ("Faturamento médio por viagem", r["media_por_viagem"], MOEDA),
        ("Peso transportado", r["peso_kg"], KG),
        ("Frete por tonelada", r["frete_por_tonelada"], MOEDA),
        ("ICMS destacado", r["icms"], MOEDA),
        ("Faturamento de CT-e sem MDF-e", r["sem_mdfe"]["faturamento"], MOEDA),
        ("  ...agrupados em viagens pelo romaneio", r["por_romaneio"]["faturamento"], MOEDA),
        ("  ...em viagens criadas à mão", r["por_viagem_manual"]["faturamento"], MOEDA),
        ("Faturamento sem viagem (sem MDF-e nem romaneio)", r["sem_viagem"]["faturamento"], MOEDA),
        ("  ...com placa/motorista lidos do próprio CT-e", r["placa_pelo_cte"]["faturamento"], MOEDA),
        ("Faturamento com placa/motorista atribuídos à mão", r["atribuido_manual"]["faturamento"], MOEDA),
        ("Faturamento sem placa identificada", r["sem_placa"]["faturamento"], MOEDA),
    ]
    for rotulo, valor, fmt in itens:
        ws.append([rotulo, valor])
        ws.cell(ws.max_row, 2).number_format = fmt
    if r["fora_do_faturamento"]:
        ws.append([])
        ws.append(["Fora do faturamento", "CT-e", "Valor"])
        for x in r["fora_do_faturamento"]:
            ws.append([x["situacao"], x["ctes"], x["valor"]])
            ws.cell(ws.max_row, 3).number_format = MOEDA
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 16

    for dim, titulo, rotulo in _ABAS:
        aba = wb.create_sheet(titulo)
        _cabecalho(aba, [(rotulo, 42), ("Faturamento", 16), ("Participação", 13), ("CT-e", 8), ("Viagens", 9),
                         ("Ticket médio", 14), ("Média por viagem", 16), ("Peso", 14)])
        for l in analise.agrupar(db, dim, f, limite=100000):
            aba.append([l["rotulo"], l["faturamento"], l["participacao"], l["ctes"], l["viagens"], l["ticket_medio"],
                        l["media_por_viagem"], l["peso_kg"]])
        _formatar(aba, {2: MOEDA, 3: PCT, 6: MOEDA, 7: MOEDA, 8: KG})

    aba = wb.create_sheet("Viagens")
    _cabecalho(aba, [("Viagem", 18), ("Emissão", 17), ("Placa", 10), ("Reboques", 16), ("Motorista", 28), ("Rota", 44),
                     ("Faturamento", 15), ("CT-e", 7), ("Peso", 13), ("Valor da carga", 16), ("Encerrado", 10),
                     ("Km", 9), ("Média km/L", 12), ("Diesel", 14), ("Diesel/faturamento", 18), ("Situação da média", 26),
                     ("Frete informado", 16)])
    for v in anexar_consumo(db, analise.viagens(db, f)):
        cons = v["consumo"] or {}
        nome = {"mdfe": f"MDF-e {v['numero']}", "romaneio": f"Romaneio {v['romaneio']}", "manual": f"Viagem manual {v['id']}"}
        aba.append([nome[v["tipo"]], datetime.fromisoformat(v["emissao"]) if v["emissao"] else None, v["placa"],
                    ", ".join(v["reboques"]), v["motorista_nome"], v["rota"], v["faturamento"], v["ctes"],
                    v["peso_kg"], v["valor_carga"], {True: "sim", False: "não"}.get(v["encerrado"], "—"),
                    cons.get("km"), cons.get("media"), cons.get("custo"), cons.get("custo_faturamento"),
                    _SITUACAO_CONSUMO.get(cons.get("situacao")), v.get("frete")])
    _formatar(aba, {2: "DD/MM/YYYY HH:MM", 7: MOEDA, 9: KG, 10: MOEDA, 12: KM, 13: MEDIA, 14: MOEDA, 15: PCT, 17: MOEDA})

    aba = wb.create_sheet("CT-e")
    _cabecalho(aba, [("Número", 9), ("Emissão", 17), ("Chave", 48), ("Tomador", 32), ("Remetente", 30),
                     ("Destinatário", 30), ("Rota", 44), ("Placa", 10), ("Motorista", 28), ("Origem placa", 12),
                     ("Valor", 14), ("ICMS", 12), ("Peso", 13), ("Produto", 22)])
    for c in db.scalars(analise.ctes(db, f)):
        aba.append([c.numero, c.emissao, c.chave, c.tomador_nome, c.remetente_nome, c.destinatario_nome, c.rota,
                    c.placa, c.motorista_nome, {"mdfe": "MDF-e", "cte": "CT-e", "manual": "Manual"}.get(c.origem_veiculo or "", ""),
                    float(c.valor_prestacao or 0), float(c.valor_icms or 0),
                    float(c.peso_kg) if c.peso_kg is not None else None, c.produto])
    _formatar(aba, {2: "DD/MM/YYYY HH:MM", 11: MOEDA, 12: MOEDA, 13: KG})

    _abas_consumo(wb, db, f)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
