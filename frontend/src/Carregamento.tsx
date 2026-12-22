/**
 * Carregamento com a marca: um ponto laranja se divide em três, os pontos se espalham e crescem até virar as
 * faixas do símbolo; depois o nome entra letra a letra. O movimento está em styles.css ("carregamento").
 *  - <Abertura>: tela inteira, ao abrir o sistema e depois do login;
 *  - <Faixas>: só o símbolo, em repetição, dentro de botões e textos de espera.
 */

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
    <svg className="faixas" viewBox="0 10 186 140" height={altura} width={(altura * 186) / 140} aria-hidden="true" focusable="false">
      <Simbolo />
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
      <svg viewBox="0 10 784 140" aria-hidden="true" focusable="false">
        <g className="abertura-simbolo">
          <Simbolo />
        </g>
        {/* lettering de marca/logo.svg, separado por letra */}
        <g className="abertura-nome" transform="translate(220 0)">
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
    </div>
  );
}
