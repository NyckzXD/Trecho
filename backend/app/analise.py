"""Consultas de faturamento. Tudo parte dos CT-e válidos (situacao = 'valido'), data = emissão do CT-e."""

from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import String, cast, distinct, func, literal_column, or_, select, text
from sqlalchemy.orm import Session

from .cadastros import chaves_dos_motoristas
from .models import Cte, Mdfe, ViagemManual
from .validacao import apenas_alfanum
from .vinculo import _nome_chave, atribuicoes, rotulo_rota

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
    "viagem": (Cte.viagem_chave, None),
}


def _f(v) -> float:
    return float(v or 0)


def _base(f: Filtros):
    return f.aplicar(select().select_from(Cte).where(Cte.situacao == "valido"))


def resumo(db: Session, f: Filtros) -> dict:
    q = _base(f).add_columns(
        func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0),
        func.count(distinct(Cte.viagem_chave)), func.coalesce(func.sum(Cte.peso_kg), 0),
        func.coalesce(func.sum(Cte.valor_icms), 0), func.coalesce(func.sum(Cte.valor_carga), 0),
        func.min(Cte.emissao), func.max(Cte.emissao),
        func.count(distinct(Cte.placa)), func.count(distinct(Cte.motorista_chave)),
        func.count(distinct(Cte.tomador_doc)),
    )
    ctes, fat, viagens, peso, icms, carga, dmin, dmax, placas, motoristas, clientes = db.execute(q).one()
    def soma(cond):
        return db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                          .where(cond)).one()
    sem_mdfe = soma(Cte.mdfe_id.is_(None))
    sem_viagem = soma(Cte.viagem_chave.is_(None))
    por_romaneio = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0),
                                                   func.count(distinct(Cte.romaneio)))
                              .where(Cte.viagem_chave.startswith("R"))).one()
    criadas = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0),
                                              func.count(distinct(Cte.viagem_chave)))
                         .where(Cte.viagem_chave.startswith("V"))).one()
    sem_placa = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                           .where(Cte.placa.is_(None))).one()
    pelo_cte = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                          .where(Cte.origem_veiculo == "cte")).one()
    manual = db.execute(_base(f).add_columns(func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                        .where(Cte.origem_veiculo == "manual")).one()
    fora = db.execute(f.aplicar(select(Cte.situacao, func.count(Cte.id), func.coalesce(func.sum(Cte.valor_prestacao), 0))
                                .where(Cte.situacao != "valido").group_by(Cte.situacao))).all()
    fat_com_viagem = _f(fat) - _f(sem_viagem[1])
    return {
        "faturamento": _f(fat), "ctes": ctes, "viagens": viagens, "peso_kg": _f(peso), "icms": _f(icms),
        "valor_carga": _f(carga), "placas": placas, "motoristas": motoristas, "clientes": clientes,
        "ticket_medio_cte": _f(fat) / ctes if ctes else 0,
        "media_por_viagem": fat_com_viagem / viagens if viagens else 0,
        "frete_por_tonelada": _f(fat) / (_f(peso) / 1000) if _f(peso) else 0,
        "periodo": {"inicio": dmin.isoformat() if dmin else None, "fim": dmax.isoformat() if dmax else None},
        "sem_viagem": {"ctes": sem_viagem[0], "faturamento": _f(sem_viagem[1])},
        "sem_mdfe": {"ctes": sem_mdfe[0], "faturamento": _f(sem_mdfe[1])},
        "por_romaneio": {"ctes": por_romaneio[0], "faturamento": _f(por_romaneio[1]), "viagens": por_romaneio[2]},
        "por_viagem_manual": {"ctes": criadas[0], "faturamento": _f(criadas[1]), "viagens": criadas[2]},
        "sem_placa": {"ctes": sem_placa[0], "faturamento": _f(sem_placa[1])},
        "placa_pelo_cte": {"ctes": pelo_cte[0], "faturamento": _f(pelo_cte[1])},
        "atribuido_manual": {"ctes": manual[0], "faturamento": _f(manual[1])},
        "fora_do_faturamento": [{"situacao": s, "ctes": n, "valor": _f(v)} for s, n, v in fora],
    }


def agrupar(db: Session, dimensao: str, f: Filtros, ordem: str = "faturamento", limite: int = 500) -> list[dict]:
    chave, rotulo = DIMENSOES[dimensao]
    fat = func.coalesce(func.sum(Cte.valor_prestacao), 0)
    q = _base(f).add_columns(
        chave.label("grupo"), (rotulo if rotulo is not None else literal_column("NULL")).label("rotulo"),
        fat.label("faturamento"), func.count(Cte.id).label("ctes"),
        func.count(distinct(Cte.viagem_chave)).label("viagens"), func.coalesce(func.sum(Cte.peso_kg), 0).label("peso"),
        func.min(Cte.emissao), func.max(Cte.emissao),
    ).group_by(text("grupo"))
    linhas = db.execute(q).all()
    total = sum(_f(l.faturamento) for l in linhas) or 1
    mdfes = {}
    if dimensao == "viagem":
        ids = [int(l.grupo[1:]) for l in linhas if l.grupo and l.grupo.startswith("M")]
        mdfes = {f"M{m.id}": m for m in db.scalars(select(Mdfe).where(Mdfe.id.in_(ids)))} if ids else {}
    saida = []
    for l in linhas:
        rot = l.rotulo if rotulo is not None else l.grupo
        if dimensao == "viagem":
            m = mdfes.get(l.grupo)
            if m:
                rot = f"MDF-e {m.numero} · {m.placa_viagem or m.placa or '?'}"
            elif l.grupo and l.grupo.startswith("R"):
                rot = f"Romaneio {l.grupo[1:]} (sem MDF-e)"
            elif l.grupo and l.grupo.startswith("V"):
                rot = f"Viagem manual {l.grupo[1:]}"
            else:
                rot = "Sem MDF-e nem romaneio"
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


DIMENSOES_SERIE = ("placa", "motorista", "rota", "tomador", "uf_destino", "uf_origem", "emitente")


def _periodos(primeiro: str, ultimo: str, escala: str) -> list[str]:
    """Todos os dias (AAAA-MM-DD) ou meses (AAAA-MM) de primeiro a último, sem pular os vazios."""
    saida = []
    if escala == "dia":
        d, fim = date.fromisoformat(primeiro), date.fromisoformat(ultimo)
        while d <= fim and len(saida) < 3700:
            saida.append(d.isoformat())
            d += timedelta(days=1)
    else:
        a, m = map(int, primeiro.split("-"))
        while f"{a}-{m:02d}" <= ultimo and len(saida) < 600:
            saida.append(f"{a}-{m:02d}")
            a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return saida


def serie(db: Session, dimensao: str, f: Filtros, escala: str = "mes", top: int = 8) -> dict:
    """Faturamento de cada grupo (placa, motorista...) ao longo do tempo: os `top` maiores e o resto somado em "Outros"."""
    ranking = agrupar(db, dimensao, f)
    principais, resto = ranking[:top], ranking[top:]
    chave, _ = DIMENSOES[dimensao]
    periodo = (_dia() if escala == "dia" else _mes()).label("periodo")
    tem_nulo = any(g["chave"] == "-" for g in principais)
    escolhidas = [g["chave"] for g in principais if g["chave"] != "-"]
    grupo = chave.label("grupo")
    q = _base(f).add_columns(
        grupo, periodo, func.coalesce(func.sum(Cte.valor_prestacao), 0), func.count(Cte.id),
        func.count(distinct(Cte.viagem_chave)), func.coalesce(func.sum(Cte.peso_kg), 0),
    ).group_by(text("grupo"), text("periodo"))
    # NOT IN deixa de fora os CT-e sem chave (NULL): eles entram no "resto" só se "-" não estiver entre os principais.
    fora = chave.not_in(escolhidas) if escolhidas else chave.is_not(None)
    resto_cond = fora if tem_nulo else or_(fora, chave.is_(None))
    if resto:
        dentro = chave.in_(escolhidas)
        q = q.where(or_(dentro, chave.is_(None)) if tem_nulo else dentro)
    valores: dict[str, dict[str, dict]] = {}
    def guardar(g, p, fat, ctes, viagens, peso):
        valores.setdefault(g, {})[p] = {"faturamento": _f(fat), "ctes": ctes, "viagens": viagens, "peso_kg": _f(peso)}
    for g, p, fat, ctes, viagens, peso in db.execute(q).all():
        guardar(str(g) if g is not None else "-", p, fat, ctes, viagens, peso)
    grupos = [{k: g[k] for k in ("chave", "rotulo", "faturamento", "ctes", "viagens", "peso_kg")} for g in principais]
    if resto:
        q2 = _base(f).add_columns(
            periodo, func.coalesce(func.sum(Cte.valor_prestacao), 0), func.count(Cte.id),
            func.count(distinct(Cte.viagem_chave)), func.coalesce(func.sum(Cte.peso_kg), 0),
        ).where(resto_cond)
        for p, fat, ctes, viagens, peso in db.execute(q2.group_by(text("periodo"))).all():
            guardar("*", p, fat, ctes, viagens, peso)
        grupos.append({
            "chave": "*", "rotulo": f"Outros {len(resto)}", "outros": len(resto),
            "faturamento": sum(g["faturamento"] for g in resto), "ctes": sum(g["ctes"] for g in resto),
            "viagens": sum(g["viagens"] for g in resto),
            "peso_kg": sum(g["peso_kg"] for g in resto),
        })
    todos = sorted({p for v in valores.values() for p in v if p})
    periodos = _periodos(todos[0], todos[-1], escala) if todos else []
    vazio = {"faturamento": 0.0, "ctes": 0, "viagens": 0, "peso_kg": 0.0}
    for g in grupos:
        v = valores.get(g["chave"], {})
        g["valores"] = [v.get(p, vazio) for p in periodos]
    return {"escala": escala, "periodos": periodos, "grupos": grupos}


def _rota_mdfe(m: Mdfe) -> str:
    origem = (m.municipios_carregamento or [None])[0]
    destino = (m.municipios_descarga or [None])[-1]
    return f"{origem or '?'}/{m.uf_inicio or '?'} → {destino or '?'}/{m.uf_fim or '?'}"


def viagens(db: Session, f: Filtros, situacao: str | None = "autorizado", busca: str | None = None):
    """Uma linha por MDF-e, por viagem criada à mão e, para os outros CT-e, por romaneio. Faturamento soma os CT-e válidos.

    MDF-e: o período usa a emissão do MDF-e. Romaneio: os filtros valem sobre os CT-e (período pela emissão do CT-e).
    Criada à mão: o período usa a data informada.
    """
    linhas = _viagens_mdfe(db, f, situacao, busca)
    if situacao in (None, "autorizado"):
        linhas += _viagens_romaneio(db, f, busca) + _viagens_criadas(db, f, busca)
    linhas.sort(key=lambda v: (v["inicio_viagem"] or v["emissao"] or ""), reverse=True)
    return linhas


def placa_mdfe():
    """Placa que vale na viagem: a atribuída à mão, senão a do XML (coalesce cobre bancos ainda não revinculados)."""
    return func.coalesce(Mdfe.placa_viagem, Mdfe.placa)


def _viagens_mdfe(db: Session, f: Filtros, situacao: str | None, busca: str | None) -> list[dict]:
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
    if f.placa == "-":
        q = q.where(placa_mdfe().is_(None))
    if f.motorista:
        # o nome é comparado sem acento; os CT-e cobrem o MDF-e sem condutor ou com motorista sem CPF
        nomes = [n for n in db.scalars(select(Mdfe.motorista_nome).where(Mdfe.motorista_nome.is_not(None)).distinct())
                 if _nome_chave(n) == f.motorista]
        dos_ctes = select(Cte.mdfe_id).where(Cte.situacao == "valido", Cte.mdfe_id.is_not(None),
                                             Cte.motorista_chave == f.motorista)
        q = q.where(or_(Mdfe.motorista_cpf == f.motorista, Mdfe.motorista_nome.in_(nomes), Mdfe.id.in_(dos_ctes)))
    if f.uf_origem:
        q = q.where(Mdfe.uf_inicio == f.uf_origem)
    if f.uf_destino:
        q = q.where(Mdfe.uf_fim == f.uf_destino)
    if f.emitente:
        q = q.where(Mdfe.emitente_cnpj == f.emitente)
    if busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Mdfe.numero.ilike(t), Mdfe.chave.ilike(t), placa_mdfe().ilike(t), Mdfe.placa.ilike(t),
                        Mdfe.motorista_nome.ilike(t)))
    linhas = []
    for m, fat_v, n in db.execute(q.order_by(Mdfe.emissao.desc(), Mdfe.id.desc())).all():
        if f.placa and f.placa != "-":  # aqui a placa vale para a tração e para os reboques
            reboques = m.reboques_viagem if m.reboques_viagem is not None else (m.reboques or [])
            if f.placa not in (m.placa_viagem or m.placa, *map(apenas_alfanum, reboques)):
                continue
        linhas.append({
            "ref": f"M{m.id}", "tipo": "mdfe", "romaneio": None,
            "id": m.id, "chave": m.chave, "numero": m.numero, "serie": m.serie,
            "emissao": m.emissao.isoformat() if m.emissao else None,
            "inicio_viagem": m.inicio_viagem.isoformat() if m.inicio_viagem else None,
            "placa": m.placa_viagem or m.placa, "placa_xml": m.placa, "atribuicao_manual": bool(m.origem_manual),
            "reboques": m.reboques_viagem if m.reboques_viagem is not None else (m.reboques or []),
            "reboques_xml": m.reboques or [], "motorista_nome": m.motorista_nome,
            "motorista_cpf": m.motorista_cpf, "condutores": m.condutores or [], "rota": _rota_mdfe(m),
            "uf_inicio": m.uf_inicio, "uf_fim": m.uf_fim, "ufs_percurso": m.ufs_percurso or [],
            "municipios_carregamento": m.municipios_carregamento or [], "municipios_descarga": m.municipios_descarga or [],
            "faturamento": _f(fat_v), "ctes": n or 0, "ctes_declarados": m.qtd_cte, "nfes_declaradas": m.qtd_nfe,
            "peso_kg": _f(m.peso_kg), "valor_carga": _f(m.valor_carga), "situacao": m.situacao,
            "encerrado": m.encerrado, "emitente_nome": m.emitente_nome, "arquivo_nome": m.arquivo_nome,
        })
    return linhas


