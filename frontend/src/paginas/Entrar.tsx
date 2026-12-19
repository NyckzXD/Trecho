import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

export type FuncaoEntrar = (email: string, senha: string, lembrar: boolean) => Promise<void>;

/**
 * Provisório: ainda não existe autenticação no backend. Espera um pouco e recusa,
 * só para dar para ver os estados de "Entrando…" e de erro. Troque por uma chamada à API.
 */
const entrarProvisorio: FuncaoEntrar = async () => {
  await new Promise((r) => setTimeout(r, 1400));
  throw new Error("E-mail ou senha incorretos. Confira os dois e tente de novo.");
};

const FORMATO_EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface Erros {
  email?: string;
  senha?: string;
}

/** As três faixas do símbolo, acesas em sequência enquanto o login é conferido. */
function FaixasCarregando() {
  return (
    <svg className="faixas" viewBox="0 0 186 140" width="26" height="20" aria-hidden="true" focusable="false">
      <g transform="translate(0 140) skewX(-16)">
        <path d="M32 -140H62L62 0H32A32 32 0 0 1 0 -32V-108A32 32 0 0 1 32 -140Z" />
        <rect x="76" y="-140" width="36" height="140" rx="5" />
        <rect x="126" y="-140" width="20" height="140" rx="4" />
      </g>
    </svg>
  );
}

