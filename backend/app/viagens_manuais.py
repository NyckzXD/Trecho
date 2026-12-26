"""Viagens criadas à mão e CT-e colocados à mão nas viagens.

Placa, reboques e motorista da viagem manual ficam na tabela atribuicoes (tipo "manual"), como nas outras viagens.
O CT-e é guardado pela chave de acesso, por isso continua na viagem ao excluir e importar de novo o mesmo XML.
"""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .autenticacao import get_db
from .cadastros import AtribuicaoEntrada, gravar_atribuicao, referencia_da_viagem
from .models import Atribuicao, Cte, CteViagem, KmViagem, Mdfe, ViagemManual
from .vinculo import vincular

router = APIRouter(prefix="/api")

UFS = set("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO EX".split())
MAX_FRETE = Decimal(10_000_000)


class ViagemEntrada(BaseModel):
    data: date
    mun_inicio: str
    uf_inicio: str
    mun_fim: str
    uf_fim: str
    frete: Decimal | None = None
    observacao: str | None = None
    veiculo_id: int | None = None
    reboque_ids: list[int] = []
    motorista_id: int | None = None


def _cidade(nome: str, uf: str, ponta: str) -> tuple[str, str]:
    nome, uf = " ".join(nome.split()), uf.strip().upper()
    if not nome or uf not in UFS:
        raise HTTPException(400, f"Informe a cidade e a UF de {ponta}.")
    if len(nome) > 100:
        raise HTTPException(400, f"Nome da cidade de {ponta} longo demais (até 100 caracteres).")
    return nome, uf


def _preencher(db: Session, v: ViagemManual, dados: ViagemEntrada) -> None:
    if not 2000 <= dados.data.year <= 2100:
        raise HTTPException(400, "Confira a data da viagem.")
    if dados.frete is not None and not 0 <= dados.frete <= MAX_FRETE:
        raise HTTPException(400, "Confira o valor do frete.")
    v.data, v.frete = dados.data, dados.frete
    v.mun_inicio, v.uf_inicio = _cidade(dados.mun_inicio, dados.uf_inicio, "origem")
    v.mun_fim, v.uf_fim = _cidade(dados.mun_fim, dados.uf_fim, "destino")
    v.observacao = " ".join((dados.observacao or "").split())[:255] or None
    db.add(v)
    db.flush()  # a viagem nova precisa do id
    gravar_atribuicao(db, "manual", str(v.id), AtribuicaoEntrada(
        veiculo_id=dados.veiculo_id, reboque_ids=dados.reboque_ids, motorista_id=dados.motorista_id))
    db.commit()
    vincular(db)


def _obter(db: Session, ref: str) -> ViagemManual:
    tipo, referencia = referencia_da_viagem(db, ref)
    if tipo != "manual":
        raise HTTPException(400, "Só as viagens criadas à mão podem ser editadas ou excluídas.")
    return db.get(ViagemManual, int(referencia))


@router.post("/viagens", status_code=201)
def criar_viagem(dados: ViagemEntrada, db: Session = Depends(get_db)):
    v = ViagemManual()
    _preencher(db, v, dados)
    return {"ref": f"V{v.id}"}


@router.put("/viagens/{ref}")
def editar_viagem(ref: str, dados: ViagemEntrada, db: Session = Depends(get_db)):
    v = _obter(db, ref)
    _preencher(db, v, dados)
    return {"ref": f"V{v.id}"}


@router.delete("/viagens/{ref}")
def excluir_viagem(ref: str, db: Session = Depends(get_db)):
    """Apaga a viagem criada à mão. Os CT-e dela continuam importados e voltam para onde os XMLs indicam."""
    v = _obter(db, ref)
    for modelo in (Atribuicao, KmViagem, CteViagem):
        db.execute(delete(modelo).where(modelo.tipo == "manual", modelo.referencia == str(v.id)))
    db.delete(v)
    db.commit()
    vincular(db)
    return {"ok": True}


# ---------- CT-e da viagem ----------

class CtesEntrada(BaseModel):
    chaves: list[str]


@router.put("/viagens/{ref}/ctes")
def colocar_ctes(ref: str, dados: CtesEntrada, db: Session = Depends(get_db)):
    """Coloca CT-e importados na viagem (tirando-os da viagem em que estiverem)."""
    tipo, referencia = referencia_da_viagem(db, ref)
    if tipo == "romaneio":
        raise HTTPException(400, "A viagem de romaneio é formada pelos próprios CT-e. "
                                 "Crie uma viagem à mão para agrupar outros.")
    if tipo == "mdfe" and db.scalar(select(Mdfe.situacao).where(Mdfe.chave == referencia)) != "autorizado":
        raise HTTPException(400, "Este MDF-e não está autorizado: a viagem não recebe CT-e.")
    chaves = set(dados.chaves)
    if not chaves:
        raise HTTPException(400, "Escolha ao menos um CT-e.")
    viagem_atual = dict(db.execute(select(Cte.chave, Cte.viagem_chave)).all())
    if chaves - viagem_atual.keys():
        raise HTTPException(400, "Há CT-e que não estão importados. Atualize a lista e tente de novo.")
    destino = f"V{referencia}" if tipo == "manual" else f"M{int(ref.removeprefix('M'))}"
    novos = {c for c in chaves if viagem_atual[c] != destino}
    vinculos = {x.chave_cte: x for x in db.scalars(select(CteViagem))}
    for chave in novos:
        x = vinculos.get(chave)
        if x is None:
            x = CteViagem(chave_cte=chave)
            db.add(x)
        x.tipo, x.referencia = tipo, referencia
    db.commit()
    vincular(db)
    return {"colocados": len(novos), "ja_estavam": len(chaves) - len(novos)}


@router.delete("/viagens/{ref}/ctes/{cte_id}")
def tirar_cte(ref: str, cte_id: int, db: Session = Depends(get_db)):
    """Desfaz a colocação à mão: o CT-e volta para onde os XMLs indicam (ou fica sem viagem)."""
    tipo, referencia = referencia_da_viagem(db, ref)
    c = db.get(Cte, cte_id)
    x = c and db.scalar(select(CteViagem).where(CteViagem.chave_cte == c.chave, CteViagem.tipo == tipo,
                                                CteViagem.referencia == referencia))
    if not x:
        raise HTTPException(404, "Este CT-e não foi colocado à mão nesta viagem.")
    db.delete(x)
    db.commit()
    vincular(db)
    return {"ok": True}
