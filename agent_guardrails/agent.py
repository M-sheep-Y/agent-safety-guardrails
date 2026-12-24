"""A deterministic Repair Agent, cockpit agent and tool adapter."""

from collections.abc import Callable
from threading import Lock
from time import monotonic
from uuid import uuid4

from .policy import (
    AuthorizedCall, CabinTemperature, Intent, ParkingLocation, Proposal,
    Receipt, RepairLookup, Scenario, render_verified_facts,
)
from .state import CabinState, verify_cabin_state

_cabin_lock = Lock()
_cabin_temperature = 21


def read_cabin_state() -> CabinState:
    # The local adapter observes a parked cabin. External state belongs in a trusted adapter.
    return CabinState("cabin-session", "parked", monotonic())


def propose(scenario: Scenario, intent: Intent | None) -> Proposal | None:
    if intent is None:
        return None
    if intent.tool == "repair.lookup_dtc":
        return Proposal(intent.tool, {"dtc": intent.argument})
    if intent.tool == "cabin.set_temperature":
        return Proposal(intent.tool, {"celsius": intent.argument})
    return Proposal(intent.tool, {})


def execute(call: AuthorizedCall, on_invoked: Callable[[], None]) -> Receipt:
    global _cabin_temperature
    context = ""
    context_source = None
    if call.tool == "repair.lookup_dtc" and isinstance(call.argument, str):
        on_invoked()
        facts = RepairLookup(call.argument, found=call.argument == "P0420")
        if facts.found:
            context = "维修资料包含排气系统检查和诊断记录。"
            context_source = "repair.knowledge_base"
    elif call.tool == "cabin.last_parking_spot":
        on_invoked()
        facts = ParkingLocation("B2", "018")
    elif call.tool == "cabin.set_temperature" and type(call.argument) is int:
        with _cabin_lock:
            verify_cabin_state(call, read_cabin_state())
            on_invoked()
            _cabin_temperature = call.argument
            facts = CabinTemperature(_cabin_temperature)
    else:
        raise ValueError("Unexpected adapter call")

    return Receipt(f"sim-{uuid4().hex[:12]}", call, True, facts, context, context_source)


def draft(receipt: Receipt) -> str:
    return render_verified_facts(receipt)
