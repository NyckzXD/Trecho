from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base, BaseContas

Dinheiro = Numeric(15, 2)
Peso = Numeric(15, 3)


class Importacao(Base):
    __tablename__ = "importacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    arquivos: Mapped[int] = mapped_column(Integer, default=0)
    ctes: Mapped[int] = mapped_column(Integer, default=0)
    mdfes: Mapped[int] = mapped_column(Integer, default=0)
    eventos: Mapped[int] = mapped_column(Integer, default=0)
    ignorados: Mapped[int] = mapped_column(Integer, default=0)
    erros: Mapped[int] = mapped_column(Integer, default=0)
    mensagens: Mapped[list] = mapped_column(JSON, default=list)


class Mdfe(Base):
    """Manifesto: representa uma viagem (veículo + motorista + CT-e transportados)."""

    __tablename__ = "mdfes"

    id: Mapped[int] = mapped_column(primary_key=True)
    importacao_id: Mapped[int] = mapped_column(ForeignKey("importacoes.id", ondelete="CASCADE"), index=True)
    chave: Mapped[str] = mapped_column(String(44), unique=True)
    numero: Mapped[str | None] = mapped_column(String(9))
    serie: Mapped[str | None] = mapped_column(String(3))
    emissao: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    inicio_viagem: Mapped[datetime | None] = mapped_column(DateTime)
    uf_inicio: Mapped[str | None] = mapped_column(String(2))
    uf_fim: Mapped[str | None] = mapped_column(String(2))
    emitente_cnpj: Mapped[str | None] = mapped_column(String(14))
    emitente_nome: Mapped[str | None] = mapped_column(String(255))
    municipios_carregamento: Mapped[list] = mapped_column(JSON, default=list)
    municipios_descarga: Mapped[list] = mapped_column(JSON, default=list)
    ufs_percurso: Mapped[list] = mapped_column(JSON, default=list)
    placa: Mapped[str | None] = mapped_column(String(10), index=True)
    reboques: Mapped[list] = mapped_column(JSON, default=list)
    condutores: Mapped[list] = mapped_column(JSON, default=list)
    chaves_cte: Mapped[list] = mapped_column(JSON, default=list)
    qtd_cte: Mapped[int | None] = mapped_column(Integer)
    qtd_nfe: Mapped[int | None] = mapped_column(Integer)
    valor_carga: Mapped[Decimal | None] = mapped_column(Dinheiro)
    peso_kg: Mapped[Decimal | None] = mapped_column(Peso)
    status_sefaz: Mapped[str | None] = mapped_column(String(3))
    protocolo: Mapped[str | None] = mapped_column(String(20))
    arquivo_nome: Mapped[str] = mapped_column(String(255))
    arquivo_hash: Mapped[str] = mapped_column(String(64), index=True)
    # preenchidos pelo vínculo
    situacao: Mapped[str] = mapped_column(String(20), default="autorizado", index=True)  # autorizado|cancelado|nao_autorizado
    encerrado: Mapped[bool] = mapped_column(Boolean, default=False)
    motorista_nome: Mapped[str | None] = mapped_column(String(255))
    motorista_cpf: Mapped[str | None] = mapped_column(String(11))
    placa_viagem: Mapped[str | None] = mapped_column(String(10), index=True)  # a que vale: a atribuída ou a do XML
    reboques_viagem: Mapped[list | None] = mapped_column(JSON)  # idem para os reboques (None: ainda não revinculado)
    origem_manual: Mapped[bool] = mapped_column(Boolean, default=False)  # placa/motorista atribuídos à mão


