from typing import TypedDict


class LinearWorkflowState(TypedDict):
    user_request: str
    executed_nodes: tuple[str, ...]
