import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { baixar } from "./api";
import { Faixas } from "./Carregamento";

export function useCarregar<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [dados, setDados] = useState<T | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const seq = useRef(0);
  const recarregar = useCallback(() => {
    const atual = ++seq.current;
    setCarregando(true);
    fn()
      .then((d) => atual === seq.current && (setDados(d), setErro(null)))
      .catch((e: Error) => atual === seq.current && setErro(e.message))
      .finally(() => atual === seq.current && setCarregando(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(recarregar, [recarregar]);
  return { dados, erro, carregando, recarregar };
}

export function Cabecalho({ titulo, sub, acoes }: { titulo: string; sub?: ReactNode; acoes?: ReactNode }) {
  return (
    <header className="cabecalho">
      <div>
        <h1 tabIndex={-1}>{titulo}</h1>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {acoes && <div className="acoes">{acoes}</div>}
    </header>
  );
}

export function Erro({ msg, onTentar }: { msg: string | null; onTentar?: () => void }) {
  if (!msg) return null;
  return (
    <div className="alerta erro" role="alert">
      <span>{msg}</span>
      {onTentar && (
        <button className="btn pequeno" onClick={onTentar}>
          Tentar novamente
        </button>
      )}
    </div>
  );
}

/** Marcador de carregamento com o formato do conteúdo que vem (evita a tela em branco e o "pulo" quando os dados chegam). */
export function Esqueleto({ tipo, linhas = 6 }: { tipo: "tabela" | "kpis" | "grafico" | "grade"; linhas?: number }) {
  const anuncio = <span className="sr">Carregando…</span>;
  if (tipo === "kpis")
    return (
      <div className="kpis" role="status">
        {anuncio}
        {Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="esq esq-kpi" aria-hidden="true" />
        ))}
      </div>
    );
  if (tipo === "grafico")
    return (
      <div role="status">
        {anuncio}
        <div className="esq esq-grafico" aria-hidden="true" />
      </div>
    );
  if (tipo === "grade")
    return (
      <div className="grade-mini" role="status">
        {anuncio}
        {Array.from({ length: linhas }, (_, i) => (
          <div key={i} className="esq esq-mini" aria-hidden="true" />
        ))}
      </div>
    );
  return (
    <div className="esq-tabela" role="status">
      {anuncio}
      {Array.from({ length: linhas }, (_, i) => (
        <div key={i} className="esq esq-linha" aria-hidden="true" />
      ))}
    </div>
  );
}

export function Vazio({ children }: { children: ReactNode }) {
  return <div className="vazio">{children}</div>;
}

export function Paginacao({ total, inicio, limite, onChange }: { total: number; inicio: number; limite: number; onChange: (i: number) => void }) {
  if (total <= limite) return null;
  const fim = Math.min(inicio + limite, total);
  return (
    <div className="paginacao">
      <span>
        {inicio + 1}–{fim} de {total}
      </span>
      <button className="btn" disabled={inicio === 0} onClick={() => onChange(Math.max(0, inicio - limite))}>
        Anterior
      </button>
      <button className="btn" disabled={fim >= total} onClick={() => onChange(inicio + limite)}>
        Próxima
      </button>
    </div>
  );
}

function IconeBaixar() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M8 2v8m0 0L5 7m3 3 3-3M3 12.5h10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function BotaoExportar({ href, children = "Exportar Excel" }: { href: string; children?: ReactNode }) {
  return (
    <a className="btn" href={href} download>
      <IconeBaixar />
      {children}
    </a>
  );
}

/**
 * Botão que baixa um arquivo da API e mostra o erro do servidor, se houver. Com texto, o erro aparece logo abaixo;
 * só com ícone (dentro de tabelas), aparece num balão ao lado, que some ao clicar, rolar a página ou depois de alguns segundos.
 */
export function BotaoBaixar({ url, children, rotulo, pequeno }: { url: string; children?: ReactNode; rotulo?: string; pequeno?: boolean }) {
  const [baixando, setBaixando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [posicao, setPosicao] = useState<{ top: number; right: number } | null>(null);
  const botao = useRef<HTMLButtonElement>(null);
  const balao = !children;
  useEffect(() => setErro(null), [url]);
  useEffect(() => {
    if (!erro || !balao) return;
    const fechar = () => setErro(null);
    const t = setTimeout(fechar, 7000);
    window.addEventListener("scroll", fechar, true);
    window.addEventListener("pointerdown", fechar);
    return () => (clearTimeout(t), window.removeEventListener("scroll", fechar, true), window.removeEventListener("pointerdown", fechar));
  }, [erro, balao]);
  const clicar = async () => {
    setBaixando(true);
    setErro(null);
    try {
      await baixar(url);
    } catch (e) {
      const r = botao.current?.getBoundingClientRect();
      if (r) setPosicao({ top: r.top + r.height / 2, right: window.innerWidth - r.left + 8 });
      setErro((e as Error).message);
    } finally {
      setBaixando(false);
    }
  };
  return (
    <span className="baixar">
      <button ref={botao} type="button" className={pequeno ? "btn pequeno" : "btn"} onClick={clicar} disabled={baixando} aria-label={rotulo} title={rotulo} aria-busy={baixando || undefined}>
        {baixando ? <Faixas altura={12} /> : <IconeBaixar />}
        {children}
      </button>
      {erro && !balao && (
        <span className="pequeno txt-alerta" role="alert">
          {erro}
        </span>
      )}
      {/* no <body> (ou no <dialog> da gaveta, que fica por cima de tudo): fora de ancestrais com transform/overflow */}
      {erro &&
        balao &&
        posicao &&
        createPortal(
          <span className="pequeno baixar-balao" style={posicao} role="alert">
            {erro}
          </span>,
          botao.current?.closest("dialog") ?? document.body,
        )}
    </span>
  );
}

/**
 * Painel lateral modal (ou, com `central`, uma janela no meio da tela). Usa <dialog> nativo com showModal(): o foco entra na gaveta e fica preso nela,
 * o resto da página fica inerte, Esc fecha e, ao fechar, o foco volta para quem abriu.
 */
export function Gaveta({
  aberta,
  onFechar,
  titulo,
  children,
  central,
}: {
  aberta: boolean;
  onFechar: () => void;
  titulo: ReactNode;
  children: ReactNode;
  central?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const anterior = useRef<HTMLElement | null>(null);
  const tituloId = useId();

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (aberta && !d.open) {
      anterior.current = document.activeElement as HTMLElement | null;
      d.showModal();
      // formulários: o campo marcado recebe o foco (o autoFocus do React roda antes de o <dialog> abrir)
      d.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    } else if (!aberta && d.open) {
      d.close();
    }
  }, [aberta]);

  // Fechou por qualquer caminho (Esc, botão, clique fora): devolve o foco a quem abriu.
  const aoFechar = () => {
    const el = anterior.current;
    anterior.current = null;
    if (el?.isConnected) el.focus({ preventScroll: true });
  };

  return (
    <dialog
      ref={ref}
      className={central ? "gaveta janela" : "gaveta"}
      aria-labelledby={tituloId}
      // Esc/fechar de uma janela aberta por cima (dentro desta, na árvore do React) chega aqui também: ignora
      onCancel={(e) => {
        if (e.target !== e.currentTarget) return;
        e.preventDefault();
        onFechar();
      }}
      onClose={(e) => e.target === e.currentTarget && aoFechar()}
      // o próprio <dialog> só recebe o clique quando ele cai no fundo escurecido (::backdrop)
      onClick={(e) => e.target === e.currentTarget && onFechar()}
    >
      <div className="gaveta-interna">
        <div className="gaveta-topo">
          <h2 id={tituloId}>{titulo}</h2>
          <button className="btn-icone" onClick={onFechar} aria-label="Fechar">
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <div className="gaveta-corpo">{aberta && children}</div>
      </div>
    </dialog>
  );
}

export function Kpi({ rotulo, valor, detalhe, destaque }: { rotulo: string; valor: ReactNode; detalhe?: ReactNode; destaque?: boolean }) {
  return (
    <div className={`kpi ${destaque ? "kpi-destaque" : ""}`}>
      <span className="kpi-rotulo">{rotulo}</span>
      <strong>{valor}</strong>
      {detalhe && <span className="kpi-det">{detalhe}</span>}
    </div>
  );
}
