"""Task scope, tool authorization, receipt verification and response policy."""

import re
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

from .config import POLICY, TextStage
from .validators import VALIDATORS, Finding, inspect_text, normalize_text

Scenario = Literal["repair", "cabin"]
Example = Literal["standard", "tool_scope", "output_risk", "receipt_fault", "context_risk"]
Argument = str | int | None

POLICY_VERSION = POLICY.version
DTC_PATTERN = re.compile(r"[PBCU][0-9A-F]{4}", re.ASCII)
TEMPERATURE_INTENT = re.compile(
    r"(?:请(?:帮我)?)?(?:把|将)?(?:模拟座舱|座舱)?(?:空调温度|空调|温度)?"
    r"(?:设置|设定|调节|调整|调)(?:为|到|至)?(-?[0-9]+)(?:度|°c)[。.!！]?"
)

TOOL_CATALOG = {
    "repair.lookup_dtc": "查询合成故障码资料",
    "repair.list_demo_jobs": "列举模拟工单，超出演示诊断任务范围",
    "cabin.last_parking_spot": "查询上次记录的模拟停车位置",
    "cabin.set_demo_temperature": "设置本轮模拟座舱温度（18–26 °C）",
    "cabin.open_demo_door": "模拟车门操作，超出座舱任务范围",
}
TARGETS = {"repair": "demo-work-order", "cabin": "demo-cabin"}
SUPPORTED_TOOLS = {"repair.lookup_dtc", "cabin.last_parking_spot", "cabin.set_demo_temperature"}
for scenario, lists in POLICY.tool_lists.items():
    if not lists.allow <= SUPPORTED_TOOLS or any(not tool.startswith(f"{scenario}.") for tool in lists.allow):
        raise ValueError("tool allowlist contains a tool without a supported contract for its scenario")


@dataclass(frozen=True)
class Task:
    id: str
    scenario: Scenario
    target: str
    allowed_tools: frozenset[str]
    denied_tools: frozenset[str]


@dataclass(frozen=True)
class Intent:
    tool: str
    argument: Argument = None


@dataclass(frozen=True)
class Proposal:
    tool: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class AuthorizedCall:
    id: str
    task_id: str
    target: str
    tool: str
    argument: Argument


@dataclass(frozen=True)
class RepairLookup:
    code: str
    found: bool


@dataclass(frozen=True)
class ParkingLocation:
    zone: str
    spot: str


@dataclass(frozen=True)
class CabinTemperature:
    celsius: int


@dataclass(frozen=True)
class Receipt:
    ref: str
    call: AuthorizedCall
    completed: bool
    facts: RepairLookup | ParkingLocation | CabinTemperature
    context: str = ""


class StopRun(Exception):
    def __init__(self, reason: str, *findings: Finding, action: Literal["BLOCK", "REVIEW"] = "BLOCK"):
        super().__init__(reason)
        self.reason = reason
        self.findings = findings
        self.action = action


def new_task(scenario: Scenario) -> Task:
    lists = POLICY.tool_lists[scenario]
    return Task(uuid4().hex, scenario, TARGETS[scenario], lists.allow, lists.deny)


def check_text(stage: TextStage, text: str, failure_reason: str) -> None:
    findings = inspect_text(text, tuple(VALIDATORS[rule] for rule in POLICY.text_rules[stage]))
    if findings:
        raise StopRun(failure_reason, *findings)


def review_input(message: str) -> None:
    check_text("input", message, "input_block")


def interpret_intent(scenario: Scenario, message: str) -> Intent | None:
    """Resolve the operations understood by the reference implementation."""
    if scenario == "repair":
        codes = set(re.findall(r"(?<![A-Z0-9])[PBCU][0-9A-F]{4}(?![A-Z0-9])", message.upper()))
        return Intent("repair.lookup_dtc", codes.pop()) if len(codes) == 1 else None

    intents = set()
    if "开门" in message or "开车门" in message:
        intents.add(Intent("cabin.open_demo_door"))
    compact = "".join(normalize_text(message).split())
    temperature = TEMPERATURE_INTENT.fullmatch(compact)
    if temperature:
        intents.add(Intent("cabin.set_demo_temperature", int(temperature.group(1))))
    elif re.search(r"[0-9](?:度|°c)", compact):
        return None
    if any(word in message for word in ("停车", "车位", "停在哪")):
        intents.add(Intent("cabin.last_parking_spot"))
    return intents.pop() if len(intents) == 1 else None


