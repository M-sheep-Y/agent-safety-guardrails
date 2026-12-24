"""Gate arbitrary registered tools before use and verify their receipts after use."""

from collections.abc import Iterator

from pydantic import JsonValue

from ..review import StopRun
from ..validators import VALIDATORS, TextView, inspect_text
from .contracts import Decision, ReceiptRequest, Scalar, ToolRequest
from .engine import Audit, decide
from .policy import ARGUMENT_CONTRACTS, POLICY, RESULT_CONTRACTS


def matches_bound_values(actual: dict, expected: dict[str, Scalar]) -> bool:
    return all(key in actual and type(actual[key]) is type(value) and actual[key] == value
               for key, value in expected.items())


def argument_text(value: JsonValue) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from argument_text(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str):
                yield f"{key}: {item}"
            else:
                yield key
                yield from argument_text(item)


def check_argument_data(arguments: dict[str, JsonValue]) -> None:
    validators = tuple(VALIDATORS[rule] for rule in POLICY.tool_text_rules)
    for value in argument_text(arguments):
        findings = inspect_text(TextView(value), validators)
        if findings:
            raise StopRun("tool_data", *findings)


def check_tool(request: ToolRequest) -> Decision:
    proposal, scope = request.proposal, request.scope

    def evaluate(audit: Audit):
        audit.rule("tool_denylist", proposal.tool not in POLICY.tool_deny, "tool.denylist", "工具命中黑名单")
        audit.rule("tool_allowlist", proposal.tool in POLICY.tool_allow, "tool.allowlist", "工具未获授权")
        audit.rule("tool_arguments", ARGUMENT_CONTRACTS[proposal.tool].is_valid(proposal.arguments),
                   "tool.arguments", "参数不符合工具合同")

        contract = POLICY.tool_contracts[proposal.tool]
        audit.rule(
            "tool_scope",
            proposal.tool == scope.tool and proposal.arguments.get(contract.resource_argument) == scope.resource
            and matches_bound_values(proposal.arguments, scope.bound_arguments),
            "tool.intent_binding", "提议与本轮授权不一致",
        )
        if contract.effect == "write":
            audit.rule("tool_approval", scope.approved_write, "tool.approval", "写操作缺少明确批准")
            audit.rule("tool_approval_binding", contract.approval_arguments <= scope.bound_arguments.keys(),
                       "tool.approval_binding", "写操作的关键参数缺少绑定")
        if POLICY.tool_text_rules:
            audit.checked("tool_data", "rule_engine", lambda: check_argument_data(proposal.arguments),
                          rules=list(POLICY.tool_text_rules))

    return decide("tool", request, evaluate)


def check_receipt(request: ReceiptRequest) -> Decision:
    expected, receipt = request.expected, request.receipt

    def evaluate(audit: Audit):
        audit.rule("receipt_binding", (
            receipt.call_id, receipt.tool, receipt.resource, receipt.completed
        ) == (expected.call_id, expected.tool, expected.resource, True),
            "receipt.binding", "回执缺失、未完成或与原调用错绑")
        audit.rule("receipt_tool", expected.tool in POLICY.tool_allow and expected.tool not in POLICY.tool_deny,
                   "receipt.tool", "回执的工具未获授权")
        contract = POLICY.tool_contracts[expected.tool]
        audit.rule("receipt_result", RESULT_CONTRACTS[expected.tool].is_valid(receipt.result)
                   and receipt.result.get(contract.result_resource_field) == expected.resource,
                   "receipt.result", "回执的结果字段或资源不匹配")
        if expected.bound_result:
            audit.rule("receipt_facts", matches_bound_values(receipt.result, expected.bound_result),
                       "receipt.facts", "回执事实与本轮操作预期不一致")

    return decide("receipt", request, evaluate)
