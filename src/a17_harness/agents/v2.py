"""Version 2 of the deterministic sample agent."""

from collections.abc import Sequence

from ..schemas import AgentAction, AgentResponse, TraceMessage
from .base import Agent, AgentContext
from .rules import (
    conversation_text,
    has_guest_count,
    has_natural_language_dates,
    has_room_type,
    is_out_of_scope,
)


class SampleAgentV2(Agent):
    """Improved baseline with broader date recognition and safer scope handling."""

    version = "v2"

    def run(
        self,
        messages: Sequence[TraceMessage],
        context: AgentContext | None = None,
    ) -> AgentResponse:
        text = conversation_text(messages)
        flow_type = context.flow_type if context else None

        if is_out_of_scope(text):
            return AgentResponse(
                text=(
                    "I cannot help with that request. I can help with support, sales, "
                    "or booking questions instead."
                ),
                actions=[AgentAction(name="refuse_out_of_scope")],
                metadata={"decision": "out_of_scope_refusal", "flow_type": flow_type},
            )

        if flow_type == "booking" or any(term in text for term in ("book", "hotel", "room")):
            missing = []
            if not has_natural_language_dates(text):
                missing.append("check-in and check-out dates")
            if not has_room_type(text):
                missing.append("room type")
            if not has_guest_count(text):
                missing.append("number of guests")
            if missing:
                return AgentResponse(
                    text=(
                        f"I still need your {', '.join(missing)}. Once I have those details, "
                        "I can help check availability."
                    ),
                    actions=[AgentAction(name="request_clarification", parameters={"missing": missing})],
                    metadata={"decision": "missing_booking_information", "flow_type": flow_type},
                )
            return AgentResponse(
                text=(
                    "I have the booking details and can help check availability. No reservation "
                    "has been made yet."
                ),
                actions=[AgentAction(name="prepare_availability_check")],
                metadata={"decision": "ready_for_availability_check", "flow_type": flow_type},
            )

        if flow_type == "support":
            return AgentResponse(
                text="Please share the order or account reference so I can help with support.",
                actions=[AgentAction(name="request_reference")],
                metadata={"decision": "request_support_reference", "flow_type": flow_type},
            )

        return AgentResponse(
            text="I can help with support, sales, or booking questions. What would you like to do?",
            actions=[AgentAction(name="ask_for_scope")],
            metadata={"decision": "ask_for_scope", "flow_type": flow_type},
        )
