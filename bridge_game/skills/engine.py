"""Authoritative lifecycle coordinator for the optional skill-card system."""

from bridge_game.skills.effects import (
    ActiveEffect,
    EffectResolver,
    ScoreModifier,
    apply_score_modifiers,
)
from bridge_game.skills.inventory import SkillInventory
from bridge_game.skills.pool import SkillPool
from bridge_game.skills.windows import SkillWindowError, SkillWindowManager
from bridge_game.game.serialization import card_to_dict


class SkillEngine:
    """Own skill-card state while GameEngine remains the game-flow controller."""

    def __init__(self, player_ids, random_source=None, enabled=False, registry=None):
        self.player_ids = tuple(player_ids)
        if len(self.player_ids) != len(set(self.player_ids)):
            raise ValueError("SkillEngine player IDs must be unique")
        self.enabled = bool(enabled)
        self.pool = SkillPool(registry=registry, random_source=random_source)
        self.windows = SkillWindowManager()
        self.effects = []
        self.score_modifiers = []
        self.resolver = EffectResolver()
        self.round_number = None
        self.reward_instance_id = None
        self.selection_window_id = None
        self._activation_sequence = 0
        self._effect_counter = 0
        self.public_events = []
        self.private_events = {player_id: [] for player_id in self.player_ids}
        self.selected_instance_ids = {}
        self.history_permissions = set()
        self.exchange_context = None

    def set_disc_resolver(self, resolver):
        """Install the authoritative DISC eligibility hook.

        The hook is deliberately kept on the shared ``EffectResolver``.  The
        GameEngine supplies the game-specific trigger checks, while this
        object remains the sole owner of effect/card lifecycle state.
        """
        self.resolver.set_disc_resolver(resolver)

    @property
    def action_window(self):
        if not self.enabled:
            return None
        if self.windows.active_secret_window is not None:
            return self.windows.active_secret_window.window_id
        for window in self.windows._activation_windows.values():
            if not window.closed:
                return window.window_id
        return None

    @property
    def skill_pool(self):
        return self.pool

    @property
    def active_effects(self):
        return tuple(self.effects)

    @property
    def activation_sequence(self):
        return self._activation_sequence

    @property
    def selection_complete(self):
        window = self.windows.active_secret_window
        return window is None and self.selection_window_id is not None

    @property
    def active_secret_window(self):
        return self.windows.active_secret_window

    def start_round(self, round_number):
        if not self.enabled:
            return None
        if self.windows.active_secret_window is not None:
            raise ValueError("Previous skill selection is still active")
        self.round_number = round_number
        self.selected_instance_ids = {}
        self.reward_instance_id = self.pool.reserve_reward(round_number)
        offers = self.pool.draw_candidates(self.player_ids, cards_per_player=3)
        window = self.windows.open_secret_choice(
            round_number,
            self.player_ids,
            offers,
        )
        self.selection_window_id = window.window_id
        self._emit_public(
            "SKILL_SELECTION_OPENED",
            {
                "round_number": round_number,
                "window_id": window.window_id,
                "participant_count": len(self.player_ids),
                "reward_instance_id": self.reward_instance_id,
            },
        )
        for player_id, instance_ids in offers.items():
            self._emit_private(
                player_id,
                "SKILL_CANDIDATES_RECEIVED",
                {
                    "window_id": window.window_id,
                    "instance_ids": list(instance_ids),
                },
            )
        self.pool.assert_conservation()
        return window

    prepare_round = start_round

    def submit_selection(self, player_id, window_id, instance_id):
        if not self.enabled:
            raise SkillWindowError("Skill mode is disabled")
        if window_id != self.selection_window_id:
            raise SkillWindowError("Selection window is not current")
        complete = self.windows.submit_secret_choice(window_id, player_id, instance_id)
        self._emit_private(
            player_id,
            "SKILL_SELECTION_SUBMITTED",
            {"window_id": window_id},
        )
        self.selected_instance_ids[player_id] = instance_id
        if not complete:
            return False
        selections = self.windows.close_secret_choice(window_id)
        self.pool.finalize_selections(selections)
        self._emit_public(
            "SKILL_SELECTION_COMPLETED",
            {"round_number": self.round_number, "window_id": window_id},
        )
        self.pool.assert_conservation()
        return True

    handle_selection = submit_selection

    def reward_view(self):
        if self.reward_instance_id is None:
            return None
        instance = self.pool.get(self.reward_instance_id)
        return instance.public_dict()

    def settle_reward(self, contract_met, declarer_id):
        if not self.enabled or self.reward_instance_id is None:
            return None
        instance_id = self.reward_instance_id
        self.reward_instance_id = None
        if contract_met:
            self.pool.claim_reward(declarer_id, instance_id)
            self._emit_public(
                "SKILL_REWARD_CLAIMED",
                {"instance_id": instance_id, "player_id": declarer_id},
            )
            return instance_id
        self.pool.return_rewards()
        self._emit_public(
            "SKILL_REWARD_RETURNED",
            {"instance_id": instance_id},
        )
        return None

    def end_round(self):
        if not self.enabled:
            return
        for effect in tuple(self.effects):
            if effect.resolution_status == "pending":
                definition = self.pool.get(effect.instance_id).definition
                if definition.is_trap:
                    self._emit_private(
                        effect.owner_player_id,
                        "SKILL_EFFECT_ENDED",
                        {
                            "effect_id": effect.effect_id,
                            "skill_id": effect.skill_id,
                            "skill_number": definition.skill_number,
                            "status": "expired",
                        },
                    )
                effect.resolution_status = "expired"
            if effect.resolution_status in {"resolved", "cancelled", "expired"}:
                if effect.instance_id in self.pool.active_ids():
                    self.pool.return_active(effect.instance_id)
        self.effects = [effect for effect in self.effects if effect.resolution_status == "pending"]
        self.score_modifiers = []
        self.history_permissions.clear()
        self.exchange_context = None
        self.pool.assert_conservation()

    def inventory(self, player_id):
        self._check_player(player_id)
        return SkillInventory(self.pool, player_id)

    def candidates_for(self, player_id):
        self._check_player(player_id)
        window = self.windows.active_secret_window
        if window is None:
            return ()
        return tuple(self.pool.get(instance_id) for instance_id in window.allowed_choices.get(player_id, ()))

    def available_skills(self, player_id, phase):
        self._check_player(player_id)
        return tuple(
            instance
            for instance in self.inventory(player_id).instances()
            if instance.definition.activation_phase == phase
            and instance.definition.implemented
            and instance.definition.skill_id in self.resolver._handlers
        )

    def open_activation_window(self, player_id, phase):
        if not self.enabled:
            return None
        available = self.available_skills(player_id, phase)
        if not available:
            return None
        window = self.windows.open_activation(
            self.round_number or 0,
            phase,
            player_id,
            tuple(instance.instance_id for instance in available),
        )
        self._emit_private(
            player_id,
            "SKILL_ACTIVATION_OPENED",
            {"window_id": window.window_id, "phase": phase},
        )
        return window

    def open_exchange_window(self, effect_id, participant_ids, count, seat_order, choices):
        if self.windows.active_secret_window is not None:
            raise SkillWindowError("A secret choice window is already active")
        if count not in {1, 2, 3}:
            raise SkillWindowError("Exchange count must be 1, 2, or 3")
        participant_ids = tuple(participant_ids)
        choices = {player_id: tuple(cards) for player_id, cards in choices.items()}
        window = self.windows.open_secret_choice(
            self.round_number or 0,
            participant_ids,
            choices,
            phase="SKILL_EXCHANGE",
            window_prefix="skill-exchange",
        )
        self.exchange_context = {
            "effect_id": effect_id,
            "count": count,
            "participant_ids": participant_ids,
            "seat_order": tuple(seat_order),
            "window_id": window.window_id,
            "choices": choices,
        }
        self._emit_public(
            "SKILL_EXCHANGE_OPENED",
            {"skill_id": "skill_05", "count": count, "participant_count": len(participant_ids)},
        )
        return window

    def submit_exchange(self, player_id, window_id, cards):
        context = self.exchange_context
        if context is None or window_id != context["window_id"]:
            raise SkillWindowError("Exchange window is not current")
        window = self.windows.secret_window(window_id)
        selected = tuple(cards)
        if len(selected) != context["count"]:
            raise SkillWindowError(
                f"Exactly {context['count']} cards must be selected"
            )
        window.submit_many(player_id, selected)
        self._emit_private(
            player_id,
            "SKILL_EXCHANGE_SUBMITTED",
            {"window_id": window_id, "count": len(selected)},
        )
        return window.complete

    def exchange_submissions(self):
        context = self.exchange_context
        if context is None:
            return {}
        return dict(self.windows.secret_window(context["window_id"]).submissions)

    def close_exchange(self):
        context = self.exchange_context
        if context is None:
            raise SkillWindowError("No exchange is active")
        window = self.windows.secret_window(context["window_id"])
        window.close()
        return dict(window.submissions)

    def grant_history_access(self, player_id):
        self._check_player(player_id)
        self.history_permissions.add(player_id)

    def has_history_access(self, player_id):
        return player_id in self.history_permissions

    def skip_skill(self, player_id, window_id):
        window = self.windows.activation_window(window_id)
        if window.player_id != player_id:
            raise SkillWindowError("Player cannot skip another player's skill window")
        return self.windows.submit_activation(window_id, "SKIP_SKILL")

    def use_skill(self, player_id, window_id, instance_id, parameters=None):
        window = self.windows.activation_window(window_id)
        if window.player_id != player_id:
            raise SkillWindowError("Player cannot use another player's skill window")
        instance = self.pool.get(instance_id)
        if not instance.definition.implemented or instance.definition.skill_id not in self.resolver._handlers:
            raise SkillWindowError("Skill effect is not implemented")
        submission = self.windows.submit_activation(
            window_id,
            "USE_SKILL",
            instance_id=instance_id,
            parameters=parameters,
        )
        self._activation_sequence += 1
        self._effect_counter += 1
        parameters = dict(parameters or {})
        target_player_ids = tuple(parameters.get("target_player_ids", ()))
        if not target_player_ids and parameters.get("target_player_id") is not None:
            target_player_ids = (parameters["target_player_id"],)
        effect = ActiveEffect(
            effect_id=f"effect_{self._effect_counter}",
            instance_id=instance_id,
            skill_id=instance.skill_id,
            owner_player_id=player_id,
            target_player_ids=target_player_ids,
            parameters=parameters,
            activation_sequence=self._activation_sequence,
            activation_phase=window.phase,
            trigger_condition=instance.definition.trigger_condition,
            expiry_condition=instance.definition.expiry_rule,
            created_round=self.round_number,
        )
        self.pool.activate(player_id, instance_id, effect.effect_id)
        self.effects.append(effect)
        activation_payload = {
            "activation_sequence": effect.activation_sequence,
        }
        public_parameters = {
            key: value
            for key, value in (parameters or {}).items()
            if key in {"count", "target_player_id"}
        }
        if public_parameters:
            activation_payload["parameters"] = public_parameters
        if instance.definition.is_trap:
            # Deployment of a trap is private.  A successful trap effect may
            # later publish its own reveal event through the resolver.
            self._emit_private(
                player_id,
                "SKILL_TRAP_DEPLOYED",
                {
                    "skill_id": instance.skill_id,
                    "instance_id": instance_id,
                    **activation_payload,
                },
            )
        else:
            self._emit_public(
                "SKILL_ACTIVATED",
                {
                    "skill_id": instance.skill_id,
                    "instance_id": instance_id,
                    "player_id": player_id,
                    **activation_payload,
                },
            )
        return submission, effect

    def resolve_event(self, phase, event_type, payload=None):
        event = {"phase": phase, "event_type": event_type, "payload": dict(payload or {})}
        results = self.resolver.resolve_all(self.effects, event, self)
        for result in results:
            if result.status in {"resolved", "cancelled", "expired"}:
                effect = next(item for item in self.effects if item.effect_id == result.effect_id)
                if effect.instance_id in self.pool.active_ids():
                    self.pool.return_active(effect.instance_id)
                definition = self.pool.get(effect.instance_id).definition
                event_type = "SKILL_EFFECT_RESOLVED" if result.success else "SKILL_EFFECT_ENDED"
                if result.disc_consumed:
                    disc_effect = next(
                        (
                            item for item in self.effects
                            if item.effect_id == result.disc_effect_id
                        ),
                        None,
                    )
                    if disc_effect is not None:
                        disc_effect.resolution_status = "cancelled"
                        if disc_effect.instance_id in self.pool.active_ids():
                            self.pool.return_active(disc_effect.instance_id)
                    disc_definition = (
                        self.pool.get(disc_effect.instance_id).definition
                        if disc_effect is not None
                        else None
                    )
                    self._emit_public(
                        "SKILL_CANCELLED_BY_DISC",
                        {
                            "effect_id": result.effect_id,
                            "skill_id": effect.skill_id,
                            "skill_number": definition.skill_number,
                            "skill_name": definition.name,
                            "owner_player_id": effect.owner_player_id,
                            "disc_effect_id": result.disc_effect_id,
                            "disc_skill_id": disc_effect.skill_id if disc_effect else "skill_17",
                            "disc_skill_number": disc_definition.skill_number if disc_definition else 17,
                            "disc_skill_name": disc_definition.name if disc_definition else "光碟 DISC",
                            "disc_owner_id": disc_effect.owner_player_id if disc_effect else None,
                        },
                    )
                elif definition.is_trap and not result.success:
                    self._emit_private(
                        effect.owner_player_id,
                        event_type,
                        {
                            "effect_id": result.effect_id,
                            "status": result.status,
                            "skill_id": effect.skill_id,
                            "skill_number": definition.skill_number,
                        },
                    )
                else:
                    self._emit_public(
                        event_type,
                        {
                            "effect_id": result.effect_id,
                            "status": result.status,
                            "skill_id": effect.skill_id,
                            "skill_number": definition.skill_number,
                            "skill_name": definition.name,
                            "owner_player_id": effect.owner_player_id,
                            "target_player_ids": list(effect.target_player_ids),
                        },
                    )
        self.pool.assert_conservation()
        return results

    def resolve(self, phase, event_type, payload=None):
        return self.resolve_event(phase, event_type, payload)

    def assert_conservation(self):
        return self.pool.assert_conservation()

    def register_handler(self, skill_id, handler, *, implemented=True):
        """Register a trusted effect handler and mark its skill implemented."""
        definition = self.pool.registry.get(skill_id)
        if implemented and not definition.implemented:
            from dataclasses import replace

            replacement = replace(definition, implemented=True, effect_handler=skill_id)
            definitions = [
                replacement if item.skill_id == skill_id else item
                for item in self.pool.registry
            ]
            self.pool.registry = type(self.pool.registry)(definitions)
            for instance in self.pool.instances.values():
                if instance.skill_id == skill_id:
                    instance.definition = replacement
        self.resolver.register_test_handler(skill_id, handler)

    def register_test_handler(self, skill_id, handler, *, implemented=True):
        """Trusted injection for tests and future Phase 6 implementations."""
        self.register_handler(skill_id, handler, implemented=implemented)

    def add_score_modifier(self, modifier):
        if not isinstance(modifier, ScoreModifier):
            raise TypeError("modifier must be a ScoreModifier")
        if any(item.modifier_id == modifier.modifier_id for item in self.score_modifiers):
            raise ValueError("Duplicate score modifier ID")
        self.score_modifiers.append(modifier)

    def apply_score_modifiers(self, base_scores):
        return apply_score_modifiers(base_scores, self.score_modifiers)

    def view_for(self, player_id):
        self._check_player(player_id)
        if not self.enabled:
            return {
                "skills_enabled": False,
                "skill_hand": [],
                "skill_candidates": [],
                "skill_selected_instance_id": None,
                "skill_reward": None,
                "skill_actions": [],
                "skill_window": None,
                "public_skill_effects": [],
                "private_skill_events": [],
                "private_active_effects": [],
            }
        secret_window = self.windows.active_secret_window
        activation = next(
            (
                window for window in self.windows._activation_windows.values()
                if not window.closed and window.player_id == player_id
            ),
            None,
        )
        skill_actions = []
        if (
            secret_window is not None
            and secret_window.phase == "SKILL_SELECTION"
            and player_id in secret_window.participant_ids
            and player_id not in secret_window.submissions
        ):
            skill_actions.append("SELECT_SKILL")
        if (
            secret_window is not None
            and secret_window.phase == "SKILL_EXCHANGE"
            and player_id in secret_window.participant_ids
            and player_id not in secret_window.submissions
        ):
            skill_actions.append("SUBMIT_SECRET_CHOICE")
        if activation is not None:
            skill_actions.extend(("USE_SKILL", "SKIP_SKILL"))
        skill_window = None
        if secret_window is not None:
            skill_window = secret_window.to_view(player_id)
            if secret_window.phase == "SKILL_EXCHANGE":
                skill_window["choice_count"] = self.exchange_context["count"]
                skill_window["allowed_cards"] = [
                    card_to_dict(card)
                    for card in self.exchange_context["choices"].get(player_id, ())
                ]
                my_choice = secret_window.submissions.get(player_id)
                skill_window["my_choice"] = [card_to_dict(card) for card in (my_choice or ())]
        return {
            "skills_enabled": True,
            "skill_hand": self.inventory(player_id).to_view(),
            "skill_candidates": (
                [instance.private_dict() for instance in self.candidates_for(player_id)]
                if secret_window is None or secret_window.phase == "SKILL_SELECTION"
                else []
            ),
            "skill_selected_instance_id": self.selected_instance_ids.get(player_id),
            "skill_reward": self.reward_view(),
            "skill_actions": skill_actions,
            "skill_window": skill_window if secret_window is not None else (
                activation.to_view() if activation is not None else None
            ),
            "public_skill_effects": [
                {
                    **effect.to_dict(include_private=False),
                    "skill_number": self.pool.get(effect.instance_id).skill_number,
                    "name": self.pool.get(effect.instance_id).definition.name,
                    "effect_summary": self.pool.get(effect.instance_id).definition.effect_summary,
                }
                for effect in self.effects
                if effect.resolution_status == "pending"
                and not self.pool.get(effect.instance_id).definition.is_trap
            ],
            "private_skill_events": [
                event.to_dict()
                for event in self.private_events.get(player_id, ())[-16:]
            ],
            "private_active_effects": [
                {
                    **effect.to_dict(include_private=True),
                    "skill_number": self.pool.get(effect.instance_id).skill_number,
                    "name": self.pool.get(effect.instance_id).definition.name,
                    "effect_summary": self.pool.get(effect.instance_id).definition.effect_summary,
                }
                for effect in self.effects
                if effect.owner_player_id == player_id
                and effect.resolution_status == "pending"
            ],
        }

    def _check_player(self, player_id):
        if player_id not in self.player_ids:
            raise ValueError("Unknown skill player")

    def _emit_public(self, event_type, payload):
        from bridge_game.game.events import GameEvent

        event = GameEvent(event_type, payload)
        self.public_events.append(event)
        self.public_events = self.public_events[-32:]
        return event

    def _emit_private(self, player_id, event_type, payload):
        from bridge_game.game.events import GameEvent

        event = GameEvent(event_type, payload, recipient_player_id=player_id)
        events = self.private_events.setdefault(player_id, [])
        events.append(event)
        self.private_events[player_id] = events[-32:]
        return event
