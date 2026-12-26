import { useState } from "react";
import { api, fmt, type Atribuicao } from "../api";
import { Erro, useCarregar } from "../componentes";
import { FormMotorista, FormVeiculo } from "./FormulariosCadastro";

const MAX_REBOQUES = 4; // o servidor recusa mais que isso

/** Tração, reboques e motorista de uma viagem, escolhidos entre os cadastrados. Usado com <CamposConjunto>. */
export function useConjunto(inicial: Atribuicao | null) {
  const veiculos = useCarregar(api.veiculos, []);
  const motoristas = useCarregar(api.motoristas, []);
  const [veiculoId, setVeiculoId] = useState(
    inicial?.veiculo?.id.toString() ?? "",
  );
  // uma linha por reboque, na ordem do conjunto ("" = linha ainda sem placa escolhida)
  const [reboques, setReboques] = useState<string[]>(
    inicial?.reboques.map((r) => r.id.toString()) ?? [],
  );
  const [motoristaId, setMotoristaId] = useState(
    inicial?.motorista?.id.toString() ?? "",
  );
  const [novo, setNovo] = useState<"tracao" | "reboque" | "motorista" | null>(
    null,
  );
  const carregando = !veiculos.dados || !motoristas.dados;
  return {
    veiculos,
    motoristas,
    veiculoId,
    setVeiculoId,
    reboques,
    setReboques,
    motoristaId,
    setMotoristaId,
    novo,
    setNovo,
    carregando,
    /** Ainda não dá para salvar: carregando ou com um cadastro rápido aberto. */
    ocupado: carregando || novo !== null,
    entrada: () => ({
      veiculo_id: veiculoId ? Number(veiculoId) : null,
      reboque_ids: reboques.filter(Boolean).map(Number),
      motorista_id: motoristaId ? Number(motoristaId) : null,
    }),
  };
}

