import {
  useEffect,
  useState,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
} from "react";
import { COMBUSTIVEL, fmt, type Comparativo } from "../api";
import { Kpi } from "../componentes";
import {
  atrasoColuna,
  coluna,
  escalaY,
  formatar,
  rotuloX,
  useGeracao,
  useLargura,
  type Escala,
} from "../graficos";

type Ponto = Comparativo["serie"][number];
const MAX_PLACAS = 8;
const pontosPct = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});

const curto = (v: number) => formatar("faturamento", v, true);
/** Gasto sobre faturamento, só quando os dois existem: sem um deles a fração não diz nada. */
const fracao = (p: { faturamento: number; gasto: number | null }) =>
  p.gasto && p.faturamento ? p.gasto / p.faturamento : null;

function Legenda({ itens }: { itens: [classe: string, texto: ReactNode][] }) {
  return (
    <p className="grafico-legenda mudo pequeno">
      {itens.map(([classe, texto]) => (
        <span key={classe} className="item-legenda">
          <span className={classe} aria-hidden="true" /> {texto}
        </span>
      ))}
    </p>
  );
}

/** Período em foco num gráfico de n faixas, pelo mouse ou pelas setas. */
function useFoco(n: number, esq: number, banda: number, dados: unknown) {
  const [foco, setFoco] = useState<number | null>(null);
  useEffect(() => setFoco(null), [dados]);
  const eventos = {
    tabIndex: 0,
    onPointerMove: (e: PointerEvent<SVGSVGElement>) => {
      const i = Math.floor(
        (e.clientX - e.currentTarget.getBoundingClientRect().left - esq) /
          banda,
      );
      setFoco(i >= 0 && i < n ? i : null);
    },
    onPointerLeave: () => setFoco(null),
    onBlur: () => setFoco(null),
    onKeyDown: (e: KeyboardEvent<SVGSVGElement>) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault();
      const d = e.key === "ArrowRight" ? 1 : -1;
      setFoco((f) => Math.min(n - 1, Math.max(0, (f ?? (d > 0 ? -1 : n)) + d)));
    },
  };
  // foco de antes de os dados mudarem pode apontar para um período que não existe mais
  return { foco: foco != null && foco < n ? foco : null, eventos };
}

function Dica({
  p,
  escala,
  x,
  esquerda,
  comGasto,
}: {
  p: Ponto;
  escala: Escala;
  x: number;
  esquerda: boolean;
  comGasto: boolean;
}) {
  const linha = (nome: string, valor: string, chave?: string) => (
    <span className="dica-linha">
      <span className={chave ? `chave ${chave}` : ""} aria-hidden="true" />
      <span>{nome}</span>
      <span className="dica-valor">{valor}</span>
    </span>
  );
  return (
    <div
      className="dica"
      style={{ left: x, transform: esquerda ? "translateX(-100%)" : "none" }}
      role="status"
    >
      <span className="dica-titulo">
        {escala === "mes" ? fmt.mes(p.periodo) : fmt.data(p.periodo)}
      </span>
      {linha("Faturamento", fmt.moeda(p.faturamento), "chave-serie")}
      {comGasto && linha("Gasto", fmt.moeda(p.gasto), "chave-gasto")}
      {comGasto &&
        linha(
          "Sobra",
          fmt.moeda(p.faturamento - (p.gasto ?? 0)),
          "chave-sobra",
        )}
      {comGasto && linha("Gasto sobre faturamento", fmt.pct(fracao(p)))}
    </div>
  );
}

