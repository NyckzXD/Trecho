import type { ReactNode } from "react";
import { useState } from "react";
import { api, DIMENSAO, fmt, SITUACAO, type Dimensao, type Filtros } from "../api";
import { BotaoExportar, Cabecalho, Erro, Esqueleto, Kpi, useCarregar } from "../componentes";
import type { Navegar } from "../App";
import TabelaGrupo from "./TabelaGrupo";
import GraficoTempo from "./GraficoTempo";
import GradeSerie from "./GradeSerie";
import { filtroDoGrupo } from "./selecao";

const BLOCOS: Dimensao[] = ["placa", "motorista", "rota", "tomador"];
const TOP = 8;

/** Até ~2 meses de dados o gráfico abre por dia; acima disso, por mês. */
function escalaPara(p?: { inicio: string | null; fim: string | null }): "dia" | "mes" {
  if (!p?.inicio || !p.fim) return "dia";
  const dias = (Date.parse(p.fim.slice(0, 10)) - Date.parse(p.inicio.slice(0, 10))) / 86_400_000;
  return dias > 62 ? "mes" : "dia";
}

function Bloco({ d, filtros, setFiltros, navegar }: { d: Dimensao; filtros: Filtros; setFiltros: (f: Filtros) => void; navegar: Navegar }) {
  const { dados, erro, carregando, recarregar } = useCarregar(() => api.agrupado(d, filtros), [d, JSON.stringify(filtros)]);
  return (
    <section className="cartao">
      <div className="cartao-topo">
        <h2>Por {DIMENSAO[d].toLowerCase()}</h2>
        {dados && dados.length > TOP && (
          <button className="link" onClick={() => navegar("resumos", { dimensao: d })}>
            Ver todos ({dados.length})
          </button>
        )}
      </div>
      <Erro msg={erro} onTentar={recarregar} />
      {!dados && !erro && <Esqueleto tipo="tabela" linhas={TOP} />}
      {dados && dados.length === 0 && <p className="mudo">Nada no filtro atual.</p>}
      {dados && dados.length > 0 && (
        <TabelaGrupo dimensao={d} dados={dados.slice(0, TOP)} compacta recarregando={carregando} onSelecionar={(g) => {
          const f = filtroDoGrupo(d, g, filtros);
          if (f) setFiltros(f);
        }} />
      )}
    </section>
  );
}

