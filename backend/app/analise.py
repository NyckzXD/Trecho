"""Consultas de faturamento. Tudo parte dos CT-e válidos (situacao = 'valido'), data = emissão do CT-e."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import String, cast, distinct, func, literal_column, or_, select, text
from sqlalchemy.orm import Session

from .models import Cte, Mdfe

SEM_VALOR = "(não informado)"
NAO_IDENTIFICADO = {"placa": "Placa não identificada", "motorista": "Motorista não identificado"}


@dataclass
class Filtros:
    inicio: date | None = None
    fim: date | None = None
    placa: str | None = None
    motorista: str | None = None
    tomador: str | None = None
    rota: str | None = None
    uf_origem: str | None = None
    uf_destino: str | None = None
    emitente: str | None = None

    def aplicar(self, q, data_col=Cte.emissao):
        if self.inicio:
            q = q.where(data_col >= datetime.combine(self.inicio, time.min))
        if self.fim:
            q = q.where(data_col < datetime.combine(self.fim + timedelta(days=1), time.min))
        if self.placa:
            q = q.where(Cte.placa.is_(None)) if self.placa == "-" else q.where(Cte.placa == self.placa)
        if self.motorista:
            q = q.where(Cte.motorista_chave.is_(None)) if self.motorista == "-" else q.where(Cte.motorista_chave == self.motorista)
        if self.tomador:
            q = q.where(Cte.tomador_doc == self.tomador)
        if self.rota:
            q = q.where(Cte.rota == self.rota)
        if self.uf_origem:
            q = q.where(Cte.uf_inicio == self.uf_origem)
        if self.uf_destino:
            q = q.where(Cte.uf_fim == self.uf_destino)
        if self.emitente:
            q = q.where(Cte.emitente_cnpj == self.emitente)
        return q


def _dia():
    return func.substr(cast(Cte.emissao, String), 1, 10)


def _mes():
    return func.substr(cast(Cte.emissao, String), 1, 7)


# dimensão -> (expressão da chave, rótulo agregado ou None para usar a própria chave)
DIMENSOES = {
    "placa": (Cte.placa, None),
    "motorista": (Cte.motorista_chave, func.max(Cte.motorista_nome)),
    "rota": (Cte.rota, None),
    "tomador": (Cte.tomador_doc, func.max(Cte.tomador_nome)),
    "uf_destino": (Cte.uf_fim, None),
    "uf_origem": (Cte.uf_inicio, None),
    "emitente": (Cte.emitente_cnpj, func.max(Cte.emitente_nome)),
    "dia": (_dia(), None),
    "mes": (_mes(), None),
    "viagem": (Cte.mdfe_id, None),
}


def _f(v) -> float:
    return float(v or 0)


def _base(f: Filtros):
    return f.aplicar(select().select_from(Cte).where(Cte.situacao == "valido"))


def resumo(db: Session, f: Filtros) -> dict:
    q = _base(f).add_columns(
        func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0),
        func.count(distinct(Cte.mdfe_id)), func.coalesce(func.sum(Cte.peso_kg), 0),
        func.coalesce(func.sum(Cte.valor_icms), 0), func.coalesce(func.sum(Cte.valor_carga), 0),
        func.min(Cte.emissao), func.max(Cte.emissao),
        func.count(distinct(Cte.placa)), func.count(distinct(Cte.motorista_chave)),
        func.count(distinct(Cte.tomador_doc)),
    )
    ctes, fat, viagens, peso, icms, carga, dmin, dmax, placas, motoristas, clientes = db.execute(q).one()
    sem_mdfe = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                          .where(Cte.mdfe_id.is_(None))).one()
    sem_placa = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                           .where(Cte.placa.is_(None))).one()
    pelo_cte = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                          .where(Cte.origem_veiculo == "cte")).one()
    fora = db.execute(f.aplicar(select(Cte.situacao, func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                                .where(Cte.situacao != "valido").group_by(Cte.situacao))).all()
    fat_com_viagem = _f(fat) - _f(sem_mdfe[1])
    return {
        "faturamento": _f(fat), "ctes": ctes, "viagens": viagens, "peso_kg": _f(peso), "icms": _f(icms),
        "valor_carga": _f(carga), "placas": placas, "motoristas": motoristas, "clientes": clientes,
        "ticket_medio_cte": _f(fat) / ctes if ctes else 0,
        "media_por_viagem": fat_com_viagem / viagens if viagens else 0,
        "frete_por_tonelada": _f(fat) / (_f(peso) / 1000) if _f(peso) else 0,
        "periodo": {"inicio": dmin.isoformat() if dmin else None, "fim": dmax.isoformat() if dmax else None},
        "sem_viagem": {"ctes": sem_mdfe[0], "faturamento": _f(sem_mdfe[1])},
        "sem_placa": {"ctes": sem_placa[0], "faturamento": _f(sem_placa[1])},
        "placa_pelo_cte": {"ctes": pelo_cte[0], "faturamento": _f(pelo_cte[1])},
        "fora_do_faturamento": [{"situacao": s, "ctes": n, "valor": _f(v)} for s, n, v in fora],
    }


def agrupar(db: Session, dimensao: str, f: Filtros, ordem: str = "faturamento", limite: int = 500) -> list[dict]:
    chave, rotulo = DIMENSOES[dimensao]
    fat = func.coalesce(func.sum(Cte.valor_prestacao), 0)
    q = _base(f).add_columns(
        chave.label("grupo"), (rotulo if rotulo is not None else literal_column("NULL")).label("rotulo"),
        fat.label("faturamento"), func.count(Cte.id).label("ctes"),
        func.count(distinct(Cte.mdfe_id)).label("viagens"), func.coalesce(func.sum(Cte.peso_kg), 0).label("peso"),
        func.min(Cte.emissao), func.max(Cte.emissao),
    ).group_by(text("grupo"))
    linhas = db.execute(q).all()
    total = sum(_f(l.faturamento) for l in linhas) or 1
    mdfes = {}
    if dimensao == "viagem":
        ids = [l.grupo for l in linhas if l.grupo]
        mdfes = {m.id: m for m in db.scalars(select(Mdfe).where(Mdfe.id.in_(ids)))} if ids else {}
    saida = []
    for l in linhas:
        rot = l.rotulo if rotulo is not None else l.grupo
        if dimensao == "viagem":
            m = mdfes.get(l.grupo)
            rot = f"MDF-e {m.numero} · {m.placa or '?'}" if m else "Sem MDF-e"
        elif dimensao == "tomador" and l.grupo:
            rot = rot or l.grupo
        fat_l = _f(l.faturamento)
        saida.append({
            "chave": str(l.grupo) if l.grupo is not None else "-",
            "rotulo": rot if rot not in (None, "") else NAO_IDENTIFICADO.get(dimensao, SEM_VALOR),
            "faturamento": fat_l, "ctes": l.ctes, "viagens": l.viagens, "peso_kg": _f(l.peso),
            "ticket_medio": fat_l / l.ctes if l.ctes else 0,
            "media_por_viagem": fat_l / l.viagens if l.viagens else None,
            "participacao": fat_l / total,
            "primeira": l[6].isoformat() if l[6] else None, "ultima": l[7].isoformat() if l[7] else None,
        })
    if dimensao in ("dia", "mes"):
        saida.sort(key=lambda x: x["chave"])
    elif ordem in ("ctes", "viagens", "peso_kg", "ticket_medio"):
        saida.sort(key=lambda x: x[ordem], reverse=True)
    else:
        saida.sort(key=lambda x: x["faturamento"], reverse=True)
    return saida[:limite]


def _rota_mdfe(m: Mdfe) -> str:
    origem = (m.municipios_carregamento or [None])[0]
    destino = (m.municipios_descarga or [None])[-1]
    return f"{origem or '?'}/{m.uf_inicio or '?'} → {destino or '?'}/{m.uf_fim or '?'}"


def viagens(db: Session, f: Filtros, situacao: str | None = "autorizado", busca: str | None = None):
    """Uma linha por MDF-e. Filtro de data usa a emissão do MDF-e; faturamento soma os CT-e válidos vinculados."""
    fat = (select(Cte.mdfe_id, func.coalesce(func.sum(Cte.valor_prestacao), 0).label("fat"),
                  func.count(Cte.id).label("n"))
           .where(Cte.situacao == "valido").group_by(Cte.mdfe_id).subquery())
    q = select(Mdfe, fat.c.fat, fat.c.n).outerjoin(fat, fat.c.mdfe_id == Mdfe.id)
    if situacao:
        q = q.where(Mdfe.situacao == situacao)
    if f.inicio:
        q = q.where(Mdfe.emissao >= datetime.combine(f.inicio, time.min))
    if f.fim:
        q = q.where(Mdfe.emissao < datetime.combine(f.fim + timedelta(days=1), time.min))
    if f.placa:
        q = q.where(Mdfe.placa == f.placa)
    if f.motorista:
        q = q.where(or_(Mdfe.motorista_cpf == f.motorista, func.upper(Mdfe.motorista_nome) == f.motorista))
    if f.uf_origem:
        q = q.where(Mdfe.uf_inicio == f.uf_origem)
    if f.uf_destino:
        q = q.where(Mdfe.uf_fim == f.uf_destino)
    if f.emitente:
        q = q.where(Mdfe.emitente_cnpj == f.emitente)
    if busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Mdfe.numero.ilike(t), Mdfe.chave.ilike(t), Mdfe.placa.ilike(t), Mdfe.motorista_nome.ilike(t)))
    linhas = []
    for m, fat_v, n in db.execute(q.order_by(Mdfe.emissao.desc(), Mdfe.id.desc())).all():
        linhas.append({
            "id": m.id, "chave": m.chave, "numero": m.numero, "serie": m.serie,
            "emissao": m.emissao.isoformat() if m.emissao else None,
            "inicio_viagem": m.inicio_viagem.isoformat() if m.inicio_viagem else None,
            "placa": m.placa, "reboques": m.reboques or [], "motorista_nome": m.motorista_nome,
            "motorista_cpf": m.motorista_cpf, "condutores": m.condutores or [], "rota": _rota_mdfe(m),
            "uf_inicio": m.uf_inicio, "uf_fim": m.uf_fim, "ufs_percurso": m.ufs_percurso or [],
            "municipios_carregamento": m.municipios_carregamento or [], "municipios_descarga": m.municipios_descarga or [],
            "faturamento": _f(fat_v), "ctes": n or 0, "ctes_declarados": m.qtd_cte, "nfes_declaradas": m.qtd_nfe,
            "peso_kg": _f(m.peso_kg), "valor_carga": _f(m.valor_carga), "situacao": m.situacao,
            "encerrado": m.encerrado, "emitente_nome": m.emitente_nome, "arquivo_nome": m.arquivo_nome,
        })
    return linhas


def cte_json(c: Cte) -> dict:
    return {
        "id": c.id, "chave": c.chave, "numero": c.numero, "serie": c.serie,
        "emissao": c.emissao.isoformat() if c.emissao else None, "tipo_cte": c.tipo_cte, "cfop": c.cfop,
        "emitente_nome": c.emitente_nome, "emitente_cnpj": c.emitente_cnpj,
        "remetente_nome": c.remetente_nome, "destinatario_nome": c.destinatario_nome,
        "tomador_nome": c.tomador_nome, "tomador_doc": c.tomador_doc, "rota": c.rota,
        "mun_inicio": c.mun_inicio, "uf_inicio": c.uf_inicio, "mun_fim": c.mun_fim, "uf_fim": c.uf_fim,
        "valor_prestacao": _f(c.valor_prestacao), "valor_receber": _f(c.valor_receber), "valor_icms": _f(c.valor_icms),
        "valor_carga": _f(c.valor_carga), "peso_kg": _f(c.peso_kg) if c.peso_kg is not None else None,
        "produto": c.produto, "componentes": c.componentes or {}, "chaves_nfe": c.chaves_nfe or [],
        "placa": c.placa, "motorista_nome": c.motorista_nome, "mdfe_id": c.mdfe_id, "situacao": c.situacao,
        "origem_veiculo": c.origem_veiculo, "placa_xml": c.placa_xml, "motorista_nome_xml": c.motorista_nome_xml,
        "fonte_veiculo_xml": c.fonte_veiculo_xml,
        "status_sefaz": c.status_sefaz, "arquivo_nome": c.arquivo_nome,
    }


def ctes(db: Session, f: Filtros, situacao: str | None = "valido", busca: str | None = None, mdfe_id: int | None = None):
    q = f.aplicar(select(Cte))
    if situacao:
        q = q.where(Cte.situacao == situacao)
    if mdfe_id is not None:
        q = q.where(Cte.mdfe_id == mdfe_id)
    if busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Cte.numero.ilike(t), Cte.chave.ilike(t), Cte.tomador_nome.ilike(t), Cte.placa.ilike(t),
                        Cte.remetente_nome.ilike(t), Cte.destinatario_nome.ilike(t)))
    return q.order_by(Cte.emissao.desc(), Cte.id.desc())


def opcoes(db: Session) -> dict:
    valido = Cte.situacao == "valido"
    placas = db.execute(select(Cte.placa, func.sum(Cte.valor_prestacao)).where(valido, Cte.placa.is_not(None))
                        .group_by(Cte.placa).order_by(Cte.placa)).all()
    motoristas = db.execute(select(Cte.motorista_chave, func.max(Cte.motorista_nome)).where(valido, Cte.motorista_chave.is_not(None))
                            .group_by(Cte.motorista_chave)).all()
    tomadores = db.execute(select(Cte.tomador_doc, func.max(Cte.tomador_nome)).where(valido, Cte.tomador_doc.is_not(None))
                           .group_by(Cte.tomador_doc)).all()
    rotas = db.scalars(select(distinct(Cte.rota)).where(valido, Cte.rota.is_not(None)).order_by(Cte.rota)).all()
    ufs_o = db.scalars(select(distinct(Cte.uf_inicio)).where(valido, Cte.uf_inicio.is_not(None)).order_by(Cte.uf_inicio)).all()
    ufs_d = db.scalars(select(distinct(Cte.uf_fim)).where(valido, Cte.uf_fim.is_not(None)).order_by(Cte.uf_fim)).all()
    emitentes = db.execute(select(Cte.emitente_cnpj, func.max(Cte.emitente_nome)).where(Cte.emitente_cnpj.is_not(None))
                           .group_by(Cte.emitente_cnpj)).all()
    dmin, dmax = db.execute(select(func.min(Cte.emissao), func.max(Cte.emissao))).one()
    return {
        "placas": [p for p, _ in placas],
        "motoristas": sorted([{"chave": k, "nome": n or k} for k, n in motoristas], key=lambda x: x["nome"]),
        "tomadores": sorted([{"chave": k, "nome": n or k} for k, n in tomadores], key=lambda x: x["nome"]),
        "rotas": rotas, "ufs_origem": ufs_o, "ufs_destino": ufs_d,
        "emitentes": [{"chave": k, "nome": n or k} for k, n in emitentes],
        "periodo": {"inicio": dmin.date().isoformat() if dmin else None, "fim": dmax.date().isoformat() if dmax else None},
    }


def valor(v) -> Decimal:
    return Decimal(str(v or 0))
