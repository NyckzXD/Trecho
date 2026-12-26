import { useEffect, useRef, useState } from "react";
import { api, fmt, type Cte, type ViagemDetalhe } from "../api";
import { Carregando, Faixas } from "../Carregamento";
import { Erro, Paginacao, useCarregar } from "../componentes";
import { emLotes } from "./Importar";

const LIMITE = 50;

/**
 * Coloca CT-e numa viagem: marcando os que já foram importados ou enviando os XMLs do computador.
 * A escolha se mantém ao buscar e ao trocar de página.
 */
export function JanelaCtes({
  viagem,
  aoSalvar,
  aoCancelar,
}: {
  viagem: ViagemDetalhe;
  aoSalvar: () => void;
  aoCancelar: () => void;
}) {
  const [texto, setTexto] = useState("");
  const [busca, setBusca] = useState("");
  const [todos, setTodos] = useState(false); // também os que já estão em outra viagem
  const [inicio, setInicio] = useState(0);
  const [escolhidos, setEscolhidos] = useState<Map<string, Cte>>(new Map());
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState<"ctes" | "xmls" | null>(null);
  const arquivos = useRef<HTMLInputElement>(null);
  const lista = useCarregar(
    () =>
      api.ctes(
        {},
        {
          busca,
          sem_viagem: !todos,
          fora_de: viagem.ref,
          limite: LIMITE,
          inicio_pag: inicio,
        },
      ),
    [busca, todos, inicio, viagem.ref],
  );

  // busca enquanto digita, sem uma consulta por tecla
  useEffect(() => {
    const t = setTimeout(() => (setBusca(texto.trim()), setInicio(0)), 300);
    return () => clearTimeout(t);
  }, [texto]);

  const alternar = (c: Cte) =>
    setEscolhidos((m) => {
      const novo = new Map(m);
      if (!novo.delete(c.chave)) novo.set(c.chave, c);
      return novo;
    });
  const marcados = [...escolhidos.values()];
  const deOutras = marcados.filter((c) => c.viagem_chave).length;

  const agir = async (oque: "ctes" | "xmls", fn: () => Promise<void>) => {
    setErro(null);
    setEnviando(oque);
    try {
      await fn();
      aoSalvar();
    } catch (e) {
      setErro((e as Error).message);
      setEnviando(null);
      lista.recarregar();
    }
  };
  const enviarXmls = (fs: File[]) =>
    agir("xmls", async () => {
      const chaves = new Set<string>();
      const mensagens: string[] = [];
      for (const lote of emLotes(fs)) {
        const r = await api.importar(lote);
        r.chaves_cte?.forEach((k) => chaves.add(k));
        if (r.erros) mensagens.push(...r.mensagens);
      }
      if (chaves.size === 0)
        throw new Error(
          `Nenhum CT-e nos arquivos enviados. ${mensagens.slice(0, 3).join(" ")}`.trim(),
        );
      await api.colocarCtes(viagem.ref, [...chaves]);
    });

  const { dados } = lista;
  return (
    <div className="janela-ctes">
      <div className="acoes">
        <button
          type="button"
          className="btn"
          disabled={enviando !== null}
          onClick={() => arquivos.current?.click()}
        >
          {enviando === "xmls" && <Faixas />}
          {enviando === "xmls" ? "Importando…" : "Enviar XMLs do computador"}
        </button>
        <span className="mudo pequeno">
          Importa os .xml ou .zip e já coloca os CT-e nesta viagem.
        </span>
        <input
          ref={arquivos}
          type="file"
          hidden
          multiple
          accept=".xml,.zip"
          onChange={(e) => {
            const fs = Array.from(e.target.files ?? []);
            e.target.value = "";
            if (fs.length) void enviarXmls(fs);
          }}
        />
      </div>
      <p className="pequeno">Ou marque entre os CT-e já importados:</p>
      <input
        type="search"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        placeholder="Número, chave, cliente, placa, romaneio…"
        aria-label="Buscar CT-e"
        data-autofocus
      />
      <label className="check">
        <input
          type="checkbox"
          checked={todos}
          onChange={(e) => (setTodos(e.target.checked), setInicio(0))}
        />
        Mostrar também os que já estão em outra viagem
      </label>
      <Erro msg={lista.erro} onTentar={lista.recarregar} />
      {!dados && !lista.erro && <Carregando />}
      {dados && dados.itens.length === 0 && (
        <p className="mudo pequeno">
          {busca
            ? "Nenhum CT-e encontrado nesta busca."
            : todos
              ? "Não há outros CT-e importados."
              : "Todos os CT-e importados já estão em alguma viagem."}
        </p>
      )}
      {dados && dados.itens.length > 0 && (
        <div className="tabela-envolve" aria-busy={lista.carregando || undefined}>
          <table className="tabela">
            <thead>
              <tr>
                <th>
                  <span className="sr">Escolher</span>
                </th>
                <th>CT-e</th>
                <th>Cliente / rota</th>
                <th className="num">Valor</th>
              </tr>
            </thead>
            <tbody>
              {dados.itens.map((c) => {
                const marcado = escolhidos.has(c.chave);
                return (
                  <tr
                    key={c.id}
                    className={`clicavel ${marcado ? "escolhido" : ""}`}
                    onClick={() => alternar(c)}
                  >
                    <td>
                      <input
                        type="checkbox"
                        checked={marcado}
                        onChange={() => alternar(c)}
                        onClick={(e) => e.stopPropagation()}
                        aria-label={`CT-e ${c.numero}, ${c.tomador_nome ?? "sem cliente"}, ${fmt.moeda(c.valor_prestacao)}`}
                      />
                    </td>
                    <td className="nowrap">
                      {c.numero}
                      <div className="mudo pequeno">{fmt.data(c.emissao)}</div>
                    </td>
                    <td>
                      {c.tomador_nome}
                      <div className="mudo pequeno">{c.rota}</div>
                      {c.viagem_nome && (
                        <div className="txt-alerta pequeno">
                          está em: {c.viagem_nome}
                        </div>
                      )}
                    </td>
                    <td className="num nowrap">{fmt.moeda(c.valor_prestacao)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {dados && (
        <Paginacao
          total={dados.total}
          inicio={inicio}
          limite={LIMITE}
          onChange={setInicio}
        />
      )}
      <Erro msg={erro} />
      <div className="rodape-ctes">
        <span className="pequeno" role="status">
          {marcados.length === 0
            ? "Nenhum CT-e marcado"
            : `${marcados.length} CT-e · ${fmt.moeda(marcados.reduce((s, c) => s + c.valor_prestacao, 0))}`}
          {deOutras > 0 && (
            <span className="txt-alerta">
              {" "}
              · {deOutras} {deOutras === 1 ? "sai" : "saem"} da viagem atual
            </span>
          )}
        </span>
        <div className="acoes">
          <button type="button" className="btn" onClick={aoCancelar}>
            Cancelar
          </button>
          <button
            type="button"
            className="btn primario"
            disabled={marcados.length === 0 || enviando !== null}
            onClick={() =>
              agir("ctes", async () => {
                await api.colocarCtes(viagem.ref, [...escolhidos.keys()]);
              })
            }
          >
            {enviando === "ctes" && <Faixas />}
            {enviando === "ctes" ? "Atribuindo…" : "Atribuir à viagem"}
          </button>
        </div>
      </div>
    </div>
  );
}
