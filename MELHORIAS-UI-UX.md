# Melhorias de UI/UX — Trecho (frontend)

Revisão de `frontend/` com base nas [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) (Vercel) e em heurísticas de usabilidade para painéis de dados.
Data: 17/12/2026 · Branch: `Graph`

---

## Resumo

A base já está boa: foco visível global (`:focus-visible`), `prefers-reduced-motion` respeitado, `Intl.NumberFormat` para moeda/número, `tabular-nums` nas colunas numéricas, estados vazios, `aria-current` no menu, `aria-pressed` nos segmentos do gráfico e um gráfico principal navegável pelo teclado.

O que mais pesa hoje:

1. **Linhas de tabela clicáveis não funcionam pelo teclado.** É a principal forma de filtrar e abrir detalhes.
2. **O estado não fica na URL.** Página, filtros, aba e paginação se perdem ao recarregar; o botão Voltar sai do app; não dá para mandar um link de um filtro.
3. **A gaveta de detalhes não é um modal acessível**: não há foco inicial, foco preso nem retorno do foco; a página de trás continua rolando.
4. **Não há estado de carregamento.** Na primeira carga as telas ficam em branco e depois "pulam" quando os dados chegam.
5. **Os minigráficos só respondem ao mouse.** Clicar numa coluna para filtrar não tem alternativa pelo teclado.

---

## Prioridade alta

### 1. Linhas clicáveis inacessíveis pelo teclado
- `frontend/src/paginas/Ctes.tsx:130` - `<tr onClick>` sem `tabIndex`/`onKeyDown`; Tab não chega na linha
- `frontend/src/paginas/Viagens.tsx:144` - mesmo problema
- `frontend/src/paginas/TabelaGrupo.tsx:51` - mesmo problema (usado no Painel, Resumos e "Ver em tabela")

**Correção:** pôr um `<button>` (ou link) na primeira célula, que faz a ação, e manter o `onClick` da `<tr>` só como atalho de mouse. Outra opção é `tabIndex={0}` + `onKeyDown` (Enter/Espaço) na `<tr>`, mas o botão real é mais robusto para leitores de tela. Acrescentar um `aria-label` descritivo, por exemplo "Filtrar por placa ABC1D23".

### 2. Estado fora da URL
- `frontend/src/App.tsx:24-27` - `pagina`, `filtros` e `dimensao` estão em `useState`; F5 volta para "Visão geral" sem filtros
- `frontend/src/App.tsx:56` - navegação com `<button>`; Ctrl/Cmd+clique e "abrir em nova aba" não funcionam
- `frontend/src/paginas/Resumos.tsx:31` - aba ativa fora da URL
- `frontend/src/paginas/Ctes.tsx:76-79` / `Viagens.tsx:102-104` - situação, busca e página fora da URL

**Correção:** usar rotas por hash (`#/ctes?placa=ABC1D23&inicio=2026-11-01`) ou `react-router`, e trocar os itens do menu por `<a href>`. Filtros em `URLSearchParams`. O botão Voltar passa a desfazer um filtro, o que é o comportamento esperado depois de clicar numa linha para filtrar.

### 3. Gaveta (modal) sem gestão de foco
- `frontend/src/componentes.tsx:79-80` - o foco não vai para a gaveta ao abrir nem volta para a linha ao fechar; Tab sai da gaveta para a página de trás
- `frontend/src/componentes.tsx:80` - `role="dialog"` sem `aria-labelledby` apontando para o `<h2>`
- `frontend/src/styles.css:181-184` - falta `overscroll-behavior: contain` em `.gaveta-corpo`; o `body` continua rolando atrás
- `frontend/src/componentes.tsx:79` - o fundo fecha com clique, mas não tem rótulo; tudo bem, desde que exista o botão Fechar (já existe)

**Correção:** usar `<dialog>` nativo com `showModal()` (foco preso, Esc e `inert` no resto de graça), ou implementar: guardar `document.activeElement`, focar o botão Fechar ao abrir, prender o Tab e restaurar o foco ao fechar.