/** Faturamento e gasto lado a lado por período. Com muitos dias, em linhas. */
function GraficoPeriodos({
  serie,
  escala,
  setEscala,
  comGasto,
}: {
  serie: Ponto[];
  escala: Escala;
  setEscala: (e: Escala) => void;
  comGasto: boolean;
}) {
  const { ref, largura, k } = useLargura();
  const geracao = useGeracao([serie]);
  const n = serie.length;
  const max = Math.max(
    0,
    ...serie.map((p) => Math.max(p.faturamento, p.gasto ?? 0)),
  );
  const { topo, passo } = escalaY(max);
  const M = { topo: 24 * k, dir: 12 * k, base: 30 * k, esq: 72 * k };
  const larg = Math.max(largura, 280);
  const alt = 290 * k;
  const banda = (larg - M.esq - M.dir) / Math.max(n, 1);
  const base = alt - M.base;
  const y = (v: number) => M.topo + (base - M.topo) * (1 - v / topo);
  const cx = (i: number) => M.esq + banda * (i + 0.5);
  const { foco, eventos } = useFoco(n, M.esq, banda, serie);
  const emLinha = escala === "dia" && n > 31;
  const vao = 2;
  const w = Math.max(
    2,
    Math.min(24 * k, comGasto ? (banda * 0.7 - vao) / 2 : banda * 0.5),
  );
  const cadaX = Math.max(1, Math.ceil((56 * k) / banda));
  const marcasY: number[] = [];
  for (let v = 0; v <= topo + passo / 2; v += passo) marcasY.push(v);
  const caminho = (valor: (p: Ponto) => number) =>
    serie.map((p, i) => `${i ? "L" : "M"}${cx(i)},${y(valor(p))}`).join("");
  const dicaEsq = foco != null && cx(foco) > larg / 2;
  const nome = escala === "mes" ? "mês" : "dia";
  const titulo = comGasto
    ? `Faturamento e gasto por ${nome}`
    : `Faturamento por ${nome}`;

  return (
    <section className="cartao grafico">
      <div className="cartao-topo grafico-topo">
        <h2>{titulo}</h2>
        <div className="segmentos" role="group" aria-label="Período">
          {(["dia", "mes"] as const).map((e) => (
            <button
              key={e}
              className={escala === e ? "ativo" : ""}
              aria-pressed={escala === e}
              onClick={() => setEscala(e)}
            >
              {e === "dia" ? "Dia" : "Mês"}
            </button>
          ))}
        </div>
      </div>
      {comGasto && (
        <Legenda
          itens={[
            ["chave chave-serie", "Faturamento"],
            ["chave chave-gasto", "Gasto com abastecimento"],
          ]}
        />
      )}
      {n === 0 && <p className="mudo">Nada no filtro atual.</p>}
      {n > 0 && (
        <div
          ref={ref}
          className="grafico-area grafico-fixo"
          style={{ height: alt }}
        >
          {largura > 0 && (
            <svg
              width={larg}
              height={alt}
              role="img"
              aria-label={`${titulo}: ${n} períodos. Use as setas para percorrer.`}
              {...eventos}
            >
              {foco != null && (
                <rect
                  x={M.esq + banda * foco}
                  y={M.topo}
                  width={banda}
                  height={base - M.topo}
                  className="faixa-foco"
                />
              )}
              {marcasY.map((v) => (
                <g key={v}>
                  <line
                    x1={M.esq}
                    x2={larg - M.dir}
                    y1={y(v)}
                    y2={y(v)}
                    className={v ? "grade" : "eixo"}
                  />
                  <text
                    x={M.esq - 8}
                    y={y(v)}
                    dy="0.32em"
                    textAnchor="end"
                    className="marca-y"
                  >
                    {curto(v)}
                  </text>
                </g>
              ))}
              {serie.map((p, i) =>
                i % cadaX === 0 ? (
                  <text
                    key={p.periodo}
                    x={cx(i)}
                    y={base + 18 * k}
                    textAnchor="middle"
                    className="marca-x"
                  >
                    {rotuloX(p.periodo, escala)}
                  </text>
                ) : null,
              )}
              <g key={geracao}>
                {emLinha ? (
                  <>
                    <path
                      d={caminho((p) => p.faturamento)}
                      pathLength={1}
                      className="serie-linha"
                    />
                    {comGasto && (
                      <path
                        d={caminho((p) => p.gasto ?? 0)}
                        pathLength={1}
                        className="serie-linha linha-gasto"
                      />
                    )}
                  </>
                ) : (
                  serie.map((p, i) => (
                    <g key={p.periodo}>
                      <path
                        d={coluna(
                          comGasto ? cx(i) - w - vao / 2 : cx(i) - w / 2,
                          y(p.faturamento),
                          w,
                          base,
                        )}
                        className="serie-coluna"
                        style={atrasoColuna(i, n)}
                      />
                      {comGasto && (
                        <path
                          d={coluna(cx(i) + vao / 2, y(p.gasto ?? 0), w, base)}
                          className="serie-coluna coluna-gasto"
                          style={atrasoColuna(i, n)}
                        />
                      )}
                    </g>
                  ))
                )}
              </g>
              {emLinha && foco != null && (
                <circle
                  cx={cx(foco)}
                  cy={y(serie[foco].faturamento)}
                  r={4.5}
                  className="serie-ponto"
                />
              )}
              {emLinha && foco != null && comGasto && (
                <circle
                  cx={cx(foco)}
                  cy={y(serie[foco].gasto ?? 0)}
                  r={4.5}
                  className="serie-ponto ponto-gasto"
                />
              )}
            </svg>
          )}
          {foco != null && (
            <Dica
              p={serie[foco]}
              escala={escala}
              comGasto={comGasto}
              esquerda={dicaEsq}
              x={cx(foco) + (dicaEsq ? -1 : 1) * (banda / 2 + 6)}
            />
          )}
        </div>
      )}
    </section>
  );
}

