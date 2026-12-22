import { useEffect, useMemo, useState, type KeyboardEvent, type PointerEvent } from "react";
import { api, fmt, type Filtros, type Grupo } from "../api";
import { Erro, useCarregar } from "../componentes";
import TabelaGrupo from "./TabelaGrupo";
import { filtroDoGrupo } from "./selecao";
import { atrasoColuna, escalaY, formatar, MEDIDAS, rotuloX, useGeracao, useLargura, type Escala, type Medida } from "../graficos";

const ALTURA_MIN = 210;

/** Barra em pílula: as duas pontas arredondadas, apoiada na base. Barras baixas viram uma pílula achatada. */
function pilula(cx: number, y: number, w: number, base: number, cls: string, extra: Record<string, unknown> = {}) {
  const h = base - y;
  if (h < 0.5) return null;
  const r = Math.min(w / 2, h / 2);
  return <rect x={cx - w / 2} y={y} width={w} height={h} rx={r} ry={r} className={cls} {...extra} />;
}

const variacao = new Intl.NumberFormat("pt-BR", { style: "percent", maximumFractionDigits: 0, signDisplay: "exceptZero" });

/** Completa os dias (ou meses) sem CT-e com zero, para o eixo do tempo não pular datas. */
function completar(grupos: Grupo[], escala: Escala): Grupo[] {
  const datados = grupos.filter((g) => g.chave !== "-");
  if (datados.length < 2) return datados;
  const porChave = new Map(datados.map((g) => [g.chave, g]));
  const vazio = (chave: string): Grupo => ({
    chave, rotulo: chave, faturamento: 0, ctes: 0, viagens: 0, peso_kg: 0, ticket_medio: 0,
    media_por_viagem: null, participacao: 0, primeira: null, ultima: null,
  });
  const saida: Grupo[] = [];
  const ultima = datados[datados.length - 1].chave;
  if (escala === "dia") {
    const d = new Date(`${datados[0].chave}T00:00:00Z`);
    for (let i = 0; i < 1000; i++) {
      const chave = d.toISOString().slice(0, 10);
      saida.push(porChave.get(chave) ?? vazio(chave));
      if (chave >= ultima) break;
      d.setUTCDate(d.getUTCDate() + 1);
    }
  } else {
    let [a, m] = datados[0].chave.split("-").map(Number);
    for (let i = 0; i < 600; i++) {
      const chave = `${a}-${String(m).padStart(2, "0")}`;
      saida.push(porChave.get(chave) ?? vazio(chave));
      if (chave >= ultima) break;
      m += 1;
      if (m > 12) (m = 1), (a += 1);
    }
  }
  return saida;
}


