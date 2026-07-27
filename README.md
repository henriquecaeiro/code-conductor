# CodeConductor

Orquestrador multiagente para engenharia de software.

O sistema recebe uma solicitação informal, cria uma especificação, investiga o
repositório, implementa a alteração em uma Git worktree isolada, revisa o
resultado com um provider diferente do que implementou e exige autorização
humana antes de commit e push.

## Sem API paga

CodeConductor usa apenas **CLIs já instalados e autenticados na máquina**, com a
assinatura que o usuário já tem:

| Provider | Comando | Autenticação |
|---|---|---|
| `mock` | — | nenhuma (offline) |
| `codex` | `codex` | plano ChatGPT (`codex login`) |
| `claude` | `claude` | assinatura Claude (`claude auth login`) |
| `cursor` | `cursor-agent` | conta Cursor (`cursor-agent login`) |

Nenhum é obrigatório: o projeto funciona só com o mock, com um único CLI, ou com
qualquer combinação. `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` e `CURSOR_API_KEY`
**não são necessários** — e um teste verifica isso.

## Instalação

```bash
python -m venv .venv
```

```bash
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```

Instale os CLIs que quiser usar (veja [docs/providers.md](docs/providers.md)) e
autentique cada um. O login abre o navegador; CodeConductor nunca manipula as
credenciais.

## Verificar o ambiente

```bash
.venv/Scripts/python.exe -m pytest -q
```

A suíte padrão é totalmente offline e nunca consome cota.

Para ver o que está disponível nesta máquina:

```python
import asyncio

from code_conductor.config import load_config
from code_conductor.domain.enums import ProviderName
from code_conductor.providers import create_agent_provider

config = load_config()
for name in (ProviderName.CODEX, ProviderName.CLAUDE, ProviderName.CURSOR):
    health = asyncio.run(create_agent_provider(name, config=config).health_check())
    print(name.value, health.installed, health.authenticated, health.version)
```

## Testes reais

```bash
.venv/Scripts/python.exe -m pytest -m provider_smoke -s
```

```bash
.venv/Scripts/python.exe -m pytest -m e2e_real -s
```

Ambos são opt-in porque gastam cota real. Veja
[docs/testing.md](docs/testing.md).

## Configuração

`config/providers.yaml`, `config/models.yaml`, `config/routing.yaml` e
`config/budgets.yaml`. Nenhum identificador de modelo é inventado: só entra na
allowlist o que o CLI instalado confirmou.

Variáveis de ambiente úteis (nenhuma credencial):

```
CODE_CONDUCTOR_CONFIG_DIR
CODE_CONDUCTOR_CODEX_ENABLED       CODE_CONDUCTOR_CODEX_COMMAND
CODE_CONDUCTOR_CLAUDE_ENABLED      CODE_CONDUCTOR_CLAUDE_COMMAND
CODE_CONDUCTOR_CURSOR_ENABLED      CODE_CONDUCTOR_CURSOR_COMMAND
CODE_CONDUCTOR_MAX_PREMIUM_CALLS
```

## Segurança

- Nenhum agente pode fazer commit ou push: essas operações são executadas pelo
  CodeConductor **após aprovação humana**, e push exige autorização separada.
- Escrita só é liberada para o Implementer, e só dentro da worktree.
- Silêncio nunca é aprovação.
- Toda saída de CLI passa por redação de segredos antes de ser registrada.
- Nenhum token ou credencial é armazenado no projeto.

## Documentação

- [Arquitetura](docs/architecture.md)
- [Providers](docs/providers.md)
- [Roteamento de modelos](docs/model-routing.md)
- [Controle de custo](docs/cost-control.md)
- [Aprovações](docs/approvals.md)
- [Git worktrees](docs/git-worktrees.md)
- [Testes](docs/testing.md)

## Status

Implementado: contratos de domínio, provider mock, providers Cursor/Claude/Codex
via CLI, roteador determinístico, orçamento, isolamento por worktree, gates de
commit e push, workflow linear em LangGraph com provider por papel, suíte
offline, smoke tests reais e E2E real.

Pendente: persistência de execuções, endpoints HTTP de execução/aprovação e o
stream SSE de eventos.
