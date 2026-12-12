import { useRef, useState, type DragEvent } from "react";
import { api, fmt, type Importacao } from "../api";
import { Cabecalho, Erro } from "../componentes";
import type { Navegar } from "../App";

export default function Importar({ navegar, aposMudanca }: { navegar: Navegar; aposMudanca: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [sobre, setSobre] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [resultados, setResultados] = useState<Importacao[]>([]);

  const enviar = async (arquivos: File[]) => {
    if (!arquivos.length) return;
    setOcupado(true);
    setErro(null);
    try {
      const r = await api.importar(arquivos);
      setResultados((a) => [r, ...a]);
      aposMudanca();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };
  const soltar = (e: DragEvent) => {
    e.preventDefault();
    setSobre(false);
    enviar(Array.from(e.dataTransfer.files));
  };

  return (
    <>
      <Cabecalho titulo="Importar XML" sub="CT-e, MDF-e e eventos (cancelamento, encerramento, inclusão de condutor). Pode misturar tudo no mesmo envio." />
      <div
        className={`zona ${sobre ? "sobre" : ""} ${ocupado ? "ocupada" : ""}`}
        onDragOver={(e) => (e.preventDefault(), setSobre(true))}
        onDragLeave={() => setSobre(false)}
        onDrop={soltar}
      >
        <h2>Arraste os XMLs ou um .zip para cá</h2>
        <p>Pastas compactadas com subpastas e zip dentro de zip funcionam. Arquivos já importados são ignorados, então pode reenviar o mês inteiro sem duplicar.</p>
        <button className="btn primario" disabled={ocupado} onClick={() => input.current?.click()}>
          {ocupado ? "Processando…" : "Escolher arquivos"}
        </button>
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
