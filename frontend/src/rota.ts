import type { Dimensao, Filtros } from "./api";

/**
 * Estado navegável guardado no hash da URL, ex.: #/resumos?d=motorista&placa=ABC1D23&inicio=2026-11-01
 * Assim F5 mantém a página e os filtros, o botão Voltar desfaz o último filtro e dá para mandar o link de uma visão.
 */
export const PAGINAS = ["painel", "resumos", "viagens", "abastecimentos", "ctes", "cadastros", "importar", "historico"] as const;
export type Pagina = (typeof PAGINAS)[number];

export interface Rota {
  pagina: Pagina;
  filtros: Filtros;
  dimensao: Dimensao;
}

const CHAVES_FILTRO: (keyof Filtros)[] = ["inicio", "fim", "placa", "motorista", "tomador", "rota", "uf_origem", "uf_destino", "emitente"];
const DIMENSOES: Dimensao[] = ["placa", "motorista", "rota", "tomador", "uf_destino", "uf_origem", "emitente", "dia", "mes", "viagem"];
const DIMENSAO_PADRAO: Dimensao = "placa";

export function lerRota(hash = window.location.hash): Rota {
  const [caminho, busca = ""] = hash.replace(/^#\/?/, "").split("?");
  const pagina = (PAGINAS as readonly string[]).includes(caminho) ? (caminho as Pagina) : "painel";
  const p = new URLSearchParams(busca);
  const filtros: Filtros = {};
  for (const k of CHAVES_FILTRO) {
    const v = p.get(k);
    if (v) filtros[k] = v;
  }
  const d = p.get("d") as Dimensao | null;
  return { pagina, filtros, dimensao: d && DIMENSOES.includes(d) ? d : DIMENSAO_PADRAO };
}

export function montarRota({ pagina, filtros, dimensao }: Rota): string {
  const p = new URLSearchParams();
  if (pagina === "resumos" && dimensao !== DIMENSAO_PADRAO) p.set("d", dimensao);
  for (const k of CHAVES_FILTRO) {
    const v = filtros[k];
    if (v) p.set(k, v);
  }
  const s = p.toString();
  return `#/${pagina}${s ? `?${s}` : ""}`;
}
