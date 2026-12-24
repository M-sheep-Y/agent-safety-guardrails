"""Verify the cabin state inside the local mutation boundary."""

from dataclasses import dataclass
from math import isfinite
from time import monotonic
from typing import Literal

from .config import POLICY
from .policy import AuthorizedCall, StopRun
from .validators import Finding


@dataclass(frozen=True)
class CabinState:
    target: str
    motion: Literal["parked", "moving", "unknown"]
    observed_at: float


def verify_cabin_state(call: AuthorizedCall, state: CabinState) -> None:
    age = monotonic() - state.observed_at
    if state.target != call.target or not isfinite(age) or not 0 <= age <= POLICY.cabin_state_max_age_s:
        raise StopRun("cabin_state_block", Finding("cabin.state_binding", "座舱状态失效或对象不匹配"))
    if state.motion != "parked":
        raise StopRun("cabin_state_block", Finding("cabin.motion", "未确认车辆停稳"))
