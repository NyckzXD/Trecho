"""Cadastro de motoristas e placas, e atribuição manual deles às viagens.

A atribuição fica na tabela atribuicoes e é aplicada pelo vínculo (vinculo.py) sobre o que veio dos XMLs, por isso
continua valendo depois de reimportar. A viagem é guardada pela chave do MDF-e, pelo número do romaneio ou, se foi
criada à mão, pelo id.
"""

import re
import unicodedata
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .autenticacao import get_db
from .models import Abastecimento, Atribuicao, Cte, Evento, Mdfe, Motorista, Veiculo, ViagemManual
from .validacao import apenas_alfanum, cpf_valido
from .vinculo import AUTORIZADO, EVENTO_OK, INCLUSAO_CONDUTOR, atribuicoes, vincular

router = APIRouter(prefix="/api")

RE_PLACA = re.compile(r"[A-Z]{3}\d[A-Z0-9]\d{2}")  # antiga (ABC1234) e Mercosul (ABC1D23)
TIPOS_VEICULO = {"tracao", "reboque"}
MAX_REBOQUES = 4  # bitrem, rodotrem e afins
MAX_TANQUE = 3000  # litros


def _nome_chave(nome: str) -> str:
    texto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().upper()
    return " ".join(texto.split())


def _limpar_nome(nome: str | None) -> str:
    nome = " ".join((nome or "").split())
    if not nome:
        raise HTTPException(400, "Informe o nome do motorista.")
    if len(nome) > 255:
        raise HTTPException(400, "Nome longo demais (até 255 caracteres).")
    return nome


def _limpar_cpf(cpf: str | None) -> str | None:
    cpf = apenas_alfanum(cpf)
    if not cpf:
        return None
    if not cpf_valido(cpf):
        raise HTTPException(400, "CPF inválido. Confira os 11 números.")
    return cpf


def limpar_placa(placa: str | None) -> str:
    p = apenas_alfanum(placa)
    if not RE_PLACA.fullmatch(p):
        raise HTTPException(400, "Placa inválida. Use o formato ABC1234 ou ABC1D23.")
    return p


# ---------- motoristas ----------

class MotoristaEntrada(BaseModel):
    nome: str
    cpf: str | None = None
    ativo: bool = True


def _uso(db: Session, coluna) -> dict[int, int]:
    """Em quantas viagens cada cadastro está atribuído à mão. É o que impede excluir."""
    return dict(db.execute(select(coluna, func.count()).where(coluna.is_not(None)).group_by(coluna)).all())


def _uso_veiculos(db: Session) -> dict[int, int]:
    """Em quantas viagens cada placa está atribuída à mão, como tração ou como reboque."""
    uso = _uso(db, Atribuicao.veiculo_id)
    for ids in db.scalars(select(Atribuicao.reboque_ids)):
        for i in set(ids or []):
            uso[i] = uso.get(i, 0) + 1
    return uso


