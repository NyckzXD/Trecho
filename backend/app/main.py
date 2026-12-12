"""API do Auditor Fiscal — Fase 1 (conferência e auditoria de documentos)."""

import hashlib
import io
import zipfile
from collections import Counter
from decimal import Decimal

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from .auditoria import CATALOGO, executar_auditoria
from .database import Base, engine, get_db
from .exemplos import gerar as gerar_exemplos, zip_xmls
from .exportacao import relatorio_documentos, relatorio_inconsistencias, relatorio_registros
from .models import Documento, Importacao, Inconsistencia, Registro
from .parsers.planilha import ler_planilha
from .parsers.xml_fiscal import XmlNaoReconhecido, ler_xml

MAX_ARQUIVO = 50 * 1024 * 1024          # por upload
MAX_DESCOMPACTADO = 500 * 1024 * 1024   # total extraído de um .zip
MAX_XML = 5 * 1024 * 1024               # por XML

Base.metadata.create_all(engine)

app = FastAPI(title="Auditor Fiscal", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- serialização ----------

def _num(v: Decimal | None):
    return float(v) if v is not None else None


def doc_json(d: Documento, pendencias: int = 0) -> dict:
    return {
        "id": d.id, "tipo": d.tipo, "chave": d.chave, "modelo": d.modelo, "numero": d.numero, "serie": d.serie,
        "data_emissao": d.data_emissao.isoformat() if d.data_emissao else None,
        "emitente_cnpj": d.emitente_cnpj, "emitente_nome": d.emitente_nome,
        "destinatario_cnpj": d.destinatario_cnpj, "destinatario_nome": d.destinatario_nome, "cfop": d.cfop,
        "valor_total": _num(d.valor_total), "valor_itens": _num(d.valor_itens), "valor_icms": _num(d.valor_icms),
        "placa": d.placa, "peso_kg": _num(d.peso_kg), "municipio_origem": d.municipio_origem,
        "municipio_destino": d.municipio_destino, "status_sefaz": d.status_sefaz, "protocolo": d.protocolo,
        "chaves_referenciadas": d.chaves_referenciadas or [], "arquivo_nome": d.arquivo_nome,
        "importacao_id": d.importacao_id, "inconsistencias": pendencias,
    }


def reg_json(r: Registro, pendencias: int = 0) -> dict:
    return {
        "id": r.id, "planilha": r.planilha, "aba": r.aba, "linha": r.linha, "chave": r.chave, "numero": r.numero,
        "serie": r.serie, "data": r.data.isoformat() if r.data else None, "emitente_cnpj": r.emitente_cnpj,
        "valor": _num(r.valor), "placa": r.placa, "peso_kg": _num(r.peso_kg), "dados_originais": r.dados_originais,
        "importacao_id": r.importacao_id, "inconsistencias": pendencias,
    }


def inc_json(i: Inconsistencia) -> dict:
    _, _, titulo, acao = CATALOGO[i.codigo]
    d, r = i.documento, i.registro
    return {
        "id": i.id, "codigo": i.codigo, "categoria": i.categoria, "severidade": i.severidade, "titulo": titulo,
        "acao_sugerida": acao, "descricao": i.descricao, "valor_documento": i.valor_documento,
        "valor_registro": i.valor_registro,
        "documento": {"id": d.id, "tipo": d.tipo, "numero": d.numero, "serie": d.serie, "chave": d.chave,
                      "emitente_nome": d.emitente_nome, "arquivo_nome": d.arquivo_nome} if d else None,
        "registro": {"id": r.id, "planilha": r.planilha, "aba": r.aba, "linha": r.linha} if r else None,
    }


def imp_json(i: Importacao) -> dict:
    return {"id": i.id, "tipo": i.tipo, "criado_em": i.criado_em.isoformat() if i.criado_em else None,
            "arquivos": i.arquivos, "importados": i.importados, "ignorados": i.ignorados, "erros": i.erros,
            "mensagens": i.mensagens or [], "nome_planilha": i.nome_planilha}


def _contagem(db: Session, coluna) -> Counter:
    return Counter(dict(db.execute(select(coluna, func.count()).where(coluna.is_not(None)).group_by(coluna)).all()))


# ---------- importação ----------

def _expandir(nome: str, conteudo: bytes, mensagens: list[str]):
    """Gera (nome, bytes) de XMLs, abrindo .zip com limites contra bombas de compressão."""
    if nome.lower().endswith(".zip"):
        try:
            zf = zipfile.ZipFile(io.BytesIO(conteudo))
        except zipfile.BadZipFile:
            mensagens.append(f"{nome}: arquivo .zip corrompido.")
            return
        total = 0
        for info in zf.infolist():
            if info.is_dir() or not info.filename.lower().endswith(".xml"):
                continue
            if info.file_size > MAX_XML:
                mensagens.append(f"{nome}/{info.filename}: XML maior que 5 MB, ignorado.")
                continue
            total += info.file_size
            if total > MAX_DESCOMPACTADO:
                mensagens.append(f"{nome}: conteúdo descompactado excede 500 MB; restante ignorado.")
                return
            yield info.filename.rsplit("/", 1)[-1], zf.read(info)
    elif nome.lower().endswith(".xml"):
        yield nome, conteudo
    else:
        mensagens.append(f"{nome}: formato não suportado (envie .xml ou .zip).")


async def _ler_upload(arq: UploadFile) -> bytes:
    conteudo = await arq.read(MAX_ARQUIVO + 1)
    if len(conteudo) > MAX_ARQUIVO:
        raise HTTPException(413, f"{arq.filename}: arquivo maior que 50 MB.")
    return conteudo


@app.post("/api/importacoes/xml")
async def importar_xml(arquivos: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    imp = Importacao(tipo="xml", mensagens=[])
    db.add(imp)
    db.flush()
    mensagens: list[str] = []
    hashes = set(db.scalars(select(Documento.arquivo_hash)))
    arquivos_lidos = importados = ignorados = erros = 0

    for arq in arquivos:
        conteudo = await _ler_upload(arq)
        for nome, xml in _expandir(arq.filename or "arquivo", conteudo, mensagens):
            arquivos_lidos += 1
            h = hashlib.sha256(xml).hexdigest()
            if h in hashes:
                ignorados += 1
                mensagens.append(f"{nome}: arquivo idêntico já importado, ignorado.")
                continue
            try:
                lido = ler_xml(xml)
            except XmlNaoReconhecido as e:
                erros += 1
                mensagens.append(f"{nome}: {e}")
                continue
            hashes.add(h)
            campos = {k: v for k, v in vars(lido).items()}
            db.add(Documento(importacao_id=imp.id, arquivo_nome=nome[:255], **campos))
            importados += 1

    imp.arquivos, imp.importados, imp.ignorados, imp.erros = arquivos_lidos, importados, ignorados, erros
    imp.mensagens = mensagens[:500]
    db.commit()
    total = executar_auditoria(db)
    return {"importacao": imp_json(imp), "inconsistencias": total}


@app.post("/api/importacoes/planilha")
async def importar_planilha(arquivo: UploadFile = File(...), db: Session = Depends(get_db)):
    nome = arquivo.filename or "planilha.xlsx"
    if not nome.lower().endswith((".xlsx", ".xlsm", ".csv")):
        raise HTTPException(400, "Envie uma planilha .xlsx, .xlsm ou .csv.")
    conteudo = await _ler_upload(arquivo)
    try:
        lida = ler_planilha(nome, conteudo)
    except Exception as e:  # planilha corrompida ou protegida
        raise HTTPException(400, f"Não foi possível ler a planilha: {e}") from e
    if not lida.linhas:
        raise HTTPException(400, "Nenhuma linha reconhecida. " + " ".join(lida.avisos[:5]))

    imp = Importacao(tipo="planilha", nome_planilha=nome[:255], arquivos=1)
    db.add(imp)
    db.flush()
    for l in lida.linhas:
        db.add(Registro(importacao_id=imp.id, planilha=nome[:255], aba=l.aba, linha=l.linha,
                        dados_originais=l.originais, **l.campos))
    colunas = ", ".join(f"{campo} ← '{orig}'" for campo, orig in lida.colunas.items())
    imp.importados = len(lida.linhas)
    imp.mensagens = [f"Colunas reconhecidas: {colunas}"] + lida.avisos[:500]
    db.commit()
    total = executar_auditoria(db)
    return {"importacao": imp_json(imp), "inconsistencias": total, "colunas": lida.colunas}


@app.get("/api/importacoes")
def listar_importacoes(db: Session = Depends(get_db)):
    return [imp_json(i) for i in db.scalars(select(Importacao).order_by(Importacao.id.desc()))]


@app.delete("/api/importacoes/{imp_id}")
def excluir_importacao(imp_id: int, db: Session = Depends(get_db)):
    imp = db.get(Importacao, imp_id)
    if not imp:
        raise HTTPException(404, "Importação não encontrada.")
    db.execute(delete(Inconsistencia))
    db.execute(delete(Documento).where(Documento.importacao_id == imp_id))
    db.execute(delete(Registro).where(Registro.importacao_id == imp_id))
    db.delete(imp)
    db.commit()
    executar_auditoria(db)
    return {"ok": True}


# ---------- consulta ----------

@app.get("/api/resumo")
def resumo(db: Session = Depends(get_db)):
    sev = dict(db.execute(select(Inconsistencia.severidade, func.count()).group_by(Inconsistencia.severidade)).all())
    cat = dict(db.execute(select(Inconsistencia.categoria, func.count()).group_by(Inconsistencia.categoria)).all())
    cod = db.execute(select(Inconsistencia.codigo, func.count()).group_by(Inconsistencia.codigo)
                     .order_by(func.count().desc())).all()
    tipos = dict(db.execute(select(Documento.tipo, func.count()).group_by(Documento.tipo)).all())
    valores = dict(db.execute(select(Documento.tipo, func.sum(Documento.valor_total)).group_by(Documento.tipo)).all())
    ordem = {"alta": 0, "media": 1, "baixa": 2}
    cod = sorted(cod, key=lambda x: (ordem[CATALOGO[x[0]][1]], -x[1]))
    return {
        "documentos": sum(tipos.values()), "por_tipo": tipos,
        "valor_por_tipo": {t: float(v or 0) for t, v in valores.items()},
        "registros": db.scalar(select(func.count()).select_from(Registro)) or 0,
        "importacoes": db.scalar(select(func.count()).select_from(Importacao)) or 0,
        "inconsistencias": sum(sev.values()), "por_severidade": sev, "por_categoria": cat,
        "por_codigo": [{"codigo": c, "titulo": CATALOGO[c][2], "severidade": CATALOGO[c][1], "total": n}
                       for c, n in cod],
    }


@app.get("/api/catalogo")
def catalogo():
    return [{"codigo": c, "categoria": v[0], "severidade": v[1], "titulo": v[2], "acao_sugerida": v[3]}
            for c, v in CATALOGO.items()]


def _filtro_docs(q, tipo, busca, com_pendencia, db):
    if tipo:
        q = q.where(Documento.tipo == tipo)
    if busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Documento.chave.ilike(t), Documento.numero.ilike(t), Documento.emitente_nome.ilike(t),
                        Documento.emitente_cnpj.ilike(t), Documento.placa.ilike(t),
                        Documento.destinatario_nome.ilike(t), Documento.arquivo_nome.ilike(t)))
    if com_pendencia:
        q = q.where(Documento.id.in_(select(Inconsistencia.documento_id).where(Inconsistencia.documento_id.is_not(None))))
    return q


