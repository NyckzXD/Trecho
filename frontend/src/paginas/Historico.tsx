import { useState } from "react";
import { api, fmt } from "../api";
import { Cabecalho, Erro, Esqueleto, useCarregar, Vazio } from "../componentes";

export default function Historico({ aposMudanca }: { aposMudanca: () => void }) {
  const { dados, erro, recarregar } = useCarregar(api.importacoes, []);
  const [erroAcao, setErroAcao] = useState<string | null>(null);

  const executar = async (msg: string, fn: () => Promise<unknown>) => {
    if (!window.confirm(msg)) return;
    try {
      await fn();
      aposMudanca();
    } catch (e) {
      setErroAcao((e as Error).message);
    }
  };

  return (
    <>
      <Cabecalho
        titulo="Histórico de importações"
        acoes={
          dados && dados.length > 0 ? (
            <button className="btn perigo" onClick={() => executar("Apagar TODOS os CT-e, MDF-e e eventos importados? Não dá para desfazer.", api.limpar)}>
              Limpar base
            </button>
          ) : undefined
        }
      />
      <Erro msg={erro} onTentar={recarregar} />
      <Erro msg={erroAcao} />
      {!dados && !erro && <Esqueleto tipo="tabela" />}
      {dados && dados.length === 0 && <Vazio>Nenhuma importação ainda.</Vazio>}
      {dados && dados.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Quando</th>
                <th className="num">Arquivos</th>
                <th className="num">CT-e</th>
                <th className="num">MDF-e</th>
                <th className="num">Eventos</th>
                <th className="num">Ignorados</th>
                <th className="num">Erros</th>
                <th>Mensagens</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {dados.map((i) => (
                <tr key={i.id}>
                  <td className="nowrap">{fmt.dataHora(i.criado_em)}</td>
                  <td className="num">{fmt.numero(i.arquivos)}</td>
                  <td className="num">{fmt.numero(i.ctes)}</td>
                  <td className="num">{fmt.numero(i.mdfes)}</td>
                  <td className="num">{fmt.numero(i.eventos)}</td>
                  <td className="num">{fmt.numero(i.ignorados)}</td>
                  <td className={`num ${i.erros ? "txt-alerta" : ""}`}>{i.erros}</td>
                  <td>
                    {i.mensagens.length > 0 ? (
                      <details>
                        <summary>{i.mensagens.length} mensagens</summary>
                        <ul className="mensagens">
                          {i.mensagens.map((m, k) => (
                            <li key={k}>{m}</li>
                          ))}
                        </ul>
                      </details>
                    ) : (
                      <span className="mudo">—</span>
                    )}
                  </td>
                  <td>
                    <button
                      className="btn pequeno perigo"
                      onClick={() => executar(`Excluir a importação de ${fmt.dataHora(i.criado_em)} e os documentos que vieram nela?`, () => api.excluirImportacao(i.id))}
                    >
                      Excluir
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
