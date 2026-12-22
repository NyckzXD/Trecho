import { useCallback, useMemo, useRef, useState, type CSSProperties } from "react";
import { fmt } from "./api";

export type Escala = "dia" | "mes";
export type Medida = "faturamento" | "ctes" | "viagens" | "peso_kg";

export const MEDIDAS: { id: Medida; rotulo: string }[] = [
  { id: "faturamento", rotulo: "Faturamento" },
  { id: "viagens", rotulo: "Viagens" },
  { id: "ctes", rotulo: "CT-e" },
  { id: "peso_kg", rotulo: "Peso" },
];

const moedaCompacta = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1 });
const numCompacto = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });

export function formatar(m: Medida, v: number, curto = false): string {
  if (m === "faturamento") return curto ? (Math.abs(v) < 1000 ? fmt.moedaCurta(v) : moedaCompacta.format(v)) : fmt.moeda(v);
  if (m === "peso_kg") return curto ? `${numCompacto.format(v / 1000)} t` : fmt.ton(v);
  return curto ? numCompacto.format(v) : fmt.numero(v);
}

/** Topo do eixo e passo em números redondos (1, 2, 2,5 ou 5 × 10^n), com 3 a 5 marcas. */
export function escalaY(max: number) {
  if (max <= 0) return { topo: 1, passo: 1 };
  const bruto = max / 4;
  const mag = 10 ** Math.floor(Math.log10(bruto));
  const n = bruto / mag;
  const passo = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
  return { topo: Math.ceil(max / passo) * passo, passo };
}

export function rotuloX(chave: string, escala: Escala) {
  if (escala === "mes") return fmt.mes(chave);
  const [, m, d] = chave.split("-");
  return `${d}/${m}`;
}

/**
 * Tamanho do elemento, acompanhando redimensionamentos. `k` é a escala da interface (1 com a fonte-base de 15px, ver :root
 * em styles.css): multiplica margens e espessuras do SVG, para o gráfico crescer junto com o texto. O ref é uma função porque o elemento só aparece quando há dados.
 */
export function useLargura() {
  const [tamanho, setTamanho] = useState({ largura: 0, altura: 0, k: 1 });
  const obs = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: HTMLDivElement | null) => {
    obs.current?.disconnect();
    obs.current = null;
    if (!el) return;
    obs.current = new ResizeObserver(([e]) =>
      setTamanho({
        largura: Math.floor(e.contentRect.width),
        altura: Math.floor(e.contentRect.height),
        k: parseFloat(getComputedStyle(document.documentElement).fontSize) / 15,
      }),
    );
    obs.current.observe(el);
  }, []);
  return { ref, ...tamanho };
}

/** Coluna com o topo arredondado (4px) e a base reta. */
export function coluna(x: number, y: number, w: number, base: number) {
  const r = Math.min(4, w / 2, base - y);
  if (base - y < 0.5) return "";
  return `M${x},${base}V${y + r}A${r},${r} 0 0 1 ${x + r},${y}H${x + w - r}A${r},${r} 0 0 1 ${x + w},${y + r}V${base}Z`;
}

/** Número que muda quando os dados mudam: usado como `key` das marcas para a animação de entrada tocar de novo. */
export function useGeracao(deps: unknown[]) {
  const ref = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => ++ref.current, deps);
}

/** Atraso em cascata da coluna i de n: a animação inteira dura no máximo ~350ms a mais que uma coluna só. */
export function atrasoColuna(i: number, n: number): CSSProperties {
  return { animationDelay: `${Math.round(i * Math.min(40, 350 / Math.max(n, 1)))}ms` };
}
