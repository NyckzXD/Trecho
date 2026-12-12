import { useState } from "react";
import { api, fmt, qs } from "../api";
import { BotaoExportar, Cabecalho, Erro, Paginacao, useCarregar, Vazio } from "../componentes";
import DetalheDocumento from "./DetalheDocumento";

const LIMITE = 50;

export default function Documentos({ filtroInicial }: { filtroInicial: Record<string, string> }) {
  const [tipo, setTipo] = useState(filtroInicial.tipo ?? "");
  const [comPendencia, setComPendencia] = useState(false);
  const [busca, setBusca] = useState("");
  const [buscaAplicada, setBuscaAplicada] = useState("");
  const [inicio, setInicio] = useState(0);
  const [aberto, setAberto] = useState<number | null>(null);
  const filtros = { tipo, busca: buscaAplicada, com_pendencia: comPendencia };
  const { dados, erro, carregando } = useCarregar(() => api.documentos({ ...filtros, limite: LIMITE, inicio }), [tipo, buscaAplicada, comPendencia, inicio]);

  return (
    <>
      <Cabecalho
        titulo="Documentos"
        sub={dados ? `${dados.total} documentos` : undefined}
        acoes={<BotaoExportar href={`/api/relatorios/documentos.xlsx${qs(filtros)}`} />}
      />
      <div className="filtros">
        <div className="chips" role="group" aria-label="Tipo">
          {[
            ["", "Todos"],
            ["NFe", "NF-e"],
            ["CTe", "CT-e"],
          ].map(([v, r]) => (
            <button key={v} className={tipo === v ? "chip ativo" : "chip"} onClick={() => (setTipo(v), setInicio(0))}>
              {r}
            </button>
          ))}
        </div>
        <label className="check">
          <input type="checkbox" checked={comPendencia} onChange={(e) => (setComPendencia(e.target.checked), setInicio(0))} />
          Só com inconsistências
        </label>
        <form className="busca" onSubmit={(e) => (e.preventDefault(), setBuscaAplicada(busca), setInicio(0))}>
          <input type="search" placeholder="Número, chave, emitente, placa…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar" />
        </form>
      </div>
      <Erro msg={erro} />
      {dados && dados.itens.length === 0 && !carregando && <Vazio>Nenhum documento encontrado.</Vazio>}
      {dados && dados.itens.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Tipo</th>
                <th className="num">Número</th>
                <th>Emissão</th>
                <th>Emitente</th>
                <th>Trajeto / destinatário</th>
                <th>Placa</th>
                <th className="num">Valor</th>
                <th className="num">Pendências</th>
              </tr>
            </thead>
            <tbody>
              {dados.itens.map((d) => (
                <tr key={d.id} className="clicavel" onClick={() => setAberto(d.id)}>
                  <td>
                    <span className={`tag tag-${d.tipo}`}>{d.tipo === "NFe" ? "NF-e" : "CT-e"}</span>
                  </td>
                  <td className="num">
                    {d.numero}
                    <span className="mudo">/{d.serie}</span>
                  </td>
                  <td className="nowrap">{fmt.data(d.data_emissao)}</td>
                  <td>
                    {d.emitente_nome}
                    <div className="mudo pequeno">{fmt.cnpj(d.emitente_cnpj)}</div>
                  </td>
                  <td>
                    {d.tipo === "CTe" ? `${d.municipio_origem ?? "—"} → ${d.municipio_destino ?? "—"}` : d.destinatario_nome}
                  </td>
                  <td className="mono">{d.placa ?? "—"}</td>
                  <td className="num nowrap">{fmt.moeda(d.valor_total)}</td>
                  <td className="num">{d.inconsistencias > 0 ? <span className="contador">{d.inconsistencias}</span> : <span className="ok">✓</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {dados && <Paginacao total={dados.total} inicio={inicio} limite={LIMITE} onChange={setInicio} />}
      <DetalheDocumento id={aberto} onFechar={() => setAberto(null)} />
    </>
  );
}