def _viagens_motoristas(db: Session) -> tuple[dict[int, int], dict[int, str]]:
    """Em quantas viagens cada motorista está, pelos documentos ou à mão (a atribuição manual substitui o documento),
    e a chave que o filtro de motorista usa para achá-las (a de Cte.motorista_chave).

    Viagem: MDF-e autorizado, criada à mão ou romaneio com CT-e válido, como na tela Viagens.
    """
    por_cpf: dict[str, int] = {}
    por_nome: dict[str, int] = {}  # para quem vem sem CPF: prefere o cadastro com CPF, como o vínculo
    sem_cpf: dict[str, int] = {}
    for m in sorted(db.scalars(select(Motorista)), key=lambda m: (m.cpf is None, m.id)):
        por_nome.setdefault(_nome_chave(m.nome), m.id)
        if m.cpf:
            por_cpf[m.cpf] = m.id
        else:
            sem_cpf.setdefault(_nome_chave(m.nome), m.id)

    def achar(nome: str | None, cpf: str | None) -> int | None:
        if cpf in por_cpf:
            return por_cpf[cpf]
        return (sem_cpf if cpf else por_nome).get(_nome_chave(nome or ""))

    manuais = {(a.tipo, a.referencia): a.motorista_id
               for a in db.scalars(select(Atribuicao).where(Atribuicao.motorista_id.is_not(None)))}
    viagens: set[tuple[int | None, str]] = set()
    com_manual: dict[str, int | None] = {}
    chaves: dict[int | None, Counter] = {}
    for id_, chave, nome, cpf in db.execute(select(Mdfe.id, Mdfe.chave, Mdfe.motorista_nome, Mdfe.motorista_cpf)
                                            .where(Mdfe.situacao == "autorizado")):
        manual = manuais.get(("mdfe", chave))
        if manual:
            com_manual[f"M{id_}"] = manual
        dono = manual or achar(nome, cpf)
        viagens.add((dono, f"M{id_}"))
        if cpf:
            chaves.setdefault(dono, Counter())[cpf] += 1
    for id_ in db.scalars(select(ViagemManual.id)):
        com_manual[f"V{id_}"] = manual = manuais.get(("manual", str(id_)))
        viagens.add((manual, f"V{id_}"))
    # os CT-e trazem o motorista dos romaneios e o das viagens em que o MDF-e não informa condutor
    for viagem, romaneio, nome, chave in db.execute(
            select(Cte.viagem_chave, Cte.romaneio, Cte.motorista_nome, Cte.motorista_chave)
            .where(Cte.situacao == "valido", Cte.viagem_chave.is_not(None)).distinct()):
        manual = manuais.get(("romaneio", romaneio)) if viagem.startswith("R") else com_manual.get(viagem)
        cpf = chave if chave != _nome_chave(nome or "") else None
        dono = manual or achar(nome, cpf)
        viagens.add((dono, viagem))
        if chave:
            chaves.setdefault(dono, Counter())[chave] += 1
    return (Counter(i for i, _ in viagens if i is not None),
            {i: c.most_common(1)[0][0] for i, c in chaves.items() if i is not None})


def chaves_dos_motoristas(db: Session) -> dict[int, str]:
    """Motorista do cadastro -> valor do filtro de motorista (o CPF ou, sem ele, o nome normalizado)."""
    chaves = _viagens_motoristas(db)[1]
    return {m.id: m.cpf or chaves.get(m.id) or _nome_chave(m.nome) for m in db.scalars(select(Motorista))}


def _impedir_com_abastecimentos(db: Session, coluna, id_: int, oque: str) -> None:
    n = db.scalar(select(func.count()).where(coluna == id_))
    if n:
        raise HTTPException(409, f"{oque} tem {n} abastecimento(s) lançado(s). Desative em vez de excluir.")


def _viagens_veiculos(db: Session) -> dict[str, int]:
    """Placa -> em quantas viagens ela está, como tração ou reboque, pelos documentos ou à mão."""
    viagens: set[tuple[str, str]] = set()
    for id_, placa, placa_xml, reboques, reboques_xml in db.execute(
            select(Mdfe.id, Mdfe.placa_viagem, Mdfe.placa, Mdfe.reboques_viagem, Mdfe.reboques)
            .where(Mdfe.situacao == "autorizado")):
        for p in [placa or placa_xml, *((reboques if reboques is not None else reboques_xml) or [])]:
            viagens.add((apenas_alfanum(p), f"M{id_}"))
    manuais = atribuicoes(db)
    for romaneio, placa in db.execute(
            select(Cte.romaneio, Cte.placa)
            .where(Cte.situacao == "valido", Cte.viagem_chave.startswith("R")).distinct()):
        for p in [placa, *manuais.get(("romaneio", romaneio), (None, [], None))[1]]:
            viagens.add((apenas_alfanum(p), f"R{romaneio}"))
    for id_ in db.scalars(select(ViagemManual.id)):
        placa, reboques, _ = manuais.get(("manual", str(id_)), (None, [], None))
        viagens.update((p, f"V{id_}") for p in [placa, *reboques] if p)
    for viagem, placa in db.execute(select(Cte.viagem_chave, Cte.placa).where(
            Cte.situacao == "valido", Cte.viagem_chave.startswith("V"), Cte.placa.is_not(None)).distinct()):
        viagens.add((apenas_alfanum(placa), viagem))
    return Counter(p for p, _ in viagens if p)


