# Frontend architecture

## Agent runtime configuration

`AgentRuntimeConfiguration` is embedded in `NewRunPage` and uses React Hook
Form plus Zod. It never hardcodes model options: `useRuntimeCatalog` reads the
typed OpenAPI endpoint, provider selection filters models, and model selection
filters confirmed efforts. Unavailable providers and the Implementer/Reviewer
conflict are disabled in the UI and validated again by the backend.

`SessionInspector` renders the persisted requested/effective profiles from
`RunDetail`; `SystemPage` renders the same catalog with availability,
limitations and default efforts. The generated OpenAPI types are the shared
wire contract.

## Visão geral

```mermaid
flowchart LR
    Browser --> React
    React --> TanStackQuery
    TanStackQuery --> OpenAPIClient
    OpenAPIClient --> FastAPI
    FastAPI --> SSE
    SSE --> EventSource
    EventSource --> SessionChat
```

## Workspace de sessão

A página `/runs/:runId` renderiza `SessionWorkspace`:

- **SessionHeader** — título, status, conexão ao vivo e ações secundárias
- **WorkflowGraph** — cinco etapas com estados visuais (pendente, em andamento, aprovação, concluída, falha)
- **SessionChat** — conversa derivada de `buildConversation()` sobre dados reais da API
- **SessionInspector** — provider, Git, consumo e detalhes técnicos em painéis expansíveis

A UI usa **Sessões** em pt-BR; rotas e contratos permanecem `runs` / `runId`.

## Camadas

| Camada | Responsabilidade |
|---|---|
| `frontend/src/pages/` | Rotas e composição de telas |
| `frontend/src/features/session/` | Projeção da conversa e estado do grafo |
| `frontend/src/features/` | Hooks de queries/mutations e SSE |
| `frontend/src/components/session/` | Workspace, chat, grafo e inspector |
| `frontend/src/api/` | Cliente tipado e query keys |
| `frontend/src/labels/` | Textos visíveis em pt-BR |

## Estado

- **TanStack Query** — dados da API
- **URL** — filtros e paginação na lista de sessões
- **localStorage** — preferência de tema
- **React local** — dialogs, inspector mobile e scroll do chat

## SSE

`useRunEventStream` conecta quando o workspace está aberto, mantém uma `EventSource` por sessão, deduplica por `sequence`, invalida detail/state/approvals/events/artifacts/usage e usa polling moderado quando o stream fica offline.

## Chat

`buildConversation` mapeia relatórios e aprovações em mensagens cronológicas lógicas. Não há endpoint de mensagens livres; o composer inferior está desabilitado com explicação.

## Segurança

- Sem `dangerouslySetInnerHTML`
- Autorização de commit exige confirmação explícita
- Aviso de ambiente local sem autenticação na página Sistema

## Screenshots

Capturas de referência em `docs/screenshots/` (geradas via `e2e/screenshots.spec.ts`).
