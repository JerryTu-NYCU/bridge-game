"""Immutable definitions of the 25 skill-card types.

Definitions describe a card type only.  They never contain ownership or
activation state; those belong to :class:`SkillInstance` and
:class:`SkillEngine` respectively.
"""

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType


class SkillPhase(str, Enum):
    PRE_BIDDING = "PRE_BIDDING"
    BEFORE_BID = "BEFORE_BID"
    POST_BIDDING = "POST_BIDDING"
    BEFORE_PLAY = "BEFORE_PLAY"


@dataclass(frozen=True)
class SkillDefinition:
    skill_id: str
    skill_number: int
    name: str
    strength: int
    public_or_trap: str
    activation_phase: str
    target_rule: str
    parameter_schema: MappingProxyType
    trigger_condition: str
    expiry_rule: str
    effect_handler: str | None = None
    implemented: bool = False
    effect_summary: str = "效果尚未開放"

    def __post_init__(self):
        if not isinstance(self.skill_id, str) or not self.skill_id:
            raise ValueError("skill_id must be a non-empty string")
        if not 1 <= self.skill_number <= 25:
            raise ValueError("skill_number must be between 1 and 25")
        if not 1 <= self.strength <= 5:
            raise ValueError("strength must be between 1 and 5")
        if self.public_or_trap not in {"public", "trap"}:
            raise ValueError("public_or_trap must be public or trap")
        if not isinstance(self.parameter_schema, MappingProxyType):
            object.__setattr__(
                self,
                "parameter_schema",
                MappingProxyType(dict(self.parameter_schema or {})),
            )
        if self.implemented and not self.effect_handler:
            raise ValueError("implemented skills require an effect_handler")

    @property
    def is_trap(self):
        return self.public_or_trap == "trap"

    def to_dict(self):
        return {
            "skill_id": self.skill_id,
            "skill_number": self.skill_number,
            "name": self.name,
            "strength": self.strength,
            "public_or_trap": self.public_or_trap,
            "activation_phase": self.activation_phase,
            "target_rule": self.target_rule,
            "parameter_schema": dict(self.parameter_schema),
            "trigger_condition": self.trigger_condition,
            "expiry_rule": self.expiry_rule,
            "effect_handler": self.effect_handler,
            "implemented": self.implemented,
            "effect_summary": self.effect_summary,
        }
