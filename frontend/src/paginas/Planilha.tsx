import { useState } from "react";
import { api, fmt } from "../api";
import { BotaoExportar, Cabecalho, Erro, Paginacao, useCarregar, Vazio } from "../componentes";

const LIMITE = 100;

export default function Planilha() {
  const [comPendencia, setComPendencia] = useState(false);
  const [busca, setBusca] = useState("");
  const [buscaAplicada, setBuscaAplicada] = useState("");
  const [inicio, setInicio] = useState(0);
  const { dados, erro, carregando } = useCarregar(
    () => api.registros({ busca: buscaAplicada, com_pendencia: comPendencia, limite: LIMITE, inicio }),
    [buscaAplicada, comPendencia, inicio],
  );

  return (
    <>
      <Cabecalho
        titulo="Planilha de controle"
        sub={dados ? `${dados.total} lançamentos importados` : undefined}
        acoes={<BotaoExportar href="/api/relatorios/planilha.xlsx">Exportar planilha conferida</BotaoExportar>}
      />
      <div className="filtros">
        <label className="check">
          <input type="checkbox" checked={comPendencia} onChange={(e) => (setComPendencia(e.target.checked), setInicio(0))} />
          Só com inconsistências
        </label>
        <form className="busca" onSubmit={(e) => (e.preventDefault(), setBuscaAplicada(busca), setInicio(0))}>
          <input type="search" placeholder="Número, chave, placa…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar" />
        </form>
      </div>
      <Erro msg={erro} />
      {dados && dados.itens.length === 0 && !carregando && <Vazio>Nenhum lançamento. Importe uma planilha na tela Importar arquivos.</Vazio>}
      {dados && dados.itens.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Origem</th>
                <th className="num">Número</th>
                <th>Chave</th>
                <th>Data</th>
                <th>Placa</th>
                <th className="num">Peso</th>
                <th className="num">Valor</th>
                <th className="num">Pendências</th>
              </tr>
            </thead>
            <tbody>
              {dados.itens.map((r) => (
                <tr key={r.id}>
                  <td className="nowrap">
                    L{r.linha}
                    <div className="mudo pequeno">{r.aba ?? r.planilha}</div>
                  </td>
                  <td className="num">{r.numero ?? "—"}</td>
                  <td className="mono pequeno">{r.chave ?? "—"}</td>
                  <td className="nowrap">{fmt.data(r.data)}</td>
                  <td className="mono">{r.placa ?? "—"}</td>
                  <td className="num nowrap">{r.peso_kg != null ? `${fmt.numero(r.peso_kg)} kg` : "—"}</td>
                  <td className="num nowrap">{fmt.moeda(r.valor)}</td>
                  <td className="num">{r.inconsistencias > 0 ? <span className="contador">{r.inconsistencias}</span> : <span className="ok">✓</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {dados && <Paginacao total={dados.total} inicio={inicio} limite={LIMITE} onChange={setInicio} />}
    </>
  );
}
