import { useId, useState, type FormEvent } from "react";
import { api, COMBUSTIVEL, fmt, type Abastecimento, type AbastecimentoEntrada, type Combustivel, type ListaAbastecimentos } from "../api";
import { Faixas } from "../Carregamento";
import { Erro, useCarregar } from "../componentes";
import { FormMotorista, FormVeiculo } from "./FormulariosCadastro";

const UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ");

/** Km com pontos de milhar enquanto digita. O hodômetro não tem casas decimais aqui. */
export const digitarKm = (texto: string) => {
  const d = texto.replace(/\D/g, "").replace(/^0+(?=\d)/, "").slice(0, 7);
  return d.replace(/\B(?=(\d{3})+$)/g, ".");
};
export const lerKm = (texto: string): number | null => (texto ? Number(texto.replace(/\D/g, "")) : null);

/** "1.234,56", "1234,56" e "1234.56" valem 1234.56; "1.234" vale 1234. */
export function lerDecimal(texto: string): number | null {
  const t = texto.replace(/[^\d.,]/g, "");
  if (!t) return null;
  const n = Number(t.includes(",") || /^\d{1,3}(\.\d{3})+$/.test(t) ? t.replace(/\./g, "").replace(",", ".") : t);
  return Number.isFinite(n) ? n : null;
}
const escrever = (n: number | undefined, casas: number) =>
  n == null ? "" : n.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: casas });

const hoje = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

interface Props {
  inicial: Abastecimento | null;
  /** Placa já filtrada na tela: um lançamento novo começa com ela. */
  placa?: string;
  ultimos: ListaAbastecimentos["ultimos"];
  postos: string[];
  /** continuar: foi "Salvar e lançar outro"; o formulário fica aberto. */
  aoSalvar: (a: Abastecimento, continuar: boolean) => void;
  aoCancelar: () => void;
}

