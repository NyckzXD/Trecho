/**
 * Carregamento com a marca: um ponto laranja se divide em três, os pontos se espalham e crescem até virar as
 * faixas do símbolo; depois o nome entra letra a letra. O movimento está em styles.css ("carregamento").
 *  - <Abertura>: tela inteira, ao abrir o sistema e depois do login;
 *  - <Transicao>: troca de seção, a logo sem fundo no lugar do conteúdo até os dados da página chegarem;
 *  - <Carregando>: a mesma logo sem fundo dentro de uma parte da tela (aba, gaveta);
 *  - <Recarregavel>: a mesma logo por cima dos dados antigos enquanto filtro, busca ou paginação buscam os novos;
 *  - <Faixas>: só o símbolo, em repetição, dentro de botões e textos de espera.
 */
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";

/** Desenho do símbolo (marca/simbolo.svg). A inclinação de 16° fica no grupo, então os pontos também seguem o ângulo da marca. */
function Simbolo() {
  return (
    <g transform="translate(0 150) skewX(-16)">
      <path className="faixa f1" d="M32 -140H62L62 0H32A32 32 0 0 1 0 -32V-108A32 32 0 0 1 32 -140Z" />
      <rect className="faixa f2" x="76" y="-140" width="36" height="140" rx="5" />
      <rect className="faixa f3" x="126" y="-140" width="20" height="140" rx="4" />
    </g>
  );
}

/** Decorativo: o texto ao lado ("Entrando…", "Processando…") é quem informa o leitor de tela. */
export function Faixas({ altura = 16 }: { altura?: number }) {
  return (
    <svg className="faixas" viewBox="0 10 186 140" height={`${altura / 15}rem`} width={`${(altura * 186) / 140 / 15}rem`} aria-hidden="true" focusable="false">
      <Simbolo />
    </svg>
  );
}

/** Símbolo e lettering. `rapida`: o mesmo movimento em cerca de 0,7 s. */
function LogoAnimada({ rapida }: { rapida?: boolean }) {
  return (
    <svg className={rapida ? "logo-animada rapida" : "logo-animada"} viewBox="0 10 784 140" aria-hidden="true" focusable="false">
      <g className="logo-simbolo">
        <Simbolo />
      </g>
      {/* lettering de marca/logo.svg, separado por letra */}
      <g className="logo-nome" transform="translate(220 0)">
        <g>
          <path d="M2 63H54" />
          <path d="M22 18V115A22 22 0 0 0 44 137H57" />
        </g>
        <g>
          <path d="M81 150V50" />
          <path d="M81 110C81 79 97 63 128 63" />
        </g>
        <g>
          <path d="M214.3 123.8A37 37 0 1 1 223 100" />
          <path className="cheio" d="M151 89H234.78A50 50 0 0 1 234.78 111H151Z" />
        </g>
        <g>
          <path d="M328.3 76.2A37 37 0 1 0 328.3 123.8" />
        </g>
        <g>
          <path d="M363 150V10" />
          <path d="M363 100A37 37 0 0 1 437 100V150" />
        </g>
        <g>
          <circle cx="514" cy="100" r="37" />
        </g>
      </g>
    </svg>
  );
}

/** Tempo da abertura completa: a última letra termina de entrar em 1,55 s e a logo fica um instante parada. */
export const DURACAO_ABERTURA = 1800;
/** Tempo da saída (o mesmo das animações .abertura.saindo). */
export const DURACAO_SAIDA = 520;

/**
 * `completa`: em fundo asfalto, tocada até o fim. Sem ela, fundo claro, e a logo só aparece se a espera for perceptível.
 * Passando do tempo, as faixas continuam em movimento até `saindo`.
 */
export function Abertura({ completa, saindo }: { completa: boolean; saindo: boolean }) {
  return (
    <div className={`abertura ${completa ? "completa" : ""} ${saindo ? "saindo" : ""}`} role="status">
      <span className="sr">Carregando o Trecho…</span>
      <LogoAnimada />
    </div>
  );
}

/** Logo sem fundo, no lugar do conteúdo que vem. Esperas curtas não chegam a mostrá-la. */
export function Carregando() {
  return (
    <div className="carregando" role="status">
      <span className="sr">Carregando…</span>
      <LogoAnimada rapida />
    </div>
  );
}

/** Mantém os dados antigos esmaecidos, com a logo por cima (uma por página: `semLogo` nos demais blocos), enquanto os novos não chegam. */
export function Recarregavel({ ativo, semLogo, children }: { ativo: boolean; semLogo?: boolean; children: ReactNode }) {
  return (
    <div className={ativo ? "recarregavel ativo" : "recarregavel"} aria-busy={ativo || undefined}>
      <div className="recarregavel-conteudo">{children}</div>
      {ativo && !semLogo && <Carregando />}
    </div>
  );
}

const Pendencias = createContext<((variacao: 1 | -1) => void) | null>(null);

/** Avisa a <Transicao> em volta que há uma busca em andamento (useCarregar já chama). */
export function usePendencia(ativa: boolean) {
  const avisar = useContext(Pendencias);
  useEffect(() => {
    if (!ativa || !avisar) return;
    avisar(1);
    return () => avisar(-1);
  }, [ativa, avisar]);
}

/** Tempo mínimo da logo na troca de seção: o suficiente para o movimento terminar, sem piscar. */
const DURACAO_TRANSICAO = 700;
/** Folga para buscas que só começam depois de outra terminar (a escala do gráfico depende do período do resumo). */
const FOLGA = 50;

/**
 * Segura o conteúdo de uma seção até a primeira carga terminar. Ele fica montado (as buscas correm em paralelo) com
 * display: none, para as animações de entrada e dos gráficos só começarem quando ele aparece. Depois disso, não esconde mais.
 *  - `imediata`: seção sem nada para carregar, aparece direto;
 *  - `semMinimo`: não espera o movimento terminar (a primeira página, que já está atrás da abertura).
 */
export function Transicao({ esperar, imediata, semMinimo, aoMostrar, children }: {
  esperar: boolean;
  imediata: boolean;
  semMinimo: boolean;
  aoMostrar: () => void;
  children: ReactNode;
}) {
  const [pendentes, setPendentes] = useState(0);
  const [avisar] = useState(() => (variacao: 1 | -1) => setPendentes((n) => n + variacao));
  const [mostrar, setMostrar] = useState(imediata && !esperar);
  const [inicio] = useState(() => performance.now());
  const [minimo] = useState(() => (imediata || semMinimo || matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : DURACAO_TRANSICAO));

  useEffect(() => {
    if (mostrar || esperar || pendentes > 0) return;
    const t = setTimeout(() => setMostrar(true), Math.max(FOLGA, inicio + minimo - performance.now()));
    return () => clearTimeout(t);
  }, [mostrar, esperar, pendentes, inicio, minimo]);

  const aviso = useRef(aoMostrar);
  aviso.current = aoMostrar;
  useEffect(() => {
    if (mostrar) aviso.current();
  }, [mostrar]);

  return (
    <Pendencias.Provider value={avisar}>
      {!mostrar && (
        <div className="transicao">
          <Carregando />
        </div>
      )}
      <div hidden={!mostrar}>{children}</div>
    </Pendencias.Provider>
  );
}
