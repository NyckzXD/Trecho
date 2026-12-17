import { useEffect, useState } from "react";
import { api, DIMENSAO, fmt, type Dimensao, type Filtros, type Grupo, type Serie } from "../api";
import { Erro, useCarregar } from "../componentes";
import { atrasoColuna, coluna, escalaY, formatar, MEDIDAS, rotuloX, useGeracao, useLargura, type Escala, type Medida } from "../graficos";
import { filtroDoGrupo } from "./selecao";

const DIMENSOES: { id: Dimensao; rotulo: string; plural: string }[] = [
  { id: "placa", rotulo: "Placa", plural: "placas" },
  { id: "motorista", rotulo: "Motorista", plural: "motoristas" },
  { id: "tomador", rotulo: "Cliente", plural: "clientes" },
  { id: "rota", rotulo: "Rota", plural: "rotas" },
];

const ALTURA = 76;

type GrupoSerie = Serie["grupos"][number];

/** Um minigráfico: colunas (ou linha, com muitos dias) de um grupo, na escala comum a todos. */
function Mini({ g, periodos, escala, medida, topo, nomeOutros, geracao, onFiltrarGrupo, onFiltrarPeriodo }: {
  g: GrupoSerie;
  periodos: string[];
  escala: Escala;
  medida: Medida;
  topo: number;
  nomeOutros: string;
  geracao: number;
  onFiltrarGrupo?: () => void;
  onFiltrarPeriodo?: (periodo: string) => void;
}) {
  const { ref, largura } = useLargura();
  const [foco, setFoco] = useState<number | null>(null);
  const n = periodos.length;
  const valores = g.valores.map((v) => v[medida]);
  const banda = n ? largura / n : largura;
  const larguraCol = Math.max(1.5, Math.min(14, banda * 0.62));
  const y = (v: number) => 4 + (ALTURA - 4) * (1 - v / topo);
  const cx = (i: number) => banda * (i + 0.5);
  const emLinha = escala === "dia" && n > 31;
  const linha = valores.map((v, i) => `${i ? "L" : "M"}${cx(i)},${y(v)}`).join("");
  const total = g[medida];
  const outros = g.chave === "*";
  const nome = outros ? `Outros ${g.outros} ${nomeOutros}` : g.rotulo;

  return (
    <article className={`mini ${outros ? "mini-outros" : ""}`}>
      <header>
        {onFiltrarGrupo ? (
          <button className="mini-nome" onClick={onFiltrarGrupo} title={`Filtrar por ${nome}`}>
            {nome}
          </button>
        ) : (
          <span className="mini-nome">{nome}</span>
        )}
        <strong>{formatar(medida, total, true)}</strong>
      </header>
      <div ref={ref} className="mini-area">
        {largura > 0 && (
          <svg
            width={largura}
            height={ALTURA}
            role="img"
            aria-label={`${nome}: ${formatar(medida, total)} no período`}
            onPointerMove={(e) => {
              const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
              setFoco(n ? Math.min(n - 1, Math.max(0, Math.floor(x / banda))) : null);
            }}
            onPointerLeave={() => setFoco(null)}
            onClick={() => foco != null && valores[foco] > 0 && onFiltrarPeriodo?.(periodos[foco])}
            style={{ cursor: onFiltrarPeriodo ? "pointer" : "default" }}
          >
            <line x1={0} x2={largura} y1={y(topo)} y2={y(topo)} className="grade" />
            {foco != null && <rect x={banda * foco} y={0} width={banda} height={ALTURA} className="faixa-foco" />}
            <line x1={0} x2={largura} y1={ALTURA - 0.5} y2={ALTURA - 0.5} className="eixo" />
            <g key={geracao}>
              {emLinha ? (
                <>
                  <path d={`${linha}L${cx(n - 1)},${ALTURA}L${cx(0)},${ALTURA}Z`} className="serie-area" />
                  <path d={linha} pathLength={1} className="serie-linha" />
                </>
              ) : (
                valores.map((v, i) => (
                  <path key={periodos[i]} d={coluna(cx(i) - larguraCol / 2, y(v), larguraCol, ALTURA)} className="serie-coluna" style={atrasoColuna(i, n)} />
                ))
              )}
            </g>
            {emLinha && foco != null && <circle cx={cx(foco)} cy={y(valores[foco])} r={3.5} className="serie-ponto" />}
          </svg>
        )}
      </div>
      <footer className="mini-rodape" aria-live="polite">
        {foco != null ? (
          <>
            <span>{escala === "mes" ? fmt.mes(periodos[foco]) : fmt.data(periodos[foco])}</span>
            <span className="forte">{formatar(medida, valores[foco])}</span>
          </>
        ) : (
          <>
            <span>{rotuloX(periodos[0], escala)}</span>
            {n > 1 && <span>{rotuloX(periodos[n - 1], escala)}</span>}
          </>
        )}
      </footer>
    </article>
  );
}

