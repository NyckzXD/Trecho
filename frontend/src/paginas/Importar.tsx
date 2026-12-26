import { useEffect, useRef, useState, type DragEvent } from "react";
import { api, fmt, type Importacao } from "../api";
import { Cabecalho, Erro } from "../componentes";
import { Faixas } from "../Carregamento";
import type { Navegar } from "../App";

export default function Importar({ navegar, aposMudanca }: { navegar: Navegar; aposMudanca: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const escolher = useRef<HTMLButtonElement>(null);
  // dragenter/dragleave disparam também ao passar sobre os filhos da zona; o contador evita a borda piscar
  const arrastes = useRef(0);
  const [sobre, setSobre] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [resultados, setResultados] = useState<Importacao[]>([]);

  const [progresso, setProgresso] = useState<string | null>(null);

  // Recarregar ou fechar a aba no meio do envio interrompe a importação: o navegador pede confirmação.
  useEffect(() => {
    if (!ocupado) return;
    const avisar = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", avisar);
    return () => window.removeEventListener("beforeunload", avisar);
  }, [ocupado]);

  const enviar = async (arquivos: File[]) => {
    if (!arquivos.length) return;
    setOcupado(true);
    setErro(null);
    const lotes = emLotes(arquivos);
    let enviados = 0;
    try {
      for (const [i, lote] of lotes.entries()) {
        setProgresso(lotes.length > 1 ? `Lote ${i + 1} de ${lotes.length} · ${fmt.numero(enviados)} de ${fmt.numero(arquivos.length)} arquivos` : null);
        const r = await api.importar(lote);
        enviados += lote.length;
        setResultados((a) => [r, ...a]);
      }
    } catch (e) {
      const restantes = arquivos.length - enviados;
      setErro(`${(e as Error).message}${enviados ? ` (${fmt.numero(enviados)} arquivos já foram importados; faltaram ${fmt.numero(restantes)}. Reenviar tudo não duplica nada.)` : ""}`);
    } finally {
      setOcupado(false);
      setProgresso(null);
      if (enviados) aposMudanca();
    }
  };
  const soltar = (e: DragEvent) => {
    e.preventDefault();
    arrastes.current = 0;
    setSobre(false);
    enviar(Array.from(e.dataTransfer.files));
  };

  const limpar = () => {
    setResultados([]);
    escolher.current?.focus();
  };

  return (
    <>
      <Cabecalho titulo="Importar XML" sub="CT-e, MDF-e e eventos (cancelamento, encerramento, inclusão de condutor). Pode misturar tudo no mesmo envio." />
      <div
        className={`zona ${sobre ? "sobre" : ""} ${ocupado ? "ocupada" : ""}`}
        onDragEnter={(e) => {
          e.preventDefault();
          arrastes.current += 1;
          setSobre(true);
        }}
        onDragOver={(e) => e.preventDefault()}
        onDragLeave={() => {
          arrastes.current = Math.max(0, arrastes.current - 1);
          if (arrastes.current === 0) setSobre(false);
        }}
        onDrop={soltar}
      >
        <h2>Arraste os XMLs ou um .zip para cá</h2>
        <p>Pastas compactadas com subpastas e zip dentro de zip funcionam. Arquivos já importados são ignorados, então pode reenviar o mês inteiro sem duplicar.</p>
        <button ref={escolher} className="btn primario" disabled={ocupado} onClick={() => input.current?.click()}>
          {ocupado && <Faixas />}
          {ocupado ? "Processando…" : "Escolher arquivos"}
        </button>
        <p className="mudo" role="status">
          {progresso ?? (ocupado ? "Enviando… não feche nem recarregue esta aba." : "")}
        </p>
        <input
          ref={input}
          type="file"
          hidden
          multiple
          accept=".xml,.zip"
          onChange={(e) => {
            enviar(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </div>
      <Erro msg={erro} />
      {resultados.length > 0 && (
        <div className="resultados-topo">
          <h2>Resultados {resultados.length > 1 && <span className="mudo">({fmt.numero(resultados.length)})</span>}</h2>
          <button className="link" onClick={limpar} disabled={ocupado}>
            Limpar resultados
          </button>
        </div>
      )}
      {resultados.map((r) => (
        <div key={r.id} className="cartao resultado">
          <h3>Importação concluída</h3>
          <ul className="numeros">
            <li>
              <strong>{fmt.numero(r.ctes)}</strong> CT-e
            </li>
            <li>
              <strong>{fmt.numero(r.mdfes)}</strong> MDF-e
            </li>
            <li>
              <strong>{fmt.numero(r.eventos)}</strong> eventos
            </li>
            {r.ignorados > 0 && (
              <li className="mudo">
                <strong>{fmt.numero(r.ignorados)}</strong> já importados
              </li>
            )}
            {r.erros > 0 && (
              <li className="txt-alerta">
                <strong>{fmt.numero(r.erros)}</strong> não reconhecidos
              </li>
            )}
          </ul>
          {r.mensagens.length > 0 && (
            <details open={r.erros > 0}>
              <summary>Mensagens ({r.mensagens.length})</summary>
              <ul className="mensagens">
                {r.mensagens.map((m, k) => (
                  <li key={k}>{m}</li>
                ))}
              </ul>
            </details>
          )}
          <button className="btn" onClick={() => navegar("painel")}>
            Ver faturamento
          </button>
        </div>
      ))}
    </>
  );
}

const MAX_POR_LOTE = 500;
const MAX_BYTES_LOTE = 50 * 1024 * 1024;

/** Divide o envio para não estourar limites de upload (zip grande vai sozinho num lote). */
export function emLotes(arquivos: File[]): File[][] {
  const lotes: File[][] = [];
  let atual: File[] = [];
  let bytes = 0;
  for (const a of arquivos) {
    if (atual.length && (atual.length >= MAX_POR_LOTE || bytes + a.size > MAX_BYTES_LOTE)) {
      lotes.push(atual);
      atual = [];
      bytes = 0;
    }
    atual.push(a);
    bytes += a.size;
  }
  if (atual.length) lotes.push(atual);
  return lotes;
}
