import { DIMENSAO, fmt, type Dimensao, type GrupoGasto } from "../api";
import { rotuloGrupo } from "./TabelaGrupo";

export type OrdemGasto = "rotulo" | "faturamento" | "gasto" | "sobra" | "parte" | "viagens" | "km" | "custo_km";

const sobra = (g: GrupoGasto) => g.faturamento - g.gasto;
const parte = (g: GrupoGasto) => (g.faturamento > 0 && g.gasto > 0 ? g.gasto / g.faturamento : null);

export function ordenarGasto(dados: GrupoGasto[], ordem: OrdemGasto, cronologico: boolean): GrupoGasto[] {
  if (ordem === "rotulo")
    return [...dados].sort((a, b) => (cronologico ? a.chave.localeCompare(b.chave) : a.rotulo.localeCompare(b.rotulo, "pt-BR")));
  const valor = (g: GrupoGasto) => (ordem === "sobra" ? sobra(g) : ordem === "parte" ? parte(g) : g[ordem]) ?? -Infinity;
  // compara em vez de subtrair: -Infinity - -Infinity daria NaN
  return [...dados].sort((a, b) => (valor(a) === valor(b) ? 0 : valor(a) > valor(b) ? -1 : 1));
}

/** Faturamento e gasto de cada placa, motorista, mês ou dia. Clicar numa linha a seleciona; clicar de novo, solta. */
export default function TabelaGasto({ dimensao, dados, ordem, setOrdem, selecionada, onSelecionar }: {
  dimensao: Dimensao;
  dados: GrupoGasto[];
  ordem: OrdemGasto;
  setOrdem: (o: OrdemGasto) => void;
  selecionada?: string;
  onSelecionar: (g: GrupoGasto) => void;
}) {
  const comKm = dimensao !== "dia"; // num dia só quase nunca há dois km para medir
  const maior = Math.max(...dados.map((g) => parte(g) ?? 0), 0.01);
  const fat = dados.reduce((s, g) => s + g.faturamento, 0);
  const gasto = dados.reduce((s, g) => s + g.gasto, 0);
  const th = (o: OrdemGasto, texto: string, num = true) => (
    <th className={num ? "num" : ""} aria-sort={ordem === o ? (o === "rotulo" ? "ascending" : "descending") : undefined}>
      <button className={`ordenar ${ordem === o ? "ativo" : ""}`} onClick={() => setOrdem(o)}>
        {texto}
        {ordem === o && (o === "rotulo" ? " ↑" : " ↓")}
      </button>
    </th>
  );
  return (
    <div className="tabela-envolve">
      <table className="tabela">
        <thead>
          <tr>
            {th("rotulo", DIMENSAO[dimensao], false)}
            {th("faturamento", "Faturamento")}
            {th("gasto", "Gasto")}
            {th("sobra", "Sobra")}
            {th("parte", "Gasto sobre faturamento")}
            {th("viagens", "Viagens")}
            {comKm && th("km", "Km")}
            {comKm && th("custo_km", "Diesel por km")}
          </tr>
        </thead>
        <tbody>
          {dados.map((g) => {
            const p = parte(g);
            const ativa = selecionada === g.chave;
            const nome = rotuloGrupo(dimensao, g);
            return (
              <tr key={g.chave} className={ativa ? "clicavel selecionada" : "clicavel"} onClick={() => onSelecionar(g)}>
                <td>
                  <button className="celula-acao forte" aria-pressed={ativa} onClick={(e) => (e.stopPropagation(), onSelecionar(g))} aria-label={`Mostrar só ${nome} nos cards e gráficos`}>
                    {nome}
                  </button>
                  {g.descricao && <span className="mudo pequeno"> {g.descricao}</span>}
                </td>
                <td className="num nowrap forte">{fmt.moeda(g.faturamento)}</td>
                <td className="num nowrap">{g.gasto ? fmt.moeda(g.gasto) : "—"}</td>
                <td className="num nowrap">{g.gasto ? fmt.moeda(sobra(g)) : "—"}</td>
                <td className="col-parte">
                  <span className="barra-linha">
                    <span className="barra" aria-hidden="true">
                      <span className="barra-fill" style={{ width: `${((p ?? 0) / maior) * 100}%` }} />
                    </span>
                    <span className="parte-valor">{fmt.pct(p)}</span>
                  </span>
                </td>
                <td className="num">{g.viagens ? fmt.numero(g.viagens) : "—"}</td>
                {comKm && <td className="num nowrap">{g.km ? fmt.numero(g.km) : "—"}</td>}
                {comKm && <td className="num nowrap">{fmt.moeda(g.custo_km)}</td>}
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          {/* viagens e km não se somam entre linhas: a mesma viagem pode cair em duas, e os km são medidos dentro de cada uma */}
          <tr>
            <th scope="row">Total</th>
            <td className="num nowrap">{fmt.moeda(fat)}</td>
            <td className="num nowrap">{gasto ? fmt.moeda(gasto) : "—"}</td>
            <td className="num nowrap">{gasto ? fmt.moeda(fat - gasto) : "—"}</td>
            <td className="num">{fmt.pct(fat > 0 && gasto > 0 ? gasto / fat : null)}</td>
            <td colSpan={comKm ? 3 : 1} />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
