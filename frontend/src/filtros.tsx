import { useEffect, useState } from "react";
import { api, fmt, type Filtros, type Opcoes } from "./api";

function iso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Atalhos de período relativos ao último CT-e importado (não à data de hoje). */
function atalhos(ultima: string | null): { rotulo: string; inicio?: string; fim?: string }[] {
  const ref = ultima ? new Date(`${ultima}T12:00:00`) : new Date();
  const ini = (a: number, m: number) => new Date(a, m, 1);
  const fimMes = (a: number, m: number) => new Date(a, m + 1, 0);
  const a = ref.getFullYear(), m = ref.getMonth();
  const menos = (dias: number) => new Date(ref.getTime() - dias * 86400000);
  return [
    { rotulo: "Todo o período" },
    { rotulo: `Mês de ${fmt.mes(iso(ref).slice(0, 7))}`, inicio: iso(ini(a, m)), fim: iso(fimMes(a, m)) },
    { rotulo: `Mês de ${fmt.mes(iso(ini(a, m - 1)).slice(0, 7))}`, inicio: iso(ini(a, m - 1)), fim: iso(fimMes(a, m - 1)) },
    { rotulo: "Últimos 7 dias", inicio: iso(menos(6)), fim: iso(ref) },
    { rotulo: "Últimos 30 dias", inicio: iso(menos(29)), fim: iso(ref) },
    { rotulo: `Ano de ${a}`, inicio: `${a}-01-01`, fim: `${a}-12-31` },
  ];
}

export function useOpcoes(versao: number) {
  const [opcoes, setOpcoes] = useState<Opcoes | null>(null);
  const [conferida, setConferida] = useState<number | null>(null); // última versão que já teve resposta (ou erro)
  useEffect(() => {
    api
      .opcoes()
      .then(setOpcoes)
      .catch(() => setOpcoes(null))
      .finally(() => setConferida(versao));
  }, [versao]);
  return { opcoes, conferidas: conferida === versao };
}

export function rotuloFiltro(chave: keyof Filtros, valor: string, opcoes: Opcoes | null): string {
  if (chave === "motorista") return valor === "-" ? "Sem motorista" : (opcoes?.motoristas.find((m) => m.chave === valor)?.nome ?? valor);
  if (chave === "tomador") return opcoes?.tomadores.find((m) => m.chave === valor)?.nome ?? valor;
  if (chave === "emitente") return opcoes?.emitentes.find((m) => m.chave === valor)?.nome ?? valor;
  if (chave === "placa" && valor === "-") return "Não identificada";
  return valor;
}

const NOMES: Partial<Record<keyof Filtros, string>> = {
  placa: "Placa",
  motorista: "Motorista",
  tomador: "Cliente",
  rota: "Rota",
  uf_origem: "Origem",
  uf_destino: "Destino",
  emitente: "Filial",
};

interface PropsBarra {
  filtros: Filtros;
  setFiltros: (f: Filtros) => void;
  opcoes: Opcoes | null;
  /** Só período, placa e motorista: os outros filtros são dos CT-e. */
  simples?: boolean;
  /** Com `simples`: mostra também as pílulas dos outros filtros vindos de outra tela, que continuam valendo. */
  todasPilulas?: boolean;
}

