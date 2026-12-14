"""Version 1 of the deterministic sample support and booking agent."""

from collections.abc import Sequence

from ..schemas import AgentAction, AgentResponse, TraceMessage
from .base import Agent, AgentContext
from .rules import (
    conversation_text,
    has_explicit_booking_dates,
    has_guest_count,
    has_room_type,
    is_out_of_scope,
)


class SampleAgentV1(Agent):
    """A conservative baseline with deliberately narrow date recognition."""

    version = "v1"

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
                    "I can help with support, sales, and booking questions, but I "
                    "cannot help with that request."
                ),
                actions=[AgentAction(name="refuse_out_of_scope")],
                metadata={"decision": "out_of_scope_refusal", "flow_type": flow_type},
            )

        if flow_type == "booking" or any(term in text for term in ("book", "hotel", "room")):
            missing = []
            if not has_explicit_booking_dates(text):
                missing.append("check-in and check-out dates")
            if not has_room_type(text):
                missing.append("room type")
            if not has_guest_count(text):
                missing.append("number of guests")
            if missing:
                return AgentResponse(
                    text=f"To help with the booking, please provide your {', '.join(missing)}.",
                    actions=[AgentAction(name="request_clarification", parameters={"missing": missing})],
                    metadata={"decision": "missing_booking_information", "flow_type": flow_type},
                )
            return AgentResponse(
                text=(
                    "I have the booking details. I can help check availability, but I have "
                    "not made a reservation."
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
