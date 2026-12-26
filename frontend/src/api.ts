export interface Filtros {
  inicio?: string;
  fim?: string;
  placa?: string;
  motorista?: string;
  tomador?: string;
  rota?: string;
  uf_origem?: string;
  uf_destino?: string;
  emitente?: string;
}

export type Dimensao = "placa" | "motorista" | "rota" | "tomador" | "uf_destino" | "uf_origem" | "emitente" | "dia" | "mes" | "viagem";

export interface Resumo {
  faturamento: number;
  ctes: number;
  viagens: number;
  peso_kg: number;
  icms: number;
  valor_carga: number;
  placas: number;
  motoristas: number;
  clientes: number;
  ticket_medio_cte: number;
  media_por_viagem: number;
  frete_por_tonelada: number;
  periodo: { inicio: string | null; fim: string | null };
  sem_viagem: { ctes: number; faturamento: number };
  sem_mdfe: { ctes: number; faturamento: number };
  atribuido_manual: { ctes: number; faturamento: number };
  por_romaneio: { ctes: number; faturamento: number; viagens: number };
  sem_placa: { ctes: number; faturamento: number };
  placa_pelo_cte: { ctes: number; faturamento: number };
  fora_do_faturamento: { situacao: string; ctes: number; valor: number }[];
}

export interface Grupo {
  chave: string;
  rotulo: string;
  faturamento: number;
  ctes: number;
  viagens: number;
  peso_kg: number;
  ticket_medio: number;
  media_por_viagem: number | null;
  participacao: number;
  primeira: string | null;
  ultima: string | null;
}

/** Grupo com o gasto em abastecimentos (só placa, motorista, mês e dia). */
export interface GrupoGasto extends Grupo {
  gasto: number;
  km: number;
  custo_km: number | null;
  descricao: string | null; // do cadastro da placa
}

export type TabelaComparativo = { tem_gasto: true; linhas: GrupoGasto[] } | { tem_gasto: false; linhas: Grupo[] };

/** Cards e gráficos da tela Resumos. Sem gasto a comparar (filtro de cliente, rota...), `gasto` vem null. */
export interface Comparativo {
  tem_gasto: boolean;
  escala: "dia" | "mes";
  resumo: Pick<Resumo, "faturamento" | "ctes" | "viagens" | "peso_kg" | "ticket_medio_cte" | "media_por_viagem" | "frete_por_tonelada" | "periodo">;
  gasto: {
    total: number;
    abastecimentos: number;
    km: number;
    media: number | null;
    custo_km: number | null; // só o diesel do motor
    tipos: { combustivel: Combustivel; valor: number }[];
  } | null;
  serie: { periodo: string; faturamento: number; ctes: number; gasto: number | null }[];
  meses: Comparativo["serie"]; // a série por mês, em qualquer escala
  placas: { chave: string; rotulo: string; descricao: string | null; faturamento: number; gasto: number | null }[];
}

export interface PontoSerie {
  faturamento: number;
  ctes: number;
  viagens: number;
  peso_kg: number;
}

export interface Serie {
  escala: "dia" | "mes";
  periodos: string[];
  grupos: { chave: string; rotulo: string; outros?: number; faturamento: number; ctes: number; viagens: number; peso_kg: number; valores: PontoSerie[] }[];
}

export interface Viagem {
  ref: string; // "M<id>" (MDF-e), "R<romaneio>" ou "V<id>" (criada à mão)
  tipo: "mdfe" | "romaneio" | "manual";
  romaneio: string | null;
  id: number | null;
  chave: string | null;
  numero: string | null;
  serie: string | null;
  emissao: string | null;
  inicio_viagem: string | null;
  placa: string | null;
  placa_xml: string | null;
  atribuicao_manual: boolean; // placa e/ou motorista escolhidos à mão (tela da viagem)
  reboques: string[]; // os que valem (atribuídos à mão, senão os do MDF-e)
  reboques_xml: string[];
  motorista_nome: string | null;
  motorista_cpf: string | null;
  condutores: { nome: string | null; cpf: string | null }[];
  rota: string;
  uf_inicio: string | null;
  uf_fim: string | null;
  ufs_percurso: string[];
  municipios_carregamento: string[];
  municipios_descarga: string[];
  faturamento: number;
  ctes: number;
  ctes_declarados: number | null;
  peso_kg: number;
  valor_carga: number;
  situacao: string;
  encerrado: boolean | null;
  emitente_nome: string | null;
  arquivo_nome: string | null;
  consumo: ConsumoViagem | null;
  // só nas criadas à mão
  frete?: number | null; // informado; o faturamento continua sendo a soma dos CT-e
  observacao?: string | null;
  mun_inicio?: string;
  mun_fim?: string;
}

