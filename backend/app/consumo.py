"""Consumo da frota: média (km/L) e custo do diesel, por período, mês, placa e viagem.

A conta é por placa, com os abastecimentos do período: (último km - primeiro km) ÷ litros de diesel colocados
depois do primeiro. Os litros do primeiro repõem o que foi gasto antes dele: contam no total e no gasto, não na média.
- A placa precisa de dois km diferentes no período; sem isso ela fica sem média e fora da média da frota.
- Várias placas: soma dos km ÷ soma dos litros, não a média das médias.
- Mês: a mesma conta, só com os abastecimentos dele. Viagem: vale a média do caminhão no mês da saída.
- Arla e diesel do aparelho de refrigeração somam no gasto, mas não no km/L.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from itertools import dropwhile

from sqlalchemy import select
from sqlalchemy.orm import Session

from .analise import Filtros
from .cadastros import chaves_dos_motoristas
from .models import Abastecimento, KmViagem, Motorista, Veiculo

COMBUSTIVEIS = {"diesel_s10": "Diesel S10", "diesel_s500": "Diesel S500", "arla": "Arla 32",
                "refrigeracao": "Diesel do aparelho de refrigeração"}
DO_MOTOR = {"diesel_s10", "diesel_s500"}  # os que entram no km/L

MEDIA_PLAUSIVEL = (0.5, 15.0)  # km/L fora disso é quase sempre erro de digitação

@dataclass
class Trecho:
    """Abastecimentos seguidos de uma placa, em ordem: do km do primeiro ao do último, com os litros postos depois do primeiro."""

    itens: list[Abastecimento]

    @property
    def km(self) -> int:
        return self.itens[-1].km - self.itens[0].km

    @property
    def gastos(self) -> list[Abastecimento]:
        """Os que repõem o diesel gasto no trecho: sem a primeira parada, que pode ter mais de um lançamento."""
        return list(dropwhile(lambda a: a.km == self.itens[0].km, self.itens))

    @property
    def litros(self) -> Decimal:
        return sum((a.litros for a in self.gastos), Decimal(0))

    @property
    def valor(self) -> Decimal:
        return sum((a.valor_total for a in self.gastos), Decimal(0))

    @property
    def conferir(self) -> bool:
        """Km fora de ordem ou média impossível: quase sempre erro de digitação."""
        if any(b.km < a.km for a, b in zip(self.itens, self.itens[1:])):
            return True
        return self.km > 0 and not MEDIA_PLAUSIVEL[0] <= self.km / self.litros <= MEDIA_PLAUSIVEL[1]


def _n(valor: float) -> str:
    return f"{valor:.2f}".replace(".", ",")


def _km(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def _ordem(a: Abastecimento):
    return a.data, a.km or 0, a.id


class Consumo:
    """Todos os abastecimentos do banco, já em ordem e com alertas. Monte um por requisição."""

    def __init__(self, db: Session):
        self.db = db
        self.veiculos = {v.id: v for v in db.scalars(select(Veiculo))}
        self.motoristas = {m.id: m for m in db.scalars(select(Motorista))}
        self.lista = list(db.scalars(select(Abastecimento)))
        self.alertas: dict[int, list[str]] = defaultdict(list)
        self.motor: dict[int, list[Abastecimento]] = defaultdict(list)  # por veículo, só o diesel do motor, em ordem
        self.posicao: dict[int, int] = {}  # de cada abastecimento em self.motor
        for a in sorted(self.lista, key=_ordem):
            if a.combustivel not in DO_MOTOR:
                continue
            anteriores = self.motor[a.veiculo_id]
            if anteriores and a.km < anteriores[-1].km:
                self.alertas[a.id].append(f"Km menor que o do abastecimento anterior ({_km(anteriores[-1].km)}).")
            tanque = self.veiculos[a.veiculo_id].capacidade_tanque
            if tanque and a.litros > tanque:
                self.alertas[a.id].append(f"{_n(float(a.litros))} L não cabem no tanque cadastrado ({tanque} L).")
            self.posicao[a.id] = len(anteriores)
            anteriores.append(a)
        self._meses: dict[tuple, dict] = {}
        self.id_da_placa = {v.placa: v.id for v in self.veiculos.values()}

    # ---------- lista e resumos ----------

    def filtrar(self, f: Filtros) -> list[Abastecimento]:
        """Só período, placa e motorista valem aqui."""
        chaves = chaves_dos_motoristas(self.db) if f.motorista else {}
        return sorted((a for a in self.lista
                       if (not f.inicio or a.data >= f.inicio) and (not f.fim or a.data <= f.fim)
                       and (not f.placa or self.veiculos[a.veiculo_id].placa == f.placa)
                       and (not f.motorista or chaves.get(a.motorista_id, "-") == f.motorista)),
                      key=_ordem, reverse=True)

    def trechos(self, motor: list[Abastecimento]) -> list[Trecho]:
        """Um por placa. Com filtro de motorista, o abastecimento de outra pessoa no meio separa em dois: os km dela
        não podem ser divididos só pelos litros dele."""
        saida: list[Trecho] = []
        for a in sorted(motor, key=lambda a: (a.veiculo_id, self.posicao[a.id])):
            fim = saida[-1].itens[-1] if saida else None
            if fim and fim.veiculo_id == a.veiculo_id and self.posicao[a.id] == self.posicao[fim.id] + 1:
                saida[-1].itens.append(a)
            else:
                saida.append(Trecho([a]))
        return saida

    def totais(self, itens: list[Abastecimento]) -> dict:
        motor = [a for a in itens if a.combustivel in DO_MOTOR]
        litros, valor = sum(a.litros for a in motor), sum(a.valor_total for a in motor)
        trechos = self.trechos(motor)
        com_km = [t for t in trechos if t.km > 0]
        km, litros_km = sum(t.km for t in com_km), sum(t.litros for t in com_km)
        placas_com_media = {t.itens[0].veiculo_id for t in com_km}
        return {
            "abastecimentos": len(itens), "litros": float(litros), "valor": float(valor),
            "preco_medio": float(valor / litros) if litros else None,
            "outros_valor": float(sum(a.valor_total for a in itens if a.combustivel not in DO_MOTOR)),
            "km": km, "media": float(km / litros_km) if litros_km else None,
            "custo_km": float(sum(t.valor for t in com_km) / km) if km else None,
            "placas_sem_media": len({a.veiculo_id for a in motor} - placas_com_media),
            "a_conferir": len({t.itens[0].veiculo_id for t in trechos if t.conferir}),  # placas
        }

    def _agrupar(self, itens, chave) -> dict:
        grupos: dict = defaultdict(list)
        for a in itens:
            grupos[chave(a)].append(a)
        return {k: self.totais(g) for k, g in grupos.items()}

    def por_mes(self, itens) -> list[dict]:
        meses = self._agrupar(itens, lambda a: f"{a.data:%Y-%m}")
        placas = self._agrupar(itens, lambda a: (f"{a.data:%Y-%m}", self.veiculos[a.veiculo_id].placa))
        return [{"mes": m, **t, "placas": [{"placa": p, **tp} for (mp, p), tp in sorted(placas.items()) if mp == m]}
                for m, t in sorted(meses.items(), reverse=True)]

    def por_placa(self, itens) -> list[dict]:
        grupos = self._agrupar(itens, lambda a: a.veiculo_id)
        return sorted(({"placa": self.veiculos[v].placa, "descricao": self.veiculos[v].descricao, **t}
                       for v, t in grupos.items()), key=lambda x: x["placa"])

    def ultimos(self) -> dict[int, dict]:
        """Último km lançado de cada veículo, para conferir na hora de digitar o próximo."""
        saida: dict[int, dict] = {}
        for a in sorted((a for a in self.lista if a.km is not None), key=lambda a: (a.data, a.km, a.id)):
            saida[a.veiculo_id] = {"km": a.km, "data": a.data.isoformat()}
        return saida

    def json(self, a: Abastecimento) -> dict:
        m = self.motoristas.get(a.motorista_id)
        return {
            "id": a.id, "veiculo_id": a.veiculo_id, "placa": self.veiculos[a.veiculo_id].placa,
            "motorista_id": a.motorista_id, "motorista_nome": m.nome if m else None,
            "data": a.data.isoformat(), "km": a.km, "combustivel": a.combustivel, "litros": float(a.litros),
            "valor_total": float(a.valor_total), "preco_litro": float(a.preco_litro or a.valor_total / a.litros),
            "posto": a.posto, "cidade": a.cidade, "uf": a.uf, "documento": a.documento, "observacao": a.observacao,
            "alertas": self.alertas.get(a.id, []),
        }

    # ---------- viagens ----------

    def _do_mes(self, veiculo_id: int | None, mes: str) -> dict:
        chave = (veiculo_id, mes)
        if chave not in self._meses:
            self._meses[chave] = self.totais([a for a in self.motor.get(veiculo_id, []) if f"{a.data:%Y-%m}" == mes])
        return self._meses[chave]

    def da_viagem(self, placa: str | None, saida: date | None, km: KmViagem | None, faturamento: float) -> dict | None:
        """Consumo de uma viagem pela média do caminhão no mês da saída, ou None se não há nada a dizer.

        situacao: "calculada" (com os km: tem litros e custo), "sem_km" (só a média) ou "sem_media" (tem km, mas a
        placa não tem média naquele mês).
        """
        mes = f"{saida:%Y-%m}" if saida else None
        do_mes = self._do_mes(self.id_da_placa.get(placa), mes) if mes else None
        media = do_mes["media"] if do_mes else None
        if km is None and media is None:
            return None
        k0, k1 = (km.km_saida, km.km_chegada) if km else (None, None)
        r = {"km_saida": k0, "km_chegada": k1, "km": k1 - k0 if k0 is not None and k1 is not None else None, "mes": mes,
             "media": media, "litros": None, "custo": None, "custo_km": None, "custo_faturamento": None,
             "situacao": "sem_media"}
        if media is not None and r["km"] is None:
            r["situacao"] = "sem_km"
        elif media is not None:
            custo = r["km"] * do_mes["custo_km"]
            r |= {"situacao": "calculada", "litros": r["km"] / media, "custo": custo, "custo_km": do_mes["custo_km"],
                  "custo_faturamento": custo / faturamento if faturamento else None}
        return r


def anexar_consumo(db: Session, linhas: list[dict]) -> list[dict]:
    """Acrescenta "consumo" a cada viagem devolvida por analise.viagens."""
    consumo = Consumo(db)
    kms = {(k.tipo, k.referencia): k for k in db.scalars(select(KmViagem))}
    for v in linhas:
        inicio = v["inicio_viagem"] or v["emissao"]
        v["consumo"] = consumo.da_viagem(v["placa"], datetime.fromisoformat(inicio).date() if inicio else None,
                                         kms.get((v["tipo"], {"mdfe": v["chave"], "romaneio": v["romaneio"],
                                                              "manual": str(v["id"])}[v["tipo"]])),
                                         v["faturamento"])
    return linhas