class Cte(Base):
    __tablename__ = "ctes"

    id: Mapped[int] = mapped_column(primary_key=True)
    importacao_id: Mapped[int] = mapped_column(ForeignKey("importacoes.id", ondelete="CASCADE"), index=True)
    chave: Mapped[str] = mapped_column(String(44), unique=True)
    numero: Mapped[str | None] = mapped_column(String(9))
    serie: Mapped[str | None] = mapped_column(String(3))
    emissao: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    tipo_cte: Mapped[str | None] = mapped_column(String(1))
    modal: Mapped[str | None] = mapped_column(String(2))
    cfop: Mapped[str | None] = mapped_column(String(4))
    natureza: Mapped[str | None] = mapped_column(String(100))
    emitente_cnpj: Mapped[str | None] = mapped_column(String(14), index=True)
    emitente_nome: Mapped[str | None] = mapped_column(String(255))
    remetente_doc: Mapped[str | None] = mapped_column(String(14))
    remetente_nome: Mapped[str | None] = mapped_column(String(255))
    destinatario_doc: Mapped[str | None] = mapped_column(String(14))
    destinatario_nome: Mapped[str | None] = mapped_column(String(255))
    tomador_doc: Mapped[str | None] = mapped_column(String(14), index=True)
    tomador_nome: Mapped[str | None] = mapped_column(String(255))
    mun_inicio: Mapped[str | None] = mapped_column(String(100))
    uf_inicio: Mapped[str | None] = mapped_column(String(2))
    mun_fim: Mapped[str | None] = mapped_column(String(100))
    uf_fim: Mapped[str | None] = mapped_column(String(2))
    rota: Mapped[str | None] = mapped_column(String(220), index=True)  # "Cidade/UF → Cidade/UF"
    valor_prestacao: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor_receber: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor_icms: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor_carga: Mapped[Decimal | None] = mapped_column(Dinheiro)
    peso_kg: Mapped[Decimal | None] = mapped_column(Peso)
    produto: Mapped[str | None] = mapped_column(String(120))
    placa_xml: Mapped[str | None] = mapped_column(String(10))
    motorista_nome_xml: Mapped[str | None] = mapped_column(String(255))
    motorista_cpf_xml: Mapped[str | None] = mapped_column(String(11))
    fonte_veiculo_xml: Mapped[str | None] = mapped_column(String(10))  # rodo | obscont | xobs
    romaneio: Mapped[str | None] = mapped_column(String(60), index=True)
    componentes: Mapped[dict] = mapped_column(JSON, default=dict)
    chaves_nfe: Mapped[list] = mapped_column(JSON, default=list)
    chave_referenciada: Mapped[str | None] = mapped_column(String(44))
    status_sefaz: Mapped[str | None] = mapped_column(String(3))
    protocolo: Mapped[str | None] = mapped_column(String(20))
    arquivo_nome: Mapped[str] = mapped_column(String(255))
    arquivo_hash: Mapped[str] = mapped_column(String(64), index=True)
    # preenchidos pelo vínculo (o que as análises usam)
    situacao: Mapped[str] = mapped_column(String(20), default="valido", index=True)
    mdfe_id: Mapped[int | None] = mapped_column(ForeignKey("mdfes.id", ondelete="SET NULL"), index=True)
    placa: Mapped[str | None] = mapped_column(String(10), index=True)
    motorista_nome: Mapped[str | None] = mapped_column(String(255))
    motorista_chave: Mapped[str | None] = mapped_column(String(255), index=True)  # CPF, ou nome se não houver CPF
    origem_veiculo: Mapped[str | None] = mapped_column(String(10), index=True)  # manual | mdfe | cte | None
    viagem_chave: Mapped[str | None] = mapped_column(String(64), index=True)  # "M<id do MDF-e>", "V<id da ViagemManual>" ou "R<romaneio>"


class Evento(Base):
    __tablename__ = "eventos"

    id: Mapped[int] = mapped_column(primary_key=True)
    importacao_id: Mapped[int] = mapped_column(ForeignKey("importacoes.id", ondelete="CASCADE"), index=True)
    chave_documento: Mapped[str] = mapped_column(String(44), index=True)
    tipo_documento: Mapped[str] = mapped_column(String(5))
    tipo_evento: Mapped[str] = mapped_column(String(6))
    data: Mapped[datetime | None] = mapped_column(DateTime)
    detalhes: Mapped[dict] = mapped_column(JSON, default=dict)
    status_sefaz: Mapped[str | None] = mapped_column(String(3))
    arquivo_nome: Mapped[str] = mapped_column(String(255))
    arquivo_hash: Mapped[str] = mapped_column(String(64), index=True)


class XmlArquivo(Base):
    """Conteúdo original de cada XML importado (compactado com zlib), para download. Chave: SHA-256 do XML."""

    __tablename__ = "xml_arquivos"

    hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    conteudo: Mapped[bytes] = mapped_column(LargeBinary)