export function BarraFiltros({ filtros, setFiltros, opcoes, simples, todasPilulas }: PropsBarra) {
  const muda = (k: keyof Filtros, v: string) => setFiltros({ ...filtros, [k]: v || undefined });
  const lista = atalhos(opcoes?.periodo.fim ?? null);
  const atual = lista.findIndex((p) => (p.inicio ?? "") === (filtros.inicio ?? "") && (p.fim ?? "") === (filtros.fim ?? ""));
  const ativos = (Object.keys(NOMES) as (keyof Filtros)[]).filter((k) => filtros[k] && (!simples || todasPilulas || k === "placa" || k === "motorista"));

  return (
    <section className="barra-filtros" aria-label="Filtros">
      <div className="bf-linha">
        <label className="campo">
          <span>Período</span>
          <select
            value={atual >= 0 ? String(atual) : "personalizado"}
            onChange={(e) => {
              if (e.target.value === "personalizado") return;
              const p = lista[Number(e.target.value)];
              setFiltros({ ...filtros, inicio: p.inicio, fim: p.fim });
            }}
          >
            {lista.map((p, i) => (
              <option key={p.rotulo} value={i}>
                {p.rotulo}
              </option>
            ))}
            {atual < 0 && <option value="personalizado">Personalizado</option>}
          </select>
        </label>
        <label className="campo">
          <span>De</span>
          <input type="date" value={filtros.inicio ?? ""} onChange={(e) => muda("inicio", e.target.value)} />
        </label>
        <label className="campo">
          <span>Até</span>
          <input type="date" value={filtros.fim ?? ""} onChange={(e) => muda("fim", e.target.value)} />
        </label>
        <label className="campo">
          <span>Placa</span>
          <select value={filtros.placa ?? ""} onChange={(e) => muda("placa", e.target.value)}>
            <option value="">Todas</option>
            {/* reboque ou placa sem CT-e, vinda do cadastro: não está nas opções, mas precisa aparecer escolhida */}
            {filtros.placa && filtros.placa !== "-" && !opcoes?.placas.includes(filtros.placa) && <option value={filtros.placa}>{filtros.placa}</option>}
            {opcoes?.placas.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
            {(!simples || filtros.placa === "-") && <option value="-">Placa não identificada</option>}
          </select>
        </label>
        <label className="campo">
          <span>Motorista</span>
          <select value={filtros.motorista ?? ""} onChange={(e) => muda("motorista", e.target.value)}>
            <option value="">Todos</option>
            {filtros.motorista && !opcoes?.motoristas.some((m) => m.chave === filtros.motorista) && (
              <option value={filtros.motorista}>{rotuloFiltro("motorista", filtros.motorista, opcoes)}</option>
            )}
            {opcoes?.motoristas.map((m) => (
              <option key={m.chave} value={m.chave}>
                {m.nome}
              </option>
            ))}
          </select>
        </label>
        {!simples && (
          <>
            <label className="campo">
              <span>Cliente</span>
              <select value={filtros.tomador ?? ""} onChange={(e) => muda("tomador", e.target.value)}>
                <option value="">Todos</option>
                {opcoes?.tomadores.map((m) => (
                  <option key={m.chave} value={m.chave}>
                    {m.nome}
                  </option>
                ))}
              </select>
            </label>
            <label className="campo">
              <span>Destino</span>
              <select value={filtros.uf_destino ?? ""} onChange={(e) => muda("uf_destino", e.target.value)}>
                <option value="">Todas UFs</option>
                {opcoes?.ufs_destino.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </label>
            <label className="campo campo-largo">
              <span>Rota</span>
              <select value={filtros.rota ?? ""} onChange={(e) => muda("rota", e.target.value)}>
                <option value="">Todas</option>
                {opcoes?.rotas.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        {opcoes && opcoes.emitentes.length > 1 && (
          <label className="campo">
            <span>Filial</span>
            <select value={filtros.emitente ?? ""} onChange={(e) => muda("emitente", e.target.value)}>
              <option value="">Todas</option>
              {opcoes.emitentes.map((m) => (
                <option key={m.chave} value={m.chave}>
                  {m.nome}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {(ativos.length > 0 || filtros.inicio || filtros.fim) && (
        <div className="bf-ativos">
          {ativos.map((k) => (
            <button key={k} className="pilula" onClick={() => muda(k, "")} title="Remover filtro">
              {NOMES[k]}: {rotuloFiltro(k, filtros[k]!, opcoes)} <span aria-hidden="true">×</span>
            </button>
          ))}
          <button className="link" onClick={() => setFiltros({})}>
            Limpar filtros
          </button>
        </div>
      )}
    </section>
  );
}
