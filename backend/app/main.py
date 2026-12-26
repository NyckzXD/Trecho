"""API do Trecho — lê XMLs de CT-e e MDF-e e gera resumos por placa, motorista, rota e período."""

import hashlib
import io
import re
import zipfile
import zlib
from datetime import date

from pathlib import Path

from fastapi.staticfiles import StaticFiles
from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile
from starlette.datastructures import UploadFile as StarletteUpload
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import delete, func, select, union
from sqlalchemy.orm import Session

from . import analise, comparativo
from .abastecimentos import router as rotas_abastecimentos
from .cadastros import atribuicao_json, referencia_da_viagem, router as rotas_cadastros
from .autenticacao import exigir_login, get_db, router as rotas_autenticacao
from .analise import DIMENSOES, Filtros
from .consumo import anexar_consumo
from .database import migrar
from .exemplos import gerar as gerar_exemplos, zip_xmls
from .exportacao import relatorio
from .models import Atribuicao, Cte, CteViagem, Evento, Importacao, KmViagem, Mdfe, XmlArquivo
from .parsers.xml_fiscal import CteLido, EventoLido, MdfeLido, XmlNaoReconhecido, ler_xml
from .viagens_manuais import router as rotas_viagens
from .vinculo import condutor_do_xml, vincular

MAX_ARQUIVO = 200 * 1024 * 1024
MAX_DESCOMPACTADO = 2 * 1024 * 1024 * 1024
MAX_XML = 5 * 1024 * 1024

migrar()

# exigir_login vale para todas as rotas /api, menos as de login (veja autenticacao.LIVRES)
app = FastAPI(title="Trecho — faturamento CT-e/MDF-e", version="0.2.0", dependencies=[Depends(exigir_login)])
app.include_router(rotas_autenticacao)
app.include_router(rotas_cadastros)
app.include_router(rotas_abastecimentos)
app.include_router(rotas_viagens)


@app.get("/api/saude")
def saude():
    """Livre de login: o iniciar.bat usa para saber se o servidor já está de pé."""
    return {"ok": True}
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
    chaves_cte: list[str] = []  # todos os CT-e do envio, novos ou repetidos: a tela da viagem usa para colocá-los nela
    # arquivo idêntico de CT-e/MDF-e é relido (assim melhorias na leitura valem para o que já foi importado);
    # evento idêntico é só ignorado
    hashes = set(db.scalars(select(Evento.arquivo_hash)))
    reprocessados = 0
    ctes = {c.chave: c for c in db.scalars(select(Cte))}
    mdfes = {m.chave: m for m in db.scalars(select(Mdfe))}
    eventos = {(e.chave_documento, e.tipo_evento) for e in db.scalars(select(Evento))}
    xmls_guardados = set(db.scalars(select(XmlArquivo.hash)))

    def guardar_xml(h: str, xml: bytes) -> None:
        if h not in xmls_guardados:
            xmls_guardados.add(h)
            db.add(XmlArquivo(hash=h, conteudo=zlib.compress(xml, 6)))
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
            guardar_xml(h, xml)  # se o documento acabar ignorado, o XML órfão sai na limpeza do fim
            if isinstance(doc, CteLido):
                chaves_cte.append(doc.chave)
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
    db.flush()
    _limpar_xmls_orfaos(db)
    db.commit()
    vincular(db)
    return {**imp_json(imp), "chaves_cte": list(dict.fromkeys(chaves_cte))}


def _limpar_xmls_orfaos(db: Session) -> None:
    """Apaga XMLs guardados que nenhum CT-e, MDF-e ou evento usa mais."""
    em_uso = union(select(Cte.arquivo_hash), select(Mdfe.arquivo_hash), select(Evento.arquivo_hash))
    db.execute(delete(XmlArquivo).where(XmlArquivo.hash.not_in(em_uso)))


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
    db.flush()
    _limpar_xmls_orfaos(db)
    db.commit()
    vincular(db)
    return {"ok": True}


@app.delete("/api/dados")
def limpar_base(db: Session = Depends(get_db)):
    db.query(Cte).update({Cte.mdfe_id: None})
    # o cadastro de motoristas e placas e os abastecimentos ficam; as atribuições e os km eram das viagens que saem
    # junto com os documentos. As viagens criadas à mão não vêm dos documentos: ficam, só que sem CT-e
    for modelo in (Cte, Mdfe, Evento, Importacao, XmlArquivo, CteViagem):
        db.execute(delete(modelo))
    for modelo in (Atribuicao, KmViagem):
        db.execute(delete(modelo).where(modelo.tipo != "manual"))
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