@app.get("/api/documentos")
def listar_documentos(tipo: str | None = None, busca: str | None = None, com_pendencia: bool = False,
                      limite: int = Query(50, le=500), inicio: int = 0, db: Session = Depends(get_db)):
    q = _filtro_docs(select(Documento), tipo, busca, com_pendencia, db)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    docs = db.scalars(q.order_by(Documento.data_emissao.desc(), Documento.id.desc()).offset(inicio).limit(limite))
    pend = _contagem(db, Inconsistencia.documento_id)
    return {"total": total, "itens": [doc_json(d, pend.get(d.id, 0)) for d in docs]}


@app.get("/api/documentos/{doc_id}")
def obter_documento(doc_id: int, db: Session = Depends(get_db)):
    d = db.get(Documento, doc_id)
    if not d:
        raise HTTPException(404, "Documento não encontrado.")
    incs = db.scalars(select(Inconsistencia).where(Inconsistencia.documento_id == doc_id)
                      .options(selectinload(Inconsistencia.documento), selectinload(Inconsistencia.registro)))
    regs = db.scalars(select(Registro).join(Inconsistencia, Inconsistencia.registro_id == Registro.id)
                      .where(Inconsistencia.documento_id == doc_id).distinct())
    if d.chave:
        regs = list(regs) + [r for r in db.scalars(select(Registro).where(Registro.chave == d.chave))]
    vistos, lista_regs = set(), []
    for r in regs:
        if r.id not in vistos:
            vistos.add(r.id)
            lista_regs.append(reg_json(r))
    incs = list(incs)
    return {**doc_json(d, len(incs)), "lista_inconsistencias": [inc_json(i) for i in incs],
            "registros_vinculados": lista_regs}


