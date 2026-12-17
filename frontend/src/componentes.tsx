import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";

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

export function BotaoExportar({ href, children = "Exportar Excel" }: { href: string; children?: ReactNode }) {
  return (
    <a className="btn" href={href} download>
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <path d="M8 2v8m0 0L5 7m3 3 3-3M3 12.5h10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {children}
    </a>
  );
}

/**
 * Painel lateral modal. Usa <dialog> nativo com showModal(): o foco entra na gaveta e fica preso nela,
 * o resto da página fica inerte, Esc fecha e, ao fechar, o foco volta para quem abriu.
 */
export function Gaveta({ aberta, onFechar, titulo, children }: { aberta: boolean; onFechar: () => void; titulo: ReactNode; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const anterior = useRef<HTMLElement | null>(null);
  const tituloId = useId();

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (aberta && !d.open) {
      anterior.current = document.activeElement as HTMLElement | null;
      d.showModal();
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
      className="gaveta"
      aria-labelledby={tituloId}
      onCancel={(e) => {
        e.preventDefault();
        onFechar();
      }}
      onClose={aoFechar}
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