def _rota_grupo(rotas: list[str]) -> str:
    distintas = sorted({r for r in rotas if r})
    if not distintas:
        return SEM_VALOR
    if len(distintas) == 1:
        return distintas[0]
    origens = {r.split(" → ")[0] for r in distintas}
    destinos = sorted({r.split(" → ")[-1] for r in distintas})
    origem = origens.pop() if len(origens) == 1 else f"{len(origens)} origens"
    return f"{origem} → {', '.join(destinos[:3])}{f' +{len(destinos) - 3}' if len(destinos) > 3 else ''}"


def _viagens_romaneio(db: Session, f: Filtros, busca: str | None, romaneio: str | None = None) -> list[dict]:
    reboques_man = {ref: rebs for (tipo, ref), (_, rebs, _) in atribuicoes(db).items() if tipo == "romaneio"}
    com_reboque = [ref for ref, rebs in reboques_man.items() if f.placa in rebs]
    q = _base(replace(f, placa=None) if com_reboque else f).add_columns(Cte).where(Cte.viagem_chave.startswith("R"))
    if com_reboque:
        q = q.where(or_(Cte.placa == f.placa, Cte.romaneio.in_(com_reboque)))
    if romaneio is not None:
        q = select(Cte).where(Cte.viagem_chave == f"R{romaneio}", Cte.situacao == "valido")
    elif busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Cte.romaneio.ilike(t), Cte.placa.ilike(t), Cte.motorista_nome.ilike(t)))
    grupos: dict[str, list[Cte]] = {}
    for c in db.scalars(q):
        grupos.setdefault(c.romaneio, []).append(c)
    linhas = []
    for rom, cs in grupos.items():
        def unico(attr):
            vals = {getattr(c, attr) for c in cs if getattr(c, attr)}
            return vals.pop() if len(vals) == 1 else None
        datas = [c.emissao for c in cs if c.emissao]
        linhas.append({
            "ref": f"R{rom}", "tipo": "romaneio", "romaneio": rom,
            "id": None, "chave": None, "numero": None, "serie": None,
            "emissao": min(datas).isoformat() if datas else None, "inicio_viagem": None,
            "ultima_emissao": max(datas).isoformat() if datas else None,
            "placa": unico("placa"), "placa_xml": unico("placa_xml"),
            "atribuicao_manual": any(c.origem_veiculo == "manual" for c in cs) or bool(reboques_man.get(rom)),
            "reboques": reboques_man.get(rom, []), "reboques_xml": [],
            "motorista_nome": unico("motorista_nome"), "motorista_cpf": None,
            "condutores": [], "rota": _rota_grupo([c.rota for c in cs]),
            "uf_inicio": unico("uf_inicio"), "uf_fim": unico("uf_fim"), "ufs_percurso": [],
            "municipios_carregamento": [], "municipios_descarga": [],
            "faturamento": sum(_f(c.valor_prestacao) for c in cs), "ctes": len(cs), "ctes_declarados": None,
            "nfes_declaradas": None, "peso_kg": sum(_f(c.peso_kg) for c in cs),
            "valor_carga": sum(_f(c.valor_carga) for c in cs), "situacao": "romaneio", "encerrado": None,
            "emitente_nome": unico("emitente_nome"), "arquivo_nome": None,
        })
    return linhas


