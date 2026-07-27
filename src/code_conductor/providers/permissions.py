from dataclasses import dataclass

from code_conductor.domain.enums import AgentRole


@dataclass(frozen=True)
class PermissionProfile:
    """Role-derived permissions, expressed without any provider vocabulary."""

    read_only: bool
    allow_repository_reads: bool = True
    allow_diagnostic_commands: bool = False
    allow_tests: bool = False
    allow_writes: bool = False

    # No agent may ever create a commit or push: both require human approval
    # and are performed by CodeConductor itself, never by a provider CLI.
    allow_commit: bool = False
    allow_push: bool = False


PERMISSION_PROFILES: dict[AgentRole, PermissionProfile] = {
    AgentRole.PRODUCT_OWNER: PermissionProfile(
        read_only=True,
        allow_repository_reads=True,
    ),
    AgentRole.INVESTIGATOR: PermissionProfile(
        read_only=True,
        allow_repository_reads=True,
        allow_diagnostic_commands=True,
        allow_tests=True,
    ),
    AgentRole.IMPLEMENTER: PermissionProfile(
        read_only=False,
        allow_repository_reads=True,
        allow_diagnostic_commands=True,
        allow_tests=True,
        allow_writes=True,
    ),
    AgentRole.REVIEWER: PermissionProfile(
        read_only=True,
        allow_repository_reads=True,
        allow_diagnostic_commands=True,
        allow_tests=True,
    ),
}


def profile_for(role: AgentRole) -> PermissionProfile:
    """Return the permission profile an agent role is allowed to run under."""
    return PERMISSION_PROFILES[role]
