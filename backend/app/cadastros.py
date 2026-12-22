"""Cadastro de motoristas e placas, e atribuição manual deles às viagens.

A atribuição fica na tabela atribuicoes e é aplicada pelo vínculo (vinculo.py) sobre o que veio dos XMLs, por isso
continua valendo depois de reimportar. A viagem é guardada pela chave do MDF-e ou pelo número do romaneio.
"""

import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .autenticacao import get_db
from .models import Atribuicao, Cte, Evento, Mdfe, Motorista, Veiculo
from .validacao import apenas_alfanum, cpf_valido
from .vinculo import AUTORIZADO, EVENTO_OK, INCLUSAO_CONDUTOR, vincular

router = APIRouter(prefix="/api")

RE_PLACA = re.compile(r"[A-Z]{3}\d[A-Z0-9]\d{2}")  # antiga (ABC1234) e Mercosul (ABC1D23)
TIPOS_VEICULO = {"tracao", "reboque"}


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
    return dict(db.execute(select(coluna, func.count()).where(coluna.is_not(None)).group_by(coluna)).all())


def motorista_json(m: Motorista, viagens: int = 0) -> dict:
    return {"id": m.id, "nome": m.nome, "cpf": m.cpf, "ativo": m.ativo, "viagens": viagens}


def veiculo_json(v: Veiculo, viagens: int = 0) -> dict:
    return {"id": v.id, "placa": v.placa, "tipo": v.tipo, "descricao": v.descricao, "ativo": v.ativo, "viagens": viagens}


@router.get("/motoristas")
def listar_motoristas(db: Session = Depends(get_db)):
    uso = _uso(db, Atribuicao.motorista_id)
    lista = db.scalars(select(Motorista)).all()
    return [motorista_json(m, uso.get(m.id, 0)) for m in sorted(lista, key=lambda m: _nome_chave(m.nome))]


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
    return motorista_json(m)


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
    return motorista_json(m, _uso(db, Atribuicao.motorista_id).get(m.id, 0))


@router.delete("/motoristas/{motorista_id}")
def excluir_motorista(motorista_id: int, db: Session = Depends(get_db)):
    m = db.get(Motorista, motorista_id)
    if not m:
        raise HTTPException(404, "Motorista não encontrado.")
    n = _uso(db, Atribuicao.motorista_id).get(m.id, 0)
    if n:
        raise HTTPException(409, f"Este motorista está atribuído a {n} viagem(ns). Desative-o em vez de excluir, "
                                 "ou remova as atribuições antes.")
    db.delete(m)
    db.commit()
    vincular(db)
    return {"ok": True}


# ---------- placas ----------

class VeiculoEntrada(BaseModel):
    placa: str
    tipo: str = "tracao"
    descricao: str | None = None
    ativo: bool = True


def _validar_veiculo(db: Session, dados: VeiculoEntrada, ignorar_id: int | None = None) -> tuple[str, str, str | None]:
    placa = limpar_placa(dados.placa)
    if dados.tipo not in TIPOS_VEICULO:
        raise HTTPException(400, "Tipo inválido. Use tracao ou reboque.")
    existente = db.scalar(select(Veiculo).where(Veiculo.placa == placa))
    if existente and existente.id != ignorar_id:
        raise HTTPException(409, "Esta placa já está cadastrada.")
    descricao = " ".join((dados.descricao or "").split())[:120] or None
    return placa, dados.tipo, descricao


@router.get("/veiculos")
def listar_veiculos(db: Session = Depends(get_db)):
    uso = _uso(db, Atribuicao.veiculo_id)
    return [veiculo_json(v, uso.get(v.id, 0)) for v in db.scalars(select(Veiculo).order_by(Veiculo.placa))]


@router.post("/veiculos", status_code=201)
def criar_veiculo(dados: VeiculoEntrada, db: Session = Depends(get_db)):
    placa, tipo, descricao = _validar_veiculo(db, dados)
    v = Veiculo(placa=placa, tipo=tipo, descricao=descricao, ativo=dados.ativo)
    db.add(v)
    db.commit()
    return veiculo_json(v)


@router.put("/veiculos/{veiculo_id}")
def editar_veiculo(veiculo_id: int, dados: VeiculoEntrada, db: Session = Depends(get_db)):
    v = db.get(Veiculo, veiculo_id)
    if not v:
        raise HTTPException(404, "Placa não encontrada.")
    v.placa, v.tipo, v.descricao = _validar_veiculo(db, dados, ignorar_id=v.id)
    v.ativo = dados.ativo
    db.commit()
    vincular(db)
    return veiculo_json(v, _uso(db, Atribuicao.veiculo_id).get(v.id, 0))


@router.delete("/veiculos/{veiculo_id}")
def excluir_veiculo(veiculo_id: int, db: Session = Depends(get_db)):
    v = db.get(Veiculo, veiculo_id)
    if not v:
        raise HTTPException(404, "Placa não encontrada.")
    n = _uso(db, Atribuicao.veiculo_id).get(v.id, 0)
    if n:
        raise HTTPException(409, f"Esta placa está atribuída a {n} viagem(ns). Desative-a em vez de excluir, "
                                 "ou remova as atribuições antes.")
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
    """ "M<id>" -> ("mdfe", chave do MDF-e); "R<romaneio>" -> ("romaneio", romaneio). 404 se a viagem não existe."""
    if ref.startswith("R"):
        romaneio = ref[1:]
        existe = db.scalar(select(Cte.id).where(Cte.mdfe_id.is_(None), Cte.romaneio == romaneio).limit(1))
        if not romaneio or existe is None:
            raise HTTPException(404, "Viagem não encontrada.")
        return "romaneio", romaneio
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
    return {
        "veiculo": veiculo_json(v) if v else None, "motorista": motorista_json(m) if m else None,
        "observacao": a.observacao,
        "atualizado_em": a.atualizado_em.isoformat() if a.atualizado_em else None,
    }


class AtribuicaoEntrada(BaseModel):
    veiculo_id: int | None = None
    motorista_id: int | None = None
    observacao: str | None = None


@router.put("/viagens/{ref}/atribuicao")
def atribuir(ref: str, dados: AtribuicaoEntrada, db: Session = Depends(get_db)):
    tipo, referencia = referencia_da_viagem(db, ref)
    if dados.veiculo_id is None and dados.motorista_id is None:
        raise HTTPException(400, "Escolha uma placa, um motorista ou os dois.")
    a = db.scalar(select(Atribuicao).where(Atribuicao.tipo == tipo, Atribuicao.referencia == referencia))
    for campo, modelo, rotulo in (("veiculo_id", Veiculo, "Placa"), ("motorista_id", Motorista, "Motorista")):
        novo = getattr(dados, campo)
        if novo is None:
            continue
        obj = db.get(modelo, novo)
        if not obj:
            raise HTTPException(400, f"{rotulo} não encontrado(a) no cadastro.")
        if not obj.ativo and (a is None or getattr(a, campo) != novo):
            raise HTTPException(400, f"{rotulo} desativado(a) no cadastro. Ative antes de atribuir.")
    if a is None:
        a = Atribuicao(tipo=tipo, referencia=referencia)
        db.add(a)
    a.veiculo_id, a.motorista_id = dados.veiculo_id, dados.motorista_id
    a.observacao = " ".join((dados.observacao or "").split())[:255] or None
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
