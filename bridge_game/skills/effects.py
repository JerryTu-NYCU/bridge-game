"""Generic active-effect and score-modifier extension points."""

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP


@dataclass
class ActiveEffect:
    effect_id: str
    instance_id: str
    skill_id: str
    owner_player_id: object
    target_player_ids: tuple = ()
    parameters: dict = field(default_factory=dict)
    activation_sequence: int = 0
    activation_phase: str = ""
    trigger_condition: str = ""
    expiry_condition: str = ""
    resolution_status: str = "pending"
    first_resolved: bool = False
    created_round: int | None = None

    def to_dict(self, include_private=True):
        data = {
            "effect_id": self.effect_id,
            "instance_id": self.instance_id,
            "skill_id": self.skill_id,
            "owner_player_id": self.owner_player_id,
            "target_player_ids": list(self.target_player_ids),
            "activation_sequence": self.activation_sequence,
            "activation_phase": self.activation_phase,
            "resolution_status": self.resolution_status,
            "first_resolved": self.first_resolved,
            "created_round": self.created_round,
        }
        if include_private:
            data["parameters"] = dict(self.parameters)
            data["trigger_condition"] = self.trigger_condition
            data["expiry_condition"] = self.expiry_condition
        return data


@dataclass(frozen=True)
class EffectResolution:
    effect_id: str
    status: str
    success: bool
    reason: str | None = None
    disc_consumed: bool = False
    disc_effect_id: str | None = None


@dataclass(frozen=True)
class ScoreModifier:
    modifier_id: str
    owner_player_id: object
    additive_points: int = 0
    multiplier: str = "1"
    source_instance_id: str | None = None
    applied: bool = False

    def __post_init__(self):
        if self.additive_points < 0:
            raise ValueError("additive_points cannot be negative")
        Decimal(str(self.multiplier))


class EffectResolver:
    """Resolve effects through trusted handlers in activation sequence order."""

    def __init__(self):
        self._handlers = {}
        self._disc_resolver = None

    def register_handler(self, skill_id, handler):
        if not callable(handler):
            raise TypeError("Effect handler must be callable")
        self._handlers[skill_id] = handler

    def register_test_handler(self, skill_id, handler):
        """Explicitly named injection point for trusted tests only."""
        self.register_handler(skill_id, handler)

    def set_disc_resolver(self, resolver):
        if resolver is not None and not callable(resolver):
            raise TypeError("DISC resolver must be callable")
        self._disc_resolver = resolver

    def resolve(self, effect, event, context=None):
        if effect.resolution_status != "pending":
            return EffectResolution(
                effect.effect_id,
                effect.resolution_status,
                effect.resolution_status == "resolved",
                "Effect is no longer pending",
            )
        disc = None
        if self._disc_resolver is not None:
            disc = self._disc_resolver(effect, event, context)
        if disc:
            disc_effect_id = getattr(disc, "effect_id", None)
            effect.resolution_status = "cancelled"
            return EffectResolution(
                effect.effect_id,
                "cancelled",
                False,
                "Cancelled by DISC",
                True,
                disc_effect_id,
            )
        handler = self._handlers.get(effect.skill_id)
        if handler is None:
            raise ValueError(f"Skill effect is not implemented: {effect.skill_id}")
        result = handler(effect, event, context)
        if isinstance(result, EffectResolution):
            status = result.status
            success = result.success
            reason = result.reason
        elif result is False:
            status = "expired"
            success = False
            reason = "Trigger condition was not satisfied"
        else:
            status = "resolved"
            success = True
            reason = None
        effect.resolution_status = status
        if success:
            effect.first_resolved = True
        return EffectResolution(effect.effect_id, status, success, reason)

    def resolve_all(self, effects, event, context=None):
        results = []
        for effect in sorted(effects, key=lambda item: item.activation_sequence):
            if effect.resolution_status == "pending":
                results.append(self.resolve(effect, event, context))
        return tuple(results)


def apply_score_modifiers(base_scores, modifiers):
    """Apply additive points then all multipliers with explicit half-up rounding."""
    grouped = {player_id: [] for player_id in base_scores}
    for modifier in modifiers:
        if modifier.applied:
            continue
        grouped.setdefault(modifier.owner_player_id, []).append(modifier)
    result = {}
    for player_id, base in base_scores.items():
        value = Decimal(base) + sum(
            (Decimal(item.additive_points) for item in grouped.get(player_id, ())),
            Decimal(0),
        )
        for modifier in grouped.get(player_id, ()):
            value *= Decimal(str(modifier.multiplier))
        result[player_id] = int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return result
