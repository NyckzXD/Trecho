"""Liga CT-e às viagens (MDF-e) e define o que entra no faturamento.

Regras:
- CT-e entra no faturamento se estiver autorizado (cStat 100/150), sem evento de cancelamento, e não tiver sido
  substituído ou anulado por outro CT-e. CT-e de anulação (tpCTe 2) não soma.
- Placa e motorista vêm do MDF-e autorizado mais recente que lista o CT-e; sem MDF-e, usa o que o próprio CT-e
  informar (leiaute 3.0 ou observações).
- Motorista da viagem: primeiro condutor do MDF-e, ou o último incluído por evento 110114.
"""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import Cte, Evento, Mdfe

AUTORIZADO = {"100", "150"}
EVENTO_OK = {None, "134", "135", "136"}
CANCELAMENTO, ENCERRAMENTO, INCLUSAO_CONDUTOR = "110111", "110112", "110114"


def rotulo_rota(mun_ini, uf_ini, mun_fim, uf_fim) -> str | None:
    if not (mun_ini or uf_ini) and not (mun_fim or uf_fim):
        return None
    a = f"{mun_ini or '?'}/{uf_ini or '?'}"
    b = f"{mun_fim or '?'}/{uf_fim or '?'}"
    return f"{a} → {b}"


def vincular(db: Session) -> None:
    eventos = [e for e in db.scalars(select(Evento).order_by(Evento.data, Evento.id)) if e.status_sefaz in EVENTO_OK]
    cancelados = {e.chave_documento for e in eventos if e.tipo_evento == CANCELAMENTO}
    encerrados = {e.chave_documento for e in eventos if e.tipo_evento == ENCERRAMENTO}
    inclusoes: dict[str, dict] = {}
    for e in eventos:
        if e.tipo_evento == INCLUSAO_CONDUTOR and e.detalhes.get("nome"):
            inclusoes[e.chave_documento] = e.detalhes  # vale o último incluído

    mdfes = list(db.scalars(select(Mdfe)))
    for m in mdfes:
        if m.chave in cancelados:
            m.situacao = "cancelado"
        elif m.status_sefaz not in AUTORIZADO:
            m.situacao = "nao_autorizado"
        else:
            m.situacao = "autorizado"
        m.encerrado = m.chave in encerrados
        condutor = inclusoes.get(m.chave) or (m.condutores[0] if m.condutores else None)
        m.motorista_nome = (condutor or {}).get("nome")
        m.motorista_cpf = (condutor or {}).get("cpf")

    # CT-e -> MDF-e válido mais recente que o lista
    mdfe_do_cte: dict[str, Mdfe] = {}
    for m in sorted((m for m in mdfes if m.situacao == "autorizado"),
                    key=lambda x: (x.emissao is not None, x.emissao)):
        for chave in m.chaves_cte or []:
            mdfe_do_cte[chave] = m

    ctes = list(db.scalars(select(Cte)))
    substituidos = {c.chave_referenciada for c in ctes
                    if c.chave_referenciada and c.tipo_cte == "3" and c.status_sefaz in AUTORIZADO
                    and c.chave not in cancelados}
    anulados = {c.chave_referenciada for c in ctes
                if c.chave_referenciada and c.tipo_cte == "2" and c.status_sefaz in AUTORIZADO
                and c.chave not in cancelados}

    for c in ctes:
        if c.chave in cancelados:
            c.situacao = "cancelado"
        elif c.status_sefaz not in AUTORIZADO:
            c.situacao = "nao_autorizado"
        elif c.chave in substituidos:
            c.situacao = "substituido"
        elif c.chave in anulados:
            c.situacao = "anulado"
        elif c.tipo_cte == "2":
            c.situacao = "anulacao"
        else:
            c.situacao = "valido"
        c.rota = rotulo_rota(c.mun_inicio, c.uf_inicio, c.mun_fim, c.uf_fim)
        m = mdfe_do_cte.get(c.chave)
        if m is not None:
            c.mdfe_id, c.placa = m.id, m.placa
            c.motorista_nome, cpf = m.motorista_nome, m.motorista_cpf
        else:
            c.mdfe_id, c.placa = None, c.placa_xml
            c.motorista_nome, cpf = c.motorista_nome_xml, c.motorista_cpf_xml
        c.motorista_chave = cpf or (c.motorista_nome.strip().upper() if c.motorista_nome else None)
    db.commit()


def limpar_vinculos(db: Session) -> None:
    db.execute(update(Cte).values(mdfe_id=None))
    db.commit()
