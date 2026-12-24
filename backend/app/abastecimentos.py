"""Lançamento de abastecimentos e dos km de cada viagem. As contas ficam em consumo.py.

Todas as conferências são feitas aqui, e não na tela, para valerem também para outras telas que venham a lançar
(por exemplo, uma para o próprio motorista).
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .analise import Filtros
from .autenticacao import get_db
from .cadastros import chaves_dos_motoristas, referencia_da_viagem
from .consumo import COMBUSTIVEIS, DO_MOTOR, Consumo
from .models import Abastecimento, KmViagem, Motorista, Veiculo

router = APIRouter(prefix="/api")

MAX_KM = 9_999_999
MAX_LITROS = 5_000
MAX_PRECO = 100
MAX_KM_VIAGEM = 30_000
UFS = set("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())


class AbastecimentoEntrada(BaseModel):
    veiculo_id: int
    motorista_id: int | None = None
    data: date
    km: int | None = None  # obrigatório para o diesel do motor
    combustivel: str = "diesel_s10"
    litros: Decimal
    preco_litro: Decimal  # o valor total é calculado aqui: litros × preço
    tanque_cheio: bool = True
    falta_anterior: bool = False
    posto: str | None = None
    cidade: str | None = None
    uf: str | None = None
    documento: str | None = None
    observacao: str | None = None


def _texto(valor: str | None, limite: int) -> str | None:
    return " ".join((valor or "").split())[:limite] or None


def _arredondar(valor: Decimal, casas: int) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-casas), ROUND_HALF_UP)


def _validar(db: Session, d: AbastecimentoEntrada, atual: Abastecimento | None = None) -> dict:
    v = db.get(Veiculo, d.veiculo_id)
    if not v:
        raise HTTPException(400, "Escolha uma placa do cadastro.")
    if v.tipo != "tracao":
        raise HTTPException(400, f"A placa {v.placa} é um reboque. Lance na placa do caminhão.")
    if not v.ativo and (atual is None or atual.veiculo_id != v.id):
        raise HTTPException(400, f"A placa {v.placa} está desativada no cadastro.")
    if d.motorista_id is not None:
        m = db.get(Motorista, d.motorista_id)
        if not m:
            raise HTTPException(400, "Motorista não encontrado no cadastro.")
        if not m.ativo and (atual is None or atual.motorista_id != m.id):
            raise HTTPException(400, f"{m.nome} está desativado(a) no cadastro.")
    if d.combustivel not in COMBUSTIVEIS:
        raise HTTPException(400, "Combustível inválido.")
    if not date(2000, 1, 1) <= d.data <= date.today() + timedelta(days=1):  # 1 dia: fuso do servidor
        raise HTTPException(400, "Confira a data: ela não pode ser futura.")
    motor = d.combustivel in DO_MOTOR
    if motor and d.km is None:
        raise HTTPException(400, "Informe o km do hodômetro: sem ele não há média.")
    if d.km is not None and not 0 <= d.km <= MAX_KM:
        raise HTTPException(400, "Confira o km do hodômetro.")
    # confere a faixa antes de arredondar: quantize falha com números absurdamente grandes
    if not 0 < d.litros <= MAX_LITROS or not (litros := _arredondar(d.litros, 3)):
        raise HTTPException(400, f"Confira os litros: use um valor entre 0 e {MAX_LITROS}.")
    if not 0 < d.preco_litro <= MAX_PRECO or not (preco := _arredondar(d.preco_litro, 4)):
        raise HTTPException(400, f"Confira o preço por litro: use um valor entre 0 e {MAX_PRECO} reais.")
    valor = _arredondar(litros * preco, 2)
    if not valor:
        raise HTTPException(400, "Confira os litros e o preço: o valor total deu zero.")
    uf = (d.uf or "").strip().upper() or None
    if uf and uf not in UFS:
        raise HTTPException(400, "UF inválida.")
    campos = dict(veiculo_id=v.id, motorista_id=d.motorista_id, data=d.data, km=d.km, combustivel=d.combustivel,
                  litros=litros, preco_litro=preco, valor_total=valor, tanque_cheio=motor and d.tanque_cheio,
                  falta_anterior=motor and d.falta_anterior, posto=_texto(d.posto, 120), cidade=_texto(d.cidade, 100),
                  uf=uf, documento=_texto(d.documento, 60), observacao=_texto(d.observacao, 255))
    iguais = db.scalars(select(Abastecimento).where(
        Abastecimento.veiculo_id == v.id, Abastecimento.data == d.data, Abastecimento.combustivel == d.combustivel))
    for a in iguais:
        if a is not atual and (a.km, a.litros, a.valor_total, a.documento) == (d.km, litros, valor, campos["documento"]):
            raise HTTPException(409, f"Este abastecimento já foi lançado para a placa {v.placa}.")
    return campos


@router.get("/abastecimentos")
def listar(inicio: date | None = None, fim: date | None = None, placa: str | None = None, motorista: str | None = None,
           so_alertas: bool = False, limite: int = Query(50, ge=1, le=1000), inicio_pag: int = Query(0, ge=0),
           db: Session = Depends(get_db)):
    c = Consumo(db)
    itens, intervalos = c.filtrar(Filtros(inicio, fim, placa or None, motorista or None))
    com_alerta = [a for a in itens if c.alertas.get(a.id)]
    lista = com_alerta if so_alertas else itens
    datas = [a.data for a in c.lista]
    chaves = chaves_dos_motoristas(db)
    usados = {a.motorista_id for a in c.lista if a.motorista_id}
    return {
        "total": len(lista), "itens": [c.json(a) for a in lista[inicio_pag:inicio_pag + limite]],
        "resumo": {**c.totais(itens, intervalos), "com_alerta": len(com_alerta)},
        "por_mes": c.por_mes(itens, intervalos), "por_placa": c.por_placa(itens, intervalos),
        "ultimos": c.ultimos(),
        "opcoes": {
            "placas": sorted({c.veiculos[a.veiculo_id].placa for a in c.lista}),
            "motoristas": sorted(({"chave": chaves[i], "nome": c.motoristas[i].nome} for i in usados), key=lambda m: m["nome"]),
            "postos": sorted({a.posto for a in c.lista if a.posto}),
            "periodo": {"inicio": min(datas).isoformat() if datas else None, "fim": max(datas).isoformat() if datas else None},
        },
    }


@router.post("/abastecimentos", status_code=201)
def criar(dados: AbastecimentoEntrada, db: Session = Depends(get_db)):
    a = Abastecimento(**_validar(db, dados))
    db.add(a)
    db.commit()
    return Consumo(db).json(a)


def _obter(db: Session, id_: int) -> Abastecimento:
    a = db.get(Abastecimento, id_)
    if not a:
        raise HTTPException(404, "Abastecimento não encontrado.")
    return a


@router.put("/abastecimentos/{abastecimento_id}")
def editar(abastecimento_id: int, dados: AbastecimentoEntrada, db: Session = Depends(get_db)):
    a = _obter(db, abastecimento_id)
    for k, v in _validar(db, dados, a).items():
        setattr(a, k, v)
    db.commit()
    return Consumo(db).json(a)


@router.delete("/abastecimentos/{abastecimento_id}")
def excluir(abastecimento_id: int, db: Session = Depends(get_db)):
    db.delete(_obter(db, abastecimento_id))
    db.commit()
    return {"ok": True}


# ---------- km da viagem ----------

class KmEntrada(BaseModel):
    km_saida: int
    km_chegada: int | None = None  # viagem ainda em andamento


@router.put("/viagens/{ref}/km")
def informar_km(ref: str, dados: KmEntrada, db: Session = Depends(get_db)):
    tipo, referencia = referencia_da_viagem(db, ref)
    k0, k1 = dados.km_saida, dados.km_chegada
    if not 0 <= k0 <= MAX_KM or (k1 is not None and not 0 <= k1 <= MAX_KM):
        raise HTTPException(400, "Confira os km do hodômetro.")
    if k1 is not None and k1 <= k0:
        raise HTTPException(400, "O km de chegada precisa ser maior que o de saída.")
    if k1 is not None and k1 - k0 > MAX_KM_VIAGEM:
        raise HTTPException(400, f"A viagem ficaria com {k1 - k0} km. Confira os números.")
    k = db.scalar(select(KmViagem).where(KmViagem.tipo == tipo, KmViagem.referencia == referencia))
    if k is None:
        k = KmViagem(tipo=tipo, referencia=referencia)
        db.add(k)
    k.km_saida, k.km_chegada = k0, k1
    db.commit()
    return {"ok": True}


@router.delete("/viagens/{ref}/km")
def remover_km(ref: str, db: Session = Depends(get_db)):
    tipo, referencia = referencia_da_viagem(db, ref)
    k = db.scalar(select(KmViagem).where(KmViagem.tipo == tipo, KmViagem.referencia == referencia))
    if k:
        db.delete(k)
        db.commit()
    return {"ok": True}
