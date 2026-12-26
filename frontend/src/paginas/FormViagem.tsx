import { useState } from "react";
import { api, type ViagemDetalhe } from "../api";
import { Faixas } from "../Carregamento";
import { Erro, useCarregar } from "../componentes";
import { CamposConjunto, useConjunto } from "./Conjunto";
import { escrever, hoje, lerDecimal, UFS } from "./FormAbastecimento";

const OUTRA = "outra";

interface Rota {
  mun_inicio: string;
  uf_inicio: string;
  mun_fim: string;
  uf_fim: string;
}
const SEM_ROTA: Rota = {
  mun_inicio: "",
  uf_inicio: "",
  mun_fim: "",
  uf_fim: "",
};

/** "Cidade/UF → Cidade/UF" em partes, ou null se falta alguma (CT-e sem município, por exemplo). */
function partesDaRota(rota: string): Rota | null {
  const m = /^(.+)\/([A-Z]{2}) → (.+)\/([A-Z]{2})$/.exec(rota);
  if (!m || m[1] === "?" || m[3] === "?") return null;
  return { mun_inicio: m[1], uf_inicio: m[2], mun_fim: m[3], uf_fim: m[4] };
}

/**
 * Cria ou edita uma viagem à mão: data, rota, conjunto, motorista e frete.
 * Não é um <form> porque os cadastros rápidos de placa e motorista, dentro dele, já são.
 */
export function FormViagem({
  inicial,
  aoSalvar,
  aoCancelar,
}: {
  inicial?: ViagemDetalhe;
  aoSalvar: (ref: string) => void;
  aoCancelar: () => void;
}) {
  const opcoes = useCarregar(api.opcoes, []);
  const conjunto = useConjunto(inicial?.atribuicao ?? null);
  const [data, setData] = useState(inicial?.emissao?.slice(0, 10) ?? hoje());
  const [escolha, setEscolha] = useState(inicial?.rota ?? ""); // uma rota da lista, OUTRA ou "" (nenhuma ainda)
  const [digitada, setDigitada] = useState<Rota>(SEM_ROTA);
  const [frete, setFrete] = useState(escrever(inicial?.frete ?? undefined, 2));
  const [observacao, setObservacao] = useState(inicial?.observacao ?? "");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const rotas = [
    ...new Set([
      ...(inicial ? [inicial.rota] : []),
      ...(opcoes.dados?.rotas ?? []),
      ...(opcoes.dados?.rotas_manuais ?? []),
    ]),
  ]
    .filter(partesDaRota)
    .sort((a, b) => a.localeCompare(b, "pt-BR"));
  const mudarRota = (parte: Partial<Rota>) =>
    setDigitada((r) => ({ ...r, ...parte }));

  const salvar = async () => {
    const rota = escolha === OUTRA ? digitada : partesDaRota(escolha);
    if (!data) return setErro("Informe a data da viagem.");
    if (!rota) return setErro("Escolha a rota.");
    if (Object.values(rota).some((x) => !x.trim()))
      return setErro("Informe a cidade e a UF de origem e de destino.");
    const valor = lerDecimal(frete);
    if (frete.trim() && valor === null)
      return setErro("Confira o valor do frete.");
    setErro(null);
    setEnviando(true);
    try {
      const dados = {
        data,
        ...rota,
        frete: valor,
        observacao: observacao || null,
        ...conjunto.entrada(),
      };
      const r = inicial
        ? await api.editarViagem(inicial.ref, dados)
        : await api.criarViagem(dados);
      aoSalvar(r.ref);
    } catch (e) {
      setErro((e as Error).message);
      setEnviando(false);
    }
  };

  const ponta = (
    titulo: string,
    mun: "mun_inicio" | "mun_fim",
    uf: "uf_inicio" | "uf_fim",
  ) => (
    <div className="formulario-linha cidade">
      <label className="campo">
        Cidade de {titulo}
        <input
          type="text"
          value={digitada[mun]}
          onChange={(e) => mudarRota({ [mun]: e.target.value })}
          maxLength={100}
        />
      </label>
      <label className="campo">
        UF
        <select
          value={digitada[uf]}
          onChange={(e) => mudarRota({ [uf]: e.target.value })}
          aria-label={`UF de ${titulo}`}
        >
          <option value="" disabled hidden />
          {UFS.map((u) => (
            <option key={u}>{u}</option>
          ))}
        </select>
      </label>
    </div>
  );

  return (
    <div
      className="atribuicao-form"
      role="group"
      aria-label={inicial ? "Editar viagem" : "Nova viagem"}
    >
      <Erro msg={opcoes.erro} onTentar={opcoes.recarregar} />
      <div className="formulario-linha iguais">
        <label className="campo">
          Data da viagem
          <input
            type="date"
            value={data}
            onChange={(e) => setData(e.target.value)}
            data-autofocus
          />
        </label>
        <label className="campo">
          <span>
            Frete em R$ <span className="mudo">(opcional)</span>
          </span>
          <input
            type="text"
            inputMode="decimal"
            value={frete}
            onChange={(e) => setFrete(e.target.value)}
            onBlur={() =>
              setFrete((f) => escrever(lerDecimal(f) ?? undefined, 2))
            }
            placeholder="0,00"
            autoComplete="off"
          />
        </label>
      </div>
      <label className="campo">
        Rota
        <select
          value={escolha}
          onChange={(e) => setEscolha(e.target.value)}
          disabled={!opcoes.dados && !opcoes.erro}
        >
          <option value="" disabled hidden>
            Selecione a rota
          </option>
          <option value={OUTRA}>Nova rota</option>
          {rotas.length > 0 && (
            <optgroup label="Rotas já usadas">
              {rotas.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </optgroup>
          )}
        </select>
      </label>
      {escolha === OUTRA && (
        <div className="cadastro-rapido rota-digitada">
          {ponta("origem", "mun_inicio", "uf_inicio")}
          {ponta("destino", "mun_fim", "uf_fim")}
        </div>
      )}

      <CamposConjunto c={conjunto} cadastrarTracao />

      <label className="campo">
        <span>
          Observação <span className="mudo">(opcional)</span>
        </span>
        <input
          type="text"
          value={observacao}
          onChange={(e) => setObservacao(e.target.value)}
          maxLength={255}
        />
      </label>
      {erro && (
        <p className="txt-alta pequeno" role="alert">
          {erro}
        </p>
      )}
      <div className="acoes">
        <button
          type="button"
          className="btn primario"
          onClick={salvar}
          disabled={enviando || conjunto.ocupado}
        >
          {enviando && <Faixas />}
          {enviando ? "Salvando…" : inicial ? "Salvar viagem" : "Criar viagem"}
        </button>
        <button type="button" className="btn" onClick={aoCancelar}>
          Cancelar
        </button>
      </div>
    </div>
  );
}
