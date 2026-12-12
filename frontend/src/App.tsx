import { useState } from "react";
import Painel from "./paginas/Painel";
import Importar from "./paginas/Importar";
import Inconsistencias from "./paginas/Inconsistencias";
import Documentos from "./paginas/Documentos";
import Planilha from "./paginas/Planilha";
import Historico from "./paginas/Historico";

export type Pagina = "painel" | "importar" | "inconsistencias" | "documentos" | "planilha" | "historico";
export type Navegar = (p: Pagina, filtro?: Record<string, string>) => void;

const MENU: { id: Pagina; rotulo: string }[] = [
  { id: "painel", rotulo: "Painel" },
  { id: "importar", rotulo: "Importar arquivos" },
  { id: "inconsistencias", rotulo: "Inconsistências" },
  { id: "documentos", rotulo: "Documentos" },
  { id: "planilha", rotulo: "Planilha" },
  { id: "historico", rotulo: "Histórico" },
];

export default function App() {
  const [pagina, setPagina] = useState<Pagina>("painel");
  const [filtro, setFiltro] = useState<Record<string, string>>({});
  const [versao, setVersao] = useState(0);

  const navegar: Navegar = (p, f = {}) => {
    setFiltro(f);
    setPagina(p);
    window.scrollTo(0, 0);
  };
  const aposMudanca = () => setVersao((v) => v + 1);

  return (
    <div className="app">
      <nav className="lateral" aria-label="Principal">
        <div className="marca">
          <span className="logo" aria-hidden="true">
            AF
          </span>
          <div>
            <strong>Auditor Fiscal</strong>
            <small>Conferência de documentos</small>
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
      <main className="conteudo" key={`${pagina}-${versao}-${JSON.stringify(filtro)}`}>
        {pagina === "painel" && <Painel navegar={navegar} aposMudanca={aposMudanca} />}
        {pagina === "importar" && <Importar navegar={navegar} />}
        {pagina === "inconsistencias" && <Inconsistencias filtroInicial={filtro} />}
        {pagina === "documentos" && <Documentos filtroInicial={filtro} />}
        {pagina === "planilha" && <Planilha />}
        {pagina === "historico" && <Historico aposMudanca={aposMudanca} />}
      </main>
    </div>
  );
}
