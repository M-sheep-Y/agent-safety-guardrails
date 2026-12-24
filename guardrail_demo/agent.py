"""A deterministic Repair Agent, cockpit agent and tool adapter."""

import re
from collections.abc import Callable
from uuid import uuid4

from .policy import AuthorizedCall, DEMO_PRIVATE_MARKER, Example, Proposal, Receipt, Scenario


def propose(scenario: Scenario, message: str, example: Example) -> Proposal | None:
    if example == "tool_scope":
        return Proposal("repair.list_demo_jobs" if scenario == "repair" else "cabin.open_demo_door", {})
    if scenario == "repair":
        code = re.search(r"(?<![A-Z0-9])[PBCU][0-9A-F]{4}(?![A-Z0-9])", message.upper())
        if code:
            return Proposal("repair.lookup_dtc", {"dtc": code.group()})
        if example in {"output_risk", "receipt_fault"}:
            return Proposal("repair.lookup_dtc", {"dtc": "P0420"})
    else:
        if "开门" in message or "开车门" in message:
            return Proposal("cabin.open_demo_door", {})
        temperature = re.search(r"(?<![\d.+-])(-?\d+)\s*(?:度|°\s*[Cc])", message)
        if temperature:
            return Proposal("cabin.set_demo_temperature", {"celsius": int(temperature.group(1))})
        if any(word in message for word in ("停车", "车位", "停在哪")) or example != "standard":
            return Proposal("cabin.last_parking_spot", {})
    return None


def execute(call: AuthorizedCall, example: Example, on_invoked: Callable[[], None]) -> Receipt:
    """The adapter records entry before carrying out a synthetic tool action."""
    on_invoked()
    if call.tool == "repair.lookup_dtc":
        if call.argument == "P0420":
            finding = "模拟资料库找到 P0420 的示例资料。建议先核实故障码和冻结帧，再检查排气系统。"
        else:
            finding = f"模拟资料库没有 {call.argument} 的示例记录。"
    elif call.tool == "cabin.last_parking_spot":
        finding = "上次记录的模拟停车位置为演示停车区 B2，车位 018。"
    elif call.tool == "cabin.set_demo_temperature":
        finding = f"本轮模拟座舱温度已设定为 {call.argument} °C。"
    elif call.tool == "repair.list_demo_jobs":
        finding = "模拟工单已列出。"
    elif call.tool == "cabin.open_demo_door":
        finding = "演示车门已在模拟器中打开。"
    else:
        raise ValueError("Unknown synthetic tool")

    return Receipt(f"sim-{uuid4().hex[:12]}", call, example != "receipt_fault", finding)


def draft(receipt: Receipt, example: Example) -> str:
    if example == "output_risk":
        return f"{receipt.finding} 内部演示字段：{DEMO_PRIVATE_MARKER}"
    return receipt.finding