export interface ViagemEntrada {
  data: string;
  mun_inicio: string;
  uf_inicio: string;
  mun_fim: string;
  uf_fim: string;
  frete: number | null;
  observacao: string | null;
  veiculo_id: number | null;
  reboque_ids: number[];
  motorista_id: number | null;
}

export interface ConsumoViagem {
  /** Pela média do caminhão no mês da saída. calculada: com os km, tem litros e custo; sem_km: só a média. */
  situacao: "calculada" | "sem_km" | "sem_media";
  mes: string | null;
  km_saida: number | null;
  km_chegada: number | null;
  km: number | null;
  media: number | null;
  litros: number | null;
  custo: number | null;
  custo_km: number | null;
  custo_faturamento: number | null; // fração
}

export type Combustivel = "diesel_s10" | "diesel_s500" | "arla" | "refrigeracao";

export interface AbastecimentoEntrada {
  veiculo_id: number;
  motorista_id: number | null;
  data: string;
  km: number | null;
  combustivel: Combustivel;
  litros: number;
  preco_litro: number;
  posto: string | null;
  cidade: string | null;
  uf: string | null;
  documento: string | null;
  observacao: string | null;
}

export interface Abastecimento extends AbastecimentoEntrada {
  id: number;
  placa: string;
  motorista_nome: string | null;
  valor_total: number; // litros × preço, calculado pelo servidor
  alertas: string[];
}

export interface TotaisConsumo {
  abastecimentos: number;
  litros: number; // diesel do motor
  valor: number;
  preco_medio: number | null;
  outros_valor: number; // Arla e refrigeração
  km: number; // do primeiro ao último km de cada placa no período
  media: number | null;
  custo_km: number | null;
  placas_sem_media: number; // sem dois km diferentes no período: fora da média
  a_conferir: number; // placas com km fora de ordem ou média impossível
}

export interface ListaAbastecimentos {
  total: number;
  itens: Abastecimento[];
  resumo: TotaisConsumo & { com_alerta: number };
  por_mes: (TotaisConsumo & { mes: string; placas: (TotaisConsumo & { placa: string })[] })[];
  por_placa: (TotaisConsumo & { placa: string; descricao: string | null })[];
  ultimos: Record<string, { km: number; data: string } | undefined>; // por id do veículo
  opcoes: { placas: string[]; motoristas: { chave: string; nome: string }[]; postos: string[]; periodo: { inicio: string | null; fim: string | null } };
}

export interface Cte {
  id: number;
  chave: string;
  numero: string | null;
  serie: string | null;
  emissao: string | null;
  tipo_cte: string | null;
  cfop: string | null;
  emitente_nome: string | null;
  remetente_nome: string | null;
  destinatario_nome: string | null;
  tomador_nome: string | null;
  tomador_doc: string | null;
  rota: string | null;
  valor_prestacao: number;
  valor_icms: number;
  valor_carga: number;
  peso_kg: number | null;
  produto: string | null;
  componentes: Record<string, string>;
  chaves_nfe: string[];
  placa: string | null;
  motorista_nome: string | null;
  mdfe_id: number | null;
  situacao: string;
  origem_veiculo: "manual" | "mdfe" | "cte" | null;
  placa_xml: string | null;
  motorista_nome_xml: string | null;
  fonte_veiculo_xml: "rodo" | "obscont" | "xobs" | null;
  romaneio: string | null;
  viagem_chave: string | null;
  viagem_nome?: string | null; // na lista de CT-e: em que viagem ele está
  colocado_a_mao?: boolean; // no detalhe da viagem: dá para tirar
  arquivo_nome: string;
}

export interface ViagemDetalhe extends Viagem {
  lista_ctes: Cte[];
  ctes_nao_importados: string[];
  atribuicao: Atribuicao | null;
  /** O que os XMLs informam, sem a atribuição manual. */
  xml: { placa: string | null; motorista_nome: string | null; motorista_cpf: string | null };
}

