"""Centralized temporary defaults for rules not yet confirmed in V4.1.

Keeping these values separate from the handlers makes later rule review a
small, explicit change instead of scattering assumptions across the engine.
"""


PHASE6B_RULE_DEFAULTS = {
    "disc_deployment_is_not_resolution": True,
    "disc_cannot_cancel_disc": True,
    "disc_priority": "earliest_deployment_among_eligible_discs",
    "force_effect_failure_allows_later_trap": True,
    "skill_16_recheck_enemy_at_resolution": True,
    "skill_20_withdrawn_card_is_not_formal_trick_card": True,
    "skill_20_public_state_restore_waits_for_skill_06": True,
    "negative_half_rounding": "away_from_zero",
}
