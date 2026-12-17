/**
 * Animações ao rolar, para todas as páginas:
 *  - "revelar": cartões, KPIs, tabelas, linhas de tabela e minigráficos sobem e ganham opacidade quando entram na tela;
 *  - "encher": as barras de participação (placa, motorista, rota, cliente...) se preenchem da esquerda para a direita.
 * Elementos que entram juntos animam em cascata. Novos elementos são encontrados sozinhos, então troca de página
 * ou dados recarregados também animam. Quem pede menos movimento no sistema não vê animação.
 *
 * Se algo falhar, o pior caso é o elemento aparecer sem animação: sem as classes abaixo ele já é visível.
 */
interface Efeito {
  seletor: string;
  inicio: string; // classe aplicada assim que o elemento aparece no DOM (estado escondido)
  fim: string; // classe aplicada quando ele entra na tela
  passoMs: number; // atraso entre elementos que entram juntos
  atrasoBaseMs: number;
  atrasoMaxMs: number;
}

const EFEITOS: Efeito[] = [
  {
    seletor: [
      ".cabecalho",
      ".kpi",
      ".avisos > *",
      ".cartao",
      ".conteudo .tabela-envolve:not(.cartao .tabela-envolve)",
      ".boas-vindas",
      ".zona",
      ".vazio",
      ".resultado",
      ".categoria",
      ".mini",
    ].join(","),
    inicio: "revelar",
    fim: "revelado",
    passoMs: 50,
    atrasoBaseMs: 0,
    atrasoMaxMs: 250,
  },
  { seletor: ".tabela tbody tr", inicio: "revelar-linha", fim: "revelado", passoMs: 20, atrasoBaseMs: 40, atrasoMaxMs: 240 },
  // Observa o trilho, não o preenchimento: recortado (clip-path), o preenchimento conta como fora da tela.
  { seletor: ".barra", inicio: "encher", fim: "cheia", passoMs: 60, atrasoBaseMs: 250, atrasoMaxMs: 900 },
];

export function iniciarRevelacao(raiz: HTMLElement) {
  if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const vistos = new WeakSet<Element>();
  const efeitoDe = new WeakMap<Element, Efeito>();
  const io = new IntersectionObserver(
    (entradas) => {
      const contagem = new Map<Efeito, number>();
      for (const e of entradas) {
        if (!e.isIntersecting) continue;
        const el = e.target as HTMLElement;
        const ef = efeitoDe.get(el)!;
        const i = contagem.get(ef) ?? 0;
        contagem.set(ef, i + 1);
        el.style.setProperty("--atraso", `${Math.min(ef.atrasoBaseMs + i * ef.passoMs, ef.atrasoMaxMs)}ms`);
        el.classList.add(ef.fim);
        io.unobserve(el);
      }
    },
    // Dispara um pouco antes de o elemento entrar na tela: rolando rápido, ele já está visível quando chega.
    { rootMargin: "0px 0px 120px 0px", threshold: 0 },
  );

  const varrer = () => {
    for (const ef of EFEITOS) {
      raiz.querySelectorAll(ef.seletor).forEach((el) => {
        if (vistos.has(el)) return;
        vistos.add(el);
        efeitoDe.set(el, ef);
        el.classList.add(ef.inicio);
        io.observe(el);
      });
    }
  };

  let agendado = false;
  new MutationObserver(() => {
    if (agendado) return;
    agendado = true;
    setTimeout(() => {
      // setTimeout, não requestAnimationFrame: este para em abas em segundo plano
      agendado = false;
      varrer();
    }, 16);
  }).observe(raiz, { childList: true, subtree: true });
  varrer();
}
