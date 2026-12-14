"""Sample agent implementations and their common interface."""

from .base import Agent, AgentContext, AgentRegistry
from .v1 import SampleAgentV1
from .v2 import SampleAgentV2

__all__ = ["Agent", "AgentContext", "AgentRegistry", "SampleAgentV1", "SampleAgentV2"]