@app.get("/api/registros")
def listar_registros(busca: str | None = None, com_pendencia: bool = False, limite: int = Query(50, le=500),
                     inicio: int = 0, db: Session = Depends(get_db)):
    q = select(Registro)
    if busca:
        t = f"%{busca.strip()}%"
        q = q.where(or_(Registro.chave.ilike(t), Registro.numero.ilike(t), Registro.placa.ilike(t),
                        Registro.planilha.ilike(t)))
    if com_pendencia:
        q = q.where(Registro.id.in_(select(Inconsistencia.registro_id).where(Inconsistencia.registro_id.is_not(None))))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    regs = db.scalars(q.order_by(Registro.importacao_id.desc(), Registro.linha).offset(inicio).limit(limite))
    pend = _contagem(db, Inconsistencia.registro_id)
    return {"total": total, "itens": [reg_json(r, pend.get(r.id, 0)) for r in regs]}


def _query_inc(severidade, categoria, codigo, busca):
    q = select(Inconsistencia).options(selectinload(Inconsistencia.documento), selectinload(Inconsistencia.registro))
    if severidade:
        q = q.where(Inconsistencia.severidade == severidade)
    if categoria:
        q = q.where(Inconsistencia.categoria == categoria)
    if codigo:
        q = q.where(Inconsistencia.codigo == codigo)
    if busca:
        q = q.where(Inconsistencia.descricao.ilike(f"%{busca.strip()}%"))
    return q


