"""Liga CT-e às viagens (MDF-e) e define o que entra no faturamento.

Regras:
- CT-e entra no faturamento se estiver autorizado (cStat 100/150), sem evento de cancelamento, e não tiver sido
  substituído ou anulado por outro CT-e. CT-e de anulação (tpCTe 2) não soma.
- Placa e motorista vêm do MDF-e autorizado mais recente que lista o CT-e; sem MDF-e, usa o que o próprio CT-e
  informar (leiaute 3.0, ObsCont ou texto de observação; ver parsers/veiculo_cte.py). origem_veiculo diz qual.
- Motorista da viagem: primeiro condutor do MDF-e, ou o último incluído por evento 110114.
- Atribuição manual (tabela atribuicoes, feita na tela da viagem) vale mais que tudo: troca a placa e/ou o motorista
  do MDF-e (ou do romaneio) e de todos os CT-e da viagem. origem_veiculo vira "manual".
- CT-e colocado à mão numa viagem (tabela ctes_viagens) fica nela, seja a de um MDF-e ou uma criada à mão, mesmo que
  outro MDF-e o liste. Se essa viagem sumir ou o MDF-e dela for cancelado, volta a valer o que os XMLs informam.
"""

import unicodedata

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import Atribuicao, Cte, CteViagem, Evento, Mdfe, Motorista, Veiculo, ViagemManual

AUTORIZADO = {"100", "150"}
EVENTO_OK = {None, "134", "135", "136"}
CANCELAMENTO, ENCERRAMENTO, INCLUSAO_CONDUTOR = "110111", "110112", "110114"


def rotulo_rota(mun_ini, uf_ini, mun_fim, uf_fim) -> str | None:
    if not (mun_ini or uf_ini) and not (mun_fim or uf_fim):
        return None
    a = f"{mun_ini or '?'}/{uf_ini or '?'}"
    b = f"{mun_fim or '?'}/{uf_fim or '?'}"
    return f"{a} → {b}"


def _nome_chave(nome: str) -> str:
    texto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().upper()
    return " ".join(texto.split())


def atribuicoes(db: Session) -> dict[tuple[str, str], tuple[str | None, list[str], Motorista | None]]:
    """(tipo, referência) -> (placa de tração atribuída, placas dos reboques atribuídos, motorista atribuído)."""
    veiculos = {v.id: v.placa for v in db.scalars(select(Veiculo))}
    motoristas = {m.id: m for m in db.scalars(select(Motorista))}
    return {(a.tipo, a.referencia): (veiculos.get(a.veiculo_id),
                                     [veiculos[i] for i in a.reboque_ids or [] if i in veiculos],
                                     motoristas.get(a.motorista_id))
            for a in db.scalars(select(Atribuicao))}


