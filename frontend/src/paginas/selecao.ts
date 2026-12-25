import type { Dimensao, Filtros, Grupo } from "../api";

/** Converte um clique numa linha agrupada em filtro (ex.: clicar na placa filtra por ela). */
export function filtroDoGrupo(d: Dimensao, g: Grupo, atual: Filtros): Filtros | null {
  switch (d) {
    case "placa":
    case "motorista":
    case "rota":
    case "tomador":
    case "uf_destino":
    case "uf_origem":
    case "emitente":
      return { ...atual, [d]: g.chave };
    case "mes": {
      if (g.chave === "-") return null;
      const [a, m] = g.chave.split("-").map(Number);
      const fim = new Date(a, m, 0).getDate();
      return { ...atual, inicio: `${g.chave}-01`, fim: `${g.chave}-${String(fim).padStart(2, "0")}` };
    }
    case "dia":
      return g.chave === "-" ? null : { ...atual, inicio: g.chave, fim: g.chave };
    default:
      return null;
  }
}

/**
 * Filtros dos cards e gráficos da tela Resumos: os da barra mais a linha escolhida na tabela.
 * Mês e dia são cortados pelo período da barra, para os cards baterem com a linha.
 */
export function filtrosDaSelecao(d: Dimensao, chave: string | undefined, atual: Filtros): Filtros {
  const f = chave == null ? null : filtroDoGrupo(d, { chave } as Grupo, atual);
  if (!f) return atual;
  if (d === "mes" || d === "dia") {
    if (atual.inicio && atual.inicio > f.inicio!) f.inicio = atual.inicio;
    if (atual.fim && atual.fim < f.fim!) f.fim = atual.fim;
  }
  return f;
}