export default function GraficoTempo({ filtros, setFiltros, escalaInicial }: {
  filtros: Filtros;
  setFiltros: (f: Filtros) => void;
  escalaInicial: Escala;
}) {
  const [escala, setEscala] = useState<Escala>(escalaInicial);
  const [medida, setMedida] = useState<Medida>("faturamento");
  const [verTabela, setVerTabela] = useState(false);
  const [foco, setFoco] = useState<number | null>(null);
  const { ref, largura, altura, k } = useLargura();
  const [alturaPresa, setAlturaPresa] = useState<number>(); // com a tabela aberta, o gráfico não encolhe para dar lugar a ela
  const { dados, erro, carregando, recarregar } = useCarregar(() => api.agrupado(escala, filtros), [escala, JSON.stringify(filtros)]);

  useEffect(() => setEscala(escalaInicial), [escalaInicial]);
  useEffect(() => setFoco(null), [dados]);

  const pontos = useMemo(() => completar(dados ?? [], escala), [dados, escala]);
  const valores = pontos.map((g) => g[medida] as number);
  const max = Math.max(0, ...valores);
  const { topo, passo } = escalaY(max);
  const geracao = useGeracao([dados, medida]);
  const comValor = valores.filter((v) => v > 0);
  const media = comValor.length ? valores.reduce((a, b) => a + b, 0) / pontos.length : 0;

  const M = { topo: 24 * k, dir: 12 * k, base: 30 * k, esq: 72 * k };
  const larg = Math.max(largura, 280);
  const alt = Math.max(altura, ALTURA_MIN);
  const plotW = larg - M.esq - M.dir;
  const plotH = alt - M.topo - M.base;
  const base = M.topo + plotH;
  const n = pontos.length;
  const banda = n ? plotW / n : plotW;
  const cx = (i: number) => M.esq + banda * (i + 0.5);
  const y = (v: number) => M.topo + plotH * (1 - v / topo);
  const emLinha = escala === "dia" && n > 31; // poucos dias leem melhor como colunas
  const larguraCol = Math.max(4, Math.min(40 * k, banda * 0.56));
  const nomeAnterior = escala === "mes" ? "Mês anterior" : "Dia anterior";

  const marcasY: number[] = [];
  for (let v = 0; v <= topo + passo / 2; v += passo) marcasY.push(v);
  const cadaX = Math.max(1, Math.ceil((56 * k) / banda));
  const iMax = valores.indexOf(max);

  const selecionar = (i: number) => {
    const g = pontos[i];
    const f = g && filtroDoGrupo(escala, g, filtros);
    if (f) setFiltros(f);
  };
  const aoMover = (e: PointerEvent<SVGSVGElement>) => {
    const caixa = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - caixa.left - M.esq;
    if (x < 0 || x > plotW || !n) return setFoco(null);
    setFoco(Math.min(n - 1, Math.max(0, Math.floor(x / banda))));
  };
  const aoTeclar = (e: KeyboardEvent<SVGSVGElement>) => {
    if (!n) return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      const d = e.key === "ArrowRight" ? 1 : -1;
      setFoco((f) => Math.min(n - 1, Math.max(0, (f ?? (d > 0 ? -1 : n)) + d)));
    } else if (e.key === "Enter" && foco != null) selecionar(foco);
  };

  const linha = pontos.map((_, i) => `${i ? "L" : "M"}${cx(i)},${y(valores[i])}`).join("");
  const area = n > 1 ? `${linha}L${cx(n - 1)},${base}L${cx(0)},${base}Z` : "";
  const nomeMedida = MEDIDAS.find((m) => m.id === medida)!.rotulo;
  const g = foco != null ? pontos[foco] : null;
  // A dica fica ao lado da faixa em foco (à direita na primeira metade, à esquerda na segunda), para não cobrir a coluna.
  const dicaEsq = foco != null && cx(foco) > larg / 2;
  const dicaX = foco != null ? cx(foco) + (dicaEsq ? -1 : 1) * (Math.max(banda / 2, larguraCol / 2) + 6) : 0;

  return (
    <section className="cartao grafico">
      <div className="cartao-topo grafico-topo">
        <h2>Evolução {escala === "mes" ? "mensal" : "diária"}</h2>
        <div className="grafico-controles">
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
      <Erro msg={erro} onTentar={recarregar} />
      {dados && n === 0 && <p className="mudo">Nada no filtro atual.</p>}
      {n > 0 && (
        <>
          <p className="grafico-legenda mudo pequeno">
            <span className="item-legenda">
              <span className="chave chave-serie" aria-hidden="true" /> {nomeMedida}
            </span>
            {!emLinha && (
              <span className="item-legenda">
                <span className="chave chave-fantasma" aria-hidden="true" /> {nomeAnterior}
              </span>
            )}
            <span className="item-legenda">
              <span className="chave-media" aria-hidden="true" /> média de {formatar(medida, media)} por {escala === "mes" ? "mês" : "dia"}
              {escala === "dia" && " (dias sem CT-e contam como zero)"}
            </span>
          </p>
          <div ref={ref} className={`grafico-area ${carregando ? "recarregando" : ""}`} style={{ minHeight: alturaPresa }}>
            {largura > 0 && (
              <svg
                width={larg}
                height={alt}
                role="img"
                tabIndex={0}
                aria-label={`${nomeMedida} por ${escala === "mes" ? "mês" : "dia"}: ${n} períodos, máximo ${formatar(medida, max)} em ${rotuloX(pontos[iMax].chave, escala)}. Use as setas para percorrer e Enter para filtrar.`}
                onPointerMove={aoMover}
                onPointerLeave={() => setFoco(null)}
                onClick={() => foco != null && selecionar(foco)}
                onKeyDown={aoTeclar}
                onBlur={() => setFoco(null)}
              >
                {marcasY.map((v) => (
                  <g key={v}>
                    <line x1={M.esq} x2={larg - M.dir} y1={y(v)} y2={y(v)} className="grade" />
                    <text x={M.esq - 8} y={y(v)} dy="0.32em" textAnchor="end" className="marca-y">
                      {formatar(medida, v, true)}
                    </text>
                  </g>
                ))}
                {pontos.map((p, i) =>
                  i % cadaX === 0 ? (
                    <text key={p.chave} x={cx(i)} y={base + 18 * k} textAnchor="middle" className="marca-x">
                      {rotuloX(p.chave, escala)}
                    </text>
                  ) : null,
                )}
                {emLinha && foco != null && <rect x={M.esq + banda * foco} y={M.topo} width={banda} height={plotH} className="faixa-foco" />}
                <g key={`marcas-${geracao}`}>
                  {emLinha ? (
                    <>
                      <path d={area} className="serie-area" />
                      <path d={linha} pathLength={1} className="serie-linha" />
                    </>
                  ) : (
                    pontos.map((p, i) => (
                      <g key={p.chave} className={foco != null && foco !== i ? "apagada" : undefined}>
                        {i > 0 && pilula(cx(i), y(valores[i - 1]), larguraCol, base, "serie-fantasma", { style: atrasoColuna(i, n) })}
                        {pilula(cx(i), y(valores[i]), larguraCol, base, "serie-coluna", { style: atrasoColuna(i, n) })}
                      </g>
                    ))
                  )}
                  {media > 0 && <line x1={M.esq} x2={larg - M.dir} y1={y(media)} y2={y(media)} className="linha-media" />}
                </g>
                {emLinha && foco != null && <line x1={cx(foco)} x2={cx(foco)} y1={M.topo} y2={base} className="mira" />}
                {emLinha && foco != null && <circle cx={cx(foco)} cy={y(valores[foco])} r={4.5} className="serie-ponto" />}
                {max > 0 && foco == null && (
                  <text key={`maximo-${geracao}`} x={Math.min(Math.max(cx(iMax), M.esq + 40 * k), larg - M.dir - 40 * k)} y={y(max) - 8} textAnchor="middle" className="rotulo-direto">
                    {formatar(medida, max, true)}
                  </text>
                )}
              </svg>
            )}
            {g && (
              <div className="dica" style={{ left: dicaX, transform: dicaEsq ? "translateX(-100%)" : "none" }} role="status">
                <span className="dica-titulo">{escala === "mes" ? fmt.mes(g.chave) : fmt.data(g.chave)}</span>
                <span className="dica-linha">
                  <span className="chave chave-serie" aria-hidden="true" />
                  <span>{nomeMedida}</span>
                  <strong>{formatar(medida, g[medida] as number)}</strong>
                </span>
                {!emLinha && foco! > 0 && (
                  <span className="dica-linha">
                    <span className="chave chave-fantasma" aria-hidden="true" />
                    <span>{nomeAnterior}</span>
                    <span className="dica-valor">
                      {formatar(medida, valores[foco! - 1])}
                      {valores[foco! - 1] > 0 && (
                        <em className={valores[foco!] >= valores[foco! - 1] ? "sobe" : "desce"}>
                          {" "}
                          {variacao.format(valores[foco!] / valores[foco! - 1] - 1)}
                        </em>
                      )}
                    </span>
                  </span>
                )}
                <span className="mudo">
                  {medida !== "faturamento" && `${fmt.moedaCurta(g.faturamento)} · `}
                  {fmt.numero(g.ctes)} CT-e · {fmt.numero(g.viagens)} {g.viagens === 1 ? "viagem" : "viagens"}
                </span>
                {g.ctes > 0 && <span className="mudo">Clique para filtrar</span>}
              </div>
            )}
          </div>
          <button className="link" onClick={() => (setAlturaPresa(verTabela ? undefined : altura), setVerTabela(!verTabela))} aria-expanded={verTabela}>
            {verTabela ? "Esconder tabela" : "Ver em tabela"}
          </button>
          {verTabela && dados && (
            <div className="grafico-tabela">
              <TabelaGrupo dimensao={escala} dados={dados} onSelecionar={(x) => {
                const f = filtroDoGrupo(escala, x, filtros);
                if (f) setFiltros(f);
              }} />
            </div>
          )}
        </>
      )}
    </section>
  );
}