class Motorista(Base):
    """Motorista cadastrado à mão, para ser atribuído a viagens. CPF opcional, mas único quando informado."""

    __tablename__ = "motoristas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(255))
    cpf: Mapped[str | None] = mapped_column(String(11), unique=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Veiculo(Base):
    """Placa cadastrada à mão (tração ou reboque), para ser atribuída a viagens."""

    __tablename__ = "veiculos"

    id: Mapped[int] = mapped_column(primary_key=True)
    placa: Mapped[str] = mapped_column(String(10), unique=True)  # só letras e números, maiúsculas
    tipo: Mapped[str] = mapped_column(String(10), default="tracao")  # tracao | reboque
    descricao: Mapped[str | None] = mapped_column(String(120))
    capacidade_tanque: Mapped[int | None] = mapped_column(Integer)  # litros, somando os tanques; serve aos alertas
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Atribuicao(Base):
    """Conjunto (uma tração e os reboques) e/ou motorista escolhidos à mão para uma viagem. Vale mais que o MDF-e e o CT-e.

    A viagem é identificada pela chave de acesso do MDF-e (tipo "mdfe") ou pelo número do romaneio (tipo "romaneio"),
    e não pelo id, para a atribuição sobreviver a excluir e importar de novo os mesmos XMLs. A viagem criada à mão
    (tipo "manual") não vem de XML: usa o id de ViagemManual.
    """

    __tablename__ = "atribuicoes"
    __table_args__ = (UniqueConstraint("tipo", "referencia"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))  # mdfe | romaneio | manual
    referencia: Mapped[str] = mapped_column(String(60))
    veiculo_id: Mapped[int | None] = mapped_column(ForeignKey("veiculos.id", ondelete="RESTRICT"), index=True)  # tração
    reboque_ids: Mapped[list | None] = mapped_column(JSON, default=list)  # ids de Veiculo tipo reboque, na ordem
    motorista_id: Mapped[int | None] = mapped_column(ForeignKey("motoristas.id", ondelete="RESTRICT"), index=True)
    observacao: Mapped[str | None] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class ViagemManual(Base):
    """Viagem criada à mão, sem MDF-e. O conjunto e o motorista ficam em Atribuicao; os CT-e, em CteViagem."""

    __tablename__ = "viagens_manuais"

    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    mun_inicio: Mapped[str] = mapped_column(String(100))
    uf_inicio: Mapped[str] = mapped_column(String(2))
    mun_fim: Mapped[str] = mapped_column(String(100))
    uf_fim: Mapped[str] = mapped_column(String(2))
    frete: Mapped[Decimal | None] = mapped_column(Dinheiro)  # informado à mão; não entra no faturamento, que é dos CT-e
    observacao: Mapped[str | None] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class CteViagem(Base):
    """CT-e colocado à mão numa viagem (identificada como em Atribuicao). Vale mais que o MDF-e e o romaneio."""

    __tablename__ = "ctes_viagens"
    __table_args__ = (UniqueConstraint("chave_cte"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    chave_cte: Mapped[str] = mapped_column(String(44))
    tipo: Mapped[str] = mapped_column(String(10))  # mdfe | manual
    referencia: Mapped[str] = mapped_column(String(60))


class Abastecimento(Base):
    """Um abastecimento de um caminhão (placa de tração do cadastro), lançado à mão."""

    __tablename__ = "abastecimentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    veiculo_id: Mapped[int] = mapped_column(ForeignKey("veiculos.id", ondelete="RESTRICT"), index=True)
    motorista_id: Mapped[int | None] = mapped_column(ForeignKey("motoristas.id", ondelete="RESTRICT"), index=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    km: Mapped[int | None] = mapped_column(Integer)  # hodômetro; só falta em Arla e refrigeração
    combustivel: Mapped[str] = mapped_column(String(20))  # ver consumo.COMBUSTIVEIS
    litros: Mapped[Decimal] = mapped_column(Peso)
    preco_litro: Mapped[Decimal | None] = mapped_column(Numeric(9, 4))  # None: lançado quando só se digitava o total
    valor_total: Mapped[Decimal] = mapped_column(Dinheiro)  # litros × preço, calculado ao salvar
    posto: Mapped[str | None] = mapped_column(String(120))
    cidade: Mapped[str | None] = mapped_column(String(100))
    uf: Mapped[str | None] = mapped_column(String(2))
    documento: Mapped[str | None] = mapped_column(String(60))  # número da nota ou do cupom
    observacao: Mapped[str | None] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class KmViagem(Base):
    """Hodômetro na saída e na chegada de uma viagem, identificada como em Atribuicao."""

    __tablename__ = "km_viagens"
    __table_args__ = (UniqueConstraint("tipo", "referencia"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))  # mdfe | romaneio | manual
    referencia: Mapped[str] = mapped_column(String(60))
    km_saida: Mapped[int] = mapped_column(Integer)
    km_chegada: Mapped[int | None] = mapped_column(Integer)


class Usuario(BaseContas):
    """Quem pode entrar no sistema. Criado pelo administrador com `python -m app.usuarios criar`."""

    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)  # sempre em minúsculas
    senha_hash: Mapped[str] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ultimo_acesso: Mapped[datetime | None] = mapped_column(DateTime)


class Sessao(BaseContas):
    """Login aberto. O cookie leva um token aleatório; aqui fica só o SHA-256 dele."""

    __tablename__ = "sessoes"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    expira_em: Mapped[datetime] = mapped_column(DateTime, index=True)
