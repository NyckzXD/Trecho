import { useState } from "react";
import { api, fmt } from "../api";
import { Cabecalho, Erro, useCarregar, Vazio } from "../componentes";

export default function Historico({ aposMudanca }: { aposMudanca: () => void }) {
  const { dados, erro } = useCarregar(api.importacoes, []);
  const [erroAcao, setErroAcao] = useState<string | null>(null);

  const excluir = async (id: number, nome: string) => {
    if (!window.confirm(`Excluir a importação "${nome}" e todos os documentos/linhas que vieram dela? A auditoria será refeita.`)) return;
    try {
      await api.excluirImportacao(id);
      aposMudanca();
    } catch (e) {
      setErroAcao((e as Error).message);
    }
  };
  const limparTudo = async () => {
    if (!window.confirm("Apagar TODOS os documentos, planilhas e inconsistências da base? Não dá para desfazer.")) return;
    try {
      await api.limpar();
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
            <button className="btn perigo" onClick={limparTudo}>
              Limpar base
            </button>
          ) : undefined
        }
      />
      <Erro msg={erro ?? erroAcao} />
      {dados && dados.length === 0 && <Vazio>Nenhuma importação ainda.</Vazio>}
      {dados && dados.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Quando</th>
                <th>Tipo</th>
                <th className="num">Arquivos</th>
                <th className="num">Importados</th>
                <th className="num">Ignorados</th>
                <th className="num">Erros</th>
                <th>Mensagens</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {dados.map((i) => {
                const nome = i.tipo === "xml" ? `Lote de XML #${i.id}` : (i.nome_planilha ?? `Planilha #${i.id}`);
                return (
                  <tr key={i.id}>
                    <td className="nowrap">{fmt.dataHora(i.criado_em)}</td>
                    <td>{i.tipo === "xml" ? "XML" : `Planilha · ${i.nome_planilha}`}</td>
                    <td className="num">{i.arquivos}</td>
                    <td className="num">{i.importados}</td>
                    <td className="num">{i.ignorados}</td>
                    <td className={`num ${i.erros ? "txt-alta" : ""}`}>{i.erros}</td>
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
                      <button className="btn pequeno perigo" onClick={() => excluir(i.id, nome)}>
                        Excluir
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