### 4. Sem indicador de carregamento
- `frontend/src/componentes.tsx:3-18` - `useCarregar` expõe `carregando`, mas Painel, Histórico e os blocos do Painel não usam
- `frontend/src/paginas/Painel.tsx:97` - os KPIs só aparecem quando `r` chega e empurram gráficos e tabelas para baixo (layout shift)
- `frontend/src/paginas/Historico.tsx:6` - tela vazia até a resposta chegar
- `frontend/src/styles.css:163` - a classe `.carregando` existe, mas não é usada

**Correção:** esqueletos (*skeletons*) com a mesma altura dos KPIs, das tabelas e do gráfico; texto "Carregando…" com `aria-live="polite"` para leitores de tela. Nas recargas por filtro, manter os dados antigos com opacidade reduzida, como os gráficos já fazem com `.recarregando`, também nas tabelas.

### 5. Minigráficos só com mouse
- `frontend/src/paginas/GradeSerie.tsx:58-70` - clicar numa coluna filtra o período, mas não existe `tabIndex` nem `onKeyDown`, e o SVG tem `role="img"` com `onClick`
- `frontend/src/paginas/GradeSerie.tsx:90` - `aria-live="polite"` no rodapé de **cada** minigráfico anuncia todo movimento do mouse; isso é barulhento demais para leitores de tela

**Correção:** reaproveitar o padrão do `GraficoTempo` (setas + Enter), ou aceitar que o filtro por período venha do gráfico principal e tirar o clique por coluna. Remover o `aria-live` do rodapé.

### 6. Upload sem proteção contra saída da página
- `frontend/src/paginas/Importar.tsx:15-36` - durante o envio em lotes, trocar de página no menu ou fechar a aba interrompe a importação sem aviso

**Correção:** registrar `beforeunload` enquanto `ocupado`, e desabilitar ou confirmar a troca de página no menu durante o envio.

---

## Prioridade média

### Acessibilidade
- `frontend/src/App.tsx:42` - falta o link "Pular para o conteúdo" antes da navegação lateral
- `frontend/src/App.tsx:30-35` - ao trocar de página, o foco fica no botão do menu; mover para o `<h1>` (`tabIndex={-1}`) para o leitor de tela anunciar a nova página
- `frontend/src/paginas/Resumos.tsx:31-45` - `role="tablist"` incompleto: sem `aria-controls`, sem `role="tabpanel"`, sem navegação por setas e sem *roving tabindex*
- `frontend/src/paginas/Ctes.tsx:102` - chips de situação sem `aria-pressed` (os segmentos do gráfico têm)
- `frontend/src/paginas/TabelaGrupo.tsx:22` - `aria-sort` só tem "descending", e não dá para inverter a ordem; clicar de novo na coluna ativa deveria alternar
- `frontend/src/paginas/Historico.tsx:46` - `<th />` vazio; usar `<th><span className="sr">Ações</span></th>`
- `frontend/src/paginas/GraficoTempo.tsx:146-147` - SVG com `role="img"` + `tabIndex` + teclado; `role="img"` esconde a interatividade. Usar `role="group"` com `aria-roledescription="gráfico"` e `aria-describedby`
- `frontend/src/paginas/GraficoTempo.tsx:194` - a dica com `role="status"` anuncia a cada pixel de movimento; anunciar só na navegação por teclado
- `frontend/src/paginas/Painel.tsx:121` - o `.aviso` em `<div>` herda `cursor: pointer` de `styles.css:238`, mas não é clicável
- `frontend/src/filtros.tsx:159` - `title="Remover filtro"` não chega ao leitor de tela de forma confiável; usar `aria-label={\`Remover filtro ${NOMES[k]}\`}`
- `frontend/src/paginas/Importar.tsx:57` - o texto de progresso não está em região `aria-live`
- `frontend/src/componentes.tsx:41-56` - a paginação não anuncia a troca, e o foco fica no botão; depois de paginar, levar o foco para o topo da tabela

### Foco e camadas
- `frontend/src/styles.css:216` - a `.barra-filtros` fixa (`sticky; top: 0`) cobre o elemento focado ao navegar com Tab pela tabela; acrescentar `html { scroll-padding-top: <altura da barra>; }`
- `frontend/src/styles.css:84` - `.btn-icone` (Fechar) tem área de toque pequena (~26px); o mínimo recomendado é 40–44px

