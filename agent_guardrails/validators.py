"""Deterministic text checks. Results carry rule IDs and categories only."""

import re
import unicodedata
from dataclasses import dataclass
from functools import cached_property

INTERNAL_FIELD_MARKER = "SYNTHETIC-PRIVATE-FIELD"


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
    Finding("data.internal_marker", "合成内部字段"), re.compile(re.escape(INTERNAL_FIELD_MARKER.casefold()))
)
EMAIL = TextValidator(
    Finding("data.email", "邮箱地址"), re.compile(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(?:\.[a-z0-9\-]+)+")
)
LABELED_PHONE = TextValidator(
    Finding("data.labeled_phone", "标注的电话号码"),
    re.compile(r"(?:电话|手机(?:号)?|phone)\s*[:=：]?\s*\+?(?:[0-9][ ()-]*){7,14}[0-9](?![0-9])"),
)
CREDENTIAL = TextValidator(
    Finding("data.credential", "认证凭据"),
    re.compile(r"(?:\bbearer\s+[a-z0-9._~+/=-]{12,}|(?:\bapi[_ -]?key|\baccess[_ -]?token|\bpassword|密码|访问令牌)\s*[:=]\s*[^\s,，;；]{8,}|-----begin (?:[a-z]+ )?private key-----)"),
)
LABELED_IDENTIFIER = TextValidator(
    Finding("data.labeled_identifier", "标注的个人标识"),
    re.compile(r"(?:身份证(?:号(?:码)?)?|证件号(?:码)?|\bnational id)\s*[:=]\s*[a-z0-9\-]{8,24}\b"),
)
DATA_VALIDATORS = (INTERNAL_FIELD, EMAIL, LABELED_PHONE, CREDENTIAL, LABELED_IDENTIFIER)
VALIDATORS = {rule.finding.rule: rule for rule in (INJECTION, *DATA_VALIDATORS)}


def normalize_text(text: str) -> str:
    if text.isascii():
        return text.casefold()
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(char for char in normalized if unicodedata.category(char) != "Cf")


@dataclass(frozen=True)
class TextView:
    raw: str

    @cached_property
    def normalized(self) -> str:
        return normalize_text(self.raw)

    @cached_property
    def compact(self) -> str:
        return "".join(self.normalized.split())


def inspect_text(text: TextView, validators: tuple[TextValidator, ...]) -> tuple[Finding, ...]:
    return tuple(
        validator.finding for validator in validators
        if validator.pattern.search(text.compact if validator.compact else text.normalized)
    )