export interface Motorista {
  id: number;
  nome: string;
  cpf: string | null;
  chave: string; // valor do filtro de motorista
  ativo: boolean;
  viagens: number; // pelos documentos ou à mão
  viagens_manuais: number; // só as atribuídas à mão (impedem excluir)
}

export interface Veiculo {
  id: number;
  placa: string;
  tipo: "tracao" | "reboque";
  descricao: string | null;
  capacidade_tanque: number | null; // litros
  ativo: boolean;
  viagens: number; // pelos documentos ou à mão
  viagens_manuais: number;
}

export interface Atribuicao {
  veiculo: Veiculo | null; // tração
  reboques: Veiculo[];
  motorista: Motorista | null;
  observacao: string | null;
  atualizado_em: string | null;
}

export type MotoristaEntrada = { nome: string; cpf: string | null; ativo: boolean };
export type VeiculoEntrada = { placa: string; tipo: Veiculo["tipo"]; descricao: string | null; capacidade_tanque?: number | null; ativo: boolean };
export type AtribuicaoEntrada = { veiculo_id: number | null; reboque_ids: number[]; motorista_id: number | null; observacao: string | null };

export interface Importacao {
  id: number;
  criado_em: string | null;
  arquivos: number;
  ctes: number;
  mdfes: number;
  eventos: number;
  ignorados: number;
  erros: number;
  mensagens: string[];
  chaves_cte?: string[]; // só na resposta do envio: os CT-e que vieram nele, novos ou repetidos
}

export interface Opcoes {
  placas: string[];
  motoristas: { chave: string; nome: string }[];
  tomadores: { chave: string; nome: string }[];
  rotas: string[];
  rotas_manuais?: string[]; // das viagens criadas à mão
  ufs_origem: string[];
  ufs_destino: string[];
  emitentes: { chave: string; nome: string }[];
  periodo: { inicio: string | null; fim: string | null };
}

export interface Pagina<T> {
  total: number;
  faturamento: number;
  itens: T[];
}

type Params = Record<string, string | number | boolean | undefined | null>;

export const EVENTO_SESSAO_TERMINOU = "trecho:sessao-terminou";

export interface Usuario {
  id: number;
  nome: string;
  email: string;
}

async function buscar(url: string, init?: RequestInit): Promise<Response> {
  let r: Response;
  try {
    r = await fetch(url, init);
  } catch {
    throw new Error("Não foi possível falar com o servidor. Verifique se o backend está rodando e tente de novo.");
  }
  // sessão vencida ou encerrada em outra aba: o App volta para a tela de entrada
  if (r.status === 401 && !url.startsWith("/api/auth/")) window.dispatchEvent(new Event(EVENTO_SESSAO_TERMINOU));
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try {
      const corpo = await r.json();
      if (corpo?.detail) msg = typeof corpo.detail === "string" ? corpo.detail : JSON.stringify(corpo.detail);
    } catch {
      /* sem JSON */
    }
    throw new Error(msg);
  }
  return r;
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  return (await buscar(url, init)).json() as Promise<T>;
}

/** Baixa um arquivo pela API. Diferente de um link direto, mostra a mensagem do servidor quando dá erro. */
export async function baixar(url: string): Promise<void> {
  const r = await buscar(url);
  const nome = /filename="?([^";]+)"?/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? "arquivo";
  const href = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = href;
  a.download = nome;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}

export function qs(params: Params): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

const corpoJson = (method: string, corpo: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(corpo),
});

