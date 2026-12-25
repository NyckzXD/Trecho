import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { EVENTO_SESSAO_TERMINOU, entrar, quemEstaConectado, sair, type Dimensao, type Filtros, type Usuario } from "./api";
import { BarraFiltros, useOpcoes } from "./filtros";
import { lerRota, montarRota, type Pagina, type Rota } from "./rota";
import Painel from "./paginas/Painel";
import Resumos from "./paginas/Resumos";
import Viagens from "./paginas/Viagens";
import Abastecimentos from "./paginas/Abastecimentos";
import Ctes from "./paginas/Ctes";
import Importar from "./paginas/Importar";
import Historico from "./paginas/Historico";
import Cadastros from "./paginas/Cadastros";
import Entrar from "./paginas/Entrar";
import { Abertura, DURACAO_ABERTURA, DURACAO_SAIDA, Transicao } from "./Carregamento";

export type { Pagina };
export type Navegar = (
  p: Pagina,
  extra?: { filtros?: Filtros; dimensao?: Dimensao },
) => void;

const MENU: { id: Pagina; rotulo: string; filtra: boolean }[] = [
  { id: "painel", rotulo: "Visão geral", filtra: true },
  { id: "resumos", rotulo: "Resumos", filtra: true },
  { id: "viagens", rotulo: "Viagens", filtra: true },
  { id: "abastecimentos", rotulo: "Abastecimentos", filtra: false }, // tem a própria barra de filtros
  { id: "ctes", rotulo: "CT-e", filtra: true },
  { id: "cadastros", rotulo: "Motoristas e placas", filtra: false },
  { id: "importar", rotulo: "Importar XML", filtra: false },
  { id: "historico", rotulo: "Histórico", filtra: false },
];

const CHAVE_ABERTURA = "trecho:abertura";

/** A abertura completa toca uma vez por aba do navegador; recarregar a página não faz ninguém esperar por ela de novo. */
function aberturaCompleta(): boolean {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  try {
    return !sessionStorage.getItem(CHAVE_ABERTURA);
  } catch {
    return false; // armazenamento bloqueado
  }
}

/**
 * Porteiro: confere se há sessão. Sem ela, mostra a tela de entrada; com ela, o sistema.
 * A rota (hash) é mantida: quem abre um link de uma visão entra e cai nela.
 */
export default function App() {
  const [usuario, setUsuario] = useState<Usuario | null | undefined>(undefined); // undefined = ainda conferindo
  const [erroInicial, setErroInicial] = useState<string | null>(null);

  // A abertura cobre a conferência da sessão e a primeira carga: sem tela em branco nem "Nenhum XML importado" piscando.
  const [abertura, setAbertura] = useState<{ completa: boolean; inicio: number } | null>(() => ({
    completa: aberturaCompleta(),
    inicio: performance.now(),
  }));
  const [saindo, setSaindo] = useState(false);
  const [sistemaPronto, setSistemaPronto] = useState(false);
  const pronto = !!erroInicial || usuario === null || sistemaPronto;

  useEffect(() => {
    if (!abertura || !pronto || saindo) return;
    const falta = abertura.completa ? Math.max(0, abertura.inicio + DURACAO_ABERTURA - performance.now()) : 0;
    const t = setTimeout(() => {
      try {
        sessionStorage.setItem(CHAVE_ABERTURA, "1");
      } catch {
        /* armazenamento bloqueado */
      }
      setSaindo(true);
    }, falta);
    return () => clearTimeout(t);
  }, [abertura, pronto, saindo]);
  useEffect(() => {
    if (!saindo) return;
    const t = setTimeout(() => {
      setAbertura(null);
      setSaindo(false);
    }, DURACAO_SAIDA);
    return () => clearTimeout(t);
  }, [saindo]);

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

  const aoEntrar = async (email: string, senha: string, lembrar: boolean) => {
    const u = await entrar(email, senha, lembrar);
    setSistemaPronto(false);
    setSaindo(false);
    setAbertura({ completa: false, inicio: performance.now() });
    setUsuario(u);
  };
  const aoCarregar = useCallback(() => setSistemaPronto(true), []);

  const aoSair = async () => {
    try {
      await sair();
    } finally {
      setUsuario(null);
    }
  };

  let tela: ReactNode = null;
  if (erroInicial)
    tela = (
      <main className="fora-do-ar" id="conteudo">
        <img src="/logo.svg" alt="Trecho" width={157} height={28} />
        <h1>O servidor não respondeu</h1>
        <p>{erroInicial}</p>
        <button className="btn primario" onClick={conferir}>
          Tentar de novo
        </button>
      </main>
    );
  else if (usuario) tela = <Sistema usuario={usuario} aoSair={aoSair} aoCarregar={aoCarregar} />;
  // o login espera a abertura começar a sair, para a entrada em cascata dele ser vista
  else if (usuario === null && (!abertura || saindo)) tela = <Entrar aoEntrar={aoEntrar} />;

  return (
    <>
      {tela}
      {abertura && <Abertura completa={abertura.completa} saindo={saindo} />}
    </>
  );
}