def viagem_romaneio(db: Session, romaneio: str) -> dict | None:
    linhas = _viagens_romaneio(db, Filtros(), None, romaneio=romaneio)
    return linhas[0] if linhas else None


def _viagens_criadas(db: Session, f: Filtros, busca: str | None = None, id_: int | None = None) -> list[dict]:
    """Viagens criadas à mão. Sem placa ou motorista escolhidos, valem os dos CT-e, se todos concordam."""
    q = select(ViagemManual)
    if id_ is not None:
        q = q.where(ViagemManual.id == id_)
    if f.inicio:
        q = q.where(ViagemManual.data >= f.inicio)
    if f.fim:
        q = q.where(ViagemManual.data <= f.fim)
    if f.uf_origem:
        q = q.where(ViagemManual.uf_inicio == f.uf_origem)
    if f.uf_destino:
        q = q.where(ViagemManual.uf_fim == f.uf_destino)
    criadas = list(db.scalars(q))
    if not criadas:
        return []
    grupos: dict[str, list[Cte]] = {}
    for c in db.scalars(select(Cte).where(Cte.viagem_chave.startswith("V"), Cte.situacao == "valido")):
        grupos.setdefault(c.viagem_chave, []).append(c)
    manuais = atribuicoes(db)
    chaves_cadastro = chaves_dos_motoristas(db) if f.motorista else {}
    termo = (busca or "").strip().lower()
    linhas = []
    for v in criadas:
        ref, rota = f"V{v.id}", rotulo_rota(v.mun_inicio, v.uf_inicio, v.mun_fim, v.uf_fim)
        cs = grupos.get(ref, [])
        placa_man, reboques, mot = manuais.get(("manual", str(v.id)), (None, [], None))

        def unico(attr):
            vals = {getattr(c, attr) for c in cs if getattr(c, attr)}
            return vals.pop() if len(vals) == 1 else None
        placa = placa_man or unico("placa")
        nome = mot.nome if mot else unico("motorista_nome")
        if f.placa and (placa is not None if f.placa == "-" else f.placa not in (placa, *reboques)):
            continue
        if f.motorista:
            chaves = {c.motorista_chave for c in cs if c.motorista_chave} | ({chaves_cadastro[mot.id]} if mot else set())
            if chaves if f.motorista == "-" else f.motorista not in chaves:
                continue
        if f.rota and f.rota != rota:
            continue
        if (f.tomador and f.tomador not in {c.tomador_doc for c in cs}) or (
                f.emitente and f.emitente not in {c.emitente_cnpj for c in cs}):
            continue
        if termo and not any(termo in (t or "").lower() for t in (f"viagem manual {v.id}", placa, nome, rota, *reboques)):
            continue
        linhas.append({
            "ref": ref, "tipo": "manual", "romaneio": None,
            "id": v.id, "chave": None, "numero": None, "serie": None,
            "emissao": v.data.isoformat(), "inicio_viagem": None,
            "placa": placa, "placa_xml": unico("placa_xml"), "atribuicao_manual": bool(placa_man or reboques or mot),
            "reboques": reboques, "reboques_xml": [], "motorista_nome": nome,
            "motorista_cpf": mot.cpf if mot else None, "condutores": [], "rota": rota,
            "mun_inicio": v.mun_inicio, "uf_inicio": v.uf_inicio, "mun_fim": v.mun_fim, "uf_fim": v.uf_fim,
            "ufs_percurso": [], "municipios_carregamento": [], "municipios_descarga": [],
            "faturamento": sum(_f(c.valor_prestacao) for c in cs), "ctes": len(cs), "ctes_declarados": None,
            "nfes_declaradas": None, "peso_kg": sum(_f(c.peso_kg) for c in cs),
            "valor_carga": sum(_f(c.valor_carga) for c in cs), "situacao": "manual", "encerrado": None,
            "emitente_nome": unico("emitente_nome"), "arquivo_nome": None,
            "frete": _f(v.frete) if v.frete is not None else None, "observacao": v.observacao,
        })
    return linhas