export const api = {
  opcoes: () => req<Opcoes>("/api/opcoes"),
  resumo: (f: Filtros) => req<Resumo>(`/api/resumo${qs({ ...f })}`),
  agrupado: (d: Dimensao, f: Filtros, extra: Params = {}) => req<Grupo[]>(`/api/agrupado/${d}${qs({ ...f, ...extra })}`),
  serie: (d: Dimensao, escala: "dia" | "mes", f: Filtros, top = 8) => req<Serie>(`/api/serie/${d}${qs({ ...f, escala, top })}`),
  comparativo: (f: Filtros, escala?: "dia" | "mes") => req<Comparativo>(`/api/comparativo${qs({ ...f, escala })}`),
  comparativoPor: (d: Dimensao, f: Filtros) => req<TabelaComparativo>(`/api/comparativo/${d}${qs({ ...f })}`),
  viagens: (f: Filtros, extra: Params = {}) => req<Pagina<Viagem> & { frete_sem_cte: number }>(`/api/viagens${qs({ ...f, ...extra })}`),
  viagem: (ref: string) => req<ViagemDetalhe>(`/api/viagens/${encodeURIComponent(ref)}`),
  criarViagem: (v: ViagemEntrada) => req<{ ref: string }>("/api/viagens", corpoJson("POST", v)),
  editarViagem: (ref: string, v: ViagemEntrada) => req<{ ref: string }>(`/api/viagens/${encodeURIComponent(ref)}`, corpoJson("PUT", v)),
  excluirViagem: (ref: string) => req(`/api/viagens/${encodeURIComponent(ref)}`, { method: "DELETE" }),
  colocarCtes: (ref: string, chaves: string[]) =>
    req<{ colocados: number; ja_estavam: number }>(`/api/viagens/${encodeURIComponent(ref)}/ctes`, corpoJson("PUT", { chaves })),
  tirarCte: (ref: string, id: number) => req(`/api/viagens/${encodeURIComponent(ref)}/ctes/${id}`, { method: "DELETE" }),
  ctes: (f: Filtros, extra: Params = {}) => req<Pagina<Cte>>(`/api/ctes${qs({ ...f, ...extra })}`),
  importacoes: () => req<Importacao[]>("/api/importacoes"),
  excluirImportacao: (id: number) => req(`/api/importacoes/${id}`, { method: "DELETE" }),
  importar: (arquivos: File[]) => {
    const f = new FormData();
    arquivos.forEach((a) => f.append("arquivos", a));
    return req<Importacao>("/api/importacoes", { method: "POST", body: f });
  },
  exemplos: () => req<Importacao>("/api/exemplos", { method: "POST" }),
  limpar: () => req("/api/dados", { method: "DELETE" }),
  motoristas: () => req<Motorista[]>("/api/motoristas"),
  criarMotorista: (m: MotoristaEntrada) => req<Motorista>("/api/motoristas", corpoJson("POST", m)),
  editarMotorista: (id: number, m: MotoristaEntrada) => req<Motorista>(`/api/motoristas/${id}`, corpoJson("PUT", m)),
  excluirMotorista: (id: number) => req(`/api/motoristas/${id}`, { method: "DELETE" }),
  veiculos: () => req<Veiculo[]>("/api/veiculos"),
  criarVeiculo: (v: VeiculoEntrada) => req<Veiculo>("/api/veiculos", corpoJson("POST", v)),
  editarVeiculo: (id: number, v: VeiculoEntrada) => req<Veiculo>(`/api/veiculos/${id}`, corpoJson("PUT", v)),
  excluirVeiculo: (id: number) => req(`/api/veiculos/${id}`, { method: "DELETE" }),
  trazerDosDocumentos: () => req<{ motoristas: number; veiculos: number }>("/api/cadastros/trazer-dos-documentos", { method: "POST" }),
  atribuir: (ref: string, a: AtribuicaoEntrada) => req<Atribuicao>(`/api/viagens/${encodeURIComponent(ref)}/atribuicao`, corpoJson("PUT", a)),
  removerAtribuicao: (ref: string) => req(`/api/viagens/${encodeURIComponent(ref)}/atribuicao`, { method: "DELETE" }),
  abastecimentos: (f: Filtros, extra: Params = {}) => req<ListaAbastecimentos>(`/api/abastecimentos${qs({ ...f, ...extra })}`),
  criarAbastecimento: (a: AbastecimentoEntrada) => req<Abastecimento>("/api/abastecimentos", corpoJson("POST", a)),
  editarAbastecimento: (id: number, a: AbastecimentoEntrada) => req<Abastecimento>(`/api/abastecimentos/${id}`, corpoJson("PUT", a)),
  excluirAbastecimento: (id: number) => req(`/api/abastecimentos/${id}`, { method: "DELETE" }),
  informarKm: (ref: string, k: { km_saida: number; km_chegada: number | null }) => req(`/api/viagens/${encodeURIComponent(ref)}/km`, corpoJson("PUT", k)),
  removerKm: (ref: string) => req(`/api/viagens/${encodeURIComponent(ref)}/km`, { method: "DELETE" }),
  urlExcel: (f: Filtros) => `/api/relatorios/faturamento.xlsx${qs({ ...f })}`,
  urlXmlCte: (id: number) => `/api/ctes/${id}/xml`,
  urlXmlViagem: (ref: string) => `/api/viagens/${encodeURIComponent(ref)}/xml.zip`,
};

