import { useState } from "react";
import type { Dimensao, Filtros } from "./api";
import { BarraFiltros, useOpcoes } from "./filtros";
import Painel from "./paginas/Painel";
import Resumos from "./paginas/Resumos";
import Viagens from "./paginas/Viagens";
import Ctes from "./paginas/Ctes";
import Importar from "./paginas/Importar";
import Historico from "./paginas/Historico";

export type Pagina = "painel" | "resumos" | "viagens" | "ctes" | "importar" | "historico";
export type Navegar = (p: Pagina, extra?: { filtros?: Filtros; dimensao?: Dimensao }) => void;

const MENU: { id: Pagina; rotulo: string; filtra: boolean }[] = [
  { id: "painel", rotulo: "Visão geral", filtra: true },
  { id: "resumos", rotulo: "Resumos", filtra: true },
  { id: "viagens", rotulo: "Viagens", filtra: true },
  { id: "ctes", rotulo: "CT-e", filtra: true },
  { id: "importar", rotulo: "Importar XML", filtra: false },
  { id: "historico", rotulo: "Histórico", filtra: false },
];

export default function App() {
  const [pagina, setPagina] = useState<Pagina>("painel");
  const [filtros, setFiltros] = useState<Filtros>({});
  const [dimensao, setDimensao] = useState<Dimensao>("placa");
  const [versao, setVersao] = useState(0);
  const opcoes = useOpcoes(versao);

  const navegar: Navegar = (p, extra = {}) => {
    if (extra.filtros) setFiltros(extra.filtros);
    if (extra.dimensao) setDimensao(extra.dimensao);
    setPagina(p);
    window.scrollTo(0, 0);
  };
  const aposMudanca = () => setVersao((v) => v + 1);
  const filtra = MENU.find((m) => m.id === pagina)?.filtra;
  const temDados = opcoes && opcoes.periodo.inicio;
  const barra = filtra && temDados ? <BarraFiltros filtros={filtros} setFiltros={setFiltros} opcoes={opcoes} /> : null;

  return (
    <div className="app">
      <nav className="lateral" aria-label="Principal">
        <div className="marca">
          <span className="logo" aria-hidden="true">
            AF
          </span>
          <div>
            <strong>Analisador de Fretes</strong>
            <small>CT-e · MDF-e</small>
          </div>
        </div>
        <ul>
          {MENU.map((m) => (
            <li key={m.id}>
              <button className={pagina === m.id ? "ativo" : ""} aria-current={pagina === m.id ? "page" : undefined} onClick={() => navegar(m.id)}>
                {m.rotulo}
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main className="conteudo">
        <div key={`${pagina}-${versao}`}>
          {pagina === "painel" && <Painel barra={barra} filtros={filtros} setFiltros={setFiltros} navegar={navegar} aposMudanca={aposMudanca} temDados={!!temDados} />}
          {pagina === "resumos" && <Resumos barra={barra} filtros={filtros} setFiltros={setFiltros} dimensao={dimensao} setDimensao={setDimensao} navegar={navegar} />}
          {pagina === "viagens" && <Viagens barra={barra} filtros={filtros} />}
          {pagina === "ctes" && <Ctes barra={barra} filtros={filtros} />}
          {pagina === "importar" && <Importar navegar={navegar} aposMudanca={aposMudanca} />}
          {pagina === "historico" && <Historico aposMudanca={aposMudanca} />}
        </div>
      </main>
    </div>
  );
}
