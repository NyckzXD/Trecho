import { useEffect, useRef, useState } from "react";
import type { Dimensao, Filtros } from "./api";
import { BarraFiltros, useOpcoes } from "./filtros";
import { lerRota, montarRota, type Pagina, type Rota } from "./rota";
import Painel from "./paginas/Painel";
import Resumos from "./paginas/Resumos";
import Viagens from "./paginas/Viagens";
import Ctes from "./paginas/Ctes";
import Importar from "./paginas/Importar";
import Historico from "./paginas/Historico";
import Entrar from "./paginas/Entrar";

export type { Pagina };
export type Navegar = (
  p: Pagina,
  extra?: { filtros?: Filtros; dimensao?: Dimensao },
) => void;

const MENU: { id: Pagina; rotulo: string; filtra: boolean }[] = [
  { id: "painel", rotulo: "Visão geral", filtra: true },
  { id: "resumos", rotulo: "Resumos", filtra: true },
  { id: "viagens", rotulo: "Viagens", filtra: true },
  { id: "ctes", rotulo: "CT-e", filtra: true },
  { id: "importar", rotulo: "Importar XML", filtra: false },
  { id: "historico", rotulo: "Histórico", filtra: false },
];

export default function App() {
  // A URL (hash) é a fonte da verdade: cada mudança de página ou filtro vira uma entrada no histórico do navegador.
  const [rota, setRota] = useState<Rota>(() => lerRota());
  const { pagina, filtros, dimensao } = rota;
  const [versao, setVersao] = useState(0);
  const opcoes = useOpcoes(versao);

  useEffect(() => {
    const aoMudar = () => setRota(lerRota());
    window.addEventListener("hashchange", aoMudar);
    return () => window.removeEventListener("hashchange", aoMudar);
  }, []);

  // Trocou de página (pelo menu, por um link ou pelo Voltar): volta ao topo e leva o foco ao título, para o leitor de tela anunciar a página nova.
  const paginaAnterior = useRef(pagina);
  useEffect(() => {
    if (paginaAnterior.current === pagina) return;
    paginaAnterior.current = pagina;
    window.scrollTo(0, 0);
    document
      .querySelector<HTMLElement>("main h1")
      ?.focus({ preventScroll: true });
  }, [pagina]);

  const ir = (nova: Rota) => {
    const hash = montarRota(nova);
    if (hash !== window.location.hash) window.location.hash = hash;
    else setRota(lerRota(hash));
  };
  const setFiltros = (f: Filtros) => ir({ ...rota, filtros: f });
  const setDimensao = (d: Dimensao) => ir({ ...rota, dimensao: d });
  const navegar: Navegar = (p, extra = {}) =>
    ir({
      pagina: p,
      filtros: extra.filtros ?? filtros,
      dimensao: extra.dimensao ?? dimensao,
    });
  const aposMudanca = () => setVersao((v) => v + 1);
  const filtra = MENU.find((m) => m.id === pagina)?.filtra;
  const temDados = opcoes && opcoes.periodo.inicio;
  const barra =
    filtra && temDados ? (
      <BarraFiltros filtros={filtros} setFiltros={setFiltros} opcoes={opcoes} />
    ) : null;

  // Tela de entrada em #/entrar, ainda sem lógica: por enquanto só o design. Depois o login decide quando ela aparece.
  if (pagina === "entrar") return <Entrar />;

  return (
    <div className="app">
      <a
        className="pular"
        href="#conteudo"
        onClick={(e) => (
          e.preventDefault(),
          document.getElementById("conteudo")?.focus()
        )}
      >
        Pular para o conteúdo
      </a>
      <nav className="lateral" aria-label="Principal">
        <div className="marca">
          <img src="/logo-negativo.svg" alt="Trecho" width={124} height={22} />
          <small>CT-e · MDF-e · CIOT</small>
        </div>
        <ul>
          {MENU.map((m) => (
            <li key={m.id}>
              <a
                href={montarRota({ pagina: m.id, filtros, dimensao })}
                className={pagina === m.id ? "ativo" : ""}
                aria-current={pagina === m.id ? "page" : undefined}
              >
                {m.rotulo}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <main className="conteudo" id="conteudo" tabIndex={-1}>
        {/* a importação não remonta após importar: os cartões de resultado precisam continuar na tela */}
        <div key={pagina === "importar" ? pagina : `${pagina}-${versao}`}>
          {pagina === "painel" && (
            <Painel
              barra={barra}
              filtros={filtros}
              setFiltros={setFiltros}
              navegar={navegar}
              aposMudanca={aposMudanca}
              temDados={!!temDados}
            />
          )}
          {pagina === "resumos" && (
            <Resumos
              barra={barra}
              filtros={filtros}
              setFiltros={setFiltros}
              dimensao={dimensao}
              setDimensao={setDimensao}
              navegar={navegar}
            />
          )}
          {pagina === "viagens" && <Viagens barra={barra} filtros={filtros} />}
          {pagina === "ctes" && <Ctes barra={barra} filtros={filtros} />}
          {pagina === "importar" && (
            <Importar navegar={navegar} aposMudanca={aposMudanca} />
          )}
          {pagina === "historico" && <Historico aposMudanca={aposMudanca} />}
        </div>
      </main>
    </div>
  );
}
