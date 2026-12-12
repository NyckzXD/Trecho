import { useState } from "react";
import { api, CATEGORIA, qs, SEVERIDADE, type Categoria, type Severidade } from "../api";
import { BotaoExportar, Cabecalho, Erro, Paginacao, SevBadge, useCarregar, Vazio } from "../componentes";
import DetalheDocumento from "./DetalheDocumento";

const LIMITE = 50;

export default function Inconsistencias({ filtroInicial }: { filtroInicial: Record<string, string> }) {
  const [severidade, setSeveridade] = useState(filtroInicial.severidade ?? "");
  const [categoria, setCategoria] = useState(filtroInicial.categoria ?? "");
  const [codigo, setCodigo] = useState(filtroInicial.codigo ?? "");
  const [busca, setBusca] = useState("");
  const [buscaAplicada, setBuscaAplicada] = useState("");
  const [inicio, setInicio] = useState(0);
  const [aberta, setAberta] = useState<number | null>(null);
  const [docAberto, setDocAberto] = useState<number | null>(null);

  const filtros = { severidade, categoria, codigo, busca: buscaAplicada };
  const catalogo = useCarregar(api.catalogo, []);
  const { dados, erro, carregando } = useCarregar(() => api.inconsistencias({ ...filtros, limite: LIMITE, inicio }), [severidade, categoria, codigo, buscaAplicada, inicio]);

  const mudar = (f: () => void) => {
    f();
    setInicio(0);
  };

  return (
    <>
      <Cabecalho
        titulo="Inconsistências"
        sub={dados ? `${dados.total} encontradas com os filtros atuais` : undefined}
        acoes={<BotaoExportar href={`/api/relatorios/inconsistencias.xlsx${qs(filtros)}`} />}
      />

      <div className="filtros">
        <div className="chips" role="group" aria-label="Gravidade">
          <button className={!severidade ? "chip ativo" : "chip"} onClick={() => mudar(() => setSeveridade(""))}>
            Todas
          </button>
          {(Object.keys(SEVERIDADE) as Severidade[]).map((s) => (
            <button key={s} className={severidade === s ? `chip ativo chip-${s}` : `chip chip-${s}`} onClick={() => mudar(() => setSeveridade(s))}>
              {SEVERIDADE[s]}
            </button>
          ))}
        </div>
        <label>
          <span className="sr">Categoria</span>
          <select value={categoria} onChange={(e) => mudar(() => setCategoria(e.target.value))}>
            <option value="">Todas as categorias</option>
            {(Object.keys(CATEGORIA) as Categoria[]).map((c) => (
              <option key={c} value={c}>
                {CATEGORIA[c]}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="sr">Tipo de problema</span>
          <select value={codigo} onChange={(e) => mudar(() => setCodigo(e.target.value))}>
            <option value="">Todos os problemas</option>
            {catalogo.dados?.map((c) => (
              <option key={c.codigo} value={c.codigo}>
                {c.titulo}
              </option>
            ))}
          </select>
        </label>
        <form
          className="busca"
          onSubmit={(e) => {
            e.preventDefault();
            mudar(() => setBuscaAplicada(busca));
          }}
        >
          <input type="search" placeholder="Buscar número, chave, placa…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar" />
        </form>
      </div>

      <Erro msg={erro} />
      {dados && dados.itens.length === 0 && !carregando && <Vazio>Nenhuma inconsistência com esses filtros.</Vazio>}
      {dados && dados.itens.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Gravidade</th>
                <th>Problema</th>
                <th>Documento</th>
                <th className="num">No XML</th>
                <th className="num">Na planilha</th>
              </tr>
            </thead>
            <tbody>
              {dados.itens.map((i) => (
                <FragmentoLinha key={i.id} i={i} aberta={aberta === i.id} alternar={() => setAberta(aberta === i.id ? null : i.id)} abrirDoc={setDocAberto} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {dados && <Paginacao total={dados.total} inicio={inicio} limite={LIMITE} onChange={setInicio} />}
      <DetalheDocumento id={docAberto} onFechar={() => setDocAberto(null)} />
    </>
  );
}

function FragmentoLinha({ i, aberta, alternar, abrirDoc }: {
  i: import("../api").Inconsistencia; aberta: boolean; alternar: () => void; abrirDoc: (id: number) => void;
}) {
  return (
    <>
      <tr className={`clicavel ${aberta ? "aberta" : ""}`} onClick={alternar}>
        <td>
          <SevBadge s={i.severidade} />
        </td>
        <td>
          <div className="titulo-linha">{i.titulo}</div>
          <div className="mudo pequeno">{i.descricao}</div>
        </td>
        <td className="nowrap">
          {i.documento ? (
            <>
              {i.documento.tipo === "NFe" ? "NF-e" : "CT-e"} {i.documento.numero}
              <div className="mudo pequeno">{i.documento.emitente_nome}</div>
            </>
          ) : i.registro ? (
            <>
              Planilha, linha {i.registro.linha}
              <div className="mudo pequeno">{i.registro.aba ?? i.registro.planilha}</div>
            </>
          ) : (
            "—"
          )}
        </td>
        <td className="num nowrap">{i.valor_documento ?? "—"}</td>
        <td className="num nowrap">{i.valor_registro ?? "—"}</td>
      </tr>
      {aberta && (
        <tr className="detalhe-linha">
          <td colSpan={5}>
            <div className="acao">
              <strong>O que fazer:</strong> {i.acao_sugerida}
            </div>
            <div className="meta">
              <span>
                Código <code>{i.codigo}</code>
              </span>
              {i.documento && <span>Arquivo {i.documento.arquivo_nome}</span>}
              {i.registro && (
                <span>
                  {i.registro.planilha} · {i.registro.aba} · linha {i.registro.linha}
                </span>
              )}
              {i.documento && (
                <button className="btn pequeno" onClick={() => abrirDoc(i.documento!.id)}>
                  Abrir documento
                </button>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