export default function Entrar({ aoEntrar = entrarProvisorio }: { aoEntrar?: FuncaoEntrar }) {
  const id = useId();
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [lembrar, setLembrar] = useState(true);
  const [verSenha, setVerSenha] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [ajudaSenha, setAjudaSenha] = useState(false);
  const [erros, setErros] = useState<Erros>({});
  const [erroServidor, setErroServidor] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const refEmail = useRef<HTMLInputElement>(null);
  const refSenha = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const anterior = document.title;
    document.title = "Entrar · Trecho";
    return () => {
      document.title = anterior;
    };
  }, []);

  const validar = (): Erros => {
    const e: Erros = {};
    const em = email.trim();
    if (!em) e.email = "Informe seu e-mail.";
    else if (!FORMATO_EMAIL.test(em)) e.email = "Confira o e-mail. O formato é nome@empresa.com.br.";
    if (!senha) e.senha = "Informe sua senha.";
    return e;
  };

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    if (enviando) return;
    const e = validar();
    setErros(e);
    setErroServidor(null);
    // leva o foco ao primeiro campo com problema, para o leitor de tela anunciar a mensagem dele
    if (e.email) return refEmail.current?.focus();
    if (e.senha) return refSenha.current?.focus();
    setEnviando(true);
    try {
      await aoEntrar(email.trim(), senha, lembrar);
    } catch (err) {
      setErroServidor(err instanceof Error ? err.message : "Não foi possível entrar agora. Tente de novo.");
      setSenha("");
      refSenha.current?.focus();
    } finally {
      setEnviando(false);
    }
  };

  const conferirCaps = (ev: KeyboardEvent<HTMLInputElement>) => setCapsLock(ev.getModifierState("CapsLock"));

  const idEmailErro = `${id}-email-erro`;
  const idSenhaErro = `${id}-senha-erro`;
  const idCaps = `${id}-caps`;
  const idAjuda = `${id}-ajuda`;
  const descricaoSenha = [erros.senha && idSenhaErro, capsLock && idCaps].filter(Boolean).join(" ") || undefined;

  return (
    <div className="entrada">
      <main className="entrada-painel" id="conteudo">
        <div className="entrada-topo">
          <img className="entrada-logo" src="/logo.svg" alt="Trecho" width={157} height={28} />
        </div>

        <div className="entrada-corpo">
          <h1>Entrar no Trecho</h1>
          <p className="entrada-sub">O faturamento da frota, lido direto dos XMLs de CT-e e MDF-e.</p>

          <form className="entrada-form" onSubmit={enviar} noValidate aria-busy={enviando}>
            {erroServidor && (
              <p className="entrada-alerta" role="alert">
                {erroServidor}
              </p>
            )}

            <div className="entrada-campo">
              <label htmlFor={`${id}-email`}>E-mail</label>
              <input
                ref={refEmail}
                id={`${id}-email`}
                name="email"
                type="email"
                inputMode="email"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (erros.email) setErros((x) => ({ ...x, email: undefined }));
                }}
                aria-invalid={!!erros.email}
                aria-describedby={erros.email ? idEmailErro : undefined}
              />
              {erros.email && (
                <p className="entrada-erro" id={idEmailErro}>
                  {erros.email}
                </p>
              )}
            </div>

            <div className="entrada-campo">
              <label htmlFor={`${id}-senha`}>Senha</label>
              <div className="entrada-senha">
                <input
                  ref={refSenha}
                  id={`${id}-senha`}
                  name="senha"
                  type={verSenha ? "text" : "password"}
                  autoComplete="current-password"
                  autoCapitalize="none"
                  spellCheck={false}
                  value={senha}
                  onChange={(e) => {
                    setSenha(e.target.value);
                    if (erros.senha) setErros((x) => ({ ...x, senha: undefined }));
                  }}
                  onKeyDown={conferirCaps}
                  onKeyUp={conferirCaps}
                  onBlur={() => setCapsLock(false)}
                  aria-invalid={!!erros.senha}
                  aria-describedby={descricaoSenha}
                />
                <button
                  type="button"
                  className="entrada-ver"
                  aria-controls={`${id}-senha`}
                  aria-label={verSenha ? "Ocultar senha" : "Mostrar senha"}
                  onClick={() => setVerSenha((v) => !v)}
                >
                  {verSenha ? "Ocultar" : "Mostrar"}
                </button>
              </div>
              {capsLock && (
                <p className="entrada-aviso" id={idCaps}>
                  Caps Lock está ativado.
                </p>
              )}
              {erros.senha && (
                <p className="entrada-erro" id={idSenhaErro}>
                  {erros.senha}
                </p>
              )}
            </div>

            <label className="entrada-check">
              <input type="checkbox" checked={lembrar} onChange={(e) => setLembrar(e.target.checked)} />
              Manter conectado neste computador
            </label>

            <button className="entrada-botao" type="submit" aria-disabled={enviando}>
              {enviando ? (
                <>
                  <FaixasCarregando />
                  Entrando…
                </>
              ) : (
                "Entrar"
              )}
            </button>

            {/* depois do botão, para o Tab ir direto do e-mail para a senha */}
            <div className="entrada-esqueci">
              <button
                type="button"
                className="entrada-link"
                aria-expanded={ajudaSenha}
                aria-controls={idAjuda}
                onClick={() => setAjudaSenha((v) => !v)}
              >
                Esqueci a senha
              </button>
              <div id={idAjuda} className="entrada-ajuda" hidden={!ajudaSenha}>
                Peça ao administrador do Trecho na sua empresa para criar uma senha nova. Ela chega no seu e-mail.
              </div>
            </div>
          </form>
        </div>

        <p className="entrada-rodape">Primeiro acesso? Peça seu usuário ao administrador do Trecho na sua empresa.</p>
      </main>

      <figure className="entrada-foto">
        <img
          src="/entrar/dutra-1920.jpg"
          srcSet="/entrar/dutra-1080.jpg 1080w, /entrar/dutra-1920.jpg 1920w"
          sizes="(max-width: 900px) 100vw, 60vw"
          width={1920}
          height={1440}
          alt="Carretas nas duas pistas da Via Dutra, vistas de cima de um viaduto"
        />
        <figcaption>
          Via Dutra (BR-116), Taubaté (SP). Foto de Fbausch,{" "}
          <a href="https://commons.wikimedia.org/wiki/File:Rodovia_Presidente_Dutra_em_Taubat%C3%A9.jpg" target="_blank" rel="noreferrer">
            CC BY-SA 4.0
          </a>
          , em tons de asfalto.
        </figcaption>
      </figure>
    </div>
  );
}