def viagem_criada(db: Session, id_: int) -> dict | None:
    linhas = _viagens_criadas(db, Filtros(), id_=id_)
    return linhas[0] if linhas else None


def nomes_das_viagens(db: Session, chaves: set[str]) -> dict[str, str]:
    """viagem_chave dos CT-e -> nome da viagem para mostrar."""
    ids = [int(k[1:]) for k in chaves if k.startswith("M")]
    numeros = dict(db.execute(select(Mdfe.id, Mdfe.numero).where(Mdfe.id.in_(ids))).all()) if ids else {}
    return {k: f"MDF-e {numeros.get(int(k[1:]))}" if k[0] == "M" else
            f"Viagem manual {k[1:]}" if k[0] == "V" else f"Romaneio {k[1:]}" for k in chaves}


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
        "fonte_veiculo_xml": c.fonte_veiculo_xml, "romaneio": c.romaneio, "viagem_chave": c.viagem_chave,
        "status_sefaz": c.status_sefaz, "arquivo_nome": c.arquivo_nome,
    }


def ctes(db: Session, f: Filtros, situacao: str | None = "valido", busca: str | None = None, mdfe_id: int | None = None,
         sem_viagem: bool = False, fora_de: str | None = None):
    """sem_viagem: só os que não estão em viagem nenhuma; fora_de: esconde os que já estão nesta viagem_chave."""
    q = f.aplicar(select(Cte))
    if situacao:
        q = q.where(Cte.situacao == situacao)
    if mdfe_id is not None:
        q = q.where(Cte.mdfe_id == mdfe_id)
    if sem_viagem:
        q = q.where(Cte.viagem_chave.is_(None))
    if fora_de:
        q = q.where(or_(Cte.viagem_chave.is_(None), Cte.viagem_chave != fora_de))
    if busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Cte.numero.ilike(t), Cte.chave.ilike(t), Cte.tomador_nome.ilike(t), Cte.placa.ilike(t),
                        Cte.romaneio.ilike(t),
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
    rotas = db.scalars(select(Cte.rota).where(valido, Cte.rota.is_not(None)).distinct().order_by(Cte.rota)).all()
    ufs_o = db.scalars(select(Cte.uf_inicio).where(valido, Cte.uf_inicio.is_not(None)).distinct().order_by(Cte.uf_inicio)).all()
    ufs_d = db.scalars(select(Cte.uf_fim).where(valido, Cte.uf_fim.is_not(None)).distinct().order_by(Cte.uf_fim)).all()
    emitentes = db.execute(select(Cte.emitente_cnpj, func.max(Cte.emitente_nome)).where(Cte.emitente_cnpj.is_not(None))
                           .group_by(Cte.emitente_cnpj)).all()
    dmin, dmax = db.execute(select(func.min(Cte.emissao), func.max(Cte.emissao))).one()
    return {
        "placas": [p for p, _ in placas],
        "motoristas": sorted([{"chave": k, "nome": n or k} for k, n in motoristas], key=lambda x: x["nome"]),
        "tomadores": sorted([{"chave": k, "nome": n or k} for k, n in tomadores], key=lambda x: x["nome"]),
        "rotas": rotas,
        "rotas_manuais": sorted({rotulo_rota(*r) for r in db.execute(select(
            ViagemManual.mun_inicio, ViagemManual.uf_inicio, ViagemManual.mun_fim, ViagemManual.uf_fim).distinct())}),
        "ufs_origem": ufs_o, "ufs_destino": ufs_d,
        "emitentes": [{"chave": k, "nome": n or k} for k, n in emitentes],
        "periodo": {"inicio": dmin.date().isoformat() if dmin else None, "fim": dmax.date().isoformat() if dmax else None},
    }


def valor(v) -> Decimal:
    return Decimal(str(v or 0))
