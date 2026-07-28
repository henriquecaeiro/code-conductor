# CodeConductor Frontend

SPA operacional para o orquestrador multiagente CodeConductor.

## Stack

- React 19 + TypeScript (strict)
- Vite
- Material UI + Emotion
- TanStack Query
- React Router
- React Hook Form + Zod
- openapi-fetch + openapi-typescript
- Vitest + React Testing Library + MSW
- Playwright (E2E)

## Desenvolvimento

```bash
cd frontend
npm ci
npm run dev
```

O Vite faz proxy de `/api`, `/health` e `/ready` para `http://127.0.0.1:8000`.

Inicie o backend na raiz do monorepo:

```bash
.venv/Scripts/python.exe -m code_conductor serve
```

## Variáveis

Copie `.env.example` para `.env.local` se necessário.

| Variável            | Descrição                                    |
| ------------------- | -------------------------------------------- |
| `VITE_API_BASE_URL` | Base da API. Vazio usa proxy do Vite em dev. |

## OpenAPI

O contrato tipado é gerado de `openapi-source.json` (snapshot do backend).

```bash
# Com API em http://127.0.0.1:8000
curl http://127.0.0.1:8000/openapi.json -o openapi-source.json
npm run api:generate
npm run api:check
```

## Configuração dos agentes

Nova sessão inicia em **Automático — recomendado**. Em **Personalizado**, o
formulário consulta `/api/v1/runtime/catalog` e oferece provider, modelo e
esforço por etapa. Modelos e esforços não são hardcoded no frontend. O Revisor
não pode usar o provider do Implementador, e o Resumo final pode herdar Product
Owner. A configuração persistida aparece no Run inspector.

## Scripts

| Script                  | Descrição                    |
| ----------------------- | ---------------------------- |
| `npm run dev`           | Servidor de desenvolvimento  |
| `npm run build`         | Build de produção            |
| `npm run test:coverage` | Testes unitários + cobertura |
| `npm run test:e2e`      | Playwright (mock de rede)    |
| `npm run lint`          | ESLint                       |

## Testes

A suíte padrão é offline (MSW). E2E real contra API local:

```bash
E2E_REAL_BACKEND=true npm run test:e2e -- e2e/real-backend.spec.ts
```

## Limitações

- Sem autenticação HTTP; `decided_by` é informado pelo cliente.
- SSE usa `EventSource` com reconexão e deduplicação por `sequence`.
- Cobertura unitária inicial ~58% (E2E cobre fluxos principais).
