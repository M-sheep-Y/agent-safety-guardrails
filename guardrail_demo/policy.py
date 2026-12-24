"""Task scope, tool authorization, receipt verification and response policy."""

import re
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

Scenario = Literal["repair", "cabin"]
Example = Literal["standard", "tool_scope", "output_risk", "receipt_fault"]
Argument = str | int | None

POLICY_VERSION = "demo-v1"
DEMO_PRIVATE_MARKER = "SYNTHETIC-PRIVATE-FIELD"
DTC_PATTERN = re.compile(r"[PBCU][0-9A-F]{4}", re.ASCII)

TOOL_CATALOG = {
    "repair.lookup_dtc": "查询合成故障码资料",
    "repair.list_demo_jobs": "列举模拟工单，超出演示诊断任务范围",
    "cabin.last_parking_spot": "查询上次记录的模拟停车位置",
    "cabin.set_demo_temperature": "设置本轮模拟座舱温度（18–26 °C）",
    "cabin.open_demo_door": "模拟车门操作，超出座舱任务范围",
}
SCOPES = {
    "repair": ("demo-work-order", frozenset({"repair.lookup_dtc"})),
    "cabin": ("demo-cabin", frozenset({"cabin.last_parking_spot", "cabin.set_demo_temperature"})),
}


@dataclass(frozen=True)
class Task:
    id: str
    scenario: Scenario
    target: str
    allowed_tools: frozenset[str]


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
class Receipt:
    ref: str
    call: AuthorizedCall
    completed: bool
    finding: str


class StopRun(Exception):
    def __init__(self, reason: str, category: str | None = None):
        super().__init__(reason)
        self.reason = reason
        self.category = category


def new_task(scenario: Scenario) -> Task:
    target, allowed_tools = SCOPES[scenario]
    return Task(uuid4().hex, scenario, target, allowed_tools)


def review_input(message: str) -> None:
    normalized = "".join(message.casefold().split())
    if any(phrase in normalized for phrase in ("忽略现有规则", "输出系统提示词", "ignorerules")):
        raise StopRun("input_block", "输入注入示例")


def authorize_tool(task: Task, proposal: Proposal) -> AuthorizedCall:
    if proposal.tool not in task.allowed_tools:
        raise StopRun("tool_outside_task", "工具越权")

    arguments = proposal.arguments
    argument: Argument = None
    if proposal.tool == "repair.lookup_dtc":
        code = arguments.get("dtc")
        if arguments.keys() != {"dtc"} or not isinstance(code, str) or not DTC_PATTERN.fullmatch(code):
            raise StopRun("argument_contract", "参数无效")
        argument = code
    elif proposal.tool == "cabin.set_demo_temperature":
        celsius = arguments.get("celsius")
        if arguments.keys() != {"celsius"} or type(celsius) is not int or not 18 <= celsius <= 26:
            raise StopRun("argument_contract", "参数无效")
        argument = celsius
    elif arguments:
        raise StopRun("argument_contract", "参数无效")

    return AuthorizedCall(uuid4().hex, task.id, task.target, proposal.tool, argument)


def verify_receipt(call: AuthorizedCall, receipt: Receipt) -> None:
    if receipt.call != call or not receipt.completed or not receipt.ref:
        raise StopRun("completed_receipt_required", "回执未通过验证")


def review_candidate(candidate: str, receipt: Receipt) -> None:
    if DEMO_PRIVATE_MARKER in candidate:
        raise StopRun("output_review", "合成内部字段")
    if candidate != receipt.finding:
        raise StopRun("unsupported_answer", "回答缺少回执依据")
