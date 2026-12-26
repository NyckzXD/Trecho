import type { ReactNode } from "react";
import { useState } from "react";
import { api, fmt, FONTE_CTE, SITUACAO, type Cte, type Filtros } from "../api";
import { Recarregavel } from "../Carregamento";
import { BotaoBaixar, BotaoExportar, Cabecalho, Erro, Gaveta, Paginacao, useCarregar, Vazio } from "../componentes";

const LIMITE = 50;

function DetalheCte({ c, onFechar }: { c: Cte | null; onFechar: () => void }) {
  return (
    <Gaveta aberta={c !== null} onFechar={onFechar} titulo={c ? `CT-e ${c.numero} / série ${c.serie ?? "—"}` : "CT-e"}>
      {c && (
        <>
          <div className="acoes-detalhe">
            <BotaoBaixar url={api.urlXmlCte(c.id)}>Baixar XML</BotaoBaixar>
          </div>
          <dl className="campos">
            <dt>Situação</dt>
            <dd className={c.situacao !== "valido" ? "txt-alerta" : ""}>{SITUACAO[c.situacao] ?? c.situacao}</dd>
            <dt>Emissão</dt>
            <dd>{fmt.dataHora(c.emissao)}</dd>
            <dt>Valor da prestação</dt>
            <dd className="forte">{fmt.moeda(c.valor_prestacao)}</dd>
            <dt>Componentes</dt>
            <dd>
              {Object.entries(c.componentes).map(([k, v]) => (
                <div key={k} className="pequeno">
                  {k}: {fmt.moeda(Number(v))}
                </div>
              ))}
            </dd>
            <dt>ICMS</dt>
            <dd>{fmt.moeda(c.valor_icms)}</dd>
            <dt>Tomador</dt>
            <dd>{c.tomador_nome ?? "—"}</dd>
            <dt>Remetente</dt>
            <dd>{c.remetente_nome ?? "—"}</dd>
            <dt>Destinatário</dt>
            <dd>{c.destinatario_nome ?? "—"}</dd>
            <dt>Rota</dt>
            <dd>{c.rota ?? "—"}</dd>
            <dt>Carga</dt>
            <dd>
              {c.produto ?? "—"} · {fmt.kg(c.peso_kg)} · {fmt.moeda(c.valor_carga)}
            </dd>
            <dt>Placa</dt>
            <dd className="mono">{c.placa ?? <span className="txt-alerta">não identificada</span>}</dd>
            <dt>Motorista</dt>
            <dd>{c.motorista_nome ?? <span className="txt-alerta">não identificado</span>}</dd>
            <dt>Origem</dt>
            <dd>
              {c.origem_veiculo === "manual" && "Atribuída à mão na viagem"}
              {c.origem_veiculo === "mdfe" && "MDF-e da viagem"}
              {c.origem_veiculo === "cte" && `Sem MDF-e importado; lido do ${FONTE_CTE[c.fonte_veiculo_xml ?? ""] ?? "CT-e"}`}
              {!c.origem_veiculo && <span className="mudo">sem MDF-e e sem placa no CT-e</span>}
              {(c.origem_veiculo === "mdfe" || c.origem_veiculo === "manual") && c.placa_xml && c.placa_xml !== c.placa && (
                <div className="txt-alerta pequeno">O CT-e informa outra placa: {c.placa_xml}</div>
              )}
            </dd>
            <dt>Viagem</dt>
            <dd>
              {c.mdfe_id || c.viagem_chave?.startsWith("V") ? c.viagem_nome : c.romaneio ? `Romaneio ${c.romaneio} (sem MDF-e)` : <span className="mudo">sem MDF-e nem romaneio</span>}
              {c.romaneio && !c.viagem_chave?.startsWith("R") && <div className="mudo pequeno">Romaneio {c.romaneio}</div>}
            </dd>
            <dt>NF-e</dt>
            <dd className="mono pequeno">
              {c.chaves_nfe.map((k) => (
                <div key={k}>{fmt.chave(k)}</div>
              ))}
            </dd>
            <dt>Chave</dt>
            <dd className="mono pequeno">{fmt.chave(c.chave)}</dd>
            <dt>Arquivo</dt>
            <dd className="quebra pequeno">{c.arquivo_nome}</dd>
          </dl>
        </>
      )}
    </Gaveta>
  );
}