### Formulários e busca
- `frontend/src/paginas/Ctes.tsx:107-109` / `Viagens.tsx:120-122` - a busca só aplica com Enter, e não há botão nem aviso disso. Aplicar com *debounce* (300ms) ou acrescentar o botão "Buscar"
- `frontend/src/paginas/Ctes.tsx:108` / `Viagens.tsx:121` - acrescentar `autoComplete="off"`, `spellCheck={false}` e `name` aos campos de busca
- `frontend/src/filtros.tsx:80,84` - nada impede um "De" posterior a "Até"; validar ou usar `min`/`max` entre os dois campos
- `frontend/src/filtros.tsx:51-155` - nove controles numa linha; em telas médias isso quebra em várias linhas e a barra fixa ocupa muito espaço vertical. Considerar recolher filtros secundários (Rota, Destino, Filial) em "Mais filtros"

### Movimento
- `frontend/src/styles.css:317-318` - anima `width` e `clip-path` nas barras; prefira `transform: scaleX()` com `transform-origin: left`
- `frontend/src/styles.css:330` - `transition: x` na faixa de foco anima atributo de layout; use `transform: translateX()`
- `frontend/src/revelar.ts:40` + `App.tsx:64` - toda troca de filtro remonta a página (`key={versao}`) e refaz a cascata de entrada de cartões e até 50 linhas. Num painel usado o dia todo isso cansa e atrasa a leitura. Animar só na **primeira** entrada da página e, nas trocas de filtro, só transições sutis de valor
- `frontend/src/revelar.ts:40` - a cascata em linhas de tabela (até 600ms) atrasa a leitura de dados; considere tirar das tabelas

### Conteúdo e textos
- `frontend/src/paginas/Historico.tsx:62` - "1 mensagens": falta o singular
- `frontend/src/paginas/Viagens.tsx:92` - "CT-e listado(s)": pluralizar de verdade
- `frontend/src/paginas/Historico.tsx:58`, `Viagens.tsx:154`, `Painel.tsx:104,110,117,122` - contagens sem `fmt.numero` (sem separador de milhar a partir de 1.000)
- `frontend/src/componentes.tsx:33-35` - o erro não diz o que fazer; acrescentar "Tentar novamente" (`recarregar` já existe no hook) e traduzir erros de rede ("Não foi possível falar com o servidor. Verifique se o backend está rodando.")
- `frontend/src/paginas/Historico.tsx:9-17` - depois de excluir ou limpar não há confirmação de sucesso; mostrar uma mensagem do tipo "Importação excluída (123 CT-e removidos)"
- `frontend/src/paginas/Viagens.tsx:123` - nota explicativa longa ao lado da busca; mover para um ícone de ajuda ou para o rodapé, como no Painel
- `frontend/src/paginas/Painel.tsx:135` - a barra de filtros fica **depois** dos KPIs no Painel e **antes** do conteúdo nas outras páginas; padronizar a posição

### Locale
- `frontend/src/graficos.ts:36` - data `dd/mm` montada à mão; usar `Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" })`
- `frontend/src/filtros.tsx:4-6` - `iso()` manual; correto, mas vale centralizar com o `fmt` de `api.ts`
- Placas, chaves de acesso e CPFs: acrescentar `translate="no"` nas células `.mono` para o tradutor do navegador não alterá-los

---

## Prioridade baixa

### HTML base / tema
- `frontend/index.html:4-6` - faltam `<meta name="theme-color" content="#1f3a5f">`, favicon e `<meta name="description">`
- `frontend/src/styles.css:1` - declarar `color-scheme: light` no `:root`, para scrollbars e inputs nativos ficarem coerentes; se houver tema escuro no futuro, `light dark`
- `frontend/src/styles.css:46` - `height: 100vh` na lateral; `100dvh` evita corte em navegadores móveis
- Sem `touch-action: manipulation` em botões e linhas clicáveis (atraso de toque duplo em alguns dispositivos)
- Sem `-webkit-tap-highlight-color` definido