/** Gasto como parte do faturamento, sempre por mês: por dia não diz nada, porque o abastecimento e o CT-e caem em dias diferentes. */
function GraficoFracao({
  serie,
  media,
}: {
  serie: Ponto[];
  media: number | null;
}) {
  const { ref, largura, k } = useLargura();
  const geracao = useGeracao([serie]);
  const n = serie.length;
  const valores = serie.map(fracao);
  const { topo, passo } = escalaY(
    Math.max(media ?? 0, ...valores.map((v) => v ?? 0)) * 100,
  );
  const M = { topo: 24 * k, dir: 12 * k, base: 30 * k, esq: 52 * k };
  const larg = Math.max(largura, 280);
  const alt = 290 * k;
  const banda = (larg - M.esq - M.dir) / Math.max(n, 1);
  const base = alt - M.base;
  const y = (v: number) => M.topo + (base - M.topo) * (1 - (v * 100) / topo);
  const cx = (i: number) => M.esq + banda * (i + 0.5);
  const { foco, eventos } = useFoco(n, M.esq, banda, serie);
  const cadaX = Math.max(1, Math.ceil((56 * k) / banda));
  const marcasY: number[] = [];
  for (let v = 0; v <= topo + passo / 2; v += passo) marcasY.push(v);
  const comValor = valores.flatMap((v, i) => (v == null ? [] : [i]));
  // rótulos só nas pontas e no maior: o resto está no eixo e na dica
  const maior = comValor.reduce(
    (m, i) => (valores[i]! > (valores[m] ?? -1) ? i : m),
    comValor[0],
  );
  const rotulados = new Set(
    n <= 12 ? [comValor[0], comValor[comValor.length - 1], maior] : [maior],
  );
  let d = "";
  valores.forEach((v, i) => {
    if (v != null)
      d += `${d && valores[i - 1] != null ? "L" : "M"}${cx(i)},${y(v)}`;
  });
  const dicaEsq = foco != null && cx(foco) > larg / 2;

  return (
    <section className="cartao grafico">
      <div className="cartao-topo">
        <h2>Gasto sobre faturamento por mês</h2>
      </div>
      {comValor.length === 0 ? (
        <p className="mudo">
          Nenhum mês do filtro atual tem faturamento e abastecimento juntos.
        </p>
      ) : (
        <>
          <Legenda
            itens={[
              ["chave chave-gasto", "Gasto sobre faturamento"],
              ["chave-media", `total do período: ${fmt.pct(media)}`],
            ]}
          />
          <div
            ref={ref}
            className="grafico-area grafico-fixo"
            style={{ height: alt }}
          >
            {largura > 0 && (
              <svg
                width={larg}
                height={alt}
                role="img"
                aria-label={
                  "Gasto sobre faturamento por mês. Use as setas para percorrer."
                }
                {...eventos}
              >
                {foco != null && (
                  <rect
                    x={M.esq + banda * foco}
                    y={M.topo}
                    width={banda}
                    height={base - M.topo}
                    className="faixa-foco"
                  />
                )}
                {marcasY.map((v) => (
                  <g key={v}>
                    <line
                      x1={M.esq}
                      x2={larg - M.dir}
                      y1={y(v / 100)}
                      y2={y(v / 100)}
                      className={v ? "grade" : "eixo"}
                    />
                    <text
                      x={M.esq - 8}
                      y={y(v / 100)}
                      dy="0.32em"
                      textAnchor="end"
                      className="marca-y"
                    >
                      {fmt.pct(v / 100)}
                    </text>
                  </g>
                ))}
                {serie.map((p, i) =>
                  i % cadaX === 0 ? (
                    <text
                      key={p.periodo}
                      x={cx(i)}
                      y={base + 18 * k}
                      textAnchor="middle"
                      className="marca-x"
                    >
                      {fmt.mes(p.periodo)}
                    </text>
                  ) : null,
                )}
                <g key={geracao}>
                  {media != null && (
                    <line
                      x1={M.esq}
                      x2={larg - M.dir}
                      y1={y(media)}
                      y2={y(media)}
                      className="linha-media"
                    />
                  )}
                  <path
                    d={d}
                    pathLength={1}
                    className="serie-linha linha-gasto"
                  />
                  {comValor.map(
                    (i) =>
                      // com muitos dias só os pontos soltos aparecem: sem vizinho não há linha que os mostre
                      (n <= 31 ||
                        (valores[i - 1] == null && valores[i + 1] == null) ||
                        foco === i) && (
                        <circle
                          key={i}
                          cx={cx(i)}
                          cy={y(valores[i]!)}
                          r={4.5 * k}
                          className="serie-ponto ponto-gasto"
                        />
                      ),
                  )}
                  {[...rotulados].map((i) => (
                    <text
                      key={i}
                      x={cx(i)}
                      y={y(valores[i]!) - 12 * k}
                      textAnchor="middle"
                      className="rotulo-direto"
                    >
                      {fmt.pct(valores[i])}
                    </text>
                  ))}
                </g>
              </svg>
            )}
            {foco != null && (
              <Dica
                p={serie[foco]}
                escala="mes"
                comGasto
                esquerda={dicaEsq}
                x={cx(foco) + (dicaEsq ? -1 : 1) * (banda / 2 + 6)}
              />
            )}
          </div>
        </>
      )}
    </section>
  );
}

