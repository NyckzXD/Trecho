"""Consumo da frota: média (km/L) e custo do diesel, por intervalo, mês, placa e viagem.

A conta é feita entre dois tanques cheios: os km rodados entre eles divididos por todos os litros colocados depois do
primeiro (os parciais do caminho e o que encheu de novo). Por isso:
- o primeiro tanque cheio de cada placa é só a base e não tem média;
- abastecimento parcial não tem média própria: os litros dele entram no próximo tanque cheio;
- km menor que o anterior, ou "faltou lançar um abastecimento antes deste", interrompe a conta, que recomeça no
  próximo tanque cheio;
- Arla e diesel do aparelho de refrigeração somam no gasto, mas não no km/L.

Mês: o intervalo conta no mês em que fechou. Viagem: recebe de cada intervalo os litros proporcionais aos km dela.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from .analise import Filtros
from .cadastros import chaves_dos_motoristas
from .models import Abastecimento, KmViagem, Motorista, Veiculo

COMBUSTIVEIS = {"diesel_s10": "Diesel S10", "diesel_s500": "Diesel S500", "arla": "Arla 32",
                "refrigeracao": "Diesel do aparelho de refrigeração"}
DO_MOTOR = {"diesel_s10", "diesel_s500"}  # os que entram no km/L

DESVIO = 0.25  # média 25% acima ou abaixo da mediana da placa vira alerta
MIN_HISTORICO = 3  # com menos intervalos que isso não há "normal" para comparar
MEDIA_PLAUSIVEL = (0.5, 15.0)  # km/L fora disso é quase sempre erro de digitação
# o hodômetro pode ser trocado e repetir os mesmos km: só valem para a viagem os intervalos perto da data dela
FOLGA_ANTES, FOLGA_DEPOIS = timedelta(days=3), timedelta(days=60)


@dataclass
class Intervalo:
    """De um tanque cheio (inicio) ao seguinte (fim). `itens`: os abastecimentos cujos litros foram gastos nele."""

    veiculo_id: int
    inicio: Abastecimento
    fim: Abastecimento
    itens: list[Abastecimento]

    @property
    def km(self) -> int:
        return self.fim.km - self.inicio.km

    @property
    def litros(self) -> Decimal:
        return sum((a.litros for a in self.itens), Decimal(0))

    @property
    def valor(self) -> Decimal:
        return sum((a.valor_total for a in self.itens), Decimal(0))

    @property
    def media(self) -> float:
        return float(self.km / self.litros)


def _n(valor: float) -> str:
    return f"{valor:.2f}".replace(".", ",")


def _km(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def intervalos_da_placa(lista: list[Abastecimento]) -> tuple[list[Intervalo], dict[int, str], dict[int, list[str]]]:
    """(intervalos fechados, situação de cada abastecimento na conta, alertas de cada abastecimento)."""
    intervalos: list[Intervalo] = []
    situacao: dict[int, str] = {}
    alertas: dict[int, list[str]] = defaultdict(list)
    base: Abastecimento | None = None
    anterior: Abastecimento | None = None
    ultimo: Intervalo | None = None  # o que terminou em `base`
    acumulado: list[Abastecimento] = []

    for a in sorted(lista, key=lambda a: (a.data, a.km or 0, a.tanque_cheio, a.id)):
        if a.combustivel not in DO_MOTOR:
            situacao[a.id] = "fora"
            continue
        km_voltou = anterior is not None and a.km < anterior.km
        if km_voltou:
            alertas[a.id].append(f"Km menor que o do abastecimento anterior ({_km(anterior.km)}).")
        interrompeu = base is not None and (km_voltou or a.falta_anterior)
        if km_voltou or a.falta_anterior:
            base, ultimo, acumulado = None, None, []
        anterior = a
        if base is None:
            situacao[a.id] = ("recomeca" if interrompeu else "base") if a.tanque_cheio else "sem_base"
            if a.tanque_cheio:
                base = a
        elif a.km == base.km and not acumulado:
            # segunda bomba na mesma parada: completa o tanque que acabou de fechar o intervalo
            situacao[a.id] = "complemento"
            if ultimo:
                ultimo.itens.append(a)
        else:
            acumulado.append(a)
            if a.tanque_cheio and a.km > base.km:
                ultimo = Intervalo(a.veiculo_id, base, a, acumulado)
                intervalos.append(ultimo)
                situacao[a.id] = "fecha"
                base, acumulado = a, []
            else:
                situacao[a.id] = "parcial"

    medias = [i.media for i in intervalos]
    for n, i in enumerate(intervalos):
        outras = medias[:n] + medias[n + 1:]
        if not MEDIA_PLAUSIVEL[0] <= i.media <= MEDIA_PLAUSIVEL[1]:
            alertas[i.fim.id].append(f"Média de {_n(i.media)} km/L: confira o km e os litros.")
        elif len(outras) >= MIN_HISTORICO and abs(i.media / (normal := median(outras)) - 1) > DESVIO:
            lado = "acima" if i.media > normal else "abaixo"
            alertas[i.fim.id].append(f"Média de {_n(i.media)} km/L, bem {lado} do normal da placa ({_n(normal)}).")
    return intervalos, situacao, alertas


class Consumo:
    """Todos os abastecimentos do banco, já com intervalos e alertas. Monte um por requisição."""

    def __init__(self, db: Session):
        self.db = db
        self.veiculos = {v.id: v for v in db.scalars(select(Veiculo))}
        self.motoristas = {m.id: m for m in db.scalars(select(Motorista))}
        self.lista = list(db.scalars(select(Abastecimento)))
        self.por_veiculo: dict[int, list[Intervalo]] = {}
        self.situacao: dict[int, str] = {}
        self.alertas: dict[int, list[str]] = {}
        grupos = defaultdict(list)
        for a in self.lista:
            grupos[a.veiculo_id].append(a)
        for vid, itens in grupos.items():
            self.por_veiculo[vid], situacao, alertas = intervalos_da_placa(itens)
            self.situacao |= situacao
            self.alertas |= alertas
            tanque = self.veiculos[vid].capacidade_tanque
            for a in itens:
                if tanque and a.combustivel in DO_MOTOR and a.litros > tanque:
                    self.alertas.setdefault(a.id, []).append(
                        f"{_n(float(a.litros))} L não cabem no tanque cadastrado ({tanque} L).")
        self.fecha = {i.fim.id: i for lista in self.por_veiculo.values() for i in lista}
        self.id_da_placa = {v.placa: v.id for v in self.veiculos.values()}

    # ---------- lista e resumos ----------

    def filtrar(self, f: Filtros) -> tuple[list[Abastecimento], list[Intervalo]]:
        """Só período, placa e motorista valem aqui. Um intervalo é do motorista que fez todos os abastecimentos dele."""
        chaves = chaves_dos_motoristas(self.db) if f.motorista else {}

        def do_filtro(a: Abastecimento) -> bool:
            if f.placa and self.veiculos[a.veiculo_id].placa != f.placa:
                return False
            return not f.motorista or chaves.get(a.motorista_id, "-") == f.motorista

        def no_periodo(d: date) -> bool:
            return (not f.inicio or d >= f.inicio) and (not f.fim or d <= f.fim)

        itens = [a for a in self.lista if no_periodo(a.data) and do_filtro(a)]
        itens.sort(key=lambda a: (a.data, a.km or 0, a.id), reverse=True)
        return itens, [i for i in self.fecha.values() if no_periodo(i.fim.data) and all(map(do_filtro, i.itens))]

    def totais(self, itens: list[Abastecimento], intervalos: list[Intervalo]) -> dict:
        motor = [a for a in itens if a.combustivel in DO_MOTOR]
        litros, valor = sum(a.litros for a in motor), sum(a.valor_total for a in motor)
        km = sum(i.km for i in intervalos)
        litros_km, valor_km = sum(i.litros for i in intervalos), sum(i.valor for i in intervalos)
        return {
            "abastecimentos": len(itens), "litros": float(litros), "valor": float(valor),
            "preco_medio": float(valor / litros) if litros else None,
            "outros_valor": float(sum(a.valor_total for a in itens if a.combustivel not in DO_MOTOR)),
            # só o que está entre tanques cheios: não é a divisão dos litros acima
            "km": km, "media": float(km / litros_km) if litros_km else None,
            "custo_km": float(valor_km / km) if km else None,
            # intervalos somados acima que têm alerta: um km errado distorce a média do grupo inteiro
            "a_conferir": sum(1 for i in intervalos if self.alertas.get(i.fim.id)),
        }

    def _agrupar(self, itens, intervalos, chave) -> dict:
        grupos: dict = defaultdict(lambda: ([], []))
        for a in itens:
            grupos[chave(a)][0].append(a)
        for i in intervalos:
            grupos[chave(i.fim)][1].append(i)
        return {k: self.totais(*g) for k, g in grupos.items()}

    def por_mes(self, itens, intervalos) -> list[dict]:
        def placa(a):
            return self.veiculos[a.veiculo_id].placa
        meses = self._agrupar(itens, intervalos, lambda a: f"{a.data:%Y-%m}")
        placas = self._agrupar(itens, intervalos, lambda a: (f"{a.data:%Y-%m}", placa(a)))
        return [{"mes": m, **t, "placas": [{"placa": p, **tp} for (mp, p), tp in sorted(placas.items()) if mp == m]}
                for m, t in sorted(meses.items(), reverse=True)]

    def por_placa(self, itens, intervalos) -> list[dict]:
        grupos = self._agrupar(itens, intervalos, lambda a: a.veiculo_id)
        return sorted(({"placa": self.veiculos[v].placa, "descricao": self.veiculos[v].descricao, **t}
                       for v, t in grupos.items()), key=lambda x: x["placa"])

    def ultimos(self) -> dict[int, dict]:
        """Último km lançado de cada veículo, para conferir na hora de digitar o próximo."""
        saida: dict[int, dict] = {}
        for a in sorted((a for a in self.lista if a.km is not None), key=lambda a: (a.data, a.km, a.id)):
            saida[a.veiculo_id] = {"km": a.km, "data": a.data.isoformat()}
        return saida

    def json(self, a: Abastecimento) -> dict:
        i = self.fecha.get(a.id)
        m = self.motoristas.get(a.motorista_id)
        return {
            "id": a.id, "veiculo_id": a.veiculo_id, "placa": self.veiculos[a.veiculo_id].placa,
            "motorista_id": a.motorista_id, "motorista_nome": m.nome if m else None,
            "data": a.data.isoformat(), "km": a.km, "combustivel": a.combustivel, "litros": float(a.litros),
            "valor_total": float(a.valor_total), "preco_litro": float(a.preco_litro or a.valor_total / a.litros),
            "tanque_cheio": a.tanque_cheio, "falta_anterior": a.falta_anterior, "posto": a.posto, "cidade": a.cidade,
            "uf": a.uf, "documento": a.documento, "observacao": a.observacao,
            "situacao": self.situacao[a.id], "alertas": self.alertas.get(a.id, []),
            "media": i.media if i else None, "km_intervalo": i.km if i else None,
        }

    # ---------- viagens ----------

    def da_viagem(self, placa: str | None, saida: date | None, km: KmViagem | None, faturamento: float) -> dict | None:
        """Consumo de uma viagem, ou None se não há nada a dizer.

        situacao: "fechada" (todos os km da viagem estão entre tanques cheios), "parcial" (só uma parte está),
        "estimada" (sem os km: vale a média do caminhão naqueles dias) ou "sem_media" (tem km, mas faltam abastecimentos).
        """
        intervalos = self.por_veiculo.get(self.id_da_placa.get(placa), [])
        k0, k1 = (km.km_saida, km.km_chegada) if km else (None, None)
        r = {"km_saida": k0, "km_chegada": k1, "km": None, "km_com_media": 0, "media": None, "litros": None,
             "custo": None, "custo_km": None, "custo_faturamento": None, "situacao": "sem_media"}
        if k0 is None or k1 is None:
            # no dia em que um intervalo acaba e outro começa, vale o que começa
            do_dia = [i for i in intervalos if saida and i.inicio.data <= saida <= i.fim.data]
            if do_dia:
                r |= {"media": max(do_dia, key=lambda i: (i.inicio.data, i.inicio.km)).media, "situacao": "estimada"}
            return r if km or do_dia else None
        r["km"] = k1 - k0
        coberto, litros, custo = 0, Decimal(0), Decimal(0)
        for i in intervalos:
            if saida and not (i.fim.data >= saida - FOLGA_ANTES and i.inicio.data <= saida + FOLGA_DEPOIS):
                continue
            comum = min(k1, i.fim.km) - max(k0, i.inicio.km)
            if comum > 0:
                coberto += comum
                litros += i.litros * comum / i.km
                custo += i.valor * comum / i.km
        if coberto:
            completa = coberto >= r["km"]
            r |= {"km_com_media": coberto, "media": float(coberto / litros), "litros": float(litros),
                  "custo": float(custo), "custo_km": float(custo / coberto),
                  "situacao": "fechada" if completa else "parcial",
                  "custo_faturamento": float(custo) / faturamento if completa and faturamento else None}
        return r


def anexar_consumo(db: Session, linhas: list[dict]) -> list[dict]:
    """Acrescenta "consumo" a cada viagem devolvida por analise.viagens."""
    consumo = Consumo(db)
    kms = {(k.tipo, k.referencia): k for k in db.scalars(select(KmViagem))}
    for v in linhas:
        inicio = v["inicio_viagem"] or v["emissao"]
        v["consumo"] = consumo.da_viagem(v["placa"], datetime.fromisoformat(inicio).date() if inicio else None,
                                         kms.get((v["tipo"], v["chave"] if v["tipo"] == "mdfe" else v["romaneio"])),
                                         v["faturamento"])
    return linhas
