import { useId, useState, type FormEvent } from "react";
import { api, fmt, type ConsumoViagem as Consumo, type ViagemDetalhe } from "../api";
import { Faixas } from "../Carregamento";
import { digitarKm, lerKm } from "./FormAbastecimento";

const EXPLICACAO: Record<Consumo["situacao"], string> = {
  fechada: "Todos os km da viagem estão entre tanques cheios.",
  parcial: "Só parte dos km da viagem está entre tanques cheios. A média pode mudar quando o próximo tanque cheio for lançado.",
  estimada: "Média do caminhão nos dias da viagem. Informe os km de saída e chegada para ter a da viagem.",
  sem_media: "Ainda não há dois tanques cheios lançados que cubram esta viagem.",
};

/** Média da viagem numa célula de tabela, com a ressalva embaixo quando ela não é definitiva. */
export function MediaViagem({ c }: { c: Consumo | null }) {
  if (!c || c.media == null) return <span className="mudo">—</span>;
  return (
    <span title={EXPLICACAO[c.situacao]}>
      {fmt.media(c.media)}
      {c.situacao !== "fechada" && <div className="mudo pequeno">{c.situacao}</div>}
    </span>
  );
}

function FormKm({ v, aoSalvar, aoCancelar }: { v: ViagemDetalhe; aoSalvar: () => void; aoCancelar: () => void }) {
  const id = useId();
  const [saida, setSaida] = useState(digitarKm(String(v.consumo?.km_saida ?? "")));
  const [chegada, setChegada] = useState(digitarKm(String(v.consumo?.km_chegada ?? "")));
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const km = (lerKm(chegada) ?? 0) - (lerKm(saida) ?? 0);

  const agir = async (fn: () => Promise<unknown>) => {
    setErro(null);
    setEnviando(true);
    try {
      await fn();
      aoSalvar();
    } catch (e) {
      setErro((e as Error).message);
      setEnviando(false);
    }
  };
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    void agir(() => api.informarKm(v.ref, { km_saida: lerKm(saida) ?? 0, km_chegada: lerKm(chegada) }));
  };
  return (
    <form className="formulario" onSubmit={enviar} aria-label="Km da viagem">
      <div className="formulario-linha iguais">
        <label className="campo" htmlFor={`${id}-saida`}>
          Km na saída
          <input id={`${id}-saida`} type="text" inputMode="numeric" value={saida} onChange={(e) => setSaida(digitarKm(e.target.value))} required autoComplete="off" autoFocus />
        </label>
        <label className="campo" htmlFor={`${id}-chegada`}>
          Km na chegada
          <input
            id={`${id}-chegada`}
            type="text"
            inputMode="numeric"
            value={chegada}
            onChange={(e) => setChegada(digitarKm(e.target.value))}
            placeholder="em andamento"
            autoComplete="off"
          />
        </label>
      </div>
      {saida && chegada && km > 0 && <p className="mudo pequeno">{fmt.km(km)} de viagem</p>}
      {erro && (
        <p className="txt-alta pequeno" role="alert">
          {erro}
        </p>
      )}
      <div className="acoes">
        <button type="submit" className="btn primario" disabled={enviando}>
          {enviando && <Faixas />}
          Salvar km
        </button>
        <button type="button" className="btn" onClick={aoCancelar}>
          Cancelar
        </button>
        {v.consumo?.km_saida != null && (
          <button type="button" className="btn perigo" disabled={enviando} onClick={() => agir(() => api.removerKm(v.ref))}>
            Remover km
          </button>
        )}
      </div>
    </form>
  );
}

/** Seção do detalhe da viagem: km, média e custo do diesel. */
export function ConsumoViagem({ v, aoMudar }: { v: ViagemDetalhe; aoMudar: () => void }) {
  const [editando, setEditando] = useState(false);
  const c = v.consumo;
  const temKm = c?.km_saida != null;
  return (
    <section className="consumo">
      <h3>Consumo</h3>
      {c && (
        <>
          <dl className="campos">
            {temKm && (
              <>
                <dt>Km da viagem</dt>
                <dd>
                  {c.km != null ? fmt.km(c.km) : "em andamento"}
                  <div className="mudo pequeno">
                    saída {fmt.numero(c.km_saida)}
                    {c.km_chegada != null && ` · chegada ${fmt.numero(c.km_chegada)}`}
                  </div>
                </dd>
              </>
            )}
            <dt>Média</dt>
            <dd>
              {c.media != null ? <strong>{fmt.media(c.media)} km/L</strong> : "—"}
              {c.situacao !== "fechada" && c.media != null && <span className="mudo"> · {c.situacao}</span>}
              {c.situacao === "parcial" && <span className="mudo"> ({fmt.numero(c.km_com_media)} de {fmt.km(c.km)})</span>}
            </dd>
            {c.custo != null && (
              <>
                <dt>Diesel</dt>
                <dd>
                  {fmt.moeda(c.custo)}
                  {c.custo_faturamento != null && ` · ${fmt.pct(c.custo_faturamento)} do faturamento`}
                  <div className="mudo pequeno">
                    {fmt.litros(c.litros)} · {fmt.moeda(c.custo_km)} por km
                  </div>
                </dd>
              </>
            )}
          </dl>
          {c.situacao !== "fechada" && <p className="mudo pequeno">{EXPLICACAO[c.situacao]}</p>}
        </>
      )}
      {!c && !editando && (
        <p className="mudo pequeno">Informe os km da viagem e lance os abastecimentos da placa para ver a média e o custo do diesel.</p>
      )}
      {editando ? (
        <FormKm v={v} aoSalvar={() => (setEditando(false), aoMudar())} aoCancelar={() => setEditando(false)} />
      ) : (
        <button type="button" className="btn pequeno" onClick={() => setEditando(true)}>
          {temKm ? "Alterar km" : "Informar km da viagem"}
        </button>
      )}
    </section>
  );
}