function Sistema({ usuario, aoSair, aoCarregar }: { usuario: Usuario; aoSair: () => void; aoCarregar: () => void }) {
  // A URL (hash) é a fonte da verdade: cada mudança de página ou filtro vira uma entrada no histórico do navegador.
  const [rota, setRota] = useState<Rota>(() => lerRota());
  const { pagina, filtros, dimensao, selecao } = rota;
  const [versao, setVersao] = useState(0);
  // atualiza só as opções dos filtros (placas e motoristas novos), sem remontar a página aberta
  const [versaoOpcoes, setVersaoOpcoes] = useState(0);
  const { opcoes, conferidas } = useOpcoes(versao * 10_000 + versaoOpcoes);

  useEffect(() => {
    const aoMudar = () => setRota(lerRota());
    window.addEventListener("hashchange", aoMudar);
    return () => window.removeEventListener("hashchange", aoMudar);
  }, []);

  // Trocou de página (pelo menu, por um link ou pelo Voltar): volta ao topo e, quando ela aparece, leva o foco ao título,
  // para o leitor de tela anunciar a página nova.
  const paginaAnterior = useRef(pagina);
  const focarTitulo = useRef(false);
  useEffect(() => {
    if (paginaAnterior.current === pagina) return;
    paginaAnterior.current = pagina;
    focarTitulo.current = true;
    window.scrollTo(0, 0);
  }, [pagina]);
  // a primeira página carrega atrás da abertura, que só sai quando ela está pronta
  const [primeira, setPrimeira] = useState(true);
  const aoMostrar = () => {
    setPrimeira(false);
    aoCarregar();
    // depois dos efeitos desta renderização: uma seção imediata aparece antes de o efeito acima marcar a troca
    setTimeout(() => {
      if (!focarTitulo.current) return;
      focarTitulo.current = false;
      document.querySelector<HTMLElement>("main h1")?.focus({ preventScroll: true });
    });
  };

  const ir = (nova: Rota) => {
    const hash = montarRota(nova);
    if (hash !== window.location.hash) window.location.hash = hash;
    else setRota(lerRota(hash));
  };
  const setFiltros = (f: Filtros) => ir({ ...rota, filtros: f });
  const setDimensao = (d: Dimensao) => ir({ ...rota, dimensao: d, selecao: undefined });
  const setSelecao = (s?: string) => ir({ ...rota, selecao: s });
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
      // Resumos compara com os abastecimentos, que só conhecem período, placa e motorista
      <BarraFiltros filtros={filtros} setFiltros={setFiltros} opcoes={opcoes} simples={pagina === "resumos"} todasPilulas />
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
        <Transicao
          key={pagina === "importar" || pagina === "cadastros" ? pagina : `${pagina}-${versao}`}
          esperar={!conferidas}
          imediata={pagina === "importar"}
          semMinimo={primeira}
          aoMostrar={aoMostrar}
        >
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
              dimensao={dimensao}
              setDimensao={setDimensao}
              selecao={selecao}
              setSelecao={setSelecao}
            />
          )}
          {pagina === "viagens" && <Viagens barra={barra} filtros={filtros} aposAtribuir={aposAtribuir} />}
          {pagina === "abastecimentos" && <Abastecimentos filtros={filtros} setFiltros={setFiltros} />}
          {pagina === "ctes" && <Ctes barra={barra} filtros={filtros} />}
          {pagina === "importar" && (
            <Importar navegar={navegar} aposMudanca={aposMudanca} />
          )}
          {pagina === "cadastros" && <Cadastros aposMudanca={aposAtribuir} />}
          {pagina === "historico" && <Historico aposMudanca={aposMudanca} />}
        </Transicao>
      </main>
    </div>
  );
}
