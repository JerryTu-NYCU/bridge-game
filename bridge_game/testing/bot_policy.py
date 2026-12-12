"""Deterministic, view-only policies for development bots."""

import random

from bridge_game.game.actions import ActionRequest, ActionType


class BotPolicy:
    """Choose legal actions using only one player's serialized PlayerView."""

    STRAINS = ("clubs", "diamonds", "hearts", "spades", "no_trump")

    def __init__(self, seed=None, random_source=None):
        if random_source is not None and seed is not None:
            raise ValueError("Pass either seed or random_source, not both")
        self.random = random_source or random.Random(seed)
        self._request_number = 0

    def choose_action(self, view):
        if not isinstance(view, dict):
            return None
        if view.get("current_phase") == "skill_selection":
            if "SELECT_SKILL" not in view.get("skill_actions", ()):
                return None
            candidates = view.get("skill_candidates", ())
            if not candidates:
                return None
            candidate = self.random.choice(tuple(candidates))
            return self._request(
                ActionType.SELECT_SKILL,
                {
                    "window_id": view.get("action_window"),
                    "instance_id": candidate.get("instance_id"),
                },
                view,
                include_state_revision=True,
            )
        if view.get("current_player_id") != view.get("player_id"):
            return None
        window = view.get("action_window")
        if not window:
            return None

        phase = view.get("current_phase")
        if phase == "bidding":
            return self._choose_bid(view, window)
        if phase == "player_turn":
            legal_cards = view.get("legal_cards") or []
            if not legal_cards:
                return None
            card = self.random.choice(legal_cards)
            return self._request(
                ActionType.PLAY_CARD,
                {"card": card},
                view,
            )
        return None

    def _choose_bid(self, view, window):
        highest_bid = None
        for entry in view.get("bidding_history", ()):
            bid = entry.get("bid") if isinstance(entry, dict) else None
            if bid is not None:
                highest_bid = bid
        if highest_bid is None:
            return self._request(
                ActionType.BID,
                {
                    "level": 1,
                    "strain": self.random.choice(self.STRAINS),
                },
                view,
            )
        return self._request(ActionType.PASS, {}, view)

    def _request(self, action_type, parameters, view, include_state_revision=True):
        self._request_number += 1
        return ActionRequest(
            request_id=f"bot-{self._request_number}",
            action_type=action_type,
            parameters=parameters,
            expected_action_window=view.get("action_window"),
            expected_state_revision=(
                view.get("state_revision") if include_state_revision else None
            ),
        )


class ScriptedBotPolicy(BotPolicy):
    """Optional fixed-window action source for future scenario tests.

    ``script`` may be a mapping from action-window strings to either an
    ``ActionRequest`` or a callable receiving the current PlayerView.  When a
    window is not scripted, the normal deterministic policy is used.
    """

    def __init__(self, script=None, seed=None, random_source=None):
        super().__init__(seed=seed, random_source=random_source)
        self.script = dict(script or {})

    def choose_action(self, view):
        window = view.get("action_window") if isinstance(view, dict) else None
        scripted = self.script.get(window)
        if scripted is not None:
            action = scripted(view) if callable(scripted) else scripted
            if not isinstance(action, ActionRequest):
                raise TypeError("Scripted bot actions must be ActionRequest objects")
            return action
        return super().choose_action(view)