_ORDEM_SEV = {"alta": 0, "media": 1, "baixa": 2}


@app.get("/api/inconsistencias")
def listar_inconsistencias(severidade: str | None = None, categoria: str | None = None, codigo: str | None = None,
                           busca: str | None = None, limite: int = Query(100, le=1000), inicio: int = 0,
                           db: Session = Depends(get_db)):
    q = _query_inc(severidade, categoria, codigo, busca)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    itens = sorted(db.scalars(q), key=lambda i: (_ORDEM_SEV[i.severidade], i.codigo, i.id))
    return {"total": total, "itens": [inc_json(i) for i in itens[inicio:inicio + limite]]}


@app.post("/api/auditoria/executar")
def reexecutar(db: Session = Depends(get_db)):
    return {"inconsistencias": executar_auditoria(db)}


@app.post("/api/exemplos")
async def carregar_exemplos(db: Session = Depends(get_db)):
    """Importa um lote de demonstração: CT-e/NF-e com problemas plantados + planilha de fretes."""
    arquivos, planilha = gerar_exemplos()
    lote = UploadFile(io.BytesIO(zip_xmls(arquivos)), filename="exemplo_xmls.zip")
    await importar_xml([lote], db)
    plan = UploadFile(io.BytesIO(planilha), filename="controle_fretes_exemplo.xlsx")
    return await importar_planilha(plan, db)


@app.delete("/api/dados")
def limpar_base(db: Session = Depends(get_db)):
    for modelo in (Inconsistencia, Documento, Registro, Importacao):
        db.execute(delete(modelo))
    db.commit()
    return {"ok": True}


# ---------- exportação ----------

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _arquivo(conteudo: bytes, nome: str) -> Response:
    return Response(conteudo, media_type=_XLSX, headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@app.get("/api/relatorios/inconsistencias.xlsx")
def exportar_inconsistencias(severidade: str | None = None, categoria: str | None = None, codigo: str | None = None,
                             busca: str | None = None, db: Session = Depends(get_db)):
    itens = list(db.scalars(_query_inc(severidade, categoria, codigo, busca)))
    return _arquivo(relatorio_inconsistencias(itens), "inconsistencias.xlsx")


@app.get("/api/relatorios/documentos.xlsx")
def exportar_documentos(tipo: str | None = None, busca: str | None = None, com_pendencia: bool = False,
                        db: Session = Depends(get_db)):
    q = _filtro_docs(select(Documento), tipo, busca, com_pendencia, db).order_by(Documento.data_emissao, Documento.id)
    return _arquivo(relatorio_documentos(list(db.scalars(q)), _contagem(db, Inconsistencia.documento_id)),
                    "documentos.xlsx")


@app.get("/api/relatorios/planilha.xlsx")
def exportar_registros(db: Session = Depends(get_db)):
    regs = list(db.scalars(select(Registro).order_by(Registro.importacao_id, Registro.linha)))
    return _arquivo(relatorio_registros(regs, _contagem(db, Inconsistencia.registro_id)), "planilha_conferida.xlsx")
