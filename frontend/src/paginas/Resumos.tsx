import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  api,
  DIMENSAO,
  fmt,
  type Dimensao,
  type Filtros,
  type Grupo,
} from "../api";
import {
  BotaoExportar,
  Cabecalho,
  Erro,
  useCarregar,
  Vazio,
} from "../componentes";
import { Carregando, Recarregavel } from "../Carregamento";
import type { Escala } from "../graficos";
import PainelComparativo from "./Comparativo";
import TabelaGasto, { ordenarGasto, type OrdemGasto } from "./TabelaGasto";
import TabelaGrupo, { ordenar, rotuloGrupo, type Ordem } from "./TabelaGrupo";
import { filtrosDaSelecao } from "./selecao";

const ABAS: Dimensao[] = [
  "placa",
  "motorista",
  "rota",
  "tomador",
  "uf_destino",
  "mes",
  "dia",
  "viagem",
];

export default function Resumos({
  barra,
  filtros,
  dimensao,
  setDimensao,
  selecao,
  setSelecao,
}: {
  barra: ReactNode;
  filtros: Filtros;
  dimensao: Dimensao;
  setDimensao: (d: Dimensao) => void;
  /** Chave da linha clicada na tabela: vale para os cards e gráficos, não para a própria tabela. */
  selecao?: string;
  setSelecao: (chave?: string) => void;
}) {
  const cronologico = dimensao === "mes" || dimensao === "dia";
  const padrao = cronologico ? "rotulo" : "faturamento";
  const [ordem, setOrdem] = useState<Ordem>(padrao);
  const [ordemGasto, setOrdemGasto] = useState<OrdemGasto>(padrao);
  useEffect(
    () => (setOrdem(padrao), setOrdemGasto(padrao)),
    [dimensao, padrao],
  );

  const filtrosPainel = filtrosDaSelecao(dimensao, selecao, filtros);
  const chavePainel = JSON.stringify(filtrosPainel);
  // a escala escolhida à mão vale enquanto o período for o mesmo (trocar de placa a mantém); noutro período o servidor decide
  const chavePeriodo = `${filtrosPainel.inicio ?? ""}|${filtrosPainel.fim ?? ""}`;
  const [escolha, setEscolha] = useState<{
    chave: string;
    escala: Escala;
  } | null>(null);
  const escala = escolha?.chave === chavePeriodo ? escolha.escala : undefined;
  const painel = useCarregar(
    () => api.comparativo(filtrosPainel, escala),
    [chavePainel, escala],
  );

  // guarda de qual aba vieram os dados: ao trocar de aba, não mostra (nem ordena) as linhas da aba anterior
  const carga = useCarregar(
    () =>
      api.comparativoPor(dimensao, filtros).then((t) => ({ dimensao, ...t })),
    [dimensao, JSON.stringify(filtros)],
  );
  const tabela = carga.dados?.dimensao === dimensao ? carga.dados : null;

  const topo = useRef<HTMLDivElement>(null);
  const selecionar = (g: Grupo) => {
    if (g.chave === selecao) return setSelecao(undefined);
    if (cronologico && g.chave === "-") return; // sem data não há período para mostrar
    setSelecao(g.chave);
    // a tabela fica abaixo dos gráficos: sem subir, o clique pareceria não ter feito nada
    topo.current?.scrollIntoView({ block: "start" });
  };
  const linha: Grupo | undefined =
    selecao == null
      ? undefined
      : tabela?.linhas.find((g) => g.chave === selecao);
  const nomeSelecao =
    selecao == null
      ? ""
      : linha
        ? rotuloGrupo(dimensao, linha)
        : cronologico
          ? dimensao === "mes"
            ? fmt.mes(selecao)
            : fmt.data(selecao)
          : selecao;
  const periodo = painel.dados?.resumo.periodo;

  return (
    <>
      <Cabecalho
        titulo="Resumos"
        sub={
          painel.dados
            ? periodo?.inicio
              ? `CT-e emitidos de ${fmt.data(periodo.inicio)} a ${fmt.data(periodo.fim)}`
              : "Nenhum CT-e no filtro"
            : undefined
        }
        acoes={<BotaoExportar href={api.urlExcel(filtrosPainel)} />}
      />
      {barra}
      <div ref={topo} className="topo-comparativo" />
      {selecao != null && (
        <p className="selecao-ativa" role="status">
          <span>Cards e gráficos só de</span>
          <button
            className="pilula"
            onClick={() => setSelecao(undefined)}
            title="Voltar a mostrar todos"
          >
            {DIMENSAO[dimensao]}: {nomeSelecao}{" "}
            <span aria-hidden="true">×</span>
          </button>
        </p>
      )}
      <Erro msg={painel.erro} onTentar={painel.recarregar} />
      {!painel.dados && !painel.erro && <Carregando />}
      {painel.dados && (
        <Recarregavel ativo={painel.carregando}>
          {!painel.dados.tem_gasto && (
            <p className="aviso neutro aviso-gasto">
              Os abastecimentos não têm cliente, rota, UF nem filial. Com esse
              recorte, a tela mostra só o faturamento.
            </p>
          )}
          <PainelComparativo
            dados={painel.dados}
            setEscala={(e) => setEscolha({ chave: chavePeriodo, escala: e })}
          />
        </Recarregavel>
      )}

      <section className="cartao detalhamento">
        <h2>Detalhamento</h2>
        <div className="abas" role="tablist" aria-label="Detalhar por">
          {ABAS.map((d) => (
            <button
              key={d}
              role="tab"
              aria-selected={dimensao === d}
              className={dimensao === d ? "aba ativa" : "aba"}
              onClick={() => setDimensao(d)}
            >
              {DIMENSAO[d]}
            </button>
          ))}
        </div>
        <Erro msg={carga.erro} onTentar={carga.recarregar} />
        {!tabela && !carga.erro && <Carregando />}
        {tabela && tabela.linhas.length === 0 && (
          <Vazio>Nada no filtro atual.</Vazio>
        )}
        {tabela && tabela.linhas.length > 0 && (
          <Recarregavel ativo={carga.carregando} semLogo>
            {tabela.tem_gasto ? (
              <TabelaGasto
                dimensao={dimensao}
                dados={ordenarGasto(tabela.linhas, ordemGasto, cronologico)}
                ordem={ordemGasto}
                setOrdem={setOrdemGasto}
                selecionada={selecao}
                onSelecionar={selecionar}
              />
            ) : (
              <TabelaGrupo
                dimensao={dimensao}
                dados={ordenar(tabela.linhas, ordem, cronologico)}
                ordem={ordem}
                setOrdem={setOrdem}
                selecionada={selecao}
                onSelecionar={dimensao === "viagem" ? undefined : selecionar}
              />
            )}
          </Recarregavel>
        )}
      </section>
      <p className="mudo pequeno rodape">
        Gasto = abastecimentos lançados: diesel, Arla 32 e diesel do aparelho de
        refrigeração. Diesel por km conta só o diesel do motor.
        {dimensao !== "viagem" &&
          " Clique numa linha da tabela para ver só ela nos cards e gráficos."}
      </p>
    </>
  );
}