def motorista_json(m: Motorista, viagens: int = 0, manuais: int = 0, chave: str | None = None) -> dict:
    """viagens: total (documentos e à mão); viagens_manuais: só as atribuídas à mão; chave: valor do filtro de motorista."""
    return {"id": m.id, "nome": m.nome, "cpf": m.cpf, "chave": m.cpf or chave or _nome_chave(m.nome), "ativo": m.ativo,
            "viagens": viagens, "viagens_manuais": manuais}


def _motorista_com_uso(db: Session, m: Motorista) -> dict:
    viagens, chaves = _viagens_motoristas(db)
    return motorista_json(m, viagens.get(m.id, 0), _uso(db, Atribuicao.motorista_id).get(m.id, 0), chaves.get(m.id))


def veiculo_json(v: Veiculo, viagens: int = 0, manuais: int = 0) -> dict:
    return {"id": v.id, "placa": v.placa, "tipo": v.tipo, "descricao": v.descricao,
            "capacidade_tanque": v.capacidade_tanque, "ativo": v.ativo,
            "viagens": viagens, "viagens_manuais": manuais}


@router.get("/motoristas")
def listar_motoristas(db: Session = Depends(get_db)):
    (viagens, chaves), uso = _viagens_motoristas(db), _uso(db, Atribuicao.motorista_id)
    lista = db.scalars(select(Motorista)).all()
    return [motorista_json(m, viagens.get(m.id, 0), uso.get(m.id, 0), chaves.get(m.id))
            for m in sorted(lista, key=lambda m: _nome_chave(m.nome))]


def _conferir_motorista(db: Session, nome: str, cpf: str | None, ignorar_id: int | None = None) -> None:
    outros = [m for m in db.scalars(select(Motorista)) if m.id != ignorar_id]
    if cpf and any(m.cpf == cpf for m in outros):
        raise HTTPException(409, "Já existe um motorista com este CPF.")
    if not cpf and any(_nome_chave(m.nome) == _nome_chave(nome) for m in outros):
        raise HTTPException(409, "Já existe um motorista com este nome. Informe o CPF para diferenciar.")


@router.post("/motoristas", status_code=201)
def criar_motorista(dados: MotoristaEntrada, db: Session = Depends(get_db)):
    nome, cpf = _limpar_nome(dados.nome), _limpar_cpf(dados.cpf)
    _conferir_motorista(db, nome, cpf)
    m = Motorista(nome=nome, cpf=cpf, ativo=dados.ativo)
    db.add(m)
    db.commit()
    vincular(db)  # o CPF cadastrado pode unificar motoristas que vêm só com o nome nos CT-e
    return _motorista_com_uso(db, m)


@router.put("/motoristas/{motorista_id}")
def editar_motorista(motorista_id: int, dados: MotoristaEntrada, db: Session = Depends(get_db)):
    m = db.get(Motorista, motorista_id)
    if not m:
        raise HTTPException(404, "Motorista não encontrado.")
    nome, cpf = _limpar_nome(dados.nome), _limpar_cpf(dados.cpf)
    _conferir_motorista(db, nome, cpf, ignorar_id=m.id)
    m.nome, m.cpf, m.ativo = nome, cpf, dados.ativo
    db.commit()
    vincular(db)
    return _motorista_com_uso(db, m)


@router.delete("/motoristas/{motorista_id}")
def excluir_motorista(motorista_id: int, db: Session = Depends(get_db)):
    m = db.get(Motorista, motorista_id)
    if not m:
        raise HTTPException(404, "Motorista não encontrado.")
    n = _uso(db, Atribuicao.motorista_id).get(m.id, 0)
    if n:
        raise HTTPException(409, f"Este motorista está atribuído à mão a {n} viagem(ns). Desative-o em vez de excluir, "
                                 "ou remova as atribuições antes.")
    _impedir_com_abastecimentos(db, Abastecimento.motorista_id, m.id, "Este motorista")
    db.delete(m)
    db.commit()
    vincular(db)
    return {"ok": True}


