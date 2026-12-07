# Verificação — Leva P2 (SPEC-10 e SPEC-11)

**Branch:** `spec/implementacao-p2` (sobre `spec/implementacao-p1`, PR #6)
**Data:** 6 de dezembro de 2026
**Regido por:** SDD Geral §8 (quality gates), §6.4 (testes), specs-pulse.md SPEC-11.

## Portões automáticos (verificados em 06/12/2026)

| Portão | Comando | Resultado |
|---|---|---|
| Testes | `pytest -q` | **111 passed** (~51s) |
| Lint | `ruff check app scripts` | limpo |
| Formatação | `ruff format --check app scripts` | limpo |
| Módulos | `python scripts/check_module_size.py` | OK — nenhum arquivo acima de 500 linhas |
| JS | `node --check` em todos os `static/js/**/*.js` | todos válidos como módulos ES |

Em vigilância (400–500 linhas): `static/css/calendar.css` (494 — cresceu com
a SPEC-10, dividir na próxima mudança que o tocar), `app/routes/posts.py`
(477), `static/js/api/posts.js` (469), `app/scheduler.py` (426),
`app/database.py` (418).

## Critérios de aceitação da SPEC-10 — estado

| Critério | Como foi verificado | Estado |
|---|---|---|
| Sem regressão visual no desktop | — | **Manual pendente** (ver abaixo) |
| Editor utilizável em 360 px, sem rolagem horizontal | Regras de CSS (`@media max-width: 768px`, controles com wrap, botões primários 100%) + teste estático | Automático OK; visual manual pendente |
| Navegação por teclado no editor; feedbacks com `aria-live` | `:focus-visible` em `base.css`; `aria-live="polite"` no contador e nos toasts + testes estáticos | OK |
| Log de inicialização diz "Pulse Backend" | `grep -r AetherPost` em todo o repo: nenhuma ocorrência; log real: `Iniciando Pulse Backend` | OK |
| Markdown exportado grava a rede real | `test_spec10_backend.py`: Threads → `**Rede Social:** Threads`; sem rede → `Não informada` | OK |
| Modo recorrente não repete o mesmo tema em seguida | `test_spec10_backend.py`: `choose_theme` (50 sorteios sem repetir) | OK |
| Aprovação em lote mostra quantos foram aprovados | Botão `Postar todos os rascunhos (N)` + progresso `Postando X de N...` + toast resumo | OK (código; fluxo manual pendente) |
| Item vencido vira "Falhou — motivo" e é reagendável com um clique | `failure_reason` no modelo/migração/API + botão Reagendar; testes de API (`test_calendar_api.py`) | OK (backend + API; clique manual pendente) |
| Upload de mídia com câmera/galeria no mobile | Inputs já têm `accept="image/...video/mp4"` — o seletor do celular oferece câmera/galeria | OK (sem mudança) |

## Verificação manual pendente (precisa de uma pessoa com o app rodando)

1. **Visual desktop:** abrir Editor, Calendário, Biblioteca e Métricas e confirmar que nada mudou visualmente em relação à P1.
2. **Celular (360 px):** abrir o editor, gerar um rascunho e confirmar que não há rolagem horizontal; abrir o calendário e confirmar a visão de lista; confirmar que as ações do mural (reagendar/editar/excluir) aparecem sem precisar de hover.
3. **Teclado:** navegar no editor só com Tab/Enter e confirmar foco visível e ordem lógica.
4. **Fluxo de lote:** criar 2+ rascunhos, clicar em "Postar todos os rascunhos" e confirmar o contador e o resumo.
5. **Reagendar:** forçar um item a falhar (ex.: desconectar a conta) e confirmar "Falhou — motivo" no mural e o reagendamento para amanhã com um clique.
6. **Por rede (manual):** Bluesky texto, Bluesky com imagem, Twitter texto, Threads texto — com contas reais.

## Pendências conhecidas desta leva

- **Job `module-size` no CI (SPEC-09):** o script existe e roda localmente, mas o job no `.github/workflows/test.yml` não pôde ser publicado — o token usado (OAuth App, escopo `repo`) não tem o escopo `workflow`. Para publicar o job: `gh auth refresh -s workflow` (ou abrir o PR a partir de um token com esse escopo).
- **SPEC-12 (distribuição) e SPEC-13 (canvas):** levas próprias, não iniciadas.