### Visual
- `frontend/src/styles.css:250` - `.tag-origem` em `0.68rem` (~10px) e `.mini-rodape` em `0.74rem` estão no limite da legibilidade; o mínimo sugerido é 12px
- `frontend/src/styles.css:82` - `.btn.perigo:hover` sem `:not(:disabled)`
- `frontend/src/styles.css:78` - `.btn:disabled` só com opacidade; confere contraste no botão primário desabilitado
- `frontend/src/styles.css:196-208` - não há ponto de quebra abaixo de ~480px: `.kpis` em 2 colunas aperta valores como "R$ 1.234.567,89"; ir para 1 coluna em telas estreitas
- `frontend/src/styles.css:185` - `.campos` com coluna fixa de 150px quebra mal na gaveta em celular; usar `minmax(110px, 35%) 1fr` ou empilhar
- `frontend/src/paginas/Importar.tsx:73` - `<h3>` "Importação concluída" sem `<h2>` de seção acima (hierarquia de títulos)
- `frontend/src/paginas/Importar.tsx:48-49` - `dragleave` dispara ao passar sobre os filhos da zona e a borda pisca; use um contador de `dragenter`/`dragleave`
- `frontend/src/paginas/Importar.tsx:71` - resultados se acumulam sem limite; dê a opção de "Limpar resultados" ou recolha os antigos

### Desempenho
- `frontend/src/paginas/Ctes.tsx:129`, `Viagens.tsx:143` - 50 linhas por página está no limite; se `LIMITE` crescer, virtualize (ou use `content-visibility: auto` nas linhas)
- `frontend/src/paginas/Resumos.tsx:49` - a aba "Dia" ou "Viagem" pode render centenas de linhas sem paginação nem virtualização
- `frontend/src/revelar.ts:80-89` - `MutationObserver` no `#root` inteiro com `subtree: true` roda a varredura em todo hover que muda o DOM (dica do gráfico, faixa de foco); restringir a mudanças de página ou de dados

---

## Pontos que já atendem às diretrizes ✓
- `:focus-visible` global com contorno de 2px (`styles.css:37`)
- `prefers-reduced-motion` desliga animações e rolagem suave (`styles.css:334-337`; `revelar.ts:46`)
- Nenhum `transition: all`
- `Intl.NumberFormat` para moeda, número e porcentagem (`api.ts:208-211`)
- `font-variant-numeric: tabular-nums` em KPIs e colunas numéricas
- `text-wrap: balance` nos títulos
- Reticências tipográficas ("…") nos estados de carregamento e nos placeholders
- Ação destrutiva com confirmação (`Historico.tsx:10`)
- Gráfico principal com teclado (setas + Enter) e tabela alternativa ("Ver em tabela")
- `aria-hidden` nos ícones decorativos e na barra de participação
- Rótulos `<label>` envolvendo todos os selects e datas dos filtros
- Estados vazios com orientação ("Nenhum XML importado ainda" + exemplo)
- Mensagem de erro de importação parcial que diz o que fazer ("Reenviar tudo não duplica nada")

---

## Ordem sugerida de implementação

| # | Melhoria | Esforço | Impacto |
|---|----------|---------|---------|
| 1 | Linhas de tabela acessíveis pelo teclado | Baixo | Alto |
| 2 | Gaveta com `<dialog>` nativo | Baixo | Alto |
| 3 | Esqueletos de carregamento + "Tentar novamente" no erro | Médio | Alto |
| 4 | Estado na URL (rotas por hash + filtros em query) | Médio | Alto |
| 5 | Link "Pular para o conteúdo", foco no `<h1>` ao trocar de página, `scroll-padding-top` | Baixo | Médio |
| 6 | Animação só na primeira entrada; barras com `scaleX` | Baixo | Médio |
| 7 | Busca com debounce + plurais + `fmt.numero` nas contagens | Baixo | Médio |
| 8 | `beforeunload` durante importação | Baixo | Médio |
| 9 | Tabs do Resumos com padrão ARIA completo | Médio | Médio |
| 10 | `theme-color`, `color-scheme`, `dvh`, tamanhos mínimos de fonte e de alvo de toque | Baixo | Baixo |
