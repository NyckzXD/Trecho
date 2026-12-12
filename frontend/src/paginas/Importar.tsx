import { useRef, useState, type DragEvent } from "react";
import { api, fmt, type Importacao } from "../api";
import { Cabecalho, Erro } from "../componentes";
import type { Navegar } from "../App";

interface Resultado {
  importacao: Importacao;
  inconsistencias: number;
}

function Zona({ titulo, ajuda, aceita, multiplo, onArquivos, ocupado }: {
  titulo: string; ajuda: string; aceita: string; multiplo: boolean; onArquivos: (f: File[]) => void; ocupado: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [sobre, setSobre] = useState(false);
  const soltar = (e: DragEvent) => {
    e.preventDefault();
    setSobre(false);
    const lista = Array.from(e.dataTransfer.files);
    if (lista.length) onArquivos(multiplo ? lista : lista.slice(0, 1));
  };
  return (
    <div
      className={`zona ${sobre ? "sobre" : ""} ${ocupado ? "ocupada" : ""}`}
      onDragOver={(e) => (e.preventDefault(), setSobre(true))}
      onDragLeave={() => setSobre(false)}
      onDrop={soltar}
    >
      <h2>{titulo}</h2>
      <p>{ajuda}</p>
      <button className="btn primario" disabled={ocupado} onClick={() => input.current?.click()}>
        {ocupado ? "Processando…" : "Escolher arquivos"}
      </button>
      <span className="mudo pequeno">ou arraste para cá</span>
      <input
        ref={input}
        type="file"
        hidden
        accept={aceita}
        multiple={multiplo}
        onChange={(e) => {
          const lista = Array.from(e.target.files ?? []);
          if (lista.length) onArquivos(lista);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function Relatorio({ r, navegar }: { r: Resultado; navegar: Navegar }) {
  const i = r.importacao;
  return (
    <div className="cartao resultado">
      <h3>{i.tipo === "xml" ? "XMLs importados" : `Planilha ${i.nome_planilha}`}</h3>
      <ul className="numeros">
        <li>
          <strong>{fmt.numero(i.importados)}</strong> {i.tipo === "xml" ? "documentos lidos" : "linhas lidas"}
        </li>
        {i.ignorados > 0 && (
          <li>
            <strong>{i.ignorados}</strong> já importados (ignorados)
          </li>
        )}
        {i.erros > 0 && (
          <li className="txt-alta">
            <strong>{i.erros}</strong> com erro
          </li>
        )}
        <li>
          <strong>{fmt.numero(r.inconsistencias)}</strong> inconsistências na base
        </li>
      </ul>
      {i.mensagens.length > 0 && (
        <details open={i.erros > 0 || i.tipo === "planilha"}>
          <summary>Mensagens ({i.mensagens.length})</summary>
          <ul className="mensagens">
            {i.mensagens.map((m, k) => (
              <li key={k}>{m}</li>
            ))}
          </ul>
        </details>
      )}
      <button className="btn" onClick={() => navegar("inconsistencias")}>
        Ver inconsistências
      </button>
    </div>
  );
}

export default function Importar({ navegar }: { navegar: Navegar }) {
  const [ocupado, setOcupado] = useState<"xml" | "planilha" | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [resultados, setResultados] = useState<Resultado[]>([]);

  const enviar = async (tipo: "xml" | "planilha", arquivos: File[]) => {
    setOcupado(tipo);
    setErro(null);
    try {
      const r = tipo === "xml" ? await api.enviarXml(arquivos) : await api.enviarPlanilha(arquivos[0]);
      setResultados((ant) => [r, ...ant]);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setOcupado(null);
    }
  };

  return (
    <>
      <Cabecalho titulo="Importar arquivos" sub="Cada envio roda a auditoria completa de novo, cruzando tudo o que já está na base." />
      <div className="grade-2">
        <Zona
          titulo="XMLs de NF-e e CT-e"
          ajuda="Envie vários .xml de uma vez ou um .zip com a pasta inteira. Arquivos idênticos já importados são ignorados."
          aceita=".xml,.zip"
          multiplo
          ocupado={ocupado === "xml"}
          onArquivos={(f) => enviar("xml", f)}
        />
        <Zona
          titulo="Planilha de controle"
          ajuda="Excel (.xlsx) ou CSV. As colunas são reconhecidas pelo nome: chave, número do documento, valor, placa, data, peso, CNPJ."
          aceita=".xlsx,.xlsm,.csv"
          multiplo={false}
          ocupado={ocupado === "planilha"}
          onArquivos={(f) => enviar("planilha", f)}
        />
      </div>
      <Erro msg={erro} />
      {resultados.map((r) => (
        <Relatorio key={`${r.importacao.tipo}-${r.importacao.id}`} r={r} navegar={navegar} />
      ))}
    </>
  );
}