export default function Ctes({ barra, filtros }: { barra: ReactNode; filtros: Filtros }) {
  const [situacao, setSituacao] = useState("valido");
  const [busca, setBusca] = useState("");
  const [buscaAplicada, setBuscaAplicada] = useState("");
  const [inicio, setInicio] = useState(0);
  const [aberto, setAberto] = useState<Cte | null>(null);
  const { dados, erro, carregando, recarregar } = useCarregar(
    () => api.ctes(filtros, { situacao: situacao === "todos" ? "" : situacao, busca: buscaAplicada, limite: LIMITE, inicio_pag: inicio }),
    [JSON.stringify(filtros), situacao, buscaAplicada, inicio],
  );

  return (
    <>
      <Cabecalho
        titulo="CT-e"
        sub={dados ? `${fmt.numero(dados.total)} CT-e · ${fmt.moeda(dados.faturamento)}` : undefined}
        acoes={<BotaoExportar href={api.urlExcel(filtros)} />}
      />
      {barra}
      <div className="filtros">
        <div className="chips" role="group" aria-label="Situação">
          {[
            ["valido", "Válidos"],
            ["cancelado", "Cancelados"],
            ["substituido", "Substituídos"],
            ["todos", "Todos"],
          ].map(([v, r]) => (
            <button key={v} className={situacao === v ? "chip ativo" : "chip"} onClick={() => (setSituacao(v), setInicio(0))}>
              {r}
            </button>
          ))}
        </div>
        <form className="busca" onSubmit={(e) => (e.preventDefault(), setBuscaAplicada(busca), setInicio(0))}>
          <input type="search" placeholder="Número, chave, cliente, placa…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar CT-e" />
        </form>
      </div>
      <Erro msg={erro} onTentar={recarregar} />
      {dados && dados.itens.length === 0 && !carregando && <Vazio>Nenhum CT-e no filtro atual.</Vazio>}
      {dados && dados.itens.length > 0 && (
        <Recarregavel ativo={carregando}>
          <div className={`tabela-envolve ${carregando ? "recarregando" : ""}`} aria-busy={carregando || undefined}>
            <table className="tabela">
              <thead>
                <tr>
                  <th>CT-e</th>
                  <th>Emissão</th>
                  <th>Cliente (tomador)</th>
                  <th>Rota</th>
                  <th>Placa</th>
                  <th>Motorista</th>
                  <th className="num">Peso</th>
                  <th className="num">Valor</th>
                  <th className="col-acao">XML</th>
                </tr>
              </thead>
              <tbody>
                {dados.itens.map((c) => (
                  <tr key={c.id} className={`clicavel ${c.situacao !== "valido" ? "riscado" : ""}`} onClick={() => setAberto(c)}>
                    <td className="nowrap">
                      <button className="celula-acao forte" onClick={(e) => (e.stopPropagation(), setAberto(c))} aria-label={`Abrir CT-e ${c.numero}`}>
                        {c.numero}
                      </button>
                      {c.situacao !== "valido" && <div className="pequeno txt-alerta">{SITUACAO[c.situacao]}</div>}
                    </td>
                    <td className="nowrap">{fmt.data(c.emissao)}</td>
                    <td>{c.tomador_nome}</td>
                    <td>{c.rota}</td>
                    <td className="mono nowrap">
                      {c.placa ?? <span className="mudo">—</span>}
                      {c.origem_veiculo === "manual" && (
                        <span className="tag-origem" title="Placa ou motorista atribuídos à mão na viagem">
                          manual
                        </span>
                      )}
                      {c.origem_veiculo === "cte" && (
                        <span className="tag-origem" title="Placa lida do próprio CT-e (sem MDF-e importado)">
                          CT-e
                        </span>
                      )}
                    </td>
                    <td>{c.motorista_nome ?? <span className="mudo">—</span>}</td>
                    <td className="num nowrap">{fmt.ton(c.peso_kg)}</td>
                    <td className="num nowrap forte">{fmt.moeda(c.valor_prestacao)}</td>
                    <td className="col-acao" onClick={(e) => e.stopPropagation()}>
                      <BotaoBaixar pequeno url={api.urlXmlCte(c.id)} rotulo={`Baixar XML do CT-e ${c.numero}`} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Recarregavel>
      )}
      {dados && <Paginacao total={dados.total} inicio={inicio} limite={LIMITE} onChange={setInicio} />}
      <DetalheCte c={aberto} onFechar={() => setAberto(null)} />
    </>
  );
}
