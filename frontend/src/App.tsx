import { useCallback, useEffect, useRef, useState } from "react";
import { EVENTO_SESSAO_TERMINOU, entrar, quemEstaConectado, sair, type Dimensao, type Filtros, type Usuario } from "./api";
import { BarraFiltros, useOpcoes } from "./filtros";
import { lerRota, montarRota, type Pagina, type Rota } from "./rota";
import Painel from "./paginas/Painel";
import Resumos from "./paginas/Resumos";
import Viagens from "./paginas/Viagens";
import Ctes from "./paginas/Ctes";
import Importar from "./paginas/Importar";
import Historico from "./paginas/Historico";
import Cadastros from "./paginas/Cadastros";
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
  { id: "cadastros", rotulo: "Motoristas e placas", filtra: false },
  { id: "importar", rotulo: "Importar XML", filtra: false },
  { id: "historico", rotulo: "Histórico", filtra: false },
];

/**
 * Porteiro: confere se há sessão. Sem ela, mostra a tela de entrada; com ela, o sistema.
 * A rota (hash) é mantida: quem abre um link de uma visão entra e cai nela.
 */
export default function App() {
  const [usuario, setUsuario] = useState<Usuario | null | undefined>(undefined); // undefined = ainda conferindo
  const [erroInicial, setErroInicial] = useState<string | null>(null);

  const conferir = useCallback(() => {
    setErroInicial(null);
    quemEstaConectado().then(setUsuario, (e: Error) => setErroInicial(e.message));
  }, []);
  useEffect(conferir, [conferir]);

  useEffect(() => {
    const terminou = () => setUsuario(null);
    window.addEventListener(EVENTO_SESSAO_TERMINOU, terminou);
    return () => window.removeEventListener(EVENTO_SESSAO_TERMINOU, terminou);
  }, []);

  const aoSair = async () => {
    try {
      await sair();
    } finally {
      setUsuario(null);
    }
  };

  if (erroInicial)
    return (
      <main className="fora-do-ar" id="conteudo">
        <img src="/logo.svg" alt="Trecho" width={157} height={28} />
        <h1>O servidor não respondeu</h1>
        <p>{erroInicial}</p>
        <button className="btn primario" onClick={conferir}>
          Tentar de novo
        </button>
      </main>
    );
  if (usuario === undefined) return null; // conferência local, leva milissegundos
  if (usuario === null)
    return <Entrar aoEntrar={async (email, senha, lembrar) => setUsuario(await entrar(email, senha, lembrar))} />;
  return <Sistema usuario={usuario} aoSair={aoSair} />;
}

function Sistema({ usuario, aoSair }: { usuario: Usuario; aoSair: () => void }) {
  // A URL (hash) é a fonte da verdade: cada mudança de página ou filtro vira uma entrada no histórico do navegador.
  const [rota, setRota] = useState<Rota>(() => lerRota());
  const { pagina, filtros, dimensao } = rota;
  const [versao, setVersao] = useState(0);
  // atualiza só as opções dos filtros (placas e motoristas novos), sem remontar a página aberta
  const [versaoOpcoes, setVersaoOpcoes] = useState(0);
  const opcoes = useOpcoes(versao * 10_000 + versaoOpcoes);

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
  const aposAtribuir = () => setVersaoOpcoes((v) => v + 1);
  const filtra = MENU.find((m) => m.id === pagina)?.filtra;
  const temDados = opcoes && opcoes.periodo.inicio;
  const barra =
    filtra && temDados ? (
      <BarraFiltros filtros={filtros} setFiltros={setFiltros} opcoes={opcoes} />
    ) : null;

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
        <div className="conectado">
          <span className="conectado-nome" title={usuario.email}>
            {usuario.nome}
          </span>
          <button type="button" className="conectado-sair" onClick={aoSair}>
            Sair
          </button>
        </div>
      </nav>
      <main className="conteudo" id="conteudo" tabIndex={-1}>
        {/* importação e cadastros não remontam após mudar algo: os resultados e a aba escolhida continuam na tela */}
        <div key={pagina === "importar" || pagina === "cadastros" ? pagina : `${pagina}-${versao}`}>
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
          {pagina === "viagens" && <Viagens barra={barra} filtros={filtros} aposAtribuir={aposAtribuir} />}
          {pagina === "ctes" && <Ctes barra={barra} filtros={filtros} />}
          {pagina === "importar" && (
            <Importar navegar={navegar} aposMudanca={aposMudanca} />
          )}
          {pagina === "cadastros" && <Cadastros aposMudanca={aposAtribuir} />}
          {pagina === "historico" && <Historico aposMudanca={aposMudanca} />}
        </div>
      </main>
    </div>
  );
}
