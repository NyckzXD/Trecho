import type { ReactNode } from "react";
import { useState } from "react";
import { api, fmt, SITUACAO, type Filtros } from "../api";
import { BotaoExportar, Cabecalho, Erro, Gaveta, Paginacao, useCarregar, Vazio } from "../componentes";

const LIMITE = 50;

function DetalheViagem({ id, onFechar }: { id: number | null; onFechar: () => void }) {
  const { dados: v } = useCarregar(() => (id ? api.viagem(id) : Promise.resolve(null)), [id]);
  return (
    <Gaveta aberta={id !== null} onFechar={onFechar} titulo={v && v.id === id ? `Viagem · MDF-e ${v.numero}` : "Viagem"}>
      {v && v.id === id && (
        <>
          <div className="destaque-valor">
            <span className="mudo pequeno">Faturamento da viagem</span>
            <strong>{fmt.moeda(v.faturamento)}</strong>
            <span className="mudo pequeno">
              {v.ctes} CT-e{v.ctes_declarados != null && v.ctes_declarados !== v.ctes ? ` (o MDF-e declara ${v.ctes_declarados})` : ""}
            </span>
          </div>
          <dl className="campos">
            <dt>Emissão</dt>
            <dd>{fmt.dataHora(v.emissao)}</dd>
            <dt>Placa</dt>
            <dd className="mono">
              {v.placa ?? "—"}
              {v.reboques.length > 0 && <span className="mudo"> + {v.reboques.join(", ")}</span>}
            </dd>
            <dt>Motorista</dt>
            <dd>
              {v.motorista_nome ?? "—"} <span className="mudo pequeno">{fmt.cpf(v.motorista_cpf)}</span>
              {v.condutores.length > 1 && <div className="mudo pequeno">Condutores: {v.condutores.map((c) => c.nome).join(", ")}</div>}
            </dd>
            <dt>Rota</dt>
            <dd>
              {v.rota}
              {v.ufs_percurso.length > 0 && <div className="mudo pequeno">passando por {v.ufs_percurso.join(", ")}</div>}
            </dd>
            <dt>Carga</dt>
            <dd>
              {fmt.ton(v.peso_kg)} · {fmt.moeda(v.valor_carga)} em mercadorias
            </dd>
            <dt>Situação</dt>
            <dd>
              {SITUACAO[v.situacao] ?? v.situacao}
              {v.encerrado ? " · encerrado" : " · não encerrado"}
            </dd>
            <dt>Chave</dt>
            <dd className="mono pequeno">{fmt.chave(v.chave)}</dd>
          </dl>
          <h3>CT-e da viagem</h3>
          <div className="tabela-envolve">
            <table className="tabela">
              <thead>
                <tr>
                  <th>CT-e</th>
                  <th>Cliente / destino</th>
                  <th className="num">Valor</th>
                </tr>
              </thead>
              <tbody>
                {v.lista_ctes.map((c) => (
                  <tr key={c.id} className={c.situacao !== "valido" ? "riscado" : ""}>
                    <td className="nowrap">
                      {c.numero}
                      {c.situacao !== "valido" && <div className="pequeno txt-alerta">{SITUACAO[c.situacao]}</div>}
                    </td>
                    <td>
                      {c.tomador_nome}
                      <div className="mudo pequeno">{c.rota}</div>
                    </td>
                    <td className="num nowrap">{fmt.moeda(c.valor_prestacao)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {v.ctes_nao_importados.length > 0 && (
            <p className="txt-alerta pequeno">
              {v.ctes_nao_importados.length} CT-e listado(s) no MDF-e ainda não foram importados: o faturamento desta viagem está incompleto.
            </p>
          )}
        </>
      )}
    </Gaveta>
  );
}

export default function Viagens({ barra, filtros }: { barra: ReactNode; filtros: Filtros }) {
  const [busca, setBusca] = useState("");
  const [buscaAplicada, setBuscaAplicada] = useState("");
  const [inicio, setInicio] = useState(0);
  const [aberta, setAberta] = useState<number | null>(null);
  const { dados, erro, carregando } = useCarregar(
    () => api.viagens(filtros, { busca: buscaAplicada, limite: LIMITE, inicio_pag: inicio }),
    [JSON.stringify(filtros), buscaAplicada, inicio],
  );

  return (
    <>
      <Cabecalho
        titulo="Viagens"
        sub={dados ? `${fmt.numero(dados.total)} viagens (MDF-e autorizados) · ${fmt.moeda(dados.faturamento)}` : undefined}
        acoes={<BotaoExportar href={api.urlExcel(filtros)} />}
      />
      {barra}
      <div className="filtros">
        <form className="busca" onSubmit={(e) => (e.preventDefault(), setBuscaAplicada(busca), setInicio(0))}>
          <input type="search" placeholder="Número do MDF-e, placa, motorista…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar viagem" />
        </form>
        <span className="mudo pequeno">O período filtra pela data de emissão do MDF-e. Filtros de cliente e rota não se aplicam aqui.</span>
      </div>
      <Erro msg={erro} />
      {dados && dados.itens.length === 0 && !carregando && <Vazio>Nenhuma viagem no filtro atual.</Vazio>}
      {dados && dados.itens.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>MDF-e</th>
                <th>Saída</th>
                <th>Placa</th>
                <th>Motorista</th>
                <th>Rota</th>
                <th className="num">CT-e</th>
                <th className="num">Peso</th>
                <th className="num">Faturamento</th>
              </tr>
            </thead>
            <tbody>
              {dados.itens.map((v) => (
                <tr key={v.id} className="clicavel" onClick={() => setAberta(v.id)}>
                  <td className="nowrap">
                    {v.numero}
                    {!v.encerrado && <div className="pequeno mudo">em aberto</div>}
                  </td>
                  <td className="nowrap">{fmt.dataHora(v.inicio_viagem ?? v.emissao)}</td>
                  <td className="mono nowrap">{v.placa ?? "—"}</td>
                  <td>{v.motorista_nome ?? "—"}</td>
                  <td>{v.rota}</td>
                  <td className="num">{v.ctes}</td>
                  <td className="num nowrap">{fmt.ton(v.peso_kg)}</td>
                  <td className="num nowrap forte">{fmt.moeda(v.faturamento)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {dados && <Paginacao total={dados.total} inicio={inicio} limite={LIMITE} onChange={setInicio} />}
      <DetalheViagem id={aberta} onFechar={() => setAberta(null)} />
    </>
  );
}
