import type { ReactNode } from "react";
import { useState } from "react";
import { api, DIMENSAO, fmt, type Dimensao, type Filtros } from "../api";
import { BotaoExportar, Cabecalho, Erro, useCarregar, Vazio } from "../componentes";
import { Carregando, Recarregavel } from "../Carregamento";
import type { Navegar } from "../App";
import TabelaGrupo, { ordenar, type Ordem } from "./TabelaGrupo";
import { filtroDoGrupo } from "./selecao";

const ABAS: Dimensao[] = ["placa", "motorista", "rota", "tomador", "uf_destino", "mes", "dia", "viagem"];

export default function Resumos({ barra, filtros, setFiltros, dimensao, setDimensao }: {
  barra: ReactNode; filtros: Filtros; setFiltros: (f: Filtros) => void; dimensao: Dimensao; setDimensao: (d: Dimensao) => void; navegar: Navegar;
}) {
  const cronologico = dimensao === "mes" || dimensao === "dia";
  const [ordem, setOrdem] = useState<Ordem>(cronologico ? "rotulo" : "faturamento");
  // guarda de qual aba vieram os dados: ao trocar de aba, não mostra (nem ordena) as linhas da aba anterior
  const carga = useCarregar(() => api.agrupado(dimensao, filtros).then((linhas) => ({ dimensao, linhas })), [dimensao, JSON.stringify(filtros)]);
  const { erro, recarregar } = carga;
  const dados = carga.dados?.dimensao === dimensao ? carga.dados.linhas : null;
  const carregando = carga.carregando || !dados;
  const total = dados?.reduce((s, g) => s + g.faturamento, 0) ?? 0;

  return (
    <>
      <Cabecalho
        titulo="Resumos"
        sub={dados ? `${dados.length} ${DIMENSAO[dimensao].toLowerCase()}${dados.length === 1 ? "" : "s"} · ${fmt.moeda(total)}` : undefined}
        acoes={<BotaoExportar href={api.urlExcel(filtros)} />}
      />
      {barra}
      <div className="abas" role="tablist">
        {ABAS.map((d) => (
          <button
            key={d}
            role="tab"
            aria-selected={dimensao === d}
            className={dimensao === d ? "aba ativa" : "aba"}
            onClick={() => {
              setDimensao(d);
              setOrdem(d === "mes" || d === "dia" ? "rotulo" : "faturamento");
            }}
          >
            {DIMENSAO[d]}
          </button>
        ))}
      </div>
      <Erro msg={erro} onTentar={recarregar} />
      {!dados && !erro && <Carregando />}
      {dados && dados.length === 0 && !carregando && <Vazio>Nenhum CT-e no filtro atual.</Vazio>}
      {dados && dados.length > 0 && (
        <Recarregavel ativo={carga.carregando}>
          <TabelaGrupo
            dimensao={dimensao}
            dados={ordenar(dados, ordem, cronologico)}
            ordem={ordem}
            setOrdem={setOrdem}
            recarregando={carga.carregando}
            onSelecionar={dimensao === "viagem" ? undefined : (g) => {
              const f = filtroDoGrupo(dimensao, g, filtros);
              if (f) setFiltros(f);
            }}
          />
        </Recarregavel>
      )}
    </>
  );
}
