export type Severidade = "alta" | "media" | "baixa";
export type Categoria = "duplicidade" | "documento" | "conciliacao";

export interface Resumo {
  documentos: number;
  por_tipo: Record<string, number>;
  valor_por_tipo: Record<string, number>;
  registros: number;
  importacoes: number;
  inconsistencias: number;
  por_severidade: Partial<Record<Severidade, number>>;
  por_categoria: Partial<Record<Categoria, number>>;
  por_codigo: { codigo: string; titulo: string; severidade: Severidade; total: number }[];
}

export interface Documento {
  id: number;
  tipo: "NFe" | "CTe";
  chave: string;
  numero: string | null;
  serie: string | null;
  data_emissao: string | null;
  emitente_cnpj: string | null;
  emitente_nome: string | null;
  destinatario_cnpj: string | null;
  destinatario_nome: string | null;
  cfop: string | null;
  valor_total: number | null;
  valor_itens: number | null;
  valor_icms: number | null;
  placa: string | null;
  peso_kg: number | null;
  municipio_origem: string | null;
  municipio_destino: string | null;
  status_sefaz: string | null;
  protocolo: string | null;
  chaves_referenciadas: string[];
  arquivo_nome: string;
  inconsistencias: number;
}

export interface Registro {
  id: number;
  planilha: string;
  aba: string | null;
  linha: number;
  chave: string | null;
  numero: string | null;
  serie: string | null;
  data: string | null;
  emitente_cnpj: string | null;
  valor: number | null;
  placa: string | null;
  peso_kg: number | null;
  dados_originais: Record<string, unknown>;
  inconsistencias: number;
}

export interface Inconsistencia {
  id: number;
  codigo: string;
  categoria: Categoria;
  severidade: Severidade;
  titulo: string;
  acao_sugerida: string;
  descricao: string;
  valor_documento: string | null;
  valor_registro: string | null;
  documento: { id: number; tipo: string; numero: string | null; serie: string | null; chave: string; emitente_nome: string | null; arquivo_nome: string } | null;
  registro: { id: number; planilha: string; aba: string | null; linha: number } | null;
}

export interface DocumentoDetalhe extends Documento {
  lista_inconsistencias: Inconsistencia[];
  registros_vinculados: Registro[];
}

export interface Importacao {
  id: number;
  tipo: "xml" | "planilha";
  criado_em: string | null;
  arquivos: number;
  importados: number;
  ignorados: number;
  erros: number;
  mensagens: string[];
  nome_planilha: string | null;
}

export interface CatalogoItem {
  codigo: string;
  categoria: Categoria;
  severidade: Severidade;
  titulo: string;
  acao_sugerida: string;
}

export interface Pagina<T> {
  total: number;
  itens: T[];
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try {
      const corpo = await r.json();
      if (corpo?.detail) msg = typeof corpo.detail === "string" ? corpo.detail : JSON.stringify(corpo.detail);
    } catch {
      /* resposta sem JSON */
    }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const api = {
  resumo: () => req<Resumo>("/api/resumo"),
  catalogo: () => req<CatalogoItem[]>("/api/catalogo"),
  importacoes: () => req<Importacao[]>("/api/importacoes"),
  excluirImportacao: (id: number) => req(`/api/importacoes/${id}`, { method: "DELETE" }),
  documentos: (p: Record<string, string | number | boolean | undefined>) => req<Pagina<Documento>>(`/api/documentos${qs(p)}`),
  documento: (id: number) => req<DocumentoDetalhe>(`/api/documentos/${id}`),
  registros: (p: Record<string, string | number | boolean | undefined>) => req<Pagina<Registro>>(`/api/registros${qs(p)}`),
  inconsistencias: (p: Record<string, string | number | undefined>) => req<Pagina<Inconsistencia>>(`/api/inconsistencias${qs(p)}`),
  enviarXml: (arquivos: File[]) => {
    const f = new FormData();
    arquivos.forEach((a) => f.append("arquivos", a));
    return req<{ importacao: Importacao; inconsistencias: number }>("/api/importacoes/xml", { method: "POST", body: f });
  },
  enviarPlanilha: (arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return req<{ importacao: Importacao; inconsistencias: number }>("/api/importacoes/planilha", { method: "POST", body: f });
  },
  exemplos: () => req("/api/exemplos", { method: "POST" }),
  limpar: () => req("/api/dados", { method: "DELETE" }),
};

const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const numero = new Intl.NumberFormat("pt-BR");

export const fmt = {
  moeda: (v: number | null | undefined) => (v == null ? "—" : moeda.format(v)),
  numero: (v: number | null | undefined) => (v == null ? "—" : numero.format(v)),
  data: (v: string | null | undefined) => (v ? v.slice(0, 10).split("-").reverse().join("/") : "—"),
  dataHora: (v: string | null | undefined) => (v ? new Date(v.replace(" ", "T")).toLocaleString("pt-BR") : "—"),
  cnpj: (v: string | null | undefined) => {
    if (!v) return "—";
    if (v.length === 14) return `${v.slice(0, 2)}.${v.slice(2, 5)}.${v.slice(5, 8)}/${v.slice(8, 12)}-${v.slice(12)}`;
    if (v.length === 11) return `${v.slice(0, 3)}.${v.slice(3, 6)}.${v.slice(6, 9)}-${v.slice(9)}`;
    return v;
  },
  chave: (v: string | null | undefined) => (v ? v.replace(/(.{4})/g, "$1 ").trim() : "—"),
};

export const SEVERIDADE: Record<Severidade, string> = { alta: "Alta", media: "Média", baixa: "Baixa" };
export const CATEGORIA: Record<Categoria, string> = { duplicidade: "Duplicidade", documento: "Documento", conciliacao: "Conciliação" };
