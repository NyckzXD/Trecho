import { useState } from "react";
import { api, fmt, TIPO_VEICULO, type Filtros, type Motorista, type Veiculo } from "../api";
import { Faixas } from "../Carregamento";
import { Cabecalho, Erro, Gaveta, useCarregar, Vazio } from "../componentes";
import { IconePessoa, IconeVeiculo } from "../icones";
import { montarRota } from "../rota";
import { FormMotorista, FormVeiculo } from "./FormulariosCadastro";

type Aba = "motoristas" | "placas";

/** Só com esse filtro, sem herdar período ou cliente, para a lista bater com a coluna "Viagens atribuídas". */
const linkViagens = (filtros: Filtros) => montarRota({ pagina: "viagens", filtros, dimensao: "placa" });

const semAcento = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/**
 * Cadastro de motoristas e placas. Eles aparecem no detalhe de cada viagem para corrigir ou completar,
 * à mão, a placa e o motorista que vieram (ou não vieram) nos XMLs.
 */
export default function Cadastros({ aposMudanca }: { aposMudanca: () => void }) {
  const [aba, setAba] = useState<Aba>("motoristas");
  const motoristas = useCarregar(api.motoristas, []);
  const veiculos = useCarregar(api.veiculos, []);
  const [busca, setBusca] = useState("");
  const [desativados, setDesativados] = useState(false);
  const [editando, setEditando] = useState<{ aba: Aba; item: Motorista | Veiculo | null } | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [erroAcao, setErroAcao] = useState<string | null>(null);
  const [trazendo, setTrazendo] = useState(false);

  const recarregar = () => {
    motoristas.recarregar();
    veiculos.recarregar();
    aposMudanca();
  };

  const agir = async (fn: () => Promise<unknown>, confirmar?: string) => {
    if (confirmar && !window.confirm(confirmar)) return;
    setErroAcao(null);
    setAviso(null);
    try {
      await fn();
      recarregar();
    } catch (e) {
      setErroAcao((e as Error).message);
    }
  };

  const trazer = async () => {
    setTrazendo(true);
    setErroAcao(null);
    setAviso(null);
    try {
      const r = await api.trazerDosDocumentos();
      setAviso(
        r.motoristas + r.veiculos === 0
          ? "Nada novo: todos os motoristas e placas dos documentos importados já estão no cadastro."
          : `Cadastrados a partir dos documentos: ${r.motoristas} ${r.motoristas === 1 ? "motorista" : "motoristas"} e ${r.veiculos} ${r.veiculos === 1 ? "placa" : "placas"}.`,
      );
      recarregar();
    } catch (e) {
      setErroAcao((e as Error).message);
    } finally {
      setTrazendo(false);
    }
  };

  const termo = semAcento(busca.trim());
  const listaMot = (motoristas.dados ?? []).filter(
    (m) => (desativados || m.ativo) && (!termo || semAcento(m.nome).includes(termo) || (m.cpf ?? "").includes(termo.replace(/\D/g, "") || "§")),
  );
  const listaVei = (veiculos.dados ?? []).filter(
    (v) => (desativados || v.ativo) && (!termo || semAcento(v.placa).includes(termo.replace(/[^a-z0-9]/g, "")) || semAcento(v.descricao ?? "").includes(termo)),
  );
  const atual = aba === "motoristas" ? motoristas : veiculos;
  const total = aba === "motoristas" ? motoristas.dados?.length : veiculos.dados?.length;
  const fechar = () => setEditando(null);
  const salvo = () => (fechar(), setAviso(null), setErroAcao(null), recarregar());

  return (
    <>
      <Cabecalho
        titulo="Motoristas e placas"
        sub="Cadastre aqui para atribuir à mão nas viagens. A atribuição vale mais que o MDF-e e o CT-e e continua valendo quando os XMLs são importados de novo."
        acoes={
          <>
            <button className="btn" onClick={trazer} disabled={trazendo} title="Cadastra as placas e os motoristas que aparecem nos XMLs importados">
              {trazendo && <Faixas />}
              {trazendo ? "Buscando…" : "Trazer dos documentos"}
            </button>
            <button className="btn primario" onClick={() => setEditando({ aba, item: null })}>
              {aba === "motoristas" ? "Novo motorista" : "Nova placa"}
            </button>
          </>
        }
      />
      <div className="abas" role="tablist" aria-label="Cadastro">
        {(["motoristas", "placas"] as Aba[]).map((a) => (
          <button key={a} role="tab" aria-selected={aba === a} className={aba === a ? "aba ativa" : "aba"} onClick={() => setAba(a)}>
            {a === "motoristas" ? "Motoristas" : "Placas"}
            <span className="mudo contagem">{(a === "motoristas" ? motoristas.dados : veiculos.dados)?.length ?? ""}</span>
          </button>
        ))}
      </div>
      <div className="filtros">
        <div className="busca">
          <input
            type="search"
            placeholder={aba === "motoristas" ? "Nome ou CPF…" : "Placa ou descrição…"}
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            aria-label={aba === "motoristas" ? "Buscar motorista" : "Buscar placa"}
          />
        </div>
        <label className="check">
          <input type="checkbox" checked={desativados} onChange={(e) => setDesativados(e.target.checked)} /> Mostrar desativados
        </label>
      </div>
      {aviso && (
        <p className="aviso neutro" role="status">
          {aviso}
        </p>
      )}
      <Erro msg={atual.erro} onTentar={atual.recarregar} />
      <Erro msg={erroAcao} />
      {atual.dados && total === 0 && (
        <Vazio>
          {aba === "motoristas" ? "Nenhum motorista cadastrado." : "Nenhuma placa cadastrada."} Cadastre um por um ou use <strong>Trazer dos documentos</strong>{" "}
          para começar com o que já aparece nos XMLs importados.
        </Vazio>
      )}
      {atual.dados && total !== 0 && (aba === "motoristas" ? listaMot : listaVei).length === 0 && <Vazio>Nada encontrado com essa busca.</Vazio>}

      {aba === "motoristas" && listaMot.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Nome</th>
                <th>CPF</th>
                <th className="num">Viagens atribuídas</th>
                <th>Situação</th>
                <th className="col-acao">Ações</th>
              </tr>
            </thead>
            <tbody>
              {listaMot.map((m) => (
                <tr key={m.id} className={m.ativo ? "" : "riscado"}>
                  <td className="forte">
                    <span className="com-icone">
                      <IconePessoa />
                      <a className="celula-acao" href={linkViagens({ motorista: m.chave })} title={`Ver as viagens de ${m.nome}`}>
                        {m.nome}
                      </a>
                    </span>
                  </td>
                  <td className="mono nowrap">{m.cpf ? fmt.cpf(m.cpf) : <span className="mudo">—</span>}</td>
                  <td className="num">{m.viagens}</td>
                  <td>{m.ativo ? "Ativo" : <span className="mudo">Desativado</span>}</td>
                  <td className="col-acao">
                    <div className="acoes-linha">
                      <button className="btn pequeno" onClick={() => setEditando({ aba: "motoristas", item: m })} aria-label={`Editar ${m.nome}`}>
                        Editar
                      </button>
                      <button
                        className="btn pequeno"
                        onClick={() => agir(() => api.editarMotorista(m.id, { nome: m.nome, cpf: m.cpf, ativo: !m.ativo }))}
                        aria-label={`${m.ativo ? "Desativar" : "Ativar"} ${m.nome}`}
                      >
                        {m.ativo ? "Desativar" : "Ativar"}
                      </button>
                      {m.viagens_manuais === 0 && (
                        <button
                          className="btn pequeno perigo"
                          onClick={() => agir(() => api.excluirMotorista(m.id), `Excluir o motorista ${m.nome} do cadastro?`)}
                          aria-label={`Excluir ${m.nome}`}
                        >
                          Excluir
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {aba === "placas" && listaVei.length > 0 && (
        <div className="tabela-envolve">
          <table className="tabela">
            <thead>
              <tr>
                <th>Placa</th>
                <th>Tipo</th>
                <th>Descrição</th>
                <th className="num">Tanque</th>
                <th className="num">Viagens atribuídas</th>
                <th>Situação</th>
                <th className="col-acao">Ações</th>
              </tr>
            </thead>
            <tbody>
              {listaVei.map((v) => (
                <tr key={v.id} className={v.ativo ? "" : "riscado"}>
                  <td className="forte nowrap">
                    <span className="com-icone">
                      <IconeVeiculo tipo={v.tipo} />
                      <a className="celula-acao mono" href={linkViagens({ placa: v.placa })} title={`Ver as viagens da placa ${v.placa}`}>
                        {v.placa}
                      </a>
                    </span>
                  </td>
                  <td className="nowrap">{TIPO_VEICULO[v.tipo]}</td>
                  <td>{v.descricao ?? <span className="mudo">—</span>}</td>
                  <td className="num nowrap">{v.capacidade_tanque ? fmt.litros(v.capacidade_tanque) : <span className="mudo">—</span>}</td>
                  <td className="num">{v.viagens}</td>
                  <td>{v.ativo ? "Ativa" : <span className="mudo">Desativada</span>}</td>
                  <td className="col-acao">
                    <div className="acoes-linha">
                      <button className="btn pequeno" onClick={() => setEditando({ aba: "placas", item: v })} aria-label={`Editar ${v.placa}`}>
                        Editar
                      </button>
                      <button
                        className="btn pequeno"
                        onClick={() => agir(() => api.editarVeiculo(v.id, { placa: v.placa, tipo: v.tipo, descricao: v.descricao, ativo: !v.ativo }))}
                        aria-label={`${v.ativo ? "Desativar" : "Ativar"} ${v.placa}`}
                      >
                        {v.ativo ? "Desativar" : "Ativar"}
                      </button>
                      {v.viagens_manuais === 0 && (
                        <button
                          className="btn pequeno perigo"
                          onClick={() => agir(() => api.excluirVeiculo(v.id), `Excluir a placa ${v.placa} do cadastro?`)}
                          aria-label={`Excluir ${v.placa}`}
                        >
                          Excluir
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(listaMot.length > 0 || listaVei.length > 0) && (
        <p className="mudo pequeno rodape">
          As viagens atribuídas somam as que vêm dos documentos e as atribuídas à mão. Quem está atribuído à mão a alguma viagem não pode ser excluído: desative para tirar da lista de escolha sem mexer nas viagens já atribuídas.
        </p>
      )}

      <Gaveta
        aberta={editando !== null}
        onFechar={fechar}
        titulo={
          editando?.aba === "motoristas" ? (editando.item ? "Editar motorista" : "Novo motorista") : editando?.item ? "Editar placa" : "Nova placa"
        }
      >
        {editando?.aba === "motoristas" && (
          <FormMotorista key={editando.item?.id ?? "novo"} inicial={editando.item as Motorista | null} aoSalvar={salvo} aoCancelar={fechar} />
        )}
        {editando?.aba === "placas" && (
          <FormVeiculo key={editando.item?.id ?? "nova"} inicial={editando.item as Veiculo | null} aoSalvar={salvo} aoCancelar={fechar} />
        )}
      </Gaveta>
    </>
  );
}