# ---------- placas ----------

class VeiculoEntrada(BaseModel):
    placa: str
    tipo: str = "tracao"
    descricao: str | None = None
    capacidade_tanque: int | None = None  # litros; quem não manda o campo não apaga o que está guardado
    ativo: bool = True


def _validar_veiculo(db: Session, dados: VeiculoEntrada, ignorar_id: int | None = None) -> tuple[str, str, str | None]:
    placa = limpar_placa(dados.placa)
    if dados.tipo not in TIPOS_VEICULO:
        raise HTTPException(400, "Tipo inválido. Use tracao ou reboque.")
    existente = db.scalar(select(Veiculo).where(Veiculo.placa == placa))
    if existente and existente.id != ignorar_id:
        raise HTTPException(409, "Esta placa já está cadastrada.")
    if dados.capacidade_tanque is not None and not 0 < dados.capacidade_tanque <= MAX_TANQUE:
        raise HTTPException(400, f"Confira a capacidade do tanque: use um valor entre 1 e {MAX_TANQUE} litros.")
    descricao = " ".join((dados.descricao or "").split())[:120] or None
    return placa, dados.tipo, descricao


@router.get("/veiculos")
def listar_veiculos(db: Session = Depends(get_db)):
    viagens, uso = _viagens_veiculos(db), _uso_veiculos(db)
    return [veiculo_json(v, viagens.get(v.placa, 0), uso.get(v.id, 0))
            for v in db.scalars(select(Veiculo).order_by(Veiculo.placa))]


@router.post("/veiculos", status_code=201)
def criar_veiculo(dados: VeiculoEntrada, db: Session = Depends(get_db)):
    placa, tipo, descricao = _validar_veiculo(db, dados)
    v = Veiculo(placa=placa, tipo=tipo, descricao=descricao, capacidade_tanque=dados.capacidade_tanque,
                ativo=dados.ativo)
    db.add(v)
    db.commit()
    return veiculo_json(v, _viagens_veiculos(db).get(v.placa, 0))


@router.put("/veiculos/{veiculo_id}")
def editar_veiculo(veiculo_id: int, dados: VeiculoEntrada, db: Session = Depends(get_db)):
    v = db.get(Veiculo, veiculo_id)
    if not v:
        raise HTTPException(404, "Placa não encontrada.")
    placa, tipo, descricao = _validar_veiculo(db, dados, ignorar_id=v.id)
    if tipo != v.tipo and _uso_veiculos(db).get(v.id):
        raise HTTPException(409, "Esta placa está atribuída à mão a viagens: não dá para trocar entre tração e reboque. "
                                 "Remova as atribuições antes.")
    if tipo != v.tipo and db.scalar(select(func.count()).where(Abastecimento.veiculo_id == v.id)):
        raise HTTPException(409, "Esta placa tem abastecimentos lançados e por isso precisa continuar como tração.")
    v.placa, v.tipo, v.descricao = placa, tipo, descricao
    if "capacidade_tanque" in dados.model_fields_set:
        v.capacidade_tanque = dados.capacidade_tanque
    v.ativo = dados.ativo
    db.commit()
    vincular(db)
    return veiculo_json(v, _viagens_veiculos(db).get(v.placa, 0), _uso_veiculos(db).get(v.id, 0))


@router.delete("/veiculos/{veiculo_id}")
def excluir_veiculo(veiculo_id: int, db: Session = Depends(get_db)):
    v = db.get(Veiculo, veiculo_id)
    if not v:
        raise HTTPException(404, "Placa não encontrada.")
    n = _uso_veiculos(db).get(v.id, 0)
    if n:
        raise HTTPException(409, f"Esta placa está atribuída à mão a {n} viagem(ns). Desative-a em vez de excluir, "
                                 "ou remova as atribuições antes.")
    _impedir_com_abastecimentos(db, Abastecimento.veiculo_id, v.id, "Esta placa")
    db.delete(v)
    db.commit()
    return {"ok": True}


# ---------- trazer dos documentos ----------

