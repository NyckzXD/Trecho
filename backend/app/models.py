from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

Dinheiro = Numeric(15, 2)
Peso = Numeric(15, 3)


class Importacao(Base):
    """Um lote de arquivos enviado de uma vez (XMLs ou uma planilha)."""

    __tablename__ = "importacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20))  # xml | planilha
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    arquivos: Mapped[int] = mapped_column(Integer, default=0)
    importados: Mapped[int] = mapped_column(Integer, default=0)
    ignorados: Mapped[int] = mapped_column(Integer, default=0)
    erros: Mapped[int] = mapped_column(Integer, default=0)
    mensagens: Mapped[list] = mapped_column(JSON, default=list)
    nome_planilha: Mapped[str | None] = mapped_column(String(255))


class Documento(Base):
    """NF-e (modelo 55) ou CT-e (modelo 57) lido de um XML."""

    __tablename__ = "documentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    importacao_id: Mapped[int] = mapped_column(ForeignKey("importacoes.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # NFe | CTe
    chave: Mapped[str] = mapped_column(String(44), index=True)
    modelo: Mapped[str | None] = mapped_column(String(2))
    numero: Mapped[str | None] = mapped_column(String(9), index=True)
    serie: Mapped[str | None] = mapped_column(String(3))
    data_emissao: Mapped[date | None] = mapped_column(Date)
    emitente_cnpj: Mapped[str | None] = mapped_column(String(14), index=True)
    emitente_nome: Mapped[str | None] = mapped_column(String(255))
    destinatario_cnpj: Mapped[str | None] = mapped_column(String(14))
    destinatario_nome: Mapped[str | None] = mapped_column(String(255))
    cfop: Mapped[str | None] = mapped_column(String(4))
    valor_total: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor_itens: Mapped[Decimal | None] = mapped_column(Dinheiro)  # soma dos itens/componentes
    valor_produtos: Mapped[Decimal | None] = mapped_column(Dinheiro)  # NF-e: ICMSTot/vProd declarado
    valor_icms: Mapped[Decimal | None] = mapped_column(Dinheiro)
    placa: Mapped[str | None] = mapped_column(String(10))
    peso_kg: Mapped[Decimal | None] = mapped_column(Peso)
    municipio_origem: Mapped[str | None] = mapped_column(String(100))
    municipio_destino: Mapped[str | None] = mapped_column(String(100))
    status_sefaz: Mapped[str | None] = mapped_column(String(3))  # cStat do protocolo
    protocolo: Mapped[str | None] = mapped_column(String(20))
    chaves_referenciadas: Mapped[list] = mapped_column(JSON, default=list)  # NF-e transportadas (CT-e)
    arquivo_nome: Mapped[str] = mapped_column(String(255))
    arquivo_hash: Mapped[str] = mapped_column(String(64), index=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    inconsistencias: Mapped[list["Inconsistencia"]] = relationship(back_populates="documento")


class Registro(Base):
    """Uma linha de planilha de controle (o que a operação diz que aconteceu)."""

    __tablename__ = "registros"

    id: Mapped[int] = mapped_column(primary_key=True)
    importacao_id: Mapped[int] = mapped_column(ForeignKey("importacoes.id", ondelete="CASCADE"), index=True)
    planilha: Mapped[str] = mapped_column(String(255))
    aba: Mapped[str | None] = mapped_column(String(100))
    linha: Mapped[int] = mapped_column(Integer)
    chave: Mapped[str | None] = mapped_column(String(44), index=True)
    numero: Mapped[str | None] = mapped_column(String(9), index=True)
    serie: Mapped[str | None] = mapped_column(String(3))
    data: Mapped[date | None] = mapped_column(Date)
    emitente_cnpj: Mapped[str | None] = mapped_column(String(14))
    valor: Mapped[Decimal | None] = mapped_column(Dinheiro)
    placa: Mapped[str | None] = mapped_column(String(10))
    peso_kg: Mapped[Decimal | None] = mapped_column(Peso)
    dados_originais: Mapped[dict] = mapped_column(JSON, default=dict)

    inconsistencias: Mapped[list["Inconsistencia"]] = relationship(back_populates="registro")


class Inconsistencia(Base):
    __tablename__ = "inconsistencias"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), index=True)
    categoria: Mapped[str] = mapped_column(String(20), index=True)  # duplicidade | documento | conciliacao
    severidade: Mapped[str] = mapped_column(String(10), index=True)  # alta | media | baixa
    descricao: Mapped[str] = mapped_column(Text)
    documento_id: Mapped[int | None] = mapped_column(ForeignKey("documentos.id", ondelete="CASCADE"), index=True)
    registro_id: Mapped[int | None] = mapped_column(ForeignKey("registros.id", ondelete="CASCADE"), index=True)
    valor_documento: Mapped[str | None] = mapped_column(String(100))
    valor_registro: Mapped[str | None] = mapped_column(String(100))
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    documento: Mapped[Documento | None] = relationship(back_populates="inconsistencias")
    registro: Mapped[Registro | None] = relationship(back_populates="inconsistencias")
