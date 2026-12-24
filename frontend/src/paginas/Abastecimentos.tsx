import { useEffect, useState } from "react";
import {
  api,
  COMBUSTIVEL,
  fmt,
  type Abastecimento,
  type Filtros,
  type Opcoes,
  type SituacaoAbastecimento,
  type TotaisConsumo,
} from "../api";
import { Carregando, Recarregavel } from "../Carregamento";
import {
  BotaoExportar,
  Cabecalho,
  Erro,
  Gaveta,
  Kpi,
  Paginacao,
  useCarregar,
  Vazio,
} from "../componentes";
import { BarraFiltros } from "../filtros";
import { IconeVeiculo } from "../icones";
import { MediaViagem } from "./ConsumoViagem";
import { FormAbastecimento } from "./FormAbastecimento";
import { DetalheViagem, nomeViagem } from "./Viagens";

const LIMITE = 50;
const ABAS = {
  lancamentos: "Lançamentos",
  mes: "Por mês",
  placa: "Por placa",
  viagem: "Por viagem",
};
type Aba = keyof typeof ABAS;

/** Por que um abastecimento não tem média própria. */
const SEM_MEDIA: Record<
  Exclude<SituacaoAbastecimento, "fecha">,
  [string, string]
> = {
  base: [
    "base",
    "Primeiro tanque cheio da placa: a média começa a contar daqui.",
  ],
  recomeca: [
    "recomeçou",
    "A conta foi interrompida (km menor ou abastecimento faltando) e recomeça neste tanque cheio.",
  ],
  parcial: [
    "parcial",
    "Não encheu o tanque: os litros entram na média do próximo tanque cheio.",
  ],
  sem_base: [
    "sem base",
    "Veio antes do primeiro tanque cheio: não dá para calcular média.",
  ],
  complemento: [
    "mesma parada",
    "Mesmo km do abastecimento anterior: os litros foram somados à média dele.",
  ],
  fora: ["—", "Não entra na média de km/L."],
};

const COLUNAS = (
  <>
    <th className="num">Abastec.</th>
    <th className="num">Litros</th>
    <th className="num">Diesel</th>
    <th className="num">Preço/L</th>
    <th className="num">Km</th>
    <th className="num">Média km/L</th>
    <th className="num">Diesel/km</th>
  </>
);
const celulas = (t: TotaisConsumo) => (
  <>
    <td className="num">{t.abastecimentos}</td>
    <td className="num nowrap">{fmt.litros(t.litros)}</td>
    <td className="num nowrap">{fmt.moeda(t.valor)}</td>
    <td className="num nowrap">{fmt.preco(t.preco_medio)}</td>
    <td className="num nowrap">{t.km ? fmt.numero(t.km) : "—"}</td>
    <td className="num">
      <span className="forte">{fmt.media(t.media)}</span>
      {t.a_conferir > 0 && (
        <div
          className="txt-alerta pequeno"
          title="Inclui abastecimentos com alerta: veja em Lançamentos"
        >
          {t.a_conferir} a conferir
        </div>
      )}
    </td>
    <td className="num nowrap">{fmt.moeda(t.custo_km)}</td>
  </>
);

