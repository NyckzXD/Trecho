import { useId, useState, type FormEvent } from "react";
import { api, TIPO_VEICULO, type Motorista, type Veiculo } from "../api";
import { Faixas } from "../Carregamento";

/** Só letras e números, em maiúsculas, até 7 caracteres (ABC1234 ou ABC1D23). */
export const digitarPlaca = (texto: string) => texto.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 7);

/** CPF com a máscara 000.000.000-00 enquanto digita. */
export function digitarCpf(texto: string) {
  const d = texto.replace(/\D/g, "").slice(0, 11);
  return d.replace(/^(\d{3})(\d)/, "$1.$2").replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3").replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
}

function useEnvio<T>(salvar: () => Promise<T>, aoSalvar: (r: T) => void) {
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setErro(null);
    setEnviando(true);
    try {
      aoSalvar(await salvar());
    } catch (err) {
      setErro((err as Error).message);
    } finally {
      setEnviando(false);
    }
  };
  return { erro, enviando, enviar };
}

interface PropsForm<T> {
  inicial?: T | null;
  aoSalvar: (r: T) => void;
  aoCancelar: () => void;
  /** Versão curta, dentro de outro formulário (detalhe da viagem): sem o campo "ativo". */
  compacto?: boolean;
  /** Tipo de placa já decidido por quem abriu (só no FormVeiculo compacto). */
  tipoFixo?: Veiculo["tipo"];
}

export function FormMotorista({ inicial, aoSalvar, aoCancelar, compacto }: PropsForm<Motorista>) {
  const id = useId();
  const [nome, setNome] = useState(inicial?.nome ?? "");
  const [cpf, setCpf] = useState(digitarCpf(inicial?.cpf ?? ""));
  const [ativo, setAtivo] = useState(inicial?.ativo ?? true);
  const dados = { nome, cpf: cpf || null, ativo };
  const { erro, enviando, enviar } = useEnvio(
    () => (inicial ? api.editarMotorista(inicial.id, dados) : api.criarMotorista(dados)),
    aoSalvar,
  );
  return (
    <form className={`formulario ${compacto ? "compacto" : ""}`} onSubmit={enviar} aria-label={inicial ? "Editar motorista" : "Novo motorista"}>
      <label className="campo" htmlFor={`${id}-nome`}>
        Nome
        <input id={`${id}-nome`} type="text" value={nome} onChange={(e) => setNome(e.target.value)} required maxLength={255} autoComplete="off" autoFocus data-autofocus />
      </label>
      <label className="campo" htmlFor={`${id}-cpf`}>
        CPF <span className="mudo">(opcional, mas une o motorista aos documentos que trazem só o nome)</span>
        <input
          id={`${id}-cpf`}
          type="text"
          inputMode="numeric"
          placeholder="000.000.000-00"
          value={cpf}
          onChange={(e) => setCpf(digitarCpf(e.target.value))}
          autoComplete="off"
        />
      </label>
      {!compacto && inicial && (
        <label className="check">
          <input type="checkbox" checked={ativo} onChange={(e) => setAtivo(e.target.checked)} /> Ativo (aparece para atribuir nas viagens)
        </label>
      )}
      {erro && (
        <p className="txt-alta pequeno" role="alert">
          {erro}
        </p>
      )}
      <div className="acoes">
        <button type="submit" className="btn primario" disabled={enviando}>
          {enviando && <Faixas />}
          {enviando ? "Salvando…" : inicial ? "Salvar" : "Cadastrar motorista"}
        </button>
        <button type="button" className="btn" onClick={aoCancelar}>
          Cancelar
        </button>
      </div>
    </form>
  );
}

export function FormVeiculo({ inicial, aoSalvar, aoCancelar, compacto, tipoFixo }: PropsForm<Veiculo>) {
  const id = useId();
  const [placa, setPlaca] = useState(inicial?.placa ?? "");
  const [tipo, setTipo] = useState<Veiculo["tipo"]>(inicial?.tipo ?? tipoFixo ?? "tracao");
  const [descricao, setDescricao] = useState(inicial?.descricao ?? "");
  const [tanque, setTanque] = useState(inicial?.capacidade_tanque?.toString() ?? "");
  const [ativo, setAtivo] = useState(inicial?.ativo ?? true);
  const dados = { placa, tipo, descricao: descricao || null, capacidade_tanque: tipo === "tracao" && tanque ? Number(tanque) : null, ativo };
  const { erro, enviando, enviar } = useEnvio(
    () => (inicial ? api.editarVeiculo(inicial.id, dados) : api.criarVeiculo(dados)),
    aoSalvar,
  );
  return (
    <form className={`formulario ${compacto ? "compacto" : ""}`} onSubmit={enviar} aria-label={inicial ? "Editar placa" : "Nova placa"}>
      <div className="formulario-linha">
        <label className="campo" htmlFor={`${id}-placa`}>
          Placa
          <input
            id={`${id}-placa`}
            className="mono"
            type="text"
            placeholder="ABC1D23"
            value={placa}
            onChange={(e) => setPlaca(digitarPlaca(e.target.value))}
            required
            pattern="[A-Z]{3}[0-9][A-Z0-9][0-9]{2}"
            title="Três letras e quatro caracteres: ABC1234 ou ABC1D23"
            autoComplete="off"
            autoFocus data-autofocus
          />
        </label>
        {!compacto && (
          <label className="campo" htmlFor={`${id}-tipo`}>
            Tipo
            <select id={`${id}-tipo`} value={tipo} onChange={(e) => setTipo(e.target.value as Veiculo["tipo"])}>
              {Object.entries(TIPO_VEICULO).map(([k, r]) => (
                <option key={k} value={k}>
                  {r}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <label className="campo" htmlFor={`${id}-desc`}>
        Descrição <span className="mudo">(opcional: modelo, frota…)</span>
        <input id={`${id}-desc`} type="text" value={descricao} onChange={(e) => setDescricao(e.target.value)} maxLength={120} autoComplete="off" />
      </label>
      {tipo === "tracao" && (
        <label className="campo" htmlFor={`${id}-tanque`}>
          Capacidade do tanque em litros <span className="mudo">(opcional: avisa quando um abastecimento não cabe)</span>
          <input
            id={`${id}-tanque`}
            type="text"
            inputMode="numeric"
            value={tanque}
            onChange={(e) => setTanque(e.target.value.replace(/\D/g, "").slice(0, 4))}
            autoComplete="off"
          />
        </label>
      )}
      {!compacto && inicial && (
        <label className="check">
          <input type="checkbox" checked={ativo} onChange={(e) => setAtivo(e.target.checked)} /> Ativa (aparece para atribuir nas viagens)
        </label>
      )}
      {erro && (
        <p className="txt-alta pequeno" role="alert">
          {erro}
        </p>
      )}
      <div className="acoes">
        <button type="submit" className="btn primario" disabled={enviando}>
          {enviando && <Faixas />}
          {enviando ? "Salvando…" : inicial ? "Salvar" : "Cadastrar placa"}
        </button>
        <button type="button" className="btn" onClick={aoCancelar}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
