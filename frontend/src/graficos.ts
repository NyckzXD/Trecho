import { useCallback, useRef, useState } from "react";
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

/** Largura do elemento, acompanhando redimensionamentos. O ref é uma função porque o elemento só aparece quando há dados. */
export function useLargura() {
  const [largura, setLargura] = useState(0);
  const obs = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: HTMLDivElement | null) => {
    obs.current?.disconnect();
    obs.current = null;
    if (!el) return;
    obs.current = new ResizeObserver(([e]) => setLargura(Math.floor(e.contentRect.width)));
    obs.current.observe(el);
  }, []);
  return { ref, largura };
}

/** Coluna com o topo arredondado (4px) e a base reta. */
export function coluna(x: number, y: number, w: number, base: number) {
  const r = Math.min(4, w / 2, base - y);
  if (base - y < 0.5) return "";
  return `M${x},${base}V${y + r}A${r},${r} 0 0 1 ${x + r},${y}H${x + w - r}A${r},${r} 0 0 1 ${x + w},${y + r}V${base}Z`;
}
