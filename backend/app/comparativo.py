"""Gasto x faturamento (tela Resumos): junta os CT-e com os abastecimentos.

O abastecimento só conhece data, placa e motorista. Por isso, com filtro de cliente, rota, UF ou filial (e nas
dimensões que não são placa, motorista, mês ou dia) não há gasto a comparar: "tem_gasto" vem False e o gasto, None.
Gasto = todos os abastecimentos lançados: diesel, Arla e refrigeração.
"""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import analise
from .analise import Filtros
from .cadastros import chaves_dos_motoristas
from .consumo import COMBUSTIVEIS, Consumo
from .models import Motorista

DIMENSOES_COM_GASTO = ("placa", "motorista", "mes", "dia")
DIAS_POR_DIA = 62  # até ~2 meses o gráfico vem por dia; acima disso, por mês
TAMANHO = {"mes": 7, "dia": 10}  # quantos caracteres da data ISO formam a chave do período


def compara_gasto(f: Filtros) -> bool:
    return not (f.tomador or f.rota or f.uf_origem or f.uf_destino or f.emitente)


def _soma(itens) -> float:
    return float(sum(a.valor_total for a in itens))


def _periodo(a, escala: str) -> str:
    return a.data.isoformat()[:TAMANHO[escala]]


def _agrupar(itens, chave) -> dict[str, list]:
    grupos: dict[str, list] = defaultdict(list)
    for a in itens:
        grupos[chave(a)].append(a)
    return grupos


def _serie(db: Session, f: Filtros, itens, escala: str, tem_gasto: bool) -> list[dict]:
    """Faturamento e gasto de cada dia ou mês, sem pular os vazios."""
    fat = {g["chave"]: g for g in analise.agrupar(db, escala, f, limite=5000)}
    gasto = {p: _soma(g) for p, g in _agrupar(itens, lambda a: _periodo(a, escala)).items()}
    chaves = (set(fat) | set(gasto)) - {"-"}
    periodos = analise._periodos(min(chaves), max(chaves), escala) if chaves else []
    return [{"periodo": p, "faturamento": fat[p]["faturamento"] if p in fat else 0.0,
             "ctes": fat[p]["ctes"] if p in fat else 0, "gasto": gasto.get(p, 0.0) if tem_gasto else None}
            for p in periodos]


def painel(db: Session, f: Filtros, escala: str | None = None) -> dict:
    """Cards e gráficos. Sem `escala`, escolhe dia ou mês pelo tamanho do período com dados."""
    tem_gasto = compara_gasto(f)
    consumo = Consumo(db)
    itens = consumo.filtrar(f) if tem_gasto else []
    r = analise.resumo(db, f)

    datas = [d[:10] for d in r["periodo"].values() if d] + [a.data.isoformat() for a in itens]
    if escala is None:
        dias = len(analise._periodos(min(datas), max(datas), "dia")) if datas else 0
        escala = "mes" if dias > DIAS_POR_DIA else "dia"
    serie = _serie(db, f, itens, escala, tem_gasto)
    # o percentual só faz sentido por mês: o caminhão abastece num dia e fatura em outro
    meses = serie if escala == "mes" else _serie(db, f, itens, "mes", tem_gasto)

    placas = {g["chave"]: g for g in analise.agrupar(db, "placa", f, limite=5000)}
    gasto_placa = {p: _soma(g) for p, g in _agrupar(itens, lambda a: consumo.veiculos[a.veiculo_id].placa).items()}
    descricoes = {v.placa: v.descricao for v in consumo.veiculos.values()}
    linhas = [{"chave": p, "rotulo": placas[p]["rotulo"] if p in placas else p, "descricao": descricoes.get(p),
               "faturamento": placas[p]["faturamento"] if p in placas else 0.0,
               "gasto": gasto_placa.get(p, 0.0) if tem_gasto else None} for p in set(placas) | set(gasto_placa)]

    totais = consumo.totais(itens) if tem_gasto else None
    tipos = _agrupar(itens, lambda a: a.combustivel)
    return {
        "tem_gasto": tem_gasto, "escala": escala,
        "resumo": {k: r[k] for k in ("faturamento", "ctes", "viagens", "peso_kg", "ticket_medio_cte", "media_por_viagem",
                                     "frete_por_tonelada", "periodo")},
        "gasto": totais and {
            "total": _soma(itens), "abastecimentos": len(itens), "km": totais["km"], "media": totais["media"],
            "custo_km": totais["custo_km"],
            "tipos": [{"combustivel": c, "valor": _soma(tipos[c])} for c in COMBUSTIVEIS if c in tipos],
        },
        "serie": serie, "meses": meses,
        "placas": sorted(linhas, key=lambda x: (-x["faturamento"], -(x["gasto"] or 0), x["chave"])),
    }


def tabela(db: Session, dimensao: str, f: Filtros) -> dict:
    """As linhas de analise.agrupar com o gasto de cada uma. Quem só abasteceu entra com faturamento zero."""
    linhas = analise.agrupar(db, dimensao, f, limite=5000)
    if dimensao not in DIMENSOES_COM_GASTO or not compara_gasto(f):
        return {"tem_gasto": False, "linhas": linhas}
    consumo = Consumo(db)
    descricoes, nomes = {}, {}
    if dimensao == "placa":
        descricoes = {v.placa: v.descricao for v in consumo.veiculos.values()}
        chave = lambda a: consumo.veiculos[a.veiculo_id].placa  # noqa: E731
    elif dimensao == "motorista":
        chaves = chaves_dos_motoristas(db)
        nomes = {chaves[m.id]: m.nome for m in db.scalars(select(Motorista))}
        chave = lambda a: chaves.get(a.motorista_id, "-")  # noqa: E731
    else:
        chave = lambda a: _periodo(a, dimensao)  # noqa: E731
    grupos = _agrupar(consumo.filtrar(f), chave)
    por_chave = {g["chave"]: g for g in linhas}
    for k in grupos.keys() - por_chave.keys():
        rotulo = analise.NAO_IDENTIFICADO.get(dimensao, analise.SEM_VALOR) if k == "-" else nomes.get(k, k)
        linhas.append({"chave": k, "rotulo": rotulo, "faturamento": 0.0, "ctes": 0, "viagens": 0, "peso_kg": 0.0,
                       "ticket_medio": 0, "media_por_viagem": None, "participacao": 0.0, "primeira": None, "ultima": None})
    for g in linhas:
        itens = grupos.get(g["chave"], [])
        t = consumo.totais(itens)
        g |= {"gasto": _soma(itens), "km": t["km"], "custo_km": t["custo_km"], "descricao": descricoes.get(g["chave"])}
    if dimensao in TAMANHO:
        linhas.sort(key=lambda g: g["chave"])
    return {"tem_gasto": True, "linhas": linhas}
