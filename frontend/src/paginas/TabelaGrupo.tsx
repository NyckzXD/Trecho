import { DIMENSAO, fmt, type Dimensao, type Grupo } from "../api";

export type Ordem = "faturamento" | "ctes" | "viagens" | "ticket_medio" | "media_por_viagem" | "peso_kg" | "rotulo";

export function rotuloGrupo(d: Dimensao, g: Grupo) {
  if (d === "mes" && g.chave !== "-") return fmt.mes(g.chave);
  if (d === "dia" && g.chave !== "-") return fmt.data(g.chave);
  return g.rotulo;
}

export default function TabelaGrupo({ dimensao, dados, onSelecionar, compacta, ordem, setOrdem, recarregando, selecionada }: {
  dimensao: Dimensao;
  dados: Grupo[];
  onSelecionar?: (g: Grupo) => void;
  compacta?: boolean;
  ordem?: Ordem;
  setOrdem?: (o: Ordem) => void;
  recarregando?: boolean;
  /** Chave da linha marcada como escolhida. Sem a prop, clicar filtra a tela inteira. */
  selecionada?: string;
}) {
  const maior = Math.max(1, ...dados.map((d) => d.faturamento));
  const Th = ({ o, children, num = true }: { o: Ordem; children: string; num?: boolean }) =>
    setOrdem ? (
      <th className={num ? "num" : ""} aria-sort={ordem === o ? "descending" : undefined}>
        <button className={`ordenar ${ordem === o ? "ativo" : ""}`} onClick={() => setOrdem(o)}>
          {children}
          {ordem === o && " ↓"}
        </button>
      </th>
    ) : (
      <th className={num ? "num" : ""}>{children}</th>
    );

  return (
    <div className={`tabela-envolve ${recarregando ? "recarregando" : ""}`} aria-busy={recarregando || undefined}>
      <table className="tabela">
        <thead>
          <tr>
            <Th o="rotulo" num={false}>
              {DIMENSAO[dimensao]}
            </Th>
            <Th o="faturamento">Faturamento</Th>
            {!compacta && <th className="col-barra">Participação</th>}
            <Th o="ctes">CT-e</Th>
            {dimensao !== "viagem" && <Th o="viagens">Viagens</Th>}
            {!compacta && <Th o="ticket_medio">Ticket médio</Th>}
            {!compacta && dimensao !== "viagem" && <Th o="media_por_viagem">Por viagem</Th>}
            {!compacta && <Th o="peso_kg">Peso</Th>}
          </tr>
        </thead>
        <tbody>
          {dados.map((g) => (
            <tr key={g.chave} className={`${onSelecionar ? "clicavel" : ""} ${selecionada === g.chave ? "selecionada" : ""}`} onClick={() => onSelecionar?.(g)}>
              <td>
                {onSelecionar ? (
                  <button
                    className="celula-acao grupo-rotulo"
                    onClick={(e) => (e.stopPropagation(), onSelecionar(g))}
                    aria-label={`Filtrar por ${rotuloGrupo(dimensao, g)} (${DIMENSAO[dimensao].toLowerCase()})`}
                  >
                    {rotuloGrupo(dimensao, g)}
                  </button>
                ) : (
                  <div className="grupo-rotulo">{rotuloGrupo(dimensao, g)}</div>
                )}
                {compacta && (
                  <span className="barra" aria-hidden="true">
                    <span className="barra-fill" style={{ width: `${(g.faturamento / maior) * 100}%` }} />
                  </span>
                )}
              </td>
              <td className="num nowrap forte">{fmt.moeda(g.faturamento)}</td>
              {!compacta && (
                <td className="col-barra">
                  <span className="barra-linha">
                    <span className="barra" aria-hidden="true">
                      <span className="barra-fill" style={{ width: `${(g.faturamento / maior) * 100}%` }} />
                    </span>
                    <span className="mudo pequeno">{fmt.pct(g.participacao)}</span>
                  </span>
                </td>
              )}
              <td className="num">{fmt.numero(g.ctes)}</td>
              {dimensao !== "viagem" && <td className="num">{g.viagens ? fmt.numero(g.viagens) : "—"}</td>}
              {!compacta && <td className="num nowrap">{fmt.moeda(g.ticket_medio)}</td>}
              {!compacta && dimensao !== "viagem" && <td className="num nowrap">{g.media_por_viagem != null ? fmt.moeda(g.media_por_viagem) : "—"}</td>}
              {!compacta && <td className="num nowrap">{fmt.ton(g.peso_kg)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ordenar(dados: Grupo[], ordem: Ordem, cronologico: boolean): Grupo[] {
  if (cronologico && ordem === "rotulo") return [...dados].sort((a, b) => String(a.chave).localeCompare(String(b.chave)));
  if (ordem === "rotulo") return [...dados].sort((a, b) => String(a.rotulo).localeCompare(String(b.rotulo), "pt-BR"));
  return [...dados].sort((a, b) => ((b[ordem] as number) ?? -1) - ((a[ordem] as number) ?? -1));
}