@app.get("/api/comparativo")
def comparativo_painel(escala: str | None = Query(None, pattern="^(dia|mes)$"), f: Filtros = Depends(filtros),
                       db: Session = Depends(get_db)):
    return comparativo.painel(db, f, escala)


@app.get("/api/comparativo/{dimensao}")
def comparativo_tabela(dimensao: str, f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    if dimensao not in DIMENSOES:
        raise HTTPException(400, f"Dimensão inválida. Use: {', '.join(DIMENSOES)}")
    return comparativo.tabela(db, dimensao, f)


@app.get("/api/viagens")
def listar_viagens(situacao: str | None = "autorizado", busca: str | None = None, limite: int = Query(50, le=1000),
                   inicio_pag: int = 0, f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    linhas = analise.viagens(db, f, situacao or None, busca)
    total_fat = sum(v["faturamento"] for v in linhas)
    # frete informado das viagens ainda sem CT-e: à parte, porque o faturamento é a soma dos CT-e
    frete_sem_cte = sum(v.get("frete") or 0 for v in linhas if not v["ctes"])
    return {"total": len(linhas), "faturamento": total_fat, "frete_sem_cte": frete_sem_cte,
            "itens": anexar_consumo(db, linhas[inicio_pag:inicio_pag + limite])}


@app.get("/api/viagens/{ref}")
def obter_viagem(ref: str, db: Session = Depends(get_db)):
    """ref: "M<id>" (MDF-e; um número sozinho também vale), "V<id>" (criada à mão) ou "R<romaneio>"."""
    if ref.startswith("V"):
        _, id_ = referencia_da_viagem(db, ref)
        linha = analise.viagem_criada(db, int(id_))
        anexar_consumo(db, [linha])
        cs = db.scalars(select(Cte).where(Cte.viagem_chave == f"V{id_}").order_by(Cte.emissao, Cte.id))
        xml = {"placa": linha["placa_xml"], "reboques": [], "motorista_nome": None, "motorista_cpf": None}
        return {**linha, "lista_ctes": [{**analise.cte_json(c), "colocado_a_mao": True} for c in cs],
                "ctes_nao_importados": [], "atribuicao": atribuicao_json(db, "manual", id_), "xml": xml}
    if ref.startswith("R"):
        linha = analise.viagem_romaneio(db, ref[1:])
        if not linha:
            raise HTTPException(404, "Viagem não encontrada.")
        anexar_consumo(db, [linha])
        q = select(Cte).where(Cte.viagem_chave == ref).order_by(Cte.emissao, Cte.id)
        cs = list(db.scalars(q))
        nomes = {c.motorista_nome_xml for c in cs if c.motorista_nome_xml}
        xml = {"placa": linha["placa_xml"], "reboques": [], "motorista_nome": nomes.pop() if len(nomes) == 1 else None, "motorista_cpf": None}
        return {**linha, "lista_ctes": [analise.cte_json(c) for c in cs], "ctes_nao_importados": [],
                "atribuicao": atribuicao_json(db, "romaneio", ref[1:]), "xml": xml}
    try:
        mdfe_id = int(ref.removeprefix("M"))
    except ValueError:
        raise HTTPException(404, "Viagem não encontrada.") from None
    m = db.get(Mdfe, mdfe_id)
    if not m:
        raise HTTPException(404, "Viagem não encontrada.")
    linha = next(v for v in analise.viagens(db, Filtros(), situacao=None) if v["ref"] == f"M{mdfe_id}")
    anexar_consumo(db, [linha])
    a_mao = set(db.scalars(select(CteViagem.chave_cte).where(CteViagem.tipo == "mdfe", CteViagem.referencia == m.chave)))
    lista = [{**analise.cte_json(c), "colocado_a_mao": c.chave in a_mao} for c in db.scalars(analise.ctes(db, Filtros(), situacao=None, mdfe_id=mdfe_id))]
    # CT-e do MDF-e que foi para outra viagem está importado, só não aparece aqui
    importados = set(db.scalars(select(Cte.chave).where(Cte.chave.in_(m.chaves_cte or []))))
    condutor = condutor_do_xml(db, m)
    xml = {"placa": m.placa, "reboques": m.reboques or [], "motorista_nome": condutor.get("nome"), "motorista_cpf": condutor.get("cpf")}
    return {**linha, "lista_ctes": lista, "ctes_nao_importados": [k for k in (m.chaves_cte or []) if k not in importados],
            "atribuicao": atribuicao_json(db, "mdfe", m.chave), "xml": xml}


@app.get("/api/ctes")
def listar_ctes(situacao: str | None = "valido", busca: str | None = None, limite: int = Query(50, le=1000),
                inicio_pag: int = 0, sem_viagem: bool = False, fora_de: str | None = None,
                f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    q = analise.ctes(db, f, situacao or None, busca, sem_viagem=sem_viagem, fora_de=fora_de)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    soma = db.scalar(select(func.coalesce(func.sum(q.subquery().c.valor_prestacao), 0)))
    itens = list(db.scalars(q.offset(inicio_pag).limit(limite)))
    nomes = analise.nomes_das_viagens(db, {c.viagem_chave for c in itens if c.viagem_chave})
    return {"total": total, "faturamento": float(soma or 0),
            "itens": [{**analise.cte_json(c), "viagem_nome": nomes.get(c.viagem_chave)} for c in itens]}


# ---------- download dos XMLs ----------

SEM_XML = "O XML original não foi guardado (o arquivo foi importado antes desta versão). Importe-o de novo para poder baixar."


def _anexo(conteudo: bytes, nome: str, tipo: str) -> Response:
    return Response(conteudo, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nome}"'})


def _xmls(db: Session, hashes: list[str]) -> dict[str, bytes]:
    if not hashes:
        return {}
    return {x.hash: zlib.decompress(x.conteudo) for x in db.scalars(select(XmlArquivo).where(XmlArquivo.hash.in_(hashes)))}


@app.get("/api/ctes/{cte_id}/xml")
def baixar_xml_cte(cte_id: int, db: Session = Depends(get_db)):
    c = db.get(Cte, cte_id)
    if not c:
        raise HTTPException(404, "CT-e não encontrado.")
    xml = _xmls(db, [c.arquivo_hash]).get(c.arquivo_hash)
    if xml is None:
        raise HTTPException(404, SEM_XML)
    return _anexo(xml, f"{c.chave}-cte.xml", "application/xml")


@app.get("/api/viagens/{ref}/xml.zip")
def baixar_xmls_viagem(ref: str, db: Session = Depends(get_db)):
    """Zip com o XML do MDF-e (quando houver) e os XMLs de todos os CT-e da viagem."""
    mdfe = None
    if ref.startswith("R"):
        romaneio = ref[1:]
        ctes = list(db.scalars(select(Cte).where(Cte.viagem_chave == ref).order_by(Cte.emissao, Cte.id)))
        nome = f"viagem-romaneio-{re.sub(r'[^0-9A-Za-z_-]', '_', romaneio)[:40]}"
    elif ref.startswith("V"):
        _, id_ = referencia_da_viagem(db, ref)
        ctes = list(db.scalars(select(Cte).where(Cte.viagem_chave == f"V{id_}").order_by(Cte.emissao, Cte.id)))
        nome = f"viagem-manual-{id_}"
        if not ctes:
            raise HTTPException(404, "Esta viagem ainda não tem CT-e.")
    else:
        try:
            mdfe = db.get(Mdfe, int(ref.removeprefix("M")))
        except ValueError:
            mdfe = None
        if not mdfe:
            raise HTTPException(404, "Viagem não encontrada.")
        ctes = list(db.scalars(select(Cte).where(Cte.mdfe_id == mdfe.id).order_by(Cte.emissao, Cte.id)))
        nome = f"viagem-mdfe-{mdfe.numero or mdfe.id}"
    if not ctes and not mdfe:
        raise HTTPException(404, "Viagem não encontrada.")

    docs = [(f"{c.chave}-cte.xml", c.arquivo_hash, f"CT-e {c.numero}") for c in ctes]
    if mdfe:
        docs.insert(0, (f"{mdfe.chave}-mdfe.xml", mdfe.arquivo_hash, f"MDF-e {mdfe.numero}"))
    xmls = _xmls(db, [h for _, h, _ in docs])
    faltando = [rotulo for _, h, rotulo in docs if h not in xmls]
    if len(faltando) == len(docs):
        raise HTTPException(404, SEM_XML)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for arquivo, h, _ in docs:
            if h in xmls:
                zf.writestr(arquivo, xmls[h])
        if faltando:
            zf.writestr("LEIA-ME.txt", "Estes documentos da viagem não estão no zip porque o XML original não foi guardado\r\n"
                        "(importados antes desta versão). Importe-os de novo para incluí-los:\r\n\r\n"
                        + "\r\n".join(faltando) + "\r\n")
    return _anexo(buf.getvalue(), f"{nome}.zip", "application/zip")


@app.get("/api/relatorios/faturamento.xlsx")
def exportar(f: Filtros = Depends(filtros), db: Session = Depends(get_db)):
    return Response(relatorio(db, f),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="faturamento.xlsx"'})


# Telas compiladas (npm run build): servidas pelo próprio backend, para rodar tudo num endereço só (iniciar.bat).
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="telas")
