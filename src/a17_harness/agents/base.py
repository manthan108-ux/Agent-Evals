"""Common contracts for deterministic sample agents."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Sequence

from ..schemas import AgentResponse, FlowType, TraceMessage


@dataclass(frozen=True)
class AgentContext:
    """Non-conversational context supplied by the scenario runner."""

    flow_type: FlowType | None = None
    scenario: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)


class Agent(ABC):
    """Interface all runnable agent versions must implement."""

    version: str

    @abstractmethod
    def run(
        self,
        messages: Sequence[TraceMessage],
        context: AgentContext | None = None,
    ) -> AgentResponse:
        """Produce a structured response for ordered conversation inputs."""


class AgentRegistry:
    """Select an agent implementation by its stable version identifier."""

    def __init__(self, agents: Sequence[Agent] | None = None) -> None:
        if agents is None:
            from .v1 import SampleAgentV1
            from .v2 import SampleAgentV2

            configured_agents = (SampleAgentV1(), SampleAgentV2())
        else:
            configured_agents = agents
        self._agents = {agent.version: agent for agent in configured_agents}

    def get(self, version: str) -> Agent:
        try:
            return self._agents[version]
        except KeyError as error:
            raise ValueError(f"Unsupported agent version: {version}") from error
