# Figma UI implementation — mapping and inventory

Branch: `feat/figma-ui-implementation` (base: `feat/session-chat-graph-redesign`)

## Figma MCP status

| Check | Result |
| ----- | ------ |
| Server | `plugin-figma-figma` — ready |
| Auth | OK (`whoami` — plano Pro em DEVS CNM) |
| File key | **Pendente** — nenhuma URL `figma.com/design/...` no repositório ou na sessão |
| Próximo passo | Enviar link do arquivo (com `node-id` do frame raiz ou de cada tela) |

Sem `fileKey`, `get_metadata`, `get_design_context` e `search_design_system` não podem listar frames.

## Rotas → páginas → componentes (app atual)

| Rota | Página | Componentes principais |
| ---- | ------ | ------------------------ |
| `/` | `DashboardPage` | métricas, últimas sessões, CTA nova sessão |
| `/runs` | `RunsListPage` | lista, filtros, paginação |
| `/runs/new` | `NewRunPage` | formulário criar sessão |
| `/runs/:runId` | `RunDetailPage` → `SessionWorkspace` | header, grafo, chat, inspector |
| `/approvals` | `ApprovalsPage` | central global de aprovações |
| `/system` | `SystemPage` | saúde API, providers |
| `/404` | `NotFoundPage` | erro de rota |

Shell: `AppShell` (nav lateral, tema claro/escuro).

## Session workspace (detalhe da sessão)

| Área Figma esperada | Componente código |
| ------------------- | ------------------- |
| Cabeçalho sessão | `SessionHeader` |
| Grafo workflow | `WorkflowGraph` |
| Conversa | `SessionChat` + `ConversationMessages` |
| Inspector | `SessionInspector` / `MobileInspectorDrawer` |
| Conexão ao vivo | `LiveConnectionIndicator` + `useRunEventStream` |

## Inventário Figma (preencher após MCP)

| Frame Figma | node-id | Rota / destino | Status |
| ----------- | ------- | -------------- | ------ |
| _aguardando URL_ | | | |

## Gaps conhecidos (pré-Figma)

- Tokens MUI em `frontend/src/app/theme/theme.ts` — alinhar variáveis Figma quando disponíveis
- Labels pt-BR em `frontend/src/labels/pt.ts` — manter “Sessões”, não renomear rotas `/runs`
- SSE, approvals e runs API — **não alterar** sem necessidade comprovada

## Ordem de implementação sugerida (após frames)

1. Design tokens / tema (`theme.ts`, surfaces, agent colors)
2. `AppShell` + navegação
3. `DashboardPage` + `RunsListPage`
4. `SessionWorkspace` (chat + grafo + inspector)
5. `ApprovalsPage` + `NewRunPage`
6. `SystemPage` + estados vazios/erro
7. Responsividade 360 / 768 / 1024 / 1440
8. Testes + E2E + screenshots

## Regras de implementação

- MUI apenas (sem segundo design system)
- Adaptar referência Figma ao código existente, não substituir hooks/API
- Commits pequenos por tela ou camada
- Push apenas com autorização explícita
