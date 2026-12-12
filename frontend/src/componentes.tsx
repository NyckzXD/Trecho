import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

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
        <h1>{titulo}</h1>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {acoes && <div className="acoes">{acoes}</div>}
    </header>
  );
}

export function Erro({ msg }: { msg: string | null }) {
  return msg ? <div className="alerta erro" role="alert">{msg}</div> : null;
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

export function Gaveta({ aberta, onFechar, titulo, children }: { aberta: boolean; onFechar: () => void; titulo: ReactNode; children: ReactNode }) {
  useEffect(() => {
    if (!aberta) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onFechar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [aberta, onFechar]);
  if (!aberta) return null;
  return (
    <div className="gaveta-fundo" onClick={onFechar}>
      <aside className="gaveta" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <div className="gaveta-topo">
          <h2>{titulo}</h2>
          <button className="btn-icone" onClick={onFechar} aria-label="Fechar">
            ×
          </button>
        </div>
        <div className="gaveta-corpo">{children}</div>
      </aside>
    </div>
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
