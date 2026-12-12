import { api, fmt } from "../api";
import { Gaveta, SevBadge, useCarregar } from "../componentes";

export default function DetalheDocumento({ id, onFechar }: { id: number | null; onFechar: () => void }) {
  const { dados: d, erro } = useCarregar(() => (id ? api.documento(id) : Promise.resolve(null)), [id]);
  const titulo = d ? `${d.tipo === "NFe" ? "NF-e" : "CT-e"} ${d.numero ?? ""} / série ${d.serie ?? "—"}` : "Documento";
  return (
    <Gaveta aberta={id !== null} onFechar={onFechar} titulo={titulo}>
      {erro && <p className="txt-alta">{erro}</p>}
      {d && d.id === id && (
        <>
          <dl className="campos">
            <dt>Chave</dt>
            <dd className="mono">{fmt.chave(d.chave)}</dd>
            <dt>Emissão</dt>
            <dd>{fmt.data(d.data_emissao)}</dd>
            <dt>Emitente</dt>
            <dd>
              {d.emitente_nome}
              <div className="mudo pequeno">{fmt.cnpj(d.emitente_cnpj)}</div>
            </dd>
            <dt>Destinatário</dt>
            <dd>
              {d.destinatario_nome ?? "—"}
              <div className="mudo pequeno">{fmt.cnpj(d.destinatario_cnpj)}</div>
            </dd>
            <dt>Valor total</dt>
            <dd>{fmt.moeda(d.valor_total)}</dd>
            <dt>{d.tipo === "CTe" ? "Soma dos componentes" : "Soma dos itens"}</dt>
            <dd>{fmt.moeda(d.valor_itens)}</dd>
            <dt>ICMS</dt>
            <dd>{fmt.moeda(d.valor_icms)}</dd>
            <dt>CFOP</dt>
            <dd>{d.cfop ?? "—"}</dd>
            <dt>Trajeto</dt>
            <dd>
              {d.municipio_origem ?? "—"} → {d.municipio_destino ?? "—"}
            </dd>
            <dt>Placa</dt>
            <dd>{d.placa ?? "—"}</dd>
            <dt>Peso</dt>
            <dd>{d.peso_kg != null ? `${fmt.numero(d.peso_kg)} kg` : "—"}</dd>
            <dt>SEFAZ</dt>
            <dd>{d.status_sefaz ? `status ${d.status_sefaz} · protocolo ${d.protocolo ?? "—"}` : <span className="txt-alta">sem protocolo</span>}</dd>
            <dt>Arquivo</dt>
            <dd className="quebra">{d.arquivo_nome}</dd>
          </dl>

          {d.chaves_referenciadas.length > 0 && (
            <>
              <h3>NF-e transportadas</h3>
              <ul className="mono pequeno lista-simples">
                {d.chaves_referenciadas.map((c) => (
                  <li key={c}>{fmt.chave(c)}</li>
                ))}
              </ul>
            </>
          )}

          <h3>Inconsistências ({d.lista_inconsistencias.length})</h3>
          {d.lista_inconsistencias.length === 0 ? (
            <p className="mudo">Nenhuma. Documento confere.</p>
          ) : (
            <ul className="lista-inc">
              {d.lista_inconsistencias.map((i) => (
                <li key={i.id}>
                  <SevBadge s={i.severidade} /> <strong>{i.titulo}</strong>
                  <p>{i.descricao}</p>
                  <p className="mudo pequeno">{i.acao_sugerida}</p>
                </li>
              ))}
            </ul>
          )}

          {d.registros_vinculados.length > 0 && (
            <>
              <h3>Na planilha</h3>
              {d.registros_vinculados.map((r) => (
                <div key={r.id} className="registro-original">
                  <div className="mudo pequeno">
                    {r.planilha} · {r.aba} · linha {r.linha}
                  </div>
                  <dl className="campos compacto">
                    {Object.entries(r.dados_originais).map(([k, v]) => (
                      <div key={k} className="par">
                        <dt>{k}</dt>
                        <dd>{String(v)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              ))}
            </>
          )}
        </>
      )}
    </Gaveta>
  );
}
