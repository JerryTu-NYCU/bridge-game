"""Physical skill-card instances and their controlled lifecycle state."""

from dataclasses import dataclass
from enum import Enum

from bridge_game.skills.definition import SkillDefinition


class SkillLocation(str, Enum):
    POOL = "POOL"
    OFFER = "OFFER"
    REWARD = "REWARD"
    HELD = "HELD"
    ACTIVE = "ACTIVE"


@dataclass
class SkillInstance:
    """One physical card, including cards sharing the same skill definition."""

    instance_id: str
    definition: SkillDefinition
    location: SkillLocation = SkillLocation.POOL
    owner_player_id: object | None = None
    offer_player_id: object | None = None
    reward_round: int | None = None
    active_effect_id: str | None = None

    @property
    def skill_id(self):
        return self.definition.skill_id

    @property
    def skill_number(self):
        return self.definition.skill_number

    @property
    def status(self):
        """Compatibility name for callers that model location as status."""
        return self.location

    @property
    def holder_player_id(self):
        return self.owner_player_id

    def public_dict(self):
        return {
            "instance_id": self.instance_id,
            "skill_id": self.definition.skill_id,
            "skill_number": self.definition.skill_number,
            "name": self.definition.name,
            "strength": self.definition.strength,
            "public_or_trap": self.definition.public_or_trap,
            "activation_phase": self.definition.activation_phase,
            "implemented": self.definition.implemented,
            "effect_summary": self.definition.effect_summary,
        }

    def private_dict(self):
        data = self.public_dict()
        data["target_rule"] = self.definition.target_rule
        data["parameter_schema"] = dict(self.definition.parameter_schema)
        data["trigger_condition"] = self.definition.trigger_condition
        data["expiry_rule"] = self.definition.expiry_rule
        data["effect_summary"] = self.definition.effect_summary
        data["location"] = self.location.value
        return data
