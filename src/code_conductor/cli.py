"""Command line entry points.

python -m code_conductor migrate
python -m code_conductor serve
python -m code_conductor doctor
python -m code_conductor proof-of-life
"""

import argparse
import asyncio
import subprocess
import sys
from pathlib import Path

from code_conductor.config.loader import ConfigurationError, load_config
from code_conductor.domain.enums import ProviderName
from code_conductor.persistence.engine import database_url

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _migrate(args: argparse.Namespace) -> int:
    """Bring the database to the latest revision."""
    revision = args.revision
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision],
        cwd=REPOSITORY_ROOT,
        check=False,
    )

    if result.returncode == 0:
        print(f"Database is at revision {revision}: {database_url()}")

    return result.returncode


def _serve(args: argparse.Namespace) -> int:
    """Run the HTTP API."""
    import uvicorn

    uvicorn.run(
        "code_conductor.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level=args.log_level,
    )

    return 0


def _doctor(args: argparse.Namespace) -> int:
    """Report what this machine can actually do."""
    from code_conductor.providers.factory import create_agent_provider

    try:
        config = load_config()
    except ConfigurationError as error:
        print(f"Configuration is invalid: {error}")
        return 1

    print(f"Database URL:  {database_url()}")
    print(f"Config:        {len(config.providers.providers)} providers configured")
    print()

    async def probe() -> int:
        usable = 0

        for settings in config.providers.providers:
            if settings.name is ProviderName.MOCK:
                continue

            label = settings.name.value

            if not settings.enabled:
                print(f"{label:<8} disabled")
                continue

            provider = create_agent_provider(settings.name, config=config)
            health = await provider.health_check()

            if health.usable:
                usable += 1

            state = (
                "ready"
                if health.usable
                else ("not signed in" if health.installed else "not installed")
            )
            print(f"{label:<8} {state:<14} {health.version or ''}")

            for limitation in health.limitations:
                print(f"{'':<8} - {limitation}")

        print()

        if usable == 0:
            print("No provider is ready. CodeConductor still runs with the mock.")
        elif usable == 1:
            print("One provider is ready. Review cannot be independent yet.")
        else:
            print(f"{usable} providers ready: implementation and review can differ.")

        return 0

    return asyncio.run(probe())


def _proof_of_life(args: argparse.Namespace) -> int:
    from code_conductor.proof_of_life import main as run_proof

    return run_proof(use_mock=args.mock, keep=args.keep, timeout=args.timeout)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code_conductor",
        description="Multi-agent orchestrator for software engineering workflows.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    migrate = subparsers.add_parser("migrate", help="Apply database migrations")
    migrate.add_argument("--revision", default="head")
    migrate.set_defaults(handler=_migrate)

    serve = subparsers.add_parser("serve", help="Run the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--log-level", default="info")
    serve.set_defaults(handler=_serve)

    doctor = subparsers.add_parser("doctor", help="Report provider availability")
    doctor.set_defaults(handler=_doctor)

    proof = subparsers.add_parser(
        "proof-of-life",
        help="Run the full pipeline against a throwaway repository",
    )
    proof.add_argument(
        "--mock",
        action="store_true",
        help="Use the deterministic provider instead of the real CLIs",
    )
    proof.add_argument(
        "--keep",
        action="store_true",
        help="Keep the temporary workspace for inspection",
    )
    proof.add_argument("--timeout", type=float, default=1800.0)
    proof.set_defaults(handler=_proof_of_life)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = args.handler

    return int(handler(args))
