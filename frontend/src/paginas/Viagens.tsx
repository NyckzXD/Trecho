import type { ReactNode } from "react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  api,
  fmt,
  SITUACAO,
  type Filtros,
  type Viagem,
  type ViagemDetalhe,
} from "../api";
import { Carregando, Faixas, Recarregavel } from "../Carregamento";
import {
  BotaoBaixar,
  BotaoExportar,
  Cabecalho,
  Erro,
  Gaveta,
  Paginacao,
  useCarregar,
  Vazio,
} from "../componentes";
import { IconeCaminhao, IconeCarreta, IconePessoa } from "../icones";
import { ConsumoViagem, MediaViagem } from "./ConsumoViagem";
import { FormMotorista, FormVeiculo } from "./FormulariosCadastro";

const LIMITE = 50;

const VISIVEIS = 5;

/**
 * Tabela que mostra só as primeiras linhas e metade da seguinte, sob um degradê, com um botão para abrir o resto.
 * A altura é medida nas linhas de verdade (elas variam com o tamanho do texto) e a abertura é animada.
 */
function TabelaRecolhivel({
  linhas,
  children,
}: {
  linhas: number;
  children: ReactNode;
}) {
  const caixa = useRef<HTMLDivElement>(null);
  const [aberta, setAberta] = useState(false);
  const [recolhida, setRecolhida] = useState<number | null>(null); // altura recolhida, em px
  const [animando, setAnimando] = useState<string | null>(null); // max-height durante a transição
  const recolhivel = linhas > VISIVEIS + 1;

  useLayoutEffect(() => {
    const el = caixa.current;
    if (!el || !recolhivel) return;
    const medir = () => {
      const linha = el.querySelectorAll<HTMLElement>("tbody tr")[VISIVEIS];
      if (!linha) return;
      const r = linha.getBoundingClientRect();
      setRecolhida(
        Math.round(r.top - el.getBoundingClientRect().top + r.height / 2),
      );
    };
    medir();
    const ro = new ResizeObserver(medir);
    ro.observe(el.querySelector("table")!);
    return () => ro.disconnect();
  }, [recolhivel, linhas]);

  // linhas escondidas não recebem foco nem cliques
  useLayoutEffect(() => {
    caixa.current
      ?.querySelectorAll<HTMLElement>("tbody tr")
      .forEach((tr, i) => (tr.inert = recolhivel && !aberta && i >= VISIVEIS));
  }, [aberta, recolhivel, linhas]);

  // terminada a abertura, tira o limite (a lista pode mudar de altura depois); o timeout cobre transição que não dispara
  useEffect(() => {
    if (!aberta || animando === "none") return;
    const t = setTimeout(() => setAnimando("none"), 500);
    return () => clearTimeout(t);
  }, [aberta, animando]);

  if (!recolhivel) return <div className="tabela-envolve">{children}</div>;

  const alternar = () => {
    const el = caixa.current!;
    if (!aberta) {
      setAnimando(`${el.scrollHeight}px`);
      setAberta(true);
      return;
    }
    // sai de "none" para a altura atual (que dá para animar), força o layout e só então recolhe
    flushSync(() => setAnimando(`${el.scrollHeight}px`));
    void el.offsetHeight;
    setAnimando(null);
    setAberta(false);
    const rolagem = el.closest(".gaveta-corpo");
    if (
      rolagem &&
      el.getBoundingClientRect().top < rolagem.getBoundingClientRect().top
    )
      el.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="recolhivel">
      <div
        ref={caixa}
        className={`tabela-envolve ${aberta ? "aberta" : "recolhida"}`}
        style={{
          maxHeight:
            animando ?? (recolhida != null ? `${recolhida}px` : "22rem"),
        }}
        onTransitionEnd={(e) =>
          e.target === caixa.current &&
          e.propertyName === "max-height" &&
          aberta &&
          setAnimando("none")
        }
      >
        {children}
      </div>
      <div className="mostrar-mais">
        <button
          type="button"
          className="btn-mostrar"
          aria-expanded={aberta}
          onClick={alternar}
        >
          {aberta ? "Mostrar menos" : `Mostrar mais ${linhas - VISIVEIS} CT-e`}
          <svg width="0.9333rem" height="0.9333rem" viewBox="0 0 16 16" aria-hidden="true">
            <path
              d="m4 6 4 4 4-4"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      </div>
    </div>
  );
}