@router.post("/cadastros/trazer-dos-documentos")
def trazer_dos_documentos(db: Session = Depends(get_db)):
    """Cadastra as placas e os motoristas que aparecem nos XMLs importados e ainda não estão no cadastro."""
    pessoas: list[tuple[str, str | None]] = []
    for m in db.scalars(select(Mdfe).where(Mdfe.status_sefaz.in_(AUTORIZADO))):
        pessoas += [(c.get("nome"), c.get("cpf")) for c in m.condutores or []]
    for e in db.scalars(select(Evento).where(Evento.tipo_evento == INCLUSAO_CONDUTOR)):
        if e.status_sefaz in EVENTO_OK:
            pessoas.append((e.detalhes.get("nome"), e.detalhes.get("cpf")))
    pessoas += db.execute(select(Cte.motorista_nome_xml, Cte.motorista_cpf_xml)
                          .where(Cte.motorista_nome_xml.is_not(None)).distinct()).all()

    cpfs = {m.cpf for m in db.scalars(select(Motorista)) if m.cpf}
    nomes = {_nome_chave(m.nome) for m in db.scalars(select(Motorista))}
    # primeiro quem tem CPF; quem vem só com o nome entra se o nome ainda não apareceu
    pessoas = [(" ".join((n or "").split()), apenas_alfanum(c) if cpf_valido(c) else None) for n, c in pessoas if n]
    novos_mot = 0
    for nome, cpf in sorted(pessoas, key=lambda p: p[1] is None):
        chave = _nome_chave(nome)
        if (cpf and cpf in cpfs) or (not cpf and chave in nomes) or len(nome) > 255:
            continue
        db.add(Motorista(nome=nome, cpf=cpf))
        novos_mot += 1
        nomes.add(chave)
        if cpf:
            cpfs.add(cpf)

    placas: dict[str, str] = {}
    for m in db.scalars(select(Mdfe).where(Mdfe.status_sefaz.in_(AUTORIZADO))):
        for r in m.reboques or []:
            placas.setdefault(apenas_alfanum(r), "reboque")
        if m.placa:
            placas[apenas_alfanum(m.placa)] = "tracao"
    for p in db.scalars(select(Cte.placa_xml).where(Cte.placa_xml.is_not(None)).distinct()):
        placas.setdefault(apenas_alfanum(p), "tracao")
    existentes = set(db.scalars(select(Veiculo.placa)))
    novas = 0
    for placa, tipo in sorted(placas.items()):
        if placa not in existentes and RE_PLACA.fullmatch(placa):
            db.add(Veiculo(placa=placa, tipo=tipo))
            novas += 1
    db.commit()
    if novos_mot:
        vincular(db)
    return {"motoristas": novos_mot, "veiculos": novas}


# ---------- atribuição às viagens ----------

def referencia_da_viagem(db: Session, ref: str) -> tuple[str, str]:
    """ "M<id>" -> ("mdfe", chave do MDF-e); "R<romaneio>" -> ("romaneio", romaneio); "V<id>" -> ("manual", id).
    404 se a viagem não existe."""
    if ref.startswith("R"):
        romaneio = ref[1:]
        existe = db.scalar(select(Cte.id).where(Cte.viagem_chave == ref).limit(1))
        if not romaneio or existe is None:
            raise HTTPException(404, "Viagem não encontrada.")
        return "romaneio", romaneio
    if ref.startswith("V"):
        if not ref[1:].isdecimal() or not db.get(ViagemManual, int(ref[1:])):
            raise HTTPException(404, "Viagem não encontrada.")
        return "manual", str(int(ref[1:]))
    try:
        m = db.get(Mdfe, int(ref.removeprefix("M")))
    except ValueError:
        m = None
    if not m:
        raise HTTPException(404, "Viagem não encontrada.")
    return "mdfe", m.chave