export function FormAbastecimento({ inicial, placa, ultimos, postos, aoSalvar, aoCancelar }: Props) {
  const id = useId();
  const veiculos = useCarregar(api.veiculos, []);
  const motoristas = useCarregar(api.motoristas, []);
  const [veiculo, setVeiculo] = useState<string | null>(inicial ? String(inicial.veiculo_id) : null); // null: ninguém escolheu ainda
  const [motorista, setMotorista] = useState(inicial?.motorista_id?.toString() ?? "");
  const [data, setData] = useState(inicial?.data ?? hoje());
  const [km, setKm] = useState(digitarKm(String(inicial?.km ?? "")));
  const [combustivel, setCombustivel] = useState<Combustivel>(inicial?.combustivel ?? "diesel_s10");
  const [litros, setLitros] = useState(escrever(inicial?.litros, 3));
  const [valor, setValor] = useState(escrever(inicial?.valor_total, 2));
  const [cheio, setCheio] = useState(inicial?.tanque_cheio ?? true);
  const [falta, setFalta] = useState(inicial?.falta_anterior ?? false);
  const [posto, setPosto] = useState(inicial?.posto ?? "");
  const [cidade, setCidade] = useState(inicial?.cidade ?? "");
  const [uf, setUf] = useState(inicial?.uf ?? "");
  const [documento, setDocumento] = useState(inicial?.documento ?? "");
  const [observacao, setObservacao] = useState(inicial?.observacao ?? "");
  const [novo, setNovo] = useState<"placa" | "motorista" | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [salvo, setSalvo] = useState<string | null>(null);

  const placas = (veiculos.dados ?? []).filter((x) => x.tipo === "tracao" && (x.ativo || x.id === inicial?.veiculo_id));
  const pessoas = (motoristas.dados ?? []).filter((x) => x.ativo || x.id === inicial?.motorista_id);
  const veiculoId = veiculo ?? placas.find((x) => x.placa === placa)?.id.toString() ?? "";
  const doMotor = combustivel === "diesel_s10" || combustivel === "diesel_s500";
  const nLitros = lerDecimal(litros), nValor = lerDecimal(valor);
  const ultimo = inicial ? undefined : ultimos[veiculoId];
  const nKm = lerKm(km);

  const salvar = async (continuar: boolean) => {
    setErro(null);
    setSalvo(null);
    if (!veiculoId) return setErro("Escolha a placa.");
    if (!nLitros || !nValor) return setErro("Confira os litros e o valor total.");
    const dados: AbastecimentoEntrada = {
      veiculo_id: Number(veiculoId),
      motorista_id: motorista ? Number(motorista) : null,
      data,
      km: nKm,
      combustivel,
      litros: nLitros,
      valor_total: nValor,
      tanque_cheio: cheio,
      falta_anterior: falta,
      posto,
      cidade,
      uf: uf || null,
      documento,
      observacao,
    };
    setEnviando(true);
    try {
      const a = inicial ? await api.editarAbastecimento(inicial.id, dados) : await api.criarAbastecimento(dados);
      if (continuar) {
        // o próximo costuma ser do mesmo caminhão: ficam placa, motorista, combustível e data
        setVeiculo(veiculoId);
        for (const limpar of [setKm, setLitros, setValor, setPosto, setCidade, setUf, setDocumento, setObservacao]) limpar("");
        setCheio(true);
        setFalta(false);
        setSalvo(`Lançado: ${a.placa}, ${fmt.data(a.data)}, ${fmt.litros(a.litros)}.${a.alertas.length ? ` Atenção: ${a.alertas.join(" ")}` : ""}`);
        // volta ao topo, onde estão a confirmação, a placa e a data
        const campoKm = document.getElementById(`${id}-km`);
        campoKm?.focus({ preventScroll: true });
        campoKm?.closest(".gaveta-corpo")?.scrollTo(0, 0);
      }
      aoSalvar(a, continuar);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    void salvar(false);
  };

  // os cadastros rápidos são formulários próprios: ficam no lugar deste, que não pode conter outro <form>
  if (novo)
    return novo === "placa" ? (
      <FormVeiculo tipoFixo="tracao" compacto aoSalvar={(x) => (setNovo(null), veiculos.recarregar(), setVeiculo(String(x.id)))} aoCancelar={() => setNovo(null)} />
    ) : (
      <FormMotorista compacto aoSalvar={(x) => (setNovo(null), motoristas.recarregar(), setMotorista(String(x.id)))} aoCancelar={() => setNovo(null)} />
    );

  return (
    <form className="formulario" onSubmit={enviar} aria-label={inicial ? "Editar abastecimento" : "Novo abastecimento"}>
      <Erro msg={veiculos.erro ?? motoristas.erro} onTentar={() => (veiculos.recarregar(), motoristas.recarregar())} />
      {salvo && (
        <p className="aviso neutro" role="status">
          {salvo}
        </p>
      )}
      <div className="formulario-linha iguais">
        <label className="campo" htmlFor={`${id}-placa`}>
          Placa
          <select id={`${id}-placa`} value={veiculoId} onChange={(e) => setVeiculo(e.target.value)} required data-autofocus>
            <option value="" disabled>
              {veiculos.dados && placas.length === 0 ? "Nenhum caminhão cadastrado" : "Selecione"}
            </option>
            {placas.map((x) => (
              <option key={x.id} value={x.id}>
                {x.placa}
                {x.descricao ? ` · ${x.descricao}` : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="campo" htmlFor={`${id}-data`}>
          Data
          <input id={`${id}-data`} type="date" value={data} max={hoje()} onChange={(e) => setData(e.target.value)} required />
        </label>
      </div>
      <div className="links-campo">
        <button type="button" className="link" onClick={() => setNovo("placa")}>
          + Cadastrar placa nova
        </button>
      </div>
      <div className="formulario-linha iguais">
        <label className="campo" htmlFor={`${id}-comb`}>
          Combustível
          <select id={`${id}-comb`} value={combustivel} onChange={(e) => setCombustivel(e.target.value as Combustivel)}>
            {Object.entries(COMBUSTIVEL).map(([k, r]) => (
              <option key={k} value={k}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label className="campo" htmlFor={`${id}-km`}>
          <span>
            Km do hodômetro {!doMotor && <span className="mudo">(opcional)</span>}
          </span>
          <input id={`${id}-km`} type="text" inputMode="numeric" value={km} onChange={(e) => setKm(digitarKm(e.target.value))} required={doMotor} autoComplete="off" />
        </label>
      </div>
      {ultimo && (
        <p className={`pequeno ${doMotor && nKm != null && nKm < ultimo.km && data >= ultimo.data ? "txt-alerta" : "mudo"}`}>
          Último km lançado desta placa: {fmt.numero(ultimo.km)}, em {fmt.data(ultimo.data)}
        </p>
      )}
      <div className="formulario-linha iguais">
        <label className="campo" htmlFor={`${id}-litros`}>
          Litros
          <input id={`${id}-litros`} type="text" inputMode="decimal" placeholder="0,00" value={litros} onChange={(e) => setLitros(e.target.value)} required autoComplete="off" />
        </label>
        <label className="campo" htmlFor={`${id}-valor`}>
          Valor total (R$)
          <input id={`${id}-valor`} type="text" inputMode="decimal" placeholder="0,00" value={valor} onChange={(e) => setValor(e.target.value)} required autoComplete="off" />
        </label>
      </div>
      {!!nLitros && !!nValor && <p className="mudo pequeno">{fmt.preco(nValor / nLitros)} por litro</p>}
      {doMotor && (
        <>
          <label className="check">
            <input type="checkbox" checked={cheio} onChange={(e) => setCheio(e.target.checked)} /> Encheu o tanque
          </label>
          <label className="check">
            <input type="checkbox" checked={falta} onChange={(e) => setFalta(e.target.checked)} /> Faltou lançar um abastecimento antes deste
          </label>
          {(!cheio || falta) && (
            <p className="mudo pequeno">
              {falta ? "A média recomeça a partir do próximo tanque cheio, para não sair errada." : "Os litros entram na média quando o próximo tanque cheio for lançado."}
            </p>
          )}
        </>
      )}
      <label className="campo" htmlFor={`${id}-posto`}>
        Posto
        <input id={`${id}-posto`} type="text" list={`${id}-postos`} value={posto} onChange={(e) => setPosto(e.target.value)} maxLength={120} autoComplete="off" />
        <datalist id={`${id}-postos`}>
          {postos.map((p) => (
            <option key={p} value={p} />
          ))}
        </datalist>
      </label>
      <div className="formulario-linha cidade">
        <label className="campo" htmlFor={`${id}-cidade`}>
          Cidade
          <input id={`${id}-cidade`} type="text" value={cidade} onChange={(e) => setCidade(e.target.value)} maxLength={100} autoComplete="off" />
        </label>
        <label className="campo" htmlFor={`${id}-uf`}>
          UF
          <select id={`${id}-uf`} value={uf} onChange={(e) => setUf(e.target.value)}>
            <option value="">—</option>
            {UFS.map((u) => (
              <option key={u}>{u}</option>
            ))}
          </select>
        </label>
      </div>
      <label className="campo" htmlFor={`${id}-mot`}>
        Motorista
        <select id={`${id}-mot`} value={motorista} onChange={(e) => setMotorista(e.target.value)} disabled={!motoristas.dados}>
          <option value="">Não informado</option>
          {pessoas.map((x) => (
            <option key={x.id} value={x.id}>
              {x.nome}
            </option>
          ))}
        </select>
      </label>
      <div className="links-campo">
        <button type="button" className="link" onClick={() => setNovo("motorista")}>
          + Cadastrar motorista novo
        </button>
      </div>
      <label className="campo" htmlFor={`${id}-doc`}>
        Nota ou cupom
        <input id={`${id}-doc`} type="text" value={documento} onChange={(e) => setDocumento(e.target.value)} maxLength={60} autoComplete="off" />
      </label>
      <label className="campo" htmlFor={`${id}-obs`}>
        Observação
        <input id={`${id}-obs`} type="text" value={observacao} onChange={(e) => setObservacao(e.target.value)} maxLength={255} autoComplete="off" />
      </label>
      {erro && (
        <p className="txt-alta pequeno" role="alert">
          {erro}
        </p>
      )}
      <div className="acoes">
        <button type="submit" className="btn primario" disabled={enviando}>
          {enviando && <Faixas />}
          Salvar
        </button>
        {!inicial && (
          <button type="button" className="btn" disabled={enviando} onClick={(e) => e.currentTarget.form?.reportValidity() && void salvar(true)}>
            Salvar e lançar outro
          </button>
        )}
        <button type="button" className="btn" onClick={aoCancelar}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
