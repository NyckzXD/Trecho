"""Gera os SVGs da marca Trecho. Uso: python gerar_marca.py <pasta-saida>"""
import sys, pathlib

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)

LARANJA = "#FF5A1F"
ASFALTO = "#14213A"
BRANCO = "#FFFFFF"

# Símbolo: três faixas de estrada inclinadas, cada vez mais curtas (origem -> trecho -> velocidade).
# Caixa: y 10..150 (140 de altura, igual à ascendente do lettering).
def simbolo(cor):
    return (
        f'<g fill="{cor}" transform="translate(0 150) skewX(-16)">'
        '<path d="M32 -140H62L62 0H32A32 32 0 0 1 0 -32V-108A32 32 0 0 1 32 -140Z"/>'
        '<rect x="76" y="-140" width="36" height="140" rx="5"/>'
        '<rect x="126" y="-140" width="20" height="140" rx="4"/>'
        '</g>'
    )
SIMB_W = 186  # largura útil do símbolo

# Lettering "trecho": traço 26, altura-x 100 (y 50..150), ascendente até y 10.
def lettering(cor, dx):
    s = f'stroke="{cor}" stroke-width="26" fill="none" stroke-linecap="butt" stroke-linejoin="miter"'
    return (
        f'<g transform="translate({dx} 0)" {s}>'
        # t
        '<path d="M2 63H54"/>'
        '<path d="M22 18V115A22 22 0 0 0 44 137H57"/>'
        # r
        '<path d="M81 150V50"/>'
        '<path d="M81 110C81 79 97 63 128 63"/>'
        # e
        '<path d="M214.3 123.8A37 37 0 1 1 223 100"/>'
        # barra preenchida, terminando exatamente no contorno externo do anel (raio 50)
        f'<path d="M151 89H234.78A50 50 0 0 1 234.78 111H151Z" fill="{cor}" stroke="none"/>'
        # c
        '<path d="M328.3 76.2A37 37 0 1 0 328.3 123.8"/>'
        # h
        '<path d="M363 150V10"/>'
        '<path d="M363 100A37 37 0 0 1 437 100V150"/>'
        # o
        '<circle cx="514" cy="100" r="37"/>'
        '</g>'
    )
LET_W = 564

def svg(w, h, corpo, vb=None, titulo="Trecho"):
    vb = vb or f"0 0 {w} {h}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" aria-label="{titulo}">'
            f'<title>{titulo}</title>{corpo}</svg>\n')

GAP = 34
HW = SIMB_W + GAP + LET_W

def horizontal(c_simb, c_txt, fundo=None):
    pad = 0 if not fundo else 60
    bg = f'<rect x="{-pad}" y="{-pad+10}" width="{HW+2*pad}" height="{140+2*pad}" rx="28" fill="{fundo}"/>' if fundo else ""
    vb = f"{-pad} {10-pad} {HW+2*pad} {140+2*pad}"
    return svg(0, 0, bg + simbolo(c_simb) + lettering(c_txt, SIMB_W + GAP), vb)

arquivos = {
    "logo.svg": horizontal(LARANJA, ASFALTO),
    "logo-negativo.svg": horizontal(LARANJA, BRANCO),
    "logo-branco.svg": horizontal(BRANCO, BRANCO),
    "logo-preto.svg": horizontal(ASFALTO, ASFALTO),
    "logo-faixa.svg": horizontal(BRANCO, BRANCO, LARANJA),
    "lettering.svg": svg(0, 0, lettering(ASFALTO, 0), f"0 10 {LET_W} 140"),
    # Favicon: versão simplificada (duas faixas mais grossas) para 16-32 px.
    "favicon.svg": svg(0, 0,
        f'<rect width="64" height="64" rx="14" fill="{LARANJA}"/>'
        '<g fill="#fff" transform="translate(14 51) skewX(-16)">'
        '<path d="M10 -38H22V0H10A10 10 0 0 1 0 -10V-28A10 10 0 0 1 10 -38Z"/>'
        '<rect x="27" y="-38" width="11" height="38" rx="1.5"/></g>',
        "0 0 64 64", "Trecho"),
    "simbolo.svg": svg(0, 0, simbolo(LARANJA), f"0 10 {SIMB_W} 140", "Trecho — símbolo"),
    # Ícone de app / favicon: símbolo branco centrado em quadrado laranja.
    "icone.svg": svg(0, 0,
        f'<rect width="256" height="256" rx="56" fill="{LARANJA}"/>'
        f'<g transform="translate({(256-SIMB_W*0.9)/2:.1f} {(256-140*0.9)/2 - 9:.1f}) scale(0.9)">{simbolo(BRANCO)}</g>',
        "0 0 256 256", "Trecho"),
}
for nome, conteudo in arquivos.items():
    (out / nome).write_text(conteudo, encoding="utf-8")
    print("gerado", nome)