function BarrasPlacas({
  placas,
  comGasto,
}: {
  placas: Comparativo["placas"];
  comGasto: boolean;
}) {
  const visiveis = placas.slice(0, MAX_PLACAS);
  const max = Math.max(
    1,
    ...visiveis.map((p) => Math.max(p.faturamento, p.gasto ?? 0)),
  );
  const barra = (v: number, classe: string, nome: string) => (
    <span className="bp-barra">
      <span className="sr">{nome}: </span>
      <span
        className={`bp-fill ${classe}`}
        style={{ width: `calc((100% - 6.5rem) * ${v / max})` }}
      />
      <span className="bp-valor">{curto(v)}</span>
    </span>
  );
  return (
    <section className="cartao grafico">
      <div className="cartao-topo">
        <h2>
          {comGasto
            ? "Faturamento e gasto por caminhão"
            : "Faturamento por caminhão"}
        </h2>
      </div>
      {comGasto && (
        <Legenda
          itens={[
            ["chave chave-serie", "Faturamento"],
            ["chave chave-gasto", "Gasto com abastecimento"],
          ]}
        />
      )}
      {placas.length === 0 && <p className="mudo">Nada no filtro atual.</p>}
      <ul className="barras-placas">
        {visiveis.map((p) => (
          <li key={p.chave}>
            <span className="bp-nome">
              <span className="forte">{p.rotulo}</span>
              {p.descricao && (
                <span className="mudo bp-descricao">{p.descricao}</span>
              )}
            </span>
            <span className="bp-barras">
              {barra(p.faturamento, "", "Faturamento")}
              {comGasto && barra(p.gasto ?? 0, "bp-gasto", "Gasto")}
            </span>
          </li>
        ))}
      </ul>
      {placas.length > MAX_PLACAS && (
        <p className="mudo pequeno">
          As {MAX_PLACAS} que mais faturaram, de {placas.length}. Todas estão em
          Detalhamento.
        </p>
      )}
    </section>
  );
}

