import { useState } from "react";
import { api, CATEGORIA, fmt, type Categoria, type Severidade } from "../api";
import { BotaoExportar, Cabecalho, Erro, SevBadge, useCarregar } from "../componentes";
import type { Navegar } from "../App";

export default function Painel({ navegar, aposMudanca }: { navegar: Navegar; aposMudanca: () => void }) {
  const { dados: r, erro, carregando } = useCarregar(api.resumo, []);
  const [ocupado, setOcupado] = useState(false);
  const [erroAcao, setErroAcao] = useState<string | null>(null);

  const carregarExemplo = async () => {
    setOcupado(true);
    setErroAcao(null);
    try {
      await api.exemplos();
      aposMudanca();
    } catch (e) {
      setErroAcao((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  if (carregando && !r) return <p className="carregando">Carregando…</p>;
  if (!r) return <Erro msg={erro ?? "Não foi possível carregar o painel. O backend está rodando?"} />;

  if (r.documentos === 0 && r.registros === 0) {
    return (
      <>
        <Cabecalho titulo="Painel" />
        <section className="boas-vindas">
          <h2>Nenhum documento importado ainda</h2>
          <p>
            Envie os XMLs de NF-e e CT-e (soltos ou em .zip) e a planilha de controle. O sistema lê cada documento, procura duplicidades e confere o que está na planilha contra o
            que está nos XMLs.
          </p>
          <div className="linha-botoes">
            <button className="btn primario" onClick={() => navegar("importar")}>
              Importar arquivos
            </button>
            <button className="btn" onClick={carregarExemplo} disabled={ocupado}>
              {ocupado ? "Carregando exemplo…" : "Carregar dados de exemplo"}
            </button>
          </div>
          <Erro msg={erroAcao} />
        </section>
      </>
    );
  }

  const sev = (s: Severidade) => r.por_severidade[s] ?? 0;
  const maior = Math.max(1, ...r.por_codigo.map((c) => c.total));

  return (
    <>
      <Cabecalho
        titulo="Painel"
        sub={`${fmt.numero(r.importacoes)} importações · ${fmt.numero(r.documentos)} documentos · ${fmt.numero(r.registros)} lançamentos na planilha`}
        acoes={<BotaoExportar href="/api/relatorios/inconsistencias.xlsx">Relatório de inconsistências</BotaoExportar>}
      />

      <section className="kpis">
        <div className="kpi">
          <span className="kpi-rotulo">Documentos</span>
          <strong>{fmt.numero(r.documentos)}</strong>
          <span className="kpi-det">
            {fmt.numero(r.por_tipo.NFe ?? 0)} NF-e · {fmt.numero(r.por_tipo.CTe ?? 0)} CT-e
          </span>
        </div>
        <div className="kpi">
          <span className="kpi-rotulo">Valor dos CT-e (fretes)</span>
          <strong>{fmt.moeda(r.valor_por_tipo.CTe ?? 0)}</strong>
          <span className="kpi-det">NF-e: {fmt.moeda(r.valor_por_tipo.NFe ?? 0)} em mercadorias</span>
        </div>
        <button className="kpi kpi-clicavel sev-borda-alta" onClick={() => navegar("inconsistencias", { severidade: "alta" })}>
          <span className="kpi-rotulo">Gravidade alta</span>
          <strong>{fmt.numero(sev("alta"))}</strong>
          <span className="kpi-det">risco financeiro ou fiscal</span>
        </button>
        <button className="kpi kpi-clicavel sev-borda-media" onClick={() => navegar("inconsistencias", { severidade: "media" })}>
          <span className="kpi-rotulo">Gravidade média</span>
          <strong>{fmt.numero(sev("media"))}</strong>
          <span className="kpi-det">pede conferência</span>
        </button>
        <button className="kpi kpi-clicavel sev-borda-baixa" onClick={() => navegar("inconsistencias", { severidade: "baixa" })}>
          <span className="kpi-rotulo">Gravidade baixa</span>
          <strong>{fmt.numero(sev("baixa"))}</strong>
          <span className="kpi-det">diferenças menores</span>
        </button>
      </section>

      <div className="grade-2">
        <section className="cartao">
          <h2>Problemas encontrados</h2>
          {r.por_codigo.length === 0 ? (
            <p className="mudo">Nenhuma inconsistência. Tudo confere.</p>
          ) : (
            <ul className="lista-barras">
              {r.por_codigo.map((c) => (
                <li key={c.codigo}>
                  <button onClick={() => navegar("inconsistencias", { codigo: c.codigo })}>
                    <span className="lb-topo">
                      <SevBadge s={c.severidade} />
                      <span className="lb-titulo">{c.titulo}</span>
                      <span className="lb-num">{c.total}</span>
                    </span>
                    <span className="barra">
                      <span className={`barra-fill sev-fundo-${c.severidade}`} style={{ width: `${(c.total / maior) * 100}%` }} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="cartao">
          <h2>Por categoria</h2>
          <dl className="categorias">
            {(Object.keys(CATEGORIA) as Categoria[]).map((c) => (
              <button key={c} className="categoria" onClick={() => navegar("inconsistencias", { categoria: c })}>
                <dt>{CATEGORIA[c]}</dt>
                <dd>{fmt.numero(r.por_categoria[c] ?? 0)}</dd>
              </button>
            ))}
          </dl>
          <p className="mudo pequeno">
            <strong>Duplicidade</strong>: documento ou lançamento repetido. <strong>Documento</strong>: problema no próprio XML. <strong>Conciliação</strong>: planilha e XML
            não batem.
          </p>
          <div className="linha-botoes">
            <button className="btn" onClick={() => navegar("importar")}>
              Importar mais arquivos
            </button>
            <BotaoExportar href="/api/relatorios/documentos.xlsx">Documentos</BotaoExportar>
          </div>
        </section>
      </div>
    </>
  );
}