def vincular(db: Session) -> None:
    manuais = atribuicoes(db)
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
        m.placa_viagem, m.reboques_viagem, m.origem_manual = m.placa, list(m.reboques or []), False
        placa_man, reboques_man, mot_man = manuais.get(("mdfe", m.chave), (None, [], None))
        if placa_man:
            m.placa_viagem, m.origem_manual = placa_man, True
        if reboques_man:
            m.reboques_viagem, m.origem_manual = reboques_man, True
        if mot_man:
            m.motorista_nome, m.motorista_cpf, m.origem_manual = mot_man.nome, mot_man.cpf, True

    # CT-e -> MDF-e válido mais recente que o lista
    mdfe_do_cte: dict[str, Mdfe] = {}
    for m in sorted((m for m in mdfes if m.situacao == "autorizado"),
                    key=lambda x: (x.emissao is not None, x.emissao)):
        for chave in m.chaves_cte or []:
            mdfe_do_cte[chave] = m

    # CT-e colocados à mão numa viagem: passam na frente do que os MDF-e listam
    viagens_manuais = {str(i) for i in db.scalars(select(ViagemManual.id))}
    mdfe_por_chave = {m.chave: m for m in mdfes if m.situacao == "autorizado"}
    manual_do_cte: dict[str, str] = {}  # chave do CT-e -> id da viagem criada à mão
    for x in db.scalars(select(CteViagem)):
        if x.tipo == "manual" and x.referencia in viagens_manuais:
            manual_do_cte[x.chave_cte] = x.referencia
        elif x.tipo == "mdfe" and x.referencia in mdfe_por_chave:
            mdfe_do_cte[x.chave_cte] = mdfe_por_chave[x.referencia]

    ctes = list(db.scalars(select(Cte)))
    substituidos = {c.chave_referenciada for c in ctes
                    if c.chave_referenciada and c.tipo_cte == "3" and c.status_sefaz in AUTORIZADO
                    and c.chave not in cancelados}
    anulados = {c.chave_referenciada for c in ctes
                if c.chave_referenciada and c.tipo_cte == "2" and c.status_sefaz in AUTORIZADO
                and c.chave not in cancelados}

    # nome -> CPF dos motoristas conhecidos (MDF-e e CT-e que trazem CPF), para unificar quem vem só com o nome
    cpf_por_nome: dict[str, str] = {}
    for mot in db.scalars(select(Motorista).where(Motorista.cpf.is_not(None))):  # o cadastro vem primeiro
        cpf_por_nome.setdefault(_nome_chave(mot.nome), mot.cpf)
    for m in mdfes:
        for cond in [*(m.condutores or []), inclusoes.get(m.chave) or {}]:
            if cond.get("nome") and cond.get("cpf"):
                cpf_por_nome.setdefault(_nome_chave(cond["nome"]), cond["cpf"])
    for c in ctes:
        if c.motorista_nome_xml and c.motorista_cpf_xml:
            cpf_por_nome.setdefault(_nome_chave(c.motorista_nome_xml), c.motorista_cpf_xml)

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
        viagem_manual = manual_do_cte.get(c.chave)
        m = None if viagem_manual else mdfe_do_cte.get(c.chave)
        if m is not None:  # o MDF-e é o documento oficial do veículo da viagem: tem prioridade
            c.mdfe_id, c.placa = m.id, m.placa_viagem
            c.origem_veiculo = "manual" if m.origem_manual else "mdfe"
            if m.motorista_nome:
                c.motorista_nome, cpf = m.motorista_nome, m.motorista_cpf
            else:
                c.motorista_nome, cpf = c.motorista_nome_xml, c.motorista_cpf_xml
        else:
            c.mdfe_id, c.placa = None, c.placa_xml
            c.motorista_nome, cpf = c.motorista_nome_xml, c.motorista_cpf_xml
            c.origem_veiculo = "cte" if (c.placa_xml or c.motorista_nome_xml) else None
        # viagem: a criada à mão em que ele foi colocado; o MDF-e; sem os dois, o romaneio da carga (se o CT-e informa)
        chave_manual = None  # onde está a atribuição de viagem que não é de MDF-e
        if viagem_manual:
            c.viagem_chave, chave_manual = f"V{viagem_manual}", ("manual", viagem_manual)
        elif c.mdfe_id:
            c.viagem_chave = f"M{c.mdfe_id}"
        elif c.romaneio:
            c.viagem_chave, chave_manual = f"R{c.romaneio}", ("romaneio", c.romaneio)
        else:
            c.viagem_chave = None
        if chave_manual:
            placa_man, reboques_man, mot_man = manuais.get(chave_manual, (None, [], None))
            if placa_man:
                c.placa, c.origem_veiculo = placa_man, "manual"
            if reboques_man:
                c.origem_veiculo = "manual"
            if mot_man:
                c.motorista_nome, cpf, c.origem_veiculo = mot_man.nome, mot_man.cpf, "manual"
        if not cpf and c.motorista_nome:
            cpf = cpf_por_nome.get(_nome_chave(c.motorista_nome))
        c.motorista_chave = cpf or (_nome_chave(c.motorista_nome) if c.motorista_nome else None)
    db.commit()


def condutor_do_xml(db: Session, m: Mdfe) -> dict:
    """Motorista que o MDF-e informa (sem a atribuição manual): o último incluído por evento, ou o primeiro condutor."""
    for e in db.scalars(select(Evento).where(Evento.chave_documento == m.chave, Evento.tipo_evento == INCLUSAO_CONDUTOR)
                        .order_by(Evento.data.desc(), Evento.id.desc())):
        if e.status_sefaz in EVENTO_OK and e.detalhes.get("nome"):
            return {"nome": e.detalhes.get("nome"), "cpf": e.detalhes.get("cpf")}
    return (m.condutores or [{}])[0] if m.condutores else {}


def limpar_vinculos(db: Session) -> None:
    db.execute(update(Cte).values(mdfe_id=None))
    db.commit()