/** Nome curto, para caber dentro da fatia; o nome completo está na lista abaixo do gráfico. */
const NOME_FATIA: Record<string, string> = {
  diesel_s10: "Diesel S10",
  diesel_s500: "Diesel S500",
  arla: "Arla 32",
  refrigeracao: "Refrigeração",
};

/**
 * Rosca do faturamento: uma fatia para cada combustível e o resto é a sobra. O rótulo só aparece na fatia em que cabe;
 * os valores das outras estão na legenda e na lista abaixo.
 */
function Rosca({
  faturamento,
  gasto,
}: {
  faturamento: number;
  gasto: NonNullable<Comparativo["gasto"]>;
}) {
  const { ref, largura, k } = useLargura();
  const geracao = useGeracao([gasto, faturamento]);
  const larg = Math.max(largura, 220);
  const r = Math.min(124 * k, larg / 2 - 2);
  const furo = r * 0.42;
  const meioAnel = (r + furo) / 2;
  const alt = 2 * r + 4;
  const cx = larg / 2;
  const cy = alt / 2;
  const sobra = 1 - gasto.total / faturamento;

  const partes = [
    ...gasto.tipos.map((t) => ({
      classe: `tipo-${t.combustivel}`,
      nome: NOME_FATIA[t.combustivel],
      valor: t.valor / faturamento,
    })),
    { classe: "fatia-sobra", nome: "Sobra", valor: sobra },
  ].filter((p) => p.valor > 0);
  // partes muito pequenas são desenhadas um pouco maiores: no tamanho real, a borda branca as esconderia. Os valores são os exatos
  const pesos = partes.map((p) => Math.max(p.valor, 0.014));
  const soma = pesos.reduce((a, b) => a + b, 0);

  // ângulos em sentido horário, a partir do topo
  const ponto = (raio: number, a: number) =>
    `${cx + raio * Math.sin(a)},${cy - raio * Math.cos(a)}`;
  let fim = 0;
  const fatias = partes.map((p, i) => {
    const ini = fim;
    fim += (pesos[i] / soma) * 2 * Math.PI;
    const meio = (ini + fim) / 2;
    const texto = fmt.moeda(p.valor * 100);
    // o rótulo cabe se os quatro cantos da sua caixa ficam dentro da fatia; se não couber no meio do anel, tenta mais para fora
    const w = Math.max(p.nome.length * 5.3, texto.length * 7) * k * 0.5;
    const h = 14 * k;
    const metade = (fim - ini) / 2;
    const raio = [0, 3, 6, 9]
      .map((d) => meioAnel + d * k)
      .find((rr) =>
        [
          [-w, -h],
          [w, -h],
          [-w, h],
          [w, h],
        ].every(([dx, dy]) => {
          const x = rr * Math.sin(meio) + dx;
          const y = -rr * Math.cos(meio) + dy;
          const dist = Math.hypot(x, y);
          const desvio = Math.abs(
            Math.atan2(
              Math.sin(Math.atan2(x, -y) - meio),
              Math.cos(Math.atan2(x, -y) - meio),
            ),
          );
          const folga = metade - desvio; // ângulo que sobra até o lado da fatia
          return (
            dist <= r - 2 * k &&
            dist >= furo &&
            (folga >= Math.PI / 2 || dist * Math.sin(folga) >= 4 * k)
          );
        }),
      );
    return {
      ...p,
      texto,
      cabe: raio != null,
      // cada arco é feito em duas metades: assim uma fatia que ocupa a rosca inteira também é desenhada
      d: `M${ponto(r, ini)}A${r},${r} 0 0 1 ${ponto(r, meio)}A${r},${r} 0 0 1 ${ponto(r, fim)}L${ponto(furo, fim)}A${furo},${furo} 0 0 0 ${ponto(furo, meio)}A${furo},${furo} 0 0 0 ${ponto(furo, ini)}Z`,
      x: cx + (raio ?? 0) * Math.sin(meio),
      y: cy - (raio ?? 0) * Math.cos(meio),
    };
  });

  return (
    <div
      ref={ref}
      className="grafico-area grafico-fixo rosca"
      style={{ height: alt }}
    >
      {largura > 0 && (
        <svg
          width={larg}
          height={alt}
          role="img"
          aria-label={`De cada R$ 100 faturados: ${fatias.map((f) => `${f.nome} ${f.texto}`).join(", ")}.`}
        >
          <g key={geracao} className="rosca-fatias">
            {fatias.map((f) => (
              <g key={f.classe} className={f.classe}>
                <title>{`${f.nome}: ${f.texto} de cada R$ 100 (${fmt.pct(f.valor)})`}</title>
                <path d={f.d} />
                {f.cabe && (
                  <text x={f.x} y={f.y} textAnchor="middle">
                    <tspan x={f.x} dy="-0.35em" className="rosca-nome">
                      {f.nome}
                    </tspan>
                    <tspan x={f.x} dy="1.15em" className="rosca-valor">
                      {f.texto}
                    </tspan>
                  </text>
                )}
              </g>
            ))}
          </g>
        </svg>
      )}
    </div>
  );
}

