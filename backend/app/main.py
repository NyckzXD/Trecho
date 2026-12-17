"""API do Analisador de Faturamento — lê XMLs de CT-e e MDF-e e gera resumos por placa, motorista, rota e período."""

import hashlib
import io
import zipfile
from datetime import date

from pathlib import Path

from fastapi.staticfiles import StaticFiles
from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile
from starlette.datastructures import UploadFile as StarletteUpload
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import analise
from .analise import DIMENSOES, Filtros
from .database import get_db, migrar
from .exemplos import gerar as gerar_exemplos, zip_xmls
from .exportacao import relatorio
from .models import Cte, Evento, Importacao, Mdfe
from .parsers.xml_fiscal import CteLido, EventoLido, MdfeLido, XmlNaoReconhecido, ler_xml
from .vinculo import vincular

MAX_ARQUIVO = 200 * 1024 * 1024
MAX_DESCOMPACTADO = 2 * 1024 * 1024 * 1024
MAX_XML = 5 * 1024 * 1024

migrar()

app = FastAPI(title="Analisador de Faturamento CT-e/MDF-e", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def filtros(inicio: date | None = None, fim: date | None = None, placa: str | None = None,
            motorista: str | None = None, tomador: str | None = None, rota: str | None = None,
            uf_origem: str | None = None, uf_destino: str | None = None, emitente: str | None = None) -> Filtros:
    return Filtros(inicio, fim, placa or None, motorista or None, tomador or None, rota or None,
                   uf_origem or None, uf_destino or None, emitente or None)


# ---------- importação ----------

def _campos_cte(c: CteLido) -> dict:
    return dict(
        chave=c.chave, numero=c.numero, serie=c.serie, emissao=c.emissao, tipo_cte=c.tipo_cte, modal=c.modal,
        cfop=c.cfop, natureza=(c.natureza or "")[:100] or None,
        emitente_cnpj=c.emitente.doc, emitente_nome=c.emitente.nome,
        remetente_doc=c.remetente.doc, remetente_nome=c.remetente.nome,
        destinatario_doc=c.destinatario.doc, destinatario_nome=c.destinatario.nome,
        tomador_doc=c.tomador.doc, tomador_nome=c.tomador.nome,
        mun_inicio=c.mun_inicio, uf_inicio=c.uf_inicio, mun_fim=c.mun_fim, uf_fim=c.uf_fim,
        valor_prestacao=c.valor_prestacao, valor_receber=c.valor_receber, valor_icms=c.valor_icms,
        valor_carga=c.valor_carga, peso_kg=c.peso_kg, produto=(c.produto or "")[:120] or None,
        placa_xml=c.placa, motorista_nome_xml=c.motorista_nome, motorista_cpf_xml=c.motorista_cpf,
        fonte_veiculo_xml=c.fonte_veiculo, romaneio=c.romaneio,
        componentes=c.componentes, chaves_nfe=c.chaves_nfe, chave_referenciada=c.chave_referenciada,
        status_sefaz=c.status_sefaz, protocolo=c.protocolo,
    )


def _campos_mdfe(m: MdfeLido) -> dict:
    return dict(
        chave=m.chave, numero=m.numero, serie=m.serie, emissao=m.emissao, inicio_viagem=m.inicio_viagem,
        uf_inicio=m.uf_inicio, uf_fim=m.uf_fim, emitente_cnpj=m.emitente.doc, emitente_nome=m.emitente.nome,
        municipios_carregamento=m.municipios_carregamento, municipios_descarga=m.municipios_descarga,
        ufs_percurso=m.ufs_percurso, placa=m.placa, reboques=m.reboques, condutores=m.condutores,
        chaves_cte=m.chaves_cte, qtd_cte=m.qtd_cte, qtd_nfe=m.qtd_nfe, valor_carga=m.valor_carga,
        peso_kg=m.peso_kg, status_sefaz=m.status_sefaz, protocolo=m.protocolo,
    )


def _expandir(nome: str, conteudo: bytes, mensagens: list[str]):
    """Gera (nome, bytes) de XMLs; abre .zip (inclusive zip dentro de zip) com limites de tamanho."""
    if nome.lower().endswith(".zip"):
        try:
            zf = zipfile.ZipFile(io.BytesIO(conteudo))
        except zipfile.BadZipFile:
            mensagens.append(f"{nome}: arquivo .zip corrompido.")
            return
        total = 0
        for info in zf.infolist():
            interno = info.filename.rsplit("/", 1)[-1]
            if info.is_dir() or not interno.lower().endswith((".xml", ".zip")):
                continue
            limite = MAX_XML if interno.lower().endswith(".xml") else MAX_ARQUIVO
            if info.file_size > limite:
                mensagens.append(f"{nome}/{interno}: arquivo grande demais, ignorado.")
                continue
            total += info.file_size
            if total > MAX_DESCOMPACTADO:
                mensagens.append(f"{nome}: conteúdo descompactado excede o limite; restante ignorado.")
                return
            dados = zf.read(info)
            if interno.lower().endswith(".zip"):
                yield from _expandir(interno, dados, mensagens)
            else:
                yield interno, dados
    elif nome.lower().endswith(".xml"):
        yield nome, conteudo
    else:
        mensagens.append(f"{nome}: formato não suportado (envie .xml ou .zip).")


MAX_ARQUIVOS_POR_ENVIO = 20000  # o padrão do Starlette é 1000; a tela também envia em lotes menores


@app.post("/api/importacoes")
async def importar_envio(request: Request, db: Session = Depends(get_db)):
    try:
        form = await request.form(max_files=MAX_ARQUIVOS_POR_ENVIO, max_fields=MAX_ARQUIVOS_POR_ENVIO)
    except Exception as e:  # multipart inválido ou acima do limite
        raise HTTPException(400, f"Não foi possível ler o envio: {e}") from e
    arquivos = [a for a in form.getlist("arquivos") if isinstance(a, StarletteUpload)]
    if not arquivos:
        raise HTTPException(400, "Nenhum arquivo recebido.")
    try:
        return await importar(arquivos, db)
    finally:
        await form.close()


async def importar(arquivos: list[UploadFile], db: Session):
    imp = Importacao(mensagens=[])
    db.add(imp)
    db.flush()
    msgs: list[str] = []
    # arquivo idêntico de CT-e/MDF-e é relido (assim melhorias na leitura valem para o que já foi importado);
    # evento idêntico é só ignorado
    hashes = set(db.scalars(select(Evento.arquivo_hash)))
    reprocessados = 0
    ctes = {c.chave: c for c in db.scalars(select(Cte))}
    mdfes = {m.chave: m for m in db.scalars(select(Mdfe))}
    eventos = {(e.chave_documento, e.tipo_evento) for e in db.scalars(select(Evento))}
    cont = {"arquivos": 0, "ctes": 0, "mdfes": 0, "eventos": 0, "ignorados": 0, "erros": 0}

    for arq in arquivos:
        conteudo = await arq.read(MAX_ARQUIVO + 1)
        if len(conteudo) > MAX_ARQUIVO:
            raise HTTPException(413, f"{arq.filename}: arquivo maior que 200 MB. Divida em lotes menores.")
        for nome, xml in _expandir(arq.filename or "arquivo", conteudo, msgs):
            cont["arquivos"] += 1
            h = hashlib.sha256(xml).hexdigest()
            if h in hashes:
                cont["ignorados"] += 1
                continue
            try:
                leitura = ler_xml(xml)
            except XmlNaoReconhecido as e:
                cont["erros"] += 1
                msgs.append(f"{nome}: {e}")
                continue
            hashes.add(h)
            doc, nome = leitura.documento, nome[:255]
            if isinstance(doc, CteLido):
                existente = ctes.get(doc.chave)
                if existente is None:
                    ctes[doc.chave] = novo = Cte(importacao_id=imp.id, arquivo_nome=nome, arquivo_hash=h, **_campos_cte(doc))
                    db.add(novo)
                    cont["ctes"] += 1
                elif existente.arquivo_hash == h:  # mesmo arquivo: relê com a versão atual do leitor
                    for k, v in _campos_cte(doc).items():
                        setattr(existente, k, v)
                    reprocessados += 1
                elif not existente.protocolo and doc.protocolo:  # chegou a versão autorizada (procCTe)
                    for k, v in _campos_cte(doc).items():
                        setattr(existente, k, v)
                    existente.arquivo_nome, existente.arquivo_hash = nome, h
                    cont["ctes"] += 1
                else:
                    cont["ignorados"] += 1
            elif isinstance(doc, MdfeLido):
                existente = mdfes.get(doc.chave)
                if existente is None:
                    mdfes[doc.chave] = novo = Mdfe(importacao_id=imp.id, arquivo_nome=nome, arquivo_hash=h, **_campos_mdfe(doc))
                    db.add(novo)
                    cont["mdfes"] += 1
                elif existente.arquivo_hash == h:
                    for k, v in _campos_mdfe(doc).items():
                        setattr(existente, k, v)
                    reprocessados += 1
                elif not existente.protocolo and doc.protocolo:
                    for k, v in _campos_mdfe(doc).items():
                        setattr(existente, k, v)
                    existente.arquivo_nome, existente.arquivo_hash = nome, h
                    cont["mdfes"] += 1
                else:
                    cont["ignorados"] += 1
            elif isinstance(doc, EventoLido):
                k = (doc.chave_documento, doc.tipo_evento)
                if k in eventos and doc.tipo_evento != "110114":
                    cont["ignorados"] += 1
                    continue
                eventos.add(k)
                db.add(Evento(importacao_id=imp.id, arquivo_nome=nome, arquivo_hash=h,
                              chave_documento=doc.chave_documento, tipo_documento=doc.tipo_documento,
                              tipo_evento=doc.tipo_evento, data=doc.data, detalhes=doc.detalhes,
                              status_sefaz=doc.status_sefaz))
                cont["eventos"] += 1

    if reprocessados:
        msgs.insert(0, f"{reprocessados} arquivo(s) já importado(s) foram relidos e atualizados.")
    if cont["ignorados"]:
        msgs.insert(0, f"{cont['ignorados']} arquivo(s) repetido(s) foram ignorados.")
    cont["ignorados"] += reprocessados
    for k, v in cont.items():
        setattr(imp, k, v)
    imp.mensagens = msgs[:500]
    db.commit()
    vincular(db)
    return imp_json(imp)


def imp_json(i: Importacao) -> dict:
    return {"id": i.id, "criado_em": i.criado_em.isoformat() if i.criado_em else None, "arquivos": i.arquivos,
            "ctes": i.ctes, "mdfes": i.mdfes, "eventos": i.eventos, "ignorados": i.ignorados, "erros": i.erros,
            "mensagens": i.mensagens or []}


@app.get("/api/importacoes")
def listar_importacoes(db: Session = Depends(get_db)):
    return [imp_json(i) for i in db.scalars(select(Importacao).order_by(Importacao.id.desc()))]


@app.delete("/api/importacoes/{imp_id}")
def excluir_importacao(imp_id: int, db: Session = Depends(get_db)):
    imp = db.get(Importacao, imp_id)
    if not imp:
        raise HTTPException(404, "Importação não encontrada.")
    ids_mdfe = list(db.scalars(select(Mdfe.id).where(Mdfe.importacao_id == imp_id)))
    if ids_mdfe:
        db.query(Cte).filter(Cte.mdfe_id.in_(ids_mdfe)).update({Cte.mdfe_id: None}, synchronize_session=False)
    for modelo in (Cte, Mdfe, Evento):
        db.execute(delete(modelo).where(modelo.importacao_id == imp_id))
    db.delete(imp)
    db.commit()
    vincular(db)
    return {"ok": True}


@app.delete("/api/dados")
def limpar_base(db: Session = Depends(get_db)):
    db.query(Cte).update({Cte.mdfe_id: None})
    for modelo in (Cte, Mdfe, Evento, Importacao):
        db.execute(delete(modelo))
    db.commit()
    return {"ok": True}


@app.post("/api/exemplos")
async def carregar_exemplos(db: Session = Depends(get_db)):
    """Importa um lote de demonstração: dois meses de CT-e/MDF-e de uma transportadora fictícia."""
    lote = UploadFile(io.BytesIO(zip_xmls(gerar_exemplos())), filename="exemplo.zip")
    return await importar([lote], db)


# ---------- análises ----------

@app.get("/api/opcoes")
def opcoes(db: Session = Depends(get_db)):
    return analise.opcoes(db)


@app.get("/api/resumo")
def resumo(f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    return analise.resumo(db, f)


@app.get("/api/agrupado/{dimensao}")
def agrupado(dimensao: str, ordem: str = "faturamento", limite: int = Query(500, le=5000),
             f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    if dimensao not in DIMENSOES:
        raise HTTPException(400, f"Dimensão inválida. Use: {', '.join(DIMENSOES)}")
    return analise.agrupar(db, dimensao, f, ordem, limite)


@app.get("/api/serie/{dimensao}")
def serie(dimensao: str, escala: str = Query("mes", pattern="^(dia|mes)$"), top: int = Query(8, ge=1, le=24),
          f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    if dimensao not in analise.DIMENSOES_SERIE:
        raise HTTPException(400, f"Dimensão inválida. Use: {', '.join(analise.DIMENSOES_SERIE)}")
    return analise.serie(db, dimensao, f, escala, top)


@app.get("/api/viagens")
def listar_viagens(situacao: str | None = "autorizado", busca: str | None = None, limite: int = Query(50, le=1000),
                   inicio_pag: int = 0, f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    linhas = analise.viagens(db, f, situacao or None, busca)
    total_fat = sum(v["faturamento"] for v in linhas)
    return {"total": len(linhas), "faturamento": total_fat, "itens": linhas[inicio_pag:inicio_pag + limite]}


@app.get("/api/viagens/{ref}")
def obter_viagem(ref: str, db: Session = Depends(get_db)):
    """ref: "M<id>" (MDF-e; um número sozinho também vale) ou "R<romaneio>"."""
    if ref.startswith("R"):
        linha = analise.viagem_romaneio(db, ref[1:])
        if not linha:
            raise HTTPException(404, "Viagem não encontrada.")
        q = select(Cte).where(Cte.mdfe_id.is_(None), Cte.romaneio == ref[1:]).order_by(Cte.emissao, Cte.id)
        return {**linha, "lista_ctes": [analise.cte_json(c) for c in db.scalars(q)], "ctes_nao_importados": []}
    try:
        mdfe_id = int(ref.removeprefix("M"))
    except ValueError:
        raise HTTPException(404, "Viagem não encontrada.") from None
    m = db.get(Mdfe, mdfe_id)
    if not m:
        raise HTTPException(404, "Viagem não encontrada.")
    linha = next(v for v in analise.viagens(db, Filtros(), situacao=None) if v["id"] == mdfe_id)
    lista = [analise.cte_json(c) for c in db.scalars(analise.ctes(db, Filtros(), situacao=None, mdfe_id=mdfe_id))]
    importados = {c["chave"] for c in lista}
    return {**linha, "lista_ctes": lista, "ctes_nao_importados": [k for k in (m.chaves_cte or []) if k not in importados]}


@app.get("/api/ctes")
def listar_ctes(situacao: str | None = "valido", busca: str | None = None, limite: int = Query(50, le=1000),
                inicio_pag: int = 0, f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    q = analise.ctes(db, f, situacao or None, busca)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    soma = db.scalar(select(func.coalesce(func.sum(q.subquery().c.valor_prestacao), 0)))
    return {"total": total, "faturamento": float(soma or 0),
            "itens": [analise.cte_json(c) for c in db.scalars(q.offset(inicio_pag).limit(limite))]}


@app.get("/api/relatorios/faturamento.xlsx")
def exportar(f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    return Response(relatorio(db, f),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="faturamento.xlsx"'})


# Telas compiladas (npm run build): servidas pelo próprio backend, para rodar tudo num endereço só (iniciar.bat).
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="telas")
