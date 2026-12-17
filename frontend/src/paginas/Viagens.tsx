import type { ReactNode } from "react";
import { useState } from "react";
import { api, fmt, SITUACAO, type Filtros, type Viagem } from "../api";
import { BotaoExportar, Cabecalho, Erro, Esqueleto, Gaveta, Paginacao, useCarregar, Vazio } from "../componentes";

const LIMITE = 50;

const nomeViagem = (v: Viagem) => (v.tipo === "mdfe" ? `MDF-e ${v.numero}` : `Romaneio ${v.romaneio}`);

function DetalheViagem({ id, onFechar }: { id: string | null; onFechar: () => void }) {
  const { dados: v, erro, recarregar } = useCarregar(() => (id ? api.viagem(id) : Promise.resolve(null)), [id]);
  return (
    <Gaveta aberta={id !== null} onFechar={onFechar} titulo={v && v.ref === id ? `Viagem · ${nomeViagem(v)}` : "Viagem"}>
      <Erro msg={erro} onTentar={recarregar} />
      {!erro && !(v && v.ref === id) && <Esqueleto tipo="tabela" linhas={8} />}
      {v && v.ref === id && (
        <>
          <div className="destaque-valor">
            <span className="mudo pequeno">Faturamento da viagem</span>
            <strong>{fmt.moeda(v.faturamento)}</strong>
            <span className="mudo pequeno">
              {v.ctes} CT-e{v.ctes_declarados != null && v.ctes_declarados !== v.ctes ? ` (o MDF-e declara ${v.ctes_declarados})` : ""}
            </span>
          </div>
          {v.tipo === "romaneio" && (
            <p className="aviso neutro pequeno">
              Sem MDF-e importado: estes CT-e foram agrupados pelo número de romaneio informado neles. Placa e motorista só aparecem
              se o próprio CT-e informar; importe o MDF-e da viagem para completá-los.
            </p>
          )}
          <dl className="campos">
            <dt>{v.tipo === "romaneio" ? "Primeiro CT-e" : "Emissão"}</dt>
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
            {v.tipo === "mdfe" && (
              <>
                <dt>Situação</dt>
                <dd>
                  {SITUACAO[v.situacao] ?? v.situacao}
                  {v.encerrado ? " · encerrado" : " · não encerrado"}
                </dd>
                <dt>Chave</dt>
                <dd className="mono pequeno">{fmt.chave(v.chave)}</dd>
              </>
            )}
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
  const [aberta, setAberta] = useState<string | null>(null);
  const { dados, erro, carregando, recarregar } = useCarregar(
    () => api.viagens(filtros, { busca: buscaAplicada, limite: LIMITE, inicio_pag: inicio }),
    [JSON.stringify(filtros), buscaAplicada, inicio],
  );

  return (
    <>
      <Cabecalho
        titulo="Viagens"
        sub={dados ? `${fmt.numero(dados.total)} viagens (MDF-e autorizados e romaneios sem MDF-e) · ${fmt.moeda(dados.faturamento)}` : undefined}
        acoes={<BotaoExportar href={api.urlExcel(filtros)} />}
      />
      {barra}
      <div className="filtros">
        <form className="busca" onSubmit={(e) => (e.preventDefault(), setBuscaAplicada(busca), setInicio(0))}>
          <input type="search" placeholder="Número do MDF-e, romaneio, placa, motorista…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar viagem" />
        </form>
        <span className="mudo pequeno">O período filtra pela emissão do MDF-e (nos romaneios, pela emissão dos CT-e). Filtros de cliente e rota não se aplicam aos MDF-e.</span>
      </div>
      <Erro msg={erro} onTentar={recarregar} />
      {!dados && !erro && <Esqueleto tipo="tabela" linhas={10} />}
      {dados && dados.itens.length === 0 && !carregando && <Vazio>Nenhuma viagem no filtro atual.</Vazio>}
      {dados && dados.itens.length > 0 && (
        <div className={`tabela-envolve ${carregando ? "recarregando" : ""}`} aria-busy={carregando || undefined}>
          <table className="tabela">
            <thead>
              <tr>
                <th>Viagem</th>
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
                <tr key={v.ref} className="clicavel" onClick={() => setAberta(v.ref)}>
                  <td className="nowrap">
                    <button className="celula-acao forte" onClick={(e) => (e.stopPropagation(), setAberta(v.ref))} aria-label={`Abrir viagem ${nomeViagem(v)}`}>
                      {nomeViagem(v)}
                    </button>
                    {v.tipo === "mdfe" && !v.encerrado && <div className="pequeno mudo">em aberto</div>}
                    {v.tipo === "romaneio" && <div className="pequeno mudo">sem MDF-e</div>}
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