const MAX_REBOQUES = 4; // o servidor recusa mais que isso

export const nomeViagem = (v: Viagem) =>
  v.tipo === "mdfe" ? `MDF-e ${v.numero}` : `Romaneio ${v.romaneio}`;

const SeloManual = ({ titulo }: { titulo: string }) => (
  <span className="selo-manual" title={titulo}>
    manual
  </span>
);

/**
 * Escolha da placa e do motorista da viagem entre os cadastrados (com atalho para cadastrar na hora).
 * Deixar um dos dois em "o do XML" mantém o que o MDF-e/CT-e informa para ele.
 */
function FormAtribuicao({
  v,
  aoSalvar,
  aoCancelar,
}: {
  v: ViagemDetalhe;
  aoSalvar: () => void;
  aoCancelar: () => void;
}) {
  const veiculos = useCarregar(api.veiculos, []);
  const motoristas = useCarregar(api.motoristas, []);
  const [veiculoId, setVeiculoId] = useState(
    v.atribuicao?.veiculo?.id.toString() ?? "",
  );
  // uma linha por reboque, na ordem do conjunto ("" = linha ainda sem placa escolhida)
  const [reboques, setReboques] = useState<string[]>(
    v.atribuicao?.reboques.map((r) => r.id.toString()) ?? [],
  );
  const [motoristaId, setMotoristaId] = useState(
    v.atribuicao?.motorista?.id.toString() ?? "",
  );
  const [observacao, setObservacao] = useState(v.atribuicao?.observacao ?? "");
  const [novo, setNovo] = useState<"tracao" | "reboque" | "motorista" | null>(
    null,
  );
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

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

  const salvar = async () => {
    const reboqueIds = reboques.filter(Boolean).map(Number);
    if (!veiculoId && reboqueIds.length === 0 && !motoristaId) {
      setErro(
        "Escolha uma placa, um motorista ou os dois. Para voltar ao que o XML informa, use Remover atribuição.",
      );
      return;
    }
    setErro(null);
    setEnviando(true);
    try {
      await api.atribuir(v.ref, {
        veiculo_id: veiculoId ? Number(veiculoId) : null,
        reboque_ids: reboqueIds,
        motorista_id: motoristaId ? Number(motoristaId) : null,
        observacao: observacao || null,
      });
      aoSalvar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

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
  const carregando = !veiculos.dados || !motoristas.dados;
  return (
    <div
      className="atribuicao-form"
      role="group"
      aria-label="Atribuir conjunto e motorista"
    >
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
          data-autofocus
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

      <label className="campo">
        Observação <span className="mudo">(opcional: por que mudou)</span>
        <input
          type="text"
          value={observacao}
          onChange={(e) => setObservacao(e.target.value)}
          maxLength={255}
          placeholder="Ex.: troca de cavalo em Resende"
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
          disabled={enviando || carregando || novo !== null}
        >
          {enviando && <Faixas />}
          {enviando ? "Salvando…" : "Salvar atribuição"}
        </button>
        <button type="button" className="btn" onClick={aoCancelar}>
          Cancelar
        </button>
      </div>
    </div>
  );
}

function Atribuicao({ v, aoMudar }: { v: ViagemDetalhe; aoMudar: () => void }) {
  const [editando, setEditando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const a = v.atribuicao;
  const remover = async () => {
    if (
      !window.confirm(
        "Remover a atribuição manual? Placa e motorista voltam a ser os que os XMLs informam.",
      )
    )
      return;
    setErro(null);
    try {
      await api.removerAtribuicao(v.ref);
      aoMudar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };
  return (
    <div className={`atribuicao ${a ? "ativa" : ""}`}>
      {/* janela no meio da tela, por cima do detalhe da viagem */}
      <Gaveta
        central
        aberta={editando}
        onFechar={() => setEditando(false)}
        titulo={`${a ? "Alterar atribuição" : "Atribuir placa/motorista"} · ${nomeViagem(v)}`}
      >
        <FormAtribuicao
          v={v}
          aoSalvar={() => (setEditando(false), aoMudar())}
          aoCancelar={() => setEditando(false)}
        />
      </Gaveta>
      {a ? (
        <p>
          <strong>Atribuição manual</strong>
          {a.veiculo && (
            <>
              {" "}
              ·{" "}
              <span className="com-icone" title="Tração">
                <IconeCaminhao />
                <span className="mono">{a.veiculo.placa}</span>
              </span>
            </>
          )}
          {a.reboques.length > 0 && (
            <>
              {" "}
              ·{" "}
              <span
                className="com-icone"
                title={a.reboques.length === 1 ? "Reboque" : "Reboques"}
              >
                <IconeCarreta />
                <span className="mono">
                  {a.reboques.map((r) => r.placa).join(", ")}
                </span>
              </span>
            </>
          )}
          {a.motorista && (
            <>
              {" "}
              ·{" "}
              <span className="com-icone">
                <IconePessoa />
                {a.motorista.nome}
              </span>
            </>
          )}
          {a.observacao && <span className="mudo"> · “{a.observacao}”</span>}
          {a.atualizado_em && (
            <span className="mudo pequeno">
              {" "}
              · {fmt.dataHora(a.atualizado_em)}
            </span>
          )}
        </p>
      ) : null}
      <Erro msg={erro} />
      <div className="acoes">
        <button
          type="button"
          className={a ? "btn pequeno" : "btn primario"}
          onClick={() => setEditando(true)}
        >
          {a ? "Alterar atribuição" : "Atribuir placa/motorista"}
        </button>
        {a && (
          <button
            type="button"
            className="btn pequeno perigo"
            onClick={remover}
          >
            Remover atribuição
          </button>
        )}
      </div>
    </div>
  );
}

export function DetalheViagem({
  id,
  onFechar,
  aoMudar,
}: {
  id: string | null;
  onFechar: () => void;
  aoMudar: () => void;
}) {
  const {
    dados: v,
    erro,
    recarregar,
  } = useCarregar(() => (id ? api.viagem(id) : Promise.resolve(null)), [id]);
  return (
    <Gaveta
      aberta={id !== null}
      onFechar={onFechar}
      titulo={v && v.ref === id ? `Viagem · ${nomeViagem(v)}` : "Viagem"}
    >
      <Erro msg={erro} onTentar={recarregar} />
      {!erro && !(v && v.ref === id) && <Carregando />}
      {v && v.ref === id && (
        <>
          <div className="destaque-valor">
            <span className="mudo pequeno">Faturamento da viagem</span>
            <strong>{fmt.moeda(v.faturamento)}</strong>
            <span className="mudo pequeno">
              {v.ctes} CT-e
              {v.ctes_declarados != null && v.ctes_declarados !== v.ctes
                ? ` (o MDF-e declara ${v.ctes_declarados})`
                : ""}
            </span>
          </div>
          <div className="acoes-detalhe">
            <BotaoBaixar url={api.urlXmlViagem(v.ref)}>
              Baixar XMLs da viagem (.zip)
            </BotaoBaixar>
          </div>
          <dl className="campos">
            <dt>{v.tipo === "romaneio" ? "Primeiro CT-e" : "Emissão"}</dt>
            <dd>{fmt.dataHora(v.emissao)}</dd>
            <dt>Placa</dt>
            <dd>
              <span className="com-icone" title="Tração">
                <IconeCaminhao />
                <span className="mono">{v.placa ?? "—"}</span>
              </span>
              {v.reboques.length > 0 && (
                <span
                  className="com-icone reboques"
                  title={v.reboques.length === 1 ? "Reboque" : "Reboques"}
                >
                  <IconeCarreta />
                  <span className="mono mudo">{v.reboques.join(", ")}</span>
                </span>
              )}
              {(v.atribuicao?.veiculo ||
                (v.atribuicao?.reboques.length ?? 0) > 0) && (
                <SeloManual titulo="Conjunto atribuído à mão" />
              )}
            </dd>
            <dt>Motorista</dt>
            <dd>
              <span className="com-icone">
                <IconePessoa />
                {v.motorista_nome ?? "—"}
              </span>{" "}
              {v.motorista_cpf && (
                <span className="mudo pequeno">{fmt.cpf(v.motorista_cpf)}</span>
              )}
              {v.atribuicao?.motorista && (
                <SeloManual titulo="Motorista atribuído à mão" />
              )}
              {v.condutores.length > 1 && (
                <div className="mudo pequeno">
                  Condutores no MDF-e:{" "}
                  {v.condutores.map((c) => c.nome).join(", ")}
                </div>
              )}
            </dd>
            <dt>Rota</dt>
            <dd>
              {v.rota}
              {v.ufs_percurso.length > 0 && (
                <div className="mudo pequeno">
                  passando por {v.ufs_percurso.join(", ")}
                </div>
              )}
            </dd>
            <dt>Carga</dt>
            <dd>
              {fmt.ton(v.peso_kg)} · {fmt.moeda(v.valor_carga)} em mercadorias
            </dd>
            {v.tipo === "mdfe" && (
              <>
                <dt>Situação</dt>
                <dd>
                  {SITUACAO[v.situacao] ?? v.situacao}
                  {v.encerrado ? " · encerrado" : " · não encerrado"}
                </dd>
                <dt>Chave</dt>
                <dd className="mono pequeno">{fmt.chave(v.chave)}</dd>
              </>
            )}
          </dl>
          <Atribuicao
            key={`atribuicao-${v.ref}`}
            v={v}
            aoMudar={() => (recarregar(), aoMudar())}
          />
          <ConsumoViagem
            key={`consumo-${v.ref}`}
            v={v}
            aoMudar={() => (recarregar(), aoMudar())}
          />
          <h3>
            CT-e da viagem{" "}
            <span className="mudo contagem">{v.lista_ctes.length}</span>
          </h3>
          <TabelaRecolhivel key={v.ref} linhas={v.lista_ctes.length}>
            <table className="tabela">
              <thead>
                <tr>
                  <th>CT-e</th>
                  <th>Cliente / destino</th>
                  <th className="num">Valor</th>
                  <th className="col-acao">XML</th>
                </tr>
              </thead>
              <tbody>
                {v.lista_ctes.map((c) => (
                  <tr
                    key={c.id}
                    className={c.situacao !== "valido" ? "riscado" : ""}
                  >
                    <td className="nowrap">
                      {c.numero}
                      {c.situacao !== "valido" && (
                        <div className="pequeno txt-alerta">
                          {SITUACAO[c.situacao]}
                        </div>
                      )}
                    </td>
                    <td>
                      {c.tomador_nome}
                      <div className="mudo pequeno">{c.rota}</div>
                    </td>
                    <td className="num nowrap">
                      {fmt.moeda(c.valor_prestacao)}
                    </td>
                    <td className="col-acao">
                      <BotaoBaixar
                        pequeno
                        url={api.urlXmlCte(c.id)}
                        rotulo={`Baixar XML do CT-e ${c.numero}`}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TabelaRecolhivel>
          {v.ctes_nao_importados.length > 0 && (
            <p className="txt-alerta pequeno">
              {v.ctes_nao_importados.length} CT-e listado(s) no MDF-e ainda não
              foram importados: o faturamento desta viagem está incompleto.
            </p>
          )}
        </>
      )}
    </Gaveta>
  );
}

export default function Viagens({
  barra,
  filtros,
  aposAtribuir,
}: {
  barra: ReactNode;
  filtros: Filtros;
  aposAtribuir: () => void;
}) {
  const [busca, setBusca] = useState("");
  const [buscaAplicada, setBuscaAplicada] = useState("");
  const [inicio, setInicio] = useState(0);
  const [aberta, setAberta] = useState<string | null>(null);
  const { dados, erro, carregando, recarregar } = useCarregar(
    () =>
      api.viagens(filtros, {
        busca: buscaAplicada,
        limite: LIMITE,
        inicio_pag: inicio,
      }),
    [JSON.stringify(filtros), buscaAplicada, inicio],
  );

  return (
    <>
      <Cabecalho
        titulo="Viagens"
        sub={
          dados
            ? `${fmt.numero(dados.total)} viagens (MDF-e autorizados e romaneios sem MDF-e) · ${fmt.moeda(dados.faturamento)}`
            : undefined
        }
        acoes={<BotaoExportar href={api.urlExcel(filtros)} />}
      />
      {barra}
      <div className="filtros">
        <form
          className="busca"
          onSubmit={(e) => (
            e.preventDefault(),
            setBuscaAplicada(busca),
            setInicio(0)
          )}
        >
          <input
            type="search"
            placeholder="Número do MDF-e, romaneio, placa, motorista…"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            aria-label="Buscar viagem"
          />
        </form>
        <span className="mudo pequeno">
          O período filtra pela emissão do MDF-e (nos romaneios, pela emissão
          dos CT-e). Filtros de cliente e rota não se aplicam aos MDF-e.
        </span>
      </div>
      <Erro msg={erro} onTentar={recarregar} />
      {dados && dados.itens.length === 0 && !carregando && (
        <Vazio>Nenhuma viagem no filtro atual.</Vazio>
      )}
      {dados && dados.itens.length > 0 && (
        <Recarregavel ativo={carregando}>
          <div
            className={`tabela-envolve ${carregando ? "recarregando" : ""}`}
            aria-busy={carregando || undefined}
          >
            <table className="tabela">
              <thead>
                <tr>
                  <th>Viagem</th>
                  <th>Saída</th>
                  <th>Placa</th>
                  <th>Motorista</th>
                  <th>Rota</th>
                  <th className="num">CT-e</th>
                  <th className="num">Peso</th>
                  <th className="num">Média km/L</th>
                  <th className="num">Faturamento</th>
                  <th className="col-acao">XMLs</th>
                </tr>
              </thead>
              <tbody>
                {dados.itens.map((v) => (
                  <tr
                    key={v.ref}
                    className="clicavel"
                    onClick={() => setAberta(v.ref)}
                  >
                    <td className="nowrap">
                      <button
                        className="celula-acao forte"
                        onClick={(e) => (e.stopPropagation(), setAberta(v.ref))}
                        aria-label={`Abrir viagem ${nomeViagem(v)}`}
                      >
                        {nomeViagem(v)}
                      </button>
                      {v.tipo === "mdfe" && !v.encerrado && (
                        <div className="pequeno mudo">em aberto</div>
                      )}
                      {v.tipo === "romaneio" && (
                        <div className="pequeno mudo">sem MDF-e</div>
                      )}
                    </td>
                    <td className="nowrap">
                      {fmt.dataHora(v.inicio_viagem ?? v.emissao)}
                    </td>
                    <td className="mono nowrap">
                      {v.placa ?? "—"}
                      {v.atribuicao_manual && (
                        <SeloManual titulo="Placa ou motorista atribuídos à mão" />
                      )}
                    </td>
                    <td>{v.motorista_nome ?? "—"}</td>
                    <td>{v.rota}</td>
                    <td className="num">{v.ctes}</td>
                    <td className="num nowrap">{fmt.ton(v.peso_kg)}</td>
                    <td className="num">
                      <MediaViagem c={v.consumo} />
                    </td>
                    <td className="num nowrap forte">
                      {fmt.moeda(v.faturamento)}
                    </td>
                    <td className="col-acao" onClick={(e) => e.stopPropagation()}>
                      <BotaoBaixar
                        pequeno
                        url={api.urlXmlViagem(v.ref)}
                        rotulo={`Baixar XMLs da viagem ${nomeViagem(v)} (.zip)`}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Recarregavel>
      )}
      {dados && (
        <Paginacao
          total={dados.total}
          inicio={inicio}
          limite={LIMITE}
          onChange={setInicio}
        />
      )}
      <DetalheViagem
        id={aberta}
        onFechar={() => setAberta(null)}
        aoMudar={() => (recarregar(), aposAtribuir())}
      />
    </>
  );
}