function Composicao({
  faturamento,
  gasto,
}: {
  faturamento: number;
  gasto: NonNullable<Comparativo["gasto"]>;
}) {
  const parte = faturamento > 0 ? gasto.total / faturamento : null;
  return (
    <section className="cartao grafico composicao">
      <div className="cartao-topo">
        <h2>De cada R$ 100 faturados</h2>
      </div>
      {gasto.abastecimentos === 0 && (
        <p className="mudo">Nenhum abastecimento lançado no filtro atual.</p>
      )}
      {gasto.abastecimentos > 0 && parte == null && (
        <p className="mudo">Sem faturamento no filtro atual.</p>
      )}
      {gasto.abastecimentos > 0 && parte != null && parte > 1 && (
        <p className="txt-alerta">
          O gasto passou do faturamento: {fmt.moeda(parte * 100)} gastos a cada
          R$ 100 faturados.
        </p>
      )}
      {gasto.total > 0 && parte != null && parte <= 1 && (
        <>
          <Legenda
            itens={[
              [
                "chave chave-gasto",
                <>
                  Abastecimento{" "}
                  <strong className="forte">{fmt.moeda(parte * 100)}</strong>
                </>,
              ],
              [
                "chave chave-sobra",
                <>
                  Sobra{" "}
                  <strong className="forte">
                    {fmt.moeda((1 - parte) * 100)}
                  </strong>
                </>,
              ],
            ]}
          />
          <Rosca faturamento={faturamento} gasto={gasto} />
        </>
      )}
      {gasto.tipos.length > 0 && (
        <>
          <h3>Gasto por tipo de combustível</h3>
          <ul className="tipos-gasto">
            {gasto.tipos.map((t) => (
              <li key={t.combustivel} className="lb-topo">
                <span
                  className={`chave tipo-${t.combustivel}`}
                  aria-hidden="true"
                />
                <span className="lb-titulo">{COMBUSTIVEL[t.combustivel]}</span>
                <span className="lb-num">{fmt.moeda(t.valor)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

/** Cards e gráficos da tela Resumos. Sem gasto a comparar (filtro de cliente, rota...), só o faturamento. */
export default function PainelComparativo({
  dados,
  setEscala,
}: {
  dados: Comparativo;
  setEscala: (e: Escala) => void;
}) {
  const { resumo: r, gasto: g, serie, escala } = dados;
  const temLancamento = !!g && g.abastecimentos > 0;
  const parte =
    temLancamento && r.faturamento > 0 ? g.total / r.faturamento : null;

  const detalheFaturamento = `${fmt.numero(r.ctes)} CT-e válidos · ${fmt.numero(r.viagens)} ${r.viagens === 1 ? "viagem" : "viagens"}`;

  // quanto o percentual mudou do primeiro ao último mês que têm os dois valores
  const meses = dados.meses.filter((p) => fracao(p) != null);
  const variacao =
    meses.length > 1
      ? (fracao(meses[meses.length - 1])! - fracao(meses[0])!) * 100
      : null;

  return (
    <>
      <section className={g ? "kpis kpis-gasto" : "kpis kpis-4"}>
        {g ? (
          <>
            <Kpi
              destaque
              rotulo="Faturamento − Gastos"
              valor={temLancamento ? fmt.moeda(r.faturamento - g.total) : "—"}
              detalhe={
                temLancamento && r.viagens > 0
                  ? `${fmt.moeda((r.faturamento - g.total) / r.viagens)} por viagem`
                  : temLancamento
                    ? undefined
                    : "sem abastecimento para descontar"
              }
            />
            <Kpi
              rotulo="Gasto com abastecimento"
              valor={fmt.moeda(g.total)}
              detalhe={
                temLancamento
                  ? `${fmt.numero(g.abastecimentos)} ${g.abastecimentos === 1 ? "abastecimento" : "abastecimentos"}`
                  : "nenhum abastecimento lançado"
              }
            />
            <Kpi
              rotulo="Faturamento"
              valor={fmt.moeda(r.faturamento)}
              detalhe={detalheFaturamento}
            />
            <Kpi
              rotulo="Gasto sobre faturamento"
              valor={fmt.pct(parte)}
              detalhe={
                variacao != null
                  ? `${pontosPct.format(variacao)} pontos desde ${fmt.mes(meses[0].periodo)}`
                  : undefined
              }
            />
            <Kpi
              rotulo="Diesel por km"
              valor={fmt.moeda(g.custo_km)}
              detalhe={
                g.media != null
                  ? `média ${fmt.media(g.media)} km/L`
                  : "precisa de dois km lançados"
              }
            />
          </>
        ) : (
          <>
            <Kpi
              destaque
              rotulo="Faturamento"
              valor={fmt.moeda(r.faturamento)}
              detalhe={detalheFaturamento}
            />
            <Kpi
              rotulo="Viagens"
              valor={fmt.numero(r.viagens)}
              detalhe={`média ${fmt.moeda(r.media_por_viagem)}`}
            />
            <Kpi
              rotulo="Ticket médio por CT-e"
              valor={fmt.moeda(r.ticket_medio_cte)}
            />
            <Kpi
              rotulo="Peso transportado"
              valor={fmt.ton(r.peso_kg)}
              detalhe={`${fmt.moeda(r.frete_por_tonelada)} por tonelada`}
            />
          </>
        )}
      </section>
      <div className={g ? "grade-comparativo" : "grade-2 grade-graficos"}>
        <GraficoPeriodos
          serie={serie}
          escala={escala}
          setEscala={setEscala}
          comGasto={!!g}
        />
        {g ? (
          <Composicao faturamento={r.faturamento} gasto={g} />
        ) : (
          <BarrasPlacas placas={dados.placas} comGasto={false} />
        )}
      </div>
      {g && (
        <div className="grade-2 grade-graficos">
          <BarrasPlacas placas={dados.placas} comGasto />
          <GraficoFracao serie={dados.meses} media={parte} />
        </div>
      )}
    </>
  );
}