export default function GradeSerie({ filtros, setFiltros, escalaInicial }: {
  filtros: Filtros;
  setFiltros: (f: Filtros) => void;
  escalaInicial: Escala;
}) {
  const [dimensao, setDimensao] = useState<Dimensao>("placa");
  const [escala, setEscala] = useState<Escala>(escalaInicial);
  const [medida, setMedida] = useState<Medida>("faturamento");
  const { dados, erro, carregando } = useCarregar(() => api.serie(dimensao, escala, filtros), [dimensao, escala, JSON.stringify(filtros)]);
  useEffect(() => setEscala(escalaInicial), [escalaInicial]);

  const info = DIMENSOES.find((d) => d.id === dimensao)!;
  const grupos = dados?.grupos ?? [];
  const periodos = dados?.periodos ?? [];
  const max = Math.max(0, ...grupos.flatMap((g) => g.valores.map((v) => v[medida])));
  const { topo } = escalaY(max);
  const geracao = useGeracao([dados, medida]);
  const comoGrupo = (chave: string) => ({ chave }) as Grupo;

  return (
    <section className="cartao grafico">
      <div className="cartao-topo grafico-topo">
        <h2>Por {info.rotulo.toLowerCase()} no tempo</h2>
        <div className="grafico-controles">
          <div className="segmentos" role="group" aria-label="Agrupar por">
            {DIMENSOES.map((d) => (
              <button key={d.id} className={dimensao === d.id ? "ativo" : ""} aria-pressed={dimensao === d.id} onClick={() => setDimensao(d.id)}>
                {d.rotulo}
              </button>
            ))}
          </div>
          <div className="segmentos" role="group" aria-label="Medida">
            {MEDIDAS.map((m) => (
              <button key={m.id} className={medida === m.id ? "ativo" : ""} aria-pressed={medida === m.id} onClick={() => setMedida(m.id)}>
                {m.rotulo}
              </button>
            ))}
          </div>
          <div className="segmentos" role="group" aria-label="Período">
            <button className={escala === "dia" ? "ativo" : ""} aria-pressed={escala === "dia"} onClick={() => setEscala("dia")}>
              Dia
            </button>
            <button className={escala === "mes" ? "ativo" : ""} aria-pressed={escala === "mes"} onClick={() => setEscala("mes")}>
              Mês
            </button>
          </div>
        </div>
      </div>
      <Erro msg={erro} />
      {dados && grupos.length === 0 && <p className="mudo">Nada no filtro atual.</p>}
      {grupos.length > 0 && periodos.length > 0 && (
        <>
          <p className="grafico-legenda mudo pequeno">
            {grupos.at(-1)?.chave === "*"
              ? `${grupos.length - 1} ${info.plural} de maior faturamento e o restante somado`
              : `${grupos.length} ${grupos.length === 1 ? DIMENSAO[dimensao].toLowerCase() : info.plural}`}
            , na mesma escala: a linha de cima vale {formatar(medida, topo)} por {escala === "mes" ? "mês" : "dia"}. Clique no nome para filtrar por {DIMENSAO[dimensao].toLowerCase()}, ou numa coluna
            para filtrar também o {escala === "mes" ? "mês" : "dia"}.
          </p>
          <div className={`grade-mini ${carregando ? "recarregando" : ""}`}>
            {grupos.map((g) => {
              const filtravel = g.chave !== "*";
              return (
                <Mini
                  key={g.chave}
                  g={g}
                  periodos={periodos}
                  escala={escala}
                  medida={medida}
                  topo={topo}
                  nomeOutros={info.plural}
                  geracao={geracao}
                  onFiltrarGrupo={filtravel ? () => setFiltros(filtroDoGrupo(dimensao, comoGrupo(g.chave), filtros)!) : undefined}
                  onFiltrarPeriodo={(p) => {
                    const base = filtravel ? filtroDoGrupo(dimensao, comoGrupo(g.chave), filtros)! : filtros;
                    const f = filtroDoGrupo(escala, comoGrupo(p), base);
                    if (f) setFiltros(f);
                  }}
                />
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
