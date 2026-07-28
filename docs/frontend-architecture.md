# Frontend architecture

## Visão geral

```mermaid
flowchart LR
    Browser --> React
    React --> TanStackQuery
    TanStackQuery --> OpenAPIClient
    OpenAPIClient --> FastAPI
    FastAPI --> SSE
    SSE --> EventSource
    EventSource --> Timeline
```

## Camadas

| Camada | Responsabilidade |
|---|---|
| `frontend/src/pages/` | Rotas e composição de telas |
| `frontend/src/features/` | Hooks de queries/mutations e SSE |
| `frontend/src/api/` | Cliente tipado e query keys |
| `frontend/src/components/` | UI reutilizável e feedback |
| `frontend/src/labels/` | Textos visíveis em pt-BR |

## Estado

- **TanStack Query** — dados da API
- **URL** — filtros, abas e paginação
- **localStorage** — preferência de tema
- **React local** — dialogs e formulários

## SSE

`useRunEventStream` conecta a `GET /api/v1/runs/{id}/events/stream`, deduplica por `sequence`, invalida queries em eventos de aprovação e reconecta com backoff.

## Segurança

- Sem `dangerouslySetInnerHTML`
- Autorização de commit exige confirmação explícita
- Aviso de ambiente local sem autenticação na página Sistema