/** Média de cada viagem: os mesmos filtros da tela, com o período pela data da viagem. */
function PorViagem({ filtros }: { filtros: Filtros }) {
  const [inicio, setInicio] = useState(0);
  const [aberta, setAberta] = useState<string | null>(null);
  const chave = JSON.stringify(filtros);
  useEffect(() => setInicio(0), [chave]);
  const { dados, erro, carregando, recarregar } = useCarregar(
    () => api.viagens(filtros, { limite: LIMITE, inicio_pag: inicio }),
    [chave, inicio],
  );
  return (
    <>
      <Erro msg={erro} onTentar={recarregar} />
      {!dados && !erro && <Carregando />}
      {dados?.total === 0 && <Vazio>Nenhuma viagem no filtro atual.</Vazio>}
      {dados && dados.total > 0 && (
        <Recarregavel ativo={carregando}>
          <div className="tabela-envolve">
            <table className="tabela">
              <thead>
                <tr>
                  <th>Viagem</th>
                  <th>Saída</th>
                  <th>Placa</th>
                  <th>Motorista</th>
                  <th>Rota</th>
                  <th className="num">Km</th>
                  <th className="num">Média km/L</th>
                  <th className="num">Diesel</th>
                  <th className="num">Do faturamento</th>
                </tr>
              </thead>
              <tbody>
                {dados.itens.map((v) => (
                  <tr
                    key={v.ref}
                    className="clicavel"
                    onClick={() => setAberta(v.ref)}
                  >
                    <td className="nowrap">
                      <button
                        className="celula-acao forte"
                        onClick={(e) => (e.stopPropagation(), setAberta(v.ref))}
                        aria-label={`Abrir viagem ${nomeViagem(v)}`}
                      >
                        {nomeViagem(v)}
                      </button>
                    </td>
                    <td className="nowrap">
                      {fmt.data(v.inicio_viagem ?? v.emissao)}
                    </td>
                    <td className="mono nowrap">{v.placa ?? "—"}</td>
                    <td>{v.motorista_nome ?? "—"}</td>
                    <td>{v.rota}</td>
                    <td className="num nowrap">
                      {v.consumo?.km != null ? (
                        fmt.numero(v.consumo.km)
                      ) : (
                        <span className="mudo">informar</span>
                      )}
                    </td>
                    <td className="num">
                      <MediaViagem c={v.consumo} />
                    </td>
                    <td className="num nowrap">
                      {fmt.moeda(v.consumo?.custo)}
                    </td>
                    <td className="num">
                      {fmt.pct(v.consumo?.custo_faturamento)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Recarregavel>
      )}
      {dados && (
        <Paginacao
          total={dados.total}
          inicio={inicio}
          limite={LIMITE}
          onChange={setInicio}
        />
      )}
      <p className="mudo pequeno rodape">
        Clique numa viagem para informar os km de saída e chegada. Sem eles, a
        média é estimada pela do caminhão naqueles dias.
      </p>
      <DetalheViagem
        id={aberta}
        onFechar={() => setAberta(null)}
        aoMudar={recarregar}
      />
    </>
  );
}

export default function Abastecimentos({
  filtros: todos,
  setFiltros,
}: {
  filtros: Filtros;
  setFiltros: (f: Filtros) => void;
}) {
  // cliente, rota e UF ficam na URL (valem nas outras telas), mas não se aplicam a abastecimentos
  const filtros: Filtros = {
    inicio: todos.inicio,
    fim: todos.fim,
    placa: todos.placa,
    motorista: todos.motorista,
  };
  const chave = JSON.stringify(filtros);
  const [aba, setAba] = useState<Aba>("lancamentos");
  const [inicio, setInicio] = useState(0);
  const [soAlertas, setSoAlertas] = useState(false);
  const [editando, setEditando] = useState<{
    item: Abastecimento | null;
  } | null>(null);
  const [aviso, setAviso] = useState<Abastecimento | null>(null);
  const [erroAcao, setErroAcao] = useState<string | null>(null);
  useEffect(() => setInicio(0), [chave, soAlertas]);
  const { dados, erro, carregando, recarregar } = useCarregar(
    () =>
      api.abastecimentos(filtros, {
        so_alertas: soAlertas,
        limite: LIMITE,
        inicio_pag: inicio,
      }),
    [chave, soAlertas, inicio],
  );

  const opcoes: Opcoes | null = dados && {
    placas: dados.opcoes.placas,
    motoristas: dados.opcoes.motoristas,
    periodo: dados.opcoes.periodo,
    tomadores: [],
    rotas: [],
    ufs_origem: [],
    ufs_destino: [],
    emitentes: [],
  };
  const vazia = dados && dados.opcoes.placas.length === 0; // nada lançado ainda, com ou sem filtro
  const r = dados?.resumo;

  const salvo = (a: Abastecimento, continuar: boolean) => {
    setErroAcao(null);
    if (!continuar) {
      setEditando(null);
      setAviso(a.alertas.length ? a : null);
    }
    recarregar();
  };
  const excluir = async (a: Abastecimento) => {
    if (
      !window.confirm(
        `Excluir o abastecimento de ${fmt.data(a.data)} da placa ${a.placa} (${fmt.litros(a.litros)})? As médias são refeitas sem ele.`,
      )
    )
      return;
    setErroAcao(null);
    setAviso(null);
    try {
      await api.excluirAbastecimento(a.id);
      if (dados?.itens.length === 1) setInicio(Math.max(0, inicio - LIMITE));
      recarregar();
    } catch (e) {
      setErroAcao((e as Error).message);
    }
  };

  return (
    <>
      <Cabecalho
        titulo="Abastecimentos"
        sub="A média é calculada entre os abastecimentos: km rodados ÷ todos os litros colocados no caminho."
        acoes={
          <>
            {!vazia && <BotaoExportar href={api.urlExcel(filtros)} />}
            <button
              className="btn primario"
              onClick={() => (setAviso(null), setEditando({ item: null }))}
              disabled={!dados}
            >
              Novo abastecimento
            </button>
          </>
        }
      />
      {!vazia && (
        <BarraFiltros
          simples
          filtros={todos}
          setFiltros={setFiltros}
          opcoes={opcoes}
        />
      )}
      <Erro msg={erro} onTentar={recarregar} />
      <Erro msg={erroAcao} />
      {aviso && (
        <div className="aviso solto" role="status">
          <strong>Abastecimento de {aviso.placa} salvo. Confira:</strong>{" "}
          {aviso.alertas.join(" ")}
        </div>
      )}
      {vazia && <Vazio>Nenhum abastecimento lançado.</Vazio>}
      {dados && r && !vazia && (
        <Recarregavel ativo={carregando}>
          <div className="kpis">
            <Kpi
              destaque
              rotulo="Média"
              valor={r.media != null ? `${fmt.media(r.media)} km/L` : "—"}
              detalhe={
                r.km
                  ? `${fmt.km(r.km)} entre tanques cheios${r.a_conferir ? ` · inclui ${r.a_conferir} a conferir` : ""}`
                  : "falta um segundo tanque cheio"
              }
            />
            <Kpi
              rotulo="Diesel"
              valor={fmt.moedaCurta(r.valor)}
              detalhe={
                r.outros_valor
                  ? `mais ${fmt.moedaCurta(r.outros_valor)} em Arla e refrigeração`
                  : `${r.abastecimentos} abastecimentos`
              }
            />
            <Kpi rotulo="Litros" valor={fmt.litros(r.litros)} />
            <Kpi
              rotulo="Preço médio"
              valor={fmt.preco(r.preco_medio)}
              detalhe="por litro"
            />
            <Kpi rotulo="Diesel por km" valor={fmt.moeda(r.custo_km)} />
          </div>
          <div className="abas" role="tablist" aria-label="Abastecimentos">
            {(Object.keys(ABAS) as Aba[]).map((a) => (
              <button
                key={a}
                role="tab"
                aria-selected={aba === a}
                className={aba === a ? "aba ativa" : "aba"}
                onClick={() => setAba(a)}
              >
                {ABAS[a]}
              </button>
            ))}
          </div>

          {aba === "lancamentos" && (
            <>
              {(r.com_alerta > 0 || soAlertas) && (
                <div className="filtros">
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={soAlertas}
                      onChange={(e) => setSoAlertas(e.target.checked)}
                    />{" "}
                    Só os que precisam de conferência ({r.com_alerta})
                  </label>
                </div>
              )}
              {dados.total === 0 ? (
                <Vazio>Nenhum abastecimento no filtro atual.</Vazio>
              ) : (
                <div className="tabela-envolve">
                  <table className="tabela">
                    <thead>
                      <tr>
                        <th>Data</th>
                        <th>Placa</th>
                        <th className="num">Km</th>
                        <th>Combustível</th>
                        <th className="num">Litros</th>
                        <th className="num">Valor</th>
                        <th className="num">Média km/L</th>
                        <th style={{ minWidth: "11rem" }}>Posto</th>
                        <th>Motorista</th>
                        <th className="col-acao">Ações</th>
                      </tr>
                    </thead>
                    <tbody>
                      {dados.itens.map((a) => (
                        <tr key={a.id}>
                          <td className="nowrap">{fmt.data(a.data)}</td>
                          <td className="mono nowrap">{a.placa}</td>
                          <td className="num nowrap">{fmt.numero(a.km)}</td>
                          <td>{COMBUSTIVEL[a.combustivel]}</td>
                          <td className="num nowrap">{fmt.litros(a.litros)}</td>
                          <td className="num nowrap">
                            {fmt.moeda(a.valor_total)}
                            <div className="mudo pequeno">
                              {fmt.preco(a.preco_litro)}/L
                            </div>
                          </td>
                          <td className="num nowrap">
                            {a.situacao === "fecha" ? (
                              <>
                                <span className="forte">
                                  {fmt.media(a.media)}
                                </span>
                                <div className="mudo pequeno">
                                  {fmt.km(a.km_intervalo)}
                                </div>
                              </>
                            ) : (
                              <span
                                className="mudo"
                                title={SEM_MEDIA[a.situacao][1]}
                              >
                                {SEM_MEDIA[a.situacao][0]}
                              </span>
                            )}
                          </td>
                          <td>
                            {a.posto ?? <span className="mudo">—</span>}
                            {(a.cidade || a.uf) && (
                              <div className="mudo pequeno">
                                {[a.cidade, a.uf].filter(Boolean).join("/")}
                              </div>
                            )}
                            {a.alertas.map((t) => (
                              <div key={t} className="txt-alerta pequeno">
                                {t}
                              </div>
                            ))}
                          </td>
                          <td>
                            {a.motorista_nome ?? (
                              <span className="mudo">—</span>
                            )}
                          </td>
                          <td className="col-acao">
                            <div className="acoes-linha">
                              <button
                                className="btn pequeno"
                                onClick={() => (
                                  setAviso(null),
                                  setEditando({ item: a })
                                )}
                                aria-label={`Editar abastecimento de ${a.placa} em ${fmt.data(a.data)}`}
                              >
                                Editar
                              </button>
                              <button
                                className="btn pequeno perigo"
                                onClick={() => excluir(a)}
                                aria-label={`Excluir abastecimento de ${a.placa} em ${fmt.data(a.data)}`}
                              >
                                Excluir
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <Paginacao
                total={dados.total}
                inicio={inicio}
                limite={LIMITE}
                onChange={setInicio}
              />
            </>
          )}

          {aba === "mes" && (
            <>
              {dados.por_mes.length === 0 ? (
                <Vazio>Nenhum abastecimento no filtro atual.</Vazio>
              ) : (
                <div className="tabela-envolve">
                  <table className="tabela">
                    <thead>
                      <tr>
                        <th>Mês</th>
                        <th>Placa</th>
                        {COLUNAS}
                      </tr>
                    </thead>
                    {dados.por_mes.map((m) => (
                      <tbody key={m.mes} className="mes-consumo">
                        {m.placas.length > 1 && (
                          <tr className="total-mes">
                            <th scope="rowgroup">{fmt.mes(m.mes)}</th>
                            <td>Todas</td>
                            {celulas(m)}
                          </tr>
                        )}
                        {m.placas.map((p) => (
                          <tr key={p.placa}>
                            <td className="nowrap">
                              {m.placas.length === 1 ? fmt.mes(m.mes) : ""}
                            </td>
                            <td className="mono nowrap">{p.placa}</td>
                            {celulas(p)}
                          </tr>
                        ))}
                      </tbody>
                    ))}
                  </table>
                </div>
              )}
              <p className="mudo pequeno rodape">
                Os km e a média contam no mês em que o tanque foi enchido de
                novo. Litros e valor são os abastecidos no mês, por isso a
                divisão de um pelo outro pode não bater com a média.
              </p>
            </>
          )}

          {aba === "placa" &&
            (dados.por_placa.length === 0 ? (
              <Vazio>Nenhum abastecimento no filtro atual.</Vazio>
            ) : (
              <div className="tabela-envolve">
                <table className="tabela">
                  <thead>
                    <tr>
                      <th>Placa</th>
                      {COLUNAS}
                    </tr>
                  </thead>
                  <tbody>
                    {dados.por_placa.map((p) => (
                      <tr key={p.placa}>
                        <td className="nowrap">
                          <span className="com-icone">
                            <IconeVeiculo tipo="tracao" />
                            <button
                              className="celula-acao mono"
                              onClick={() => (
                                setFiltros({ ...todos, placa: p.placa }),
                                setAba("lancamentos")
                              )}
                              title={`Ver os abastecimentos de ${p.placa}`}
                            >
                              {p.placa}
                            </button>
                          </span>
                          {p.descricao && (
                            <div className="mudo pequeno">{p.descricao}</div>
                          )}
                        </td>
                        {celulas(p)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}

          {aba === "viagem" && <PorViagem filtros={filtros} />}
        </Recarregavel>
      )}

      <Gaveta
        aberta={editando !== null}
        onFechar={() => setEditando(null)}
        titulo={editando?.item ? "Editar abastecimento" : "Novo abastecimento"}
      >
        {editando && dados && (
          <FormAbastecimento
            key={editando.item?.id ?? "novo"}
            inicial={editando.item}
            placa={filtros.placa}
            ultimos={dados.ultimos}
            postos={dados.opcoes.postos}
            aoSalvar={salvo}
            aoCancelar={() => setEditando(null)}
          />
        )}
      </Gaveta>
    </>
  );
}
