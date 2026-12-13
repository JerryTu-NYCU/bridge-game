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
    # V4.1 leaves the exact delayed trigger points for 19/21 open.  These
    # values document the Phase 7B-1 temporary interpretation in one place.
    "skill_19_trigger_starts_after_deployment_trick": True,
    "skill_19_leadership_resolves_at_next_trick_start": True,
    "skill_21_checks_after_leadership_and_immediate_skills": True,
    "negative_half_rounding": "away_from_zero",
    # V4.1 does not define an all-pass prediction.  Phase 7B-2 accepts only
    # ordinary 1..7 contracts and consumes a failed prediction on all-pass.
    "skill_18_all_pass_prediction": "temporarily_disallowed",
    # During Flash, 05 reveals only counts in its private result, not card
    # faces or the new opaque positions.
    "skill_05_flash_private_result": "counts_only",
    # Phase 7C keeps the V4.1 ordering explicit: 12/22 operate by set
    # intersection and 16/25 share the activation-sequence order at the same
    # boundary.  This does not introduce a general conflict priority system.
    "skill_12_22_winner_eligibility": "intersection_then_exclusion",
    "skill_16_25_boundary_order": "activation_sequence",
}
