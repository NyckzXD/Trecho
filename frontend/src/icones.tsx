/** Ícones de linha (16×16, cor do texto), decorativos: quem lê a tela ouve só o texto ao lado. */

const props = {
  width: "1.0667rem", // 16px na fonte-base de 15px; acompanha a escala da interface
  height: "1.0667rem",
  viewBox: "0 0 16 16",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.4,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
  focusable: false,
  className: "icone",
};

export function IconePessoa() {
  return (
    <svg {...props}>
      <circle cx="8" cy="5.2" r="2.7" />
      <path d="M2.8 14c.5-2.8 2.6-4.4 5.2-4.4s4.7 1.6 5.2 4.4" />
    </svg>
  );
}

/** Caminhão / cavalo mecânico (veículo de tração). */
export function IconeCaminhao() {
  return (
    <svg {...props}>
      <path d="M1.5 11.5V4.5h7.5v7" />
      <path d="M9 6.5h2.8l2.7 2.8v2.2H13" />
      <path d="M5.4 11.5h4.1" />
      <path d="M1.5 11.5h1" />
      <circle cx="4" cy="11.8" r="1.4" />
      <circle cx="11.5" cy="11.8" r="1.4" />
    </svg>
  );
}

/** Carreta / semirreboque: baú sem cabine, pé de apoio na frente e eixos atrás. */
export function IconeCarreta() {
  return (
    <svg {...props}>
      <path d="M1 5.5h14v5h-14z" />
      <path d="M2.8 10.5v2.6" />
      <path d="M2 13.1h1.6" />
      <circle cx="10.4" cy="12" r="1.3" />
      <circle cx="13.2" cy="12" r="1.3" />
    </svg>
  );
}

/** Ícone do veículo pelo tipo do cadastro. */
export function IconeVeiculo({ tipo }: { tipo: "tracao" | "reboque" }) {
  return tipo === "reboque" ? <IconeCarreta /> : <IconeCaminhao />;
}