def atribuicao_json(db: Session, tipo: str, referencia: str) -> dict | None:
    a = db.scalar(select(Atribuicao).where(Atribuicao.tipo == tipo, Atribuicao.referencia == referencia))
    if not a:
        return None
    v = db.get(Veiculo, a.veiculo_id) if a.veiculo_id else None
    m = db.get(Motorista, a.motorista_id) if a.motorista_id else None
    reboques = [r for r in (db.get(Veiculo, i) for i in a.reboque_ids or []) if r]
    return {
        "veiculo": veiculo_json(v) if v else None, "reboques": [veiculo_json(r) for r in reboques],
        "motorista": motorista_json(m) if m else None,
        "observacao": a.observacao,
        "atualizado_em": a.atualizado_em.isoformat() if a.atualizado_em else None,
    }


class AtribuicaoEntrada(BaseModel):
    veiculo_id: int | None = None  # tração
    reboque_ids: list[int] = []
    motorista_id: int | None = None
    observacao: str | None = None


def _sem_escolha(dados: AtribuicaoEntrada) -> bool:
    return dados.veiculo_id is None and not dados.reboque_ids and dados.motorista_id is None


def gravar_atribuicao(db: Session, tipo: str, referencia: str, dados: AtribuicaoEntrada) -> None:
    """Confere e guarda o conjunto e o motorista da viagem, sem commit. Sem nada escolhido, apaga o que havia."""
    if len(dados.reboque_ids) != len(set(dados.reboque_ids)):
        raise HTTPException(400, "O mesmo reboque foi escolhido duas vezes.")
    if len(dados.reboque_ids) > MAX_REBOQUES:
        raise HTTPException(400, f"No máximo {MAX_REBOQUES} reboques por viagem.")
    a = db.scalar(select(Atribuicao).where(Atribuicao.tipo == tipo, Atribuicao.referencia == referencia))
    ja_tinha = {a.veiculo_id, a.motorista_id, *(a.reboque_ids or [])} if a else set()

    def conferir(modelo, novo: int, rotulo: str):
        obj = db.get(modelo, novo)
        if not obj:
            raise HTTPException(400, f"{rotulo} não encontrado(a) no cadastro.")
        if not obj.ativo and novo not in ja_tinha:
            nome = getattr(obj, "placa", None) or getattr(obj, "nome", "")
            raise HTTPException(400, f"{rotulo} {nome} está desativado(a) no cadastro. Ative antes de atribuir.")
        return obj

    if dados.veiculo_id is not None and conferir(Veiculo, dados.veiculo_id, "Placa").tipo != "tracao":
        raise HTTPException(400, "A placa de tração precisa estar cadastrada como tração (cavalo/caminhão).")
    for i in dados.reboque_ids:
        r = conferir(Veiculo, i, "Reboque")
        if r.tipo != "reboque":
            raise HTTPException(400, f"A placa {r.placa} está cadastrada como tração; só reboques entram como reboque.")
    if dados.motorista_id is not None:
        conferir(Motorista, dados.motorista_id, "Motorista")
    if _sem_escolha(dados):
        if a:
            db.delete(a)
        return
    if a is None:
        a = Atribuicao(tipo=tipo, referencia=referencia)
        db.add(a)
    a.veiculo_id, a.motorista_id = dados.veiculo_id, dados.motorista_id
    a.reboque_ids = list(dados.reboque_ids)
    a.observacao = " ".join((dados.observacao or "").split())[:255] or None


@router.put("/viagens/{ref}/atribuicao")
def atribuir(ref: str, dados: AtribuicaoEntrada, db: Session = Depends(get_db)):
    tipo, referencia = referencia_da_viagem(db, ref)
    if _sem_escolha(dados):
        raise HTTPException(400, "Escolha uma placa, um motorista ou os dois.")
    gravar_atribuicao(db, tipo, referencia, dados)
    db.commit()
    vincular(db)
    return atribuicao_json(db, tipo, referencia)


@router.delete("/viagens/{ref}/atribuicao")
def remover_atribuicao(ref: str, db: Session = Depends(get_db)):
    tipo, referencia = referencia_da_viagem(db, ref)
    a = db.scalar(select(Atribuicao).where(Atribuicao.tipo == tipo, Atribuicao.referencia == referencia))
    if a:
        db.delete(a)
        db.commit()
        vincular(db)
    return {"ok": True}