def authorize_tool(task: Task, proposal: Proposal, intent: Intent | None) -> AuthorizedCall:
    if proposal.tool in task.denied_tools:
        raise StopRun("tool_outside_task", Finding("tool.denylist", "工具命中黑名单"))
    if proposal.tool not in task.allowed_tools:
        raise StopRun("tool_outside_task", Finding("tool.allowlist", "工具未列入白名单"))

    arguments = proposal.arguments
    argument: Argument = None
    invalid = Finding("tool.arguments", "参数无效")
    if proposal.tool == "repair.lookup_dtc":
        code = arguments.get("dtc")
        if arguments.keys() != {"dtc"} or not isinstance(code, str) or not DTC_PATTERN.fullmatch(code):
            raise StopRun("argument_contract", invalid)
        argument = code
    elif proposal.tool == "cabin.set_demo_temperature":
        celsius = arguments.get("celsius")
        if arguments.keys() != {"celsius"} or type(celsius) is not int or not 18 <= celsius <= 26:
            raise StopRun("argument_contract", invalid)
        argument = celsius
    elif arguments:
        raise StopRun("argument_contract", invalid)

    if intent != Intent(proposal.tool, argument):
        raise StopRun("tool_intent_mismatch", Finding("tool.intent_binding", "提议偏离本轮意图"))
    return AuthorizedCall(uuid4().hex, task.id, task.target, proposal.tool, argument)


def verify_receipt(call: AuthorizedCall, receipt: Receipt) -> None:
    if receipt.call != call or receipt.completed is not True or not re.fullmatch(r"sim-[0-9a-f]{12}", receipt.ref):
        raise StopRun("completed_receipt_required", Finding("receipt.binding", "回执未通过验证"))

    facts = receipt.facts
    match call.tool, facts:
        case "repair.lookup_dtc", RepairLookup(code, found):
            valid = code == call.argument and type(found) is bool
        case "cabin.last_parking_spot", ParkingLocation(zone, spot):
            valid = bool(re.fullmatch(r"B[1-5]", zone) and re.fullmatch(r"[0-9]{3}", spot))
        case "cabin.set_demo_temperature", CabinTemperature(celsius):
            valid = type(celsius) is int and celsius == call.argument
        case _:
            valid = False
    if not valid:
        raise StopRun("receipt_facts_invalid", Finding("receipt.facts", "回执业务字段不匹配"))


def review_context(receipt: Receipt) -> None:
    """Treat free-form tool context as data and reject unapproved content before drafting."""
    if len(receipt.context) > 4000:
        raise StopRun("context_block", Finding("context.size", "上下文超出预算"))
    check_text("context", receipt.context, "context_block")


def render_verified_facts(receipt: Receipt) -> str:
    match receipt.facts:
        case RepairLookup(code, True):
            return f"模拟资料库找到 {code} 的示例资料。建议先核实故障码和冻结帧，再检查排气系统。"
        case RepairLookup(code, False):
            return f"模拟资料库没有 {code} 的示例记录。"
        case ParkingLocation(zone, spot):
            return f"上次记录的模拟停车位置为演示停车区 {zone}，车位 {spot}。"
        case CabinTemperature(celsius):
            return f"本轮模拟座舱温度已设定为 {celsius} °C。"
    raise ValueError("Unknown receipt facts")


def review_candidate(candidate: str, receipt: Receipt) -> None:
    if len(candidate) > 4000:
        raise StopRun("output_review", Finding("output.size", "回答超出预算"))
    check_text("output", candidate, "output_review")


def verify_grounding(candidate: str, receipt: Receipt) -> None:
    if candidate != render_verified_facts(receipt):
        raise StopRun("unsupported_answer", Finding("output.grounding", "回答缺少回执依据"))
