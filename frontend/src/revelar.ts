/**
 * Animação de entrada ao rolar, para todas as páginas: cartões, KPIs, tabelas e minigráficos aparecem
 * (sobem e ganham opacidade) quando entram na tela. Novos elementos são encontrados sozinhos, então troca
 * de página ou dados recarregados também animam. Quem pede menos movimento no sistema não vê animação.
 *
 * Se algo falhar, o pior caso é o elemento aparecer sem animação: sem a classe "revelar" ele já é visível.
 */
const SELETOR = [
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
].join(",");

const PASSO_MS = 60; // atraso entre elementos que aparecem juntos
const ATRASO_MAX_MS = 360;

export function iniciarRevelacao(raiz: HTMLElement) {
  if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const vistos = new WeakSet<Element>();
  const io = new IntersectionObserver(
    (entradas) => {
      let i = 0;
      for (const e of entradas) {
        if (!e.isIntersecting) continue;
        const el = e.target as HTMLElement;
        el.style.setProperty("--atraso", `${Math.min(i++ * PASSO_MS, ATRASO_MAX_MS)}ms`);
        el.classList.add("revelado");
        io.unobserve(el);
      }
    },
    { rootMargin: "0px 0px -32px 0px", threshold: 0.04 },
  );

  const varrer = () => {
    raiz.querySelectorAll(SELETOR).forEach((el) => {
      if (vistos.has(el)) return;
      vistos.add(el);
      el.classList.add("revelar");
      io.observe(el);
    });
  };

  let agendado = false;
  new MutationObserver(() => {
    if (agendado) return;
    agendado = true;
    setTimeout(() => {   // setTimeout, não requestAnimationFrame: este para em abas em segundo plano
      agendado = false;
      varrer();
    }, 16);
  }).observe(raiz, { childList: true, subtree: true });
  varrer();
}