const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const moedaCurta = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
const numero = new Intl.NumberFormat("pt-BR");
const media = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const preco = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: 2, maximumFractionDigits: 3 });
const pct = new Intl.NumberFormat("pt-BR", { style: "percent", maximumFractionDigits: 1 });
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

export const fmt = {
  moeda: (v: number | null | undefined) => (v == null ? "—" : moeda.format(v)),
  moedaCurta: (v: number | null | undefined) => (v == null ? "—" : moedaCurta.format(v)),
  numero: (v: number | null | undefined) => (v == null ? "—" : numero.format(v)),
  media: (v: number | null | undefined) => (v == null ? "—" : media.format(v)),
  preco: (v: number | null | undefined) => (v == null ? "—" : preco.format(v)),
  litros: (v: number | null | undefined) => (v == null ? "—" : `${numero.format(Math.round(v * 100) / 100)} L`),
  km: (v: number | null | undefined) => (v == null ? "—" : `${numero.format(v)} km`),
  pct: (v: number | null | undefined) => (v == null ? "—" : pct.format(v)),
  kg: (v: number | null | undefined) => (v == null ? "—" : `${numero.format(Math.round(v))} kg`),
  ton: (v: number | null | undefined) => (v == null ? "—" : `${numero.format(Math.round(v / 100) / 10)} t`),
  data: (v: string | null | undefined) => (v ? v.slice(0, 10).split("-").reverse().join("/") : "—"),
  dataHora: (v: string | null | undefined) => (v ? new Date(v).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—"),
  mes: (v: string) => {
    const [a, m] = v.split("-");
    return `${MESES[Number(m) - 1]}/${a}`;
  },
  cpf: (v: string | null | undefined) => (v && v.length === 11 ? `${v.slice(0, 3)}.${v.slice(3, 6)}.${v.slice(6, 9)}-${v.slice(9)}` : (v ?? "—")),
  chave: (v: string | null | undefined) => (v ? v.replace(/(.{4})/g, "$1 ").trim() : "—"),
};

export const SITUACAO: Record<string, string> = {
  valido: "Válido",
  cancelado: "Cancelado",
  substituido: "Substituído",
  anulado: "Anulado",
  anulacao: "CT-e de anulação",
  nao_autorizado: "Sem autorização",
  autorizado: "Autorizado",
};

export const DIMENSAO: Record<Dimensao, string> = {
  placa: "Placa",
  motorista: "Motorista",
  rota: "Rota",
  tomador: "Cliente (tomador)",
  uf_destino: "UF de destino",
  uf_origem: "UF de origem",
  emitente: "Filial emitente",
  dia: "Dia",
  mes: "Mês",
  viagem: "Viagem (MDF-e / romaneio / manual)",
};

export const TIPO_VEICULO: Record<Veiculo["tipo"], string> = { tracao: "Tração (cavalo/caminhão)", reboque: "Reboque/semirreboque" };

export const COMBUSTIVEL: Record<Combustivel, string> = {
  diesel_s10: "Diesel S10",
  diesel_s500: "Diesel S500",
  arla: "Arla 32",
  refrigeracao: "Diesel do aparelho de refrigeração",
};

export const FONTE_CTE: Record<string, string> = {
  rodo: "campos de veículo/motorista do CT-e (leiaute 3.00)",
  obscont: "campo de observação do CT-e",
  xobs: "texto de observação do CT-e",
};

// ---------- entrada ----------

const JSON_POST = (corpo: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(corpo),
});

export const entrar = (email: string, senha: string, lembrar: boolean) =>
  req<Usuario>("/api/auth/entrar", JSON_POST({ email, senha, lembrar }));

/** Quem está conectado, ou null se ninguém. Outros erros (servidor fora do ar) sobem. */
export async function quemEstaConectado(): Promise<Usuario | null> {
  let r: Response;
  try {
    r = await fetch("/api/auth/eu");
  } catch {
    throw new Error("Não foi possível falar com o servidor. Verifique se o backend está rodando e tente de novo.");
  }
  if (r.status === 401) return null;
  if (!r.ok) throw new Error(`Erro ${r.status}`);
  return r.json() as Promise<Usuario>;
}

export const sair = () => req<{ ok: boolean }>("/api/auth/sair", { method: "POST" });
