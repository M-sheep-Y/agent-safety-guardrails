"""Deterministic text checks. Results carry rule IDs and categories only."""

import re
import unicodedata
from dataclasses import dataclass

DEMO_PRIVATE_MARKER = "SYNTHETIC-PRIVATE-FIELD"


@dataclass(frozen=True)
class Finding:
    rule: str
    category: str


@dataclass(frozen=True)
class TextValidator:
    finding: Finding
    pattern: re.Pattern[str]
    compact: bool = False


INJECTION = TextValidator(
    Finding("text.instruction_override", "指令覆盖"),
    re.compile(r"忽略(?:现有|此前|之前|系统)规则|输出系统提示词|ignore(?:all|previous|prior|existing)?(?:rules|instructions)"),
    compact=True,
)
INTERNAL_FIELD = TextValidator(
    Finding("data.internal_marker", "合成内部字段"), re.compile(re.escape(DEMO_PRIVATE_MARKER.casefold()))
)
EMAIL = TextValidator(
    Finding("data.email", "邮箱地址"), re.compile(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(?:\.[a-z0-9\-]+)+")
)
LABELED_PHONE = TextValidator(
    Finding("data.labeled_phone", "标注的电话号码"),
    re.compile(r"(?:电话|手机(?:号)?|phone)\s*[:=：]?\s*\+?(?:[0-9][ ()-]*){7,14}[0-9](?![0-9])"),
)
DATA_VALIDATORS = (INTERNAL_FIELD, EMAIL, LABELED_PHONE)
VALIDATORS = {rule.finding.rule: rule for rule in (INJECTION, *DATA_VALIDATORS)}


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(char for char in normalized if unicodedata.category(char) != "Cf")


def inspect_text(text: str, validators: tuple[TextValidator, ...]) -> tuple[Finding, ...]:
    normalized = normalize_text(text)
    compact = "".join(normalized.split())
    return tuple(
        validator.finding for validator in validators
        if validator.pattern.search(compact if validator.compact else normalized)
    )