export function CamposConjunto({
  c,
  focar,
  cadastrarTracao,
}: {
  c: ReturnType<typeof useConjunto>;
  /** A placa recebe o foco quando a janela abre. */
  focar?: boolean;
  /** Mostra o atalho para cadastrar uma placa de tração na hora. */
  cadastrarTracao?: boolean;
}) {
  const {
    veiculos,
    motoristas,
    veiculoId,
    setVeiculoId,
    reboques,
    setReboques,
    motoristaId,
    setMotoristaId,
    novo,
    setNovo,
    carregando,
  } = c;

  // só os ativos, mais o que já está escolhido (mesmo que tenha sido desativado depois)
  const visivel = (x: { id: number; ativo: boolean }, escolhidos: string[]) =>
    x.ativo || escolhidos.includes(x.id.toString());
  const tracoes = (veiculos.dados ?? []).filter(
    (x) => x.tipo === "tracao" && visivel(x, [veiculoId]),
  );
  const carretas = (veiculos.dados ?? []).filter(
    (x) => x.tipo === "reboque" && visivel(x, reboques),
  );
  const pessoas = (motoristas.dados ?? []).filter((x) =>
    visivel(x, [motoristaId]),
  );

  const trocarReboque = (i: number, id: string) =>
    setReboques((rs) => rs.map((r, k) => (k === i ? id : r)));
  const tirarReboque = (i: number) =>
    setReboques((rs) => rs.filter((_, k) => k !== i));
  const incluirReboque = (id: string) =>
    setReboques((rs) => {
      const vazia = rs.indexOf("");
      return vazia >= 0
        ? rs.map((r, k) => (k === vazia ? id : r))
        : [...rs, id];
    });

  const opcaoPlaca = (x: {
    id: number;
    placa: string;
    descricao: string | null;
    ativo: boolean;
  }) => (
    <option key={x.id} value={x.id}>
      {x.placa}
      {x.descricao ? ` · ${x.descricao}` : ""}
      {x.ativo ? "" : " (desativada)"}
    </option>
  );
  return (
    <>
      <Erro
        msg={veiculos.erro ?? motoristas.erro}
        onTentar={() => (veiculos.recarregar(), motoristas.recarregar())}
      />

      <label className="campo">
        Placa (tração)
        {/* só as placas cadastradas; o marcador vazio não aparece na lista aberta */}
        <select
          value={veiculoId}
          onChange={(e) => setVeiculoId(e.target.value)}
          disabled={carregando || tracoes.length === 0}
          data-autofocus={focar || undefined}
        >
          <option value="" disabled hidden>
            {tracoes.length === 0
              ? "Nenhuma tração cadastrada"
              : "Selecione a placa"}
          </option>
          {tracoes.length > 0 && (
            <optgroup label="Tração">{tracoes.map(opcaoPlaca)}</optgroup>
          )}
        </select>
      </label>
      <div className="links-campo">
        {veiculoId && (
          <button
            type="button"
            className="link"
            onClick={() => setVeiculoId("")}
          >
            Não atribuir tração
          </button>
        )}
        {cadastrarTracao && novo !== "tracao" && (
          <button
            type="button"
            className="link"
            onClick={() => setNovo("tracao")}
          >
            + Cadastrar placa nova
          </button>
        )}
      </div>
      {novo === "tracao" && (
        <div className="cadastro-rapido">
          <FormVeiculo
            compacto
            tipoFixo="tracao"
            aoSalvar={(x) => (
              setNovo(null),
              veiculos.recarregar(),
              setVeiculoId(x.id.toString())
            )}
            aoCancelar={() => setNovo(null)}
          />
        </div>
      )}

      <fieldset className="reboques-campo">
        <legend>
          Reboques{" "}
          {reboques.length > 0 && (
            <span className="mudo">({reboques.length})</span>
          )}
        </legend>
        {reboques.map((r, i) => {
          // cada reboque só pode aparecer uma vez no conjunto
          const livres = carretas.filter(
            (x) => x.id.toString() === r || !reboques.includes(x.id.toString()),
          );
          return (
            <div key={i} className="reboque-linha">
              <span className="reboque-ordem mudo" aria-hidden="true">
                {i + 1}º
              </span>
              <select
                value={r}
                onChange={(e) => trocarReboque(i, e.target.value)}
                disabled={carregando}
                aria-label={`${i + 1}º reboque`}
              >
                <option value="" disabled hidden>
                  {livres.length === 0
                    ? "Nenhum reboque disponível"
                    : "Selecione o reboque"}
                </option>
                {livres.length > 0 && (
                  <optgroup label="Reboques">{livres.map(opcaoPlaca)}</optgroup>
                )}
              </select>
              <button
                type="button"
                className="btn-icone pequeno"
                onClick={() => tirarReboque(i)}
                aria-label={`Tirar o ${i + 1}º reboque`}
                title="Tirar este reboque"
              >
                <span aria-hidden="true">×</span>
              </button>
            </div>
          );
        })}
        <div className="links-campo">
          {reboques.length < MAX_REBOQUES && (
            <button
              type="button"
              className="link"
              onClick={() => setReboques((rs) => [...rs, ""])}
              disabled={carregando}
            >
              + Adicionar reboque
            </button>
          )}
          {novo !== "reboque" &&
            reboques.filter(Boolean).length < MAX_REBOQUES && (
              <button
                type="button"
                className="link"
                onClick={() => setNovo("reboque")}
              >
                + Cadastrar reboque novo
              </button>
            )}
        </div>
        {novo === "reboque" && (
          <div className="cadastro-rapido">
            <FormVeiculo
              compacto
              tipoFixo="reboque"
              aoSalvar={(x) => (
                setNovo(null),
                veiculos.recarregar(),
                incluirReboque(x.id.toString())
              )}
              aoCancelar={() => setNovo(null)}
            />
          </div>
        )}
      </fieldset>

      <label className="campo">
        Motorista
        <select
          value={motoristaId}
          onChange={(e) => setMotoristaId(e.target.value)}
          disabled={carregando || pessoas.length === 0}
        >
          <option value="" disabled hidden>
            {pessoas.length === 0
              ? "Nenhum motorista cadastrado"
              : "Selecione o motorista"}
          </option>
          {pessoas.length > 0 && (
            <optgroup label="Motoristas">
              {pessoas.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.nome}
                  {x.cpf ? ` · ${fmt.cpf(x.cpf)}` : ""}
                  {x.ativo ? "" : " (desativado)"}
                </option>
              ))}
            </optgroup>
          )}
        </select>
      </label>
      <div className="links-campo">
        {motoristaId && (
          <button
            type="button"
            className="link"
            onClick={() => setMotoristaId("")}
          >
            Não atribuir motorista
          </button>
        )}
        {novo !== "motorista" && (
          <button
            type="button"
            className="link"
            onClick={() => setNovo("motorista")}
          >
            + Cadastrar motorista novo
          </button>
        )}
      </div>
      {novo === "motorista" && (
        <div className="cadastro-rapido">
          <FormMotorista
            compacto
            aoSalvar={(x) => (
              setNovo(null),
              motoristas.recarregar(),
              setMotoristaId(x.id.toString())
            )}
            aoCancelar={() => setNovo(null)}
          />
        </div>
      )}
    </>
  );
}