export default function Painel({ barra, filtros, setFiltros, navegar, aposMudanca, temDados }: {
  barra: ReactNode; filtros: Filtros; setFiltros: (f: Filtros) => void; navegar: Navegar; aposMudanca: () => void; temDados: boolean;
}) {
  const chave = JSON.stringify(filtros);
  const { dados: r, erro, recarregar } = useCarregar(() => api.resumo(filtros), [chave]);
  const [ocupado, setOcupado] = useState(false);
  const [erroAcao, setErroAcao] = useState<string | null>(null);

  if (!temDados) {
    const exemplo = async () => {
      setOcupado(true);
      setErroAcao(null);
      try {
        await api.exemplos();
        aposMudanca();
      } catch (e) {
        setErroAcao((e as Error).message);
      } finally {
        setOcupado(false);
      }
    };
    return (
      <>
        <Cabecalho titulo="Visão geral" />
        <section className="boas-vindas">
          <h2>Nenhum XML importado ainda</h2>
          <p>
            Envie os XMLs de CT-e e MDF-e (soltos ou em .zip, com os eventos de cancelamento se tiver). O sistema liga cada CT-e à viagem do MDF-e e calcula o faturamento
            por placa, motorista, rota, cliente e período.
          </p>
          <div className="linha-botoes">
            <button className="btn primario" onClick={() => navegar("importar")}>
              Importar XML
            </button>
            <button className="btn" onClick={exemplo} disabled={ocupado}>
              {ocupado ? "Carregando exemplo…" : "Carregar dados de exemplo"}
            </button>
          </div>
          <Erro msg={erroAcao} />
        </section>
      </>
    );
  }

  return (
    <>
      <Cabecalho
        titulo="Visão geral"
        sub={r?.periodo.inicio ? `CT-e emitidos de ${fmt.data(r.periodo.inicio)} a ${fmt.data(r.periodo.fim)}` : "Nenhum CT-e no filtro"}
        acoes={<BotaoExportar href={api.urlExcel(filtros)}>Exportar Excel</BotaoExportar>}
      />
      {barra}
      <Erro msg={erro} onTentar={recarregar} />
      {!r && !erro && <Esqueleto tipo="kpis" />}
      {r && (
        <>
          <section className="kpis">
            <Kpi destaque rotulo="Faturamento" valor={fmt.moeda(r.faturamento)} detalhe={`${fmt.numero(r.ctes)} CT-e válidos`} />
            <Kpi rotulo="Viagens" valor={fmt.numero(r.viagens)} detalhe={`média ${fmt.moeda(r.media_por_viagem)}`} />
            <Kpi rotulo="Ticket médio por CT-e" valor={fmt.moeda(r.ticket_medio_cte)} />
            <Kpi rotulo="Peso transportado" valor={fmt.ton(r.peso_kg)} detalhe={`${fmt.moeda(r.frete_por_tonelada)} por tonelada`} />
            <Kpi rotulo="Frota e equipe" valor={`${r.placas} ${r.placas === 1 ? "placa" : "placas"}`} detalhe={`${r.motoristas} ${r.motoristas === 1 ? "motorista" : "motoristas"} · ${r.clientes} ${r.clientes === 1 ? "cliente" : "clientes"}`} />
          </section>
          {(r.sem_placa.ctes > 0 || r.placa_pelo_cte.ctes > 0 || r.atribuido_manual.ctes > 0 || r.por_romaneio.ctes > 0 || r.fora_do_faturamento.length > 0) && (
            <div className="avisos">
              {r.sem_placa.ctes > 0 && (
                <button className="aviso" onClick={() => setFiltros({ ...filtros, placa: "-" })}>
                  <strong>{fmt.moeda(r.sem_placa.faturamento)}</strong> em {r.sem_placa.ctes} CT-e sem placa identificada: não têm MDF-e importado nem placa
                  informada no próprio CT-e.
                </button>
              )}
              {r.por_romaneio.ctes > 0 && (
                <button className="aviso neutro" onClick={() => navegar("viagens")}>
                  {fmt.numero(r.por_romaneio.ctes)} CT-e sem MDF-e ({fmt.moedaCurta(r.por_romaneio.faturamento)}) foram agrupados em{" "}
                  {r.por_romaneio.viagens} {r.por_romaneio.viagens === 1 ? "viagem" : "viagens"} pelo romaneio.
                </button>
              )}
              {r.placa_pelo_cte.ctes > 0 && (
                <div className="aviso neutro">
                  {r.placa_pelo_cte.ctes} CT-e sem MDF-e ({fmt.moedaCurta(r.placa_pelo_cte.faturamento)}) tiveram placa ou motorista lidos do próprio CT-e.
                </div>
              )}
              {r.atribuido_manual.ctes > 0 && (
                <button className="aviso neutro" onClick={() => navegar("viagens")}>
                  {fmt.numero(r.atribuido_manual.ctes)} CT-e ({fmt.moedaCurta(r.atribuido_manual.faturamento)}) estão em viagens com placa ou motorista
                  atribuídos à mão.
                </button>
              )}
              {r.fora_do_faturamento.length > 0 && (
                <button className="aviso neutro" onClick={() => navegar("ctes")}>
                  Fora do faturamento:{" "}
                  {r.fora_do_faturamento.map((x) => `${x.ctes} ${SITUACAO[x.situacao]?.toLowerCase() ?? x.situacao} (${fmt.moedaCurta(x.valor)})`).join(", ")}.
                </button>
              )}
            </div>
          )}
        </>
      )}
      <GraficoTempo filtros={filtros} setFiltros={setFiltros} escalaInicial={escalaPara(r?.periodo)} />
      <GradeSerie filtros={filtros} setFiltros={setFiltros} escalaInicial={escalaPara(r?.periodo)} />
      <div className="grade-2">
        {BLOCOS.map((d) => (
          <Bloco key={d} d={d} filtros={filtros} setFiltros={setFiltros} navegar={navegar} />
        ))}
      </div>
      <p className="mudo pequeno rodape">
        Faturamento = soma do valor da prestação (vTPrest) dos CT-e autorizados, sem cancelados, substituídos ou anulados, pela data de emissão do CT-e. Placa e motorista vêm do
        MDF-e que transportou o CT-e; sem MDF-e, do que o próprio CT-e informar. Clique numa linha para filtrar.
      </p>
    </>
  );
}
