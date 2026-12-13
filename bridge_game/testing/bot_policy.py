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
        skill_window = view.get("skill_window") or {}
        if (
            skill_window.get("phase") == "SKILL_EXCHANGE"
            and "SUBMIT_SECRET_CHOICE" in view.get("skill_actions", ())
        ):
            allowed_cards = skill_window.get("allowed_cards", ())
            count = skill_window.get("choice_count", 0)
            if len(allowed_cards) < count:
                return None
            selected = list(allowed_cards[:count])
            return self._request(
                ActionType.SUBMIT_SECRET_CHOICE,
                {"window_id": view.get("action_window"), "cards": selected},
                view,
                include_state_revision=False,
            )
        if (
            skill_window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}
            and skill_window.get("player_id") == view.get("player_id")
            and "USE_SKILL" in view.get("skill_actions", ())
        ):
            allowed = set(skill_window.get("allowed_skill_ids", ()))
            owned = [item for item in view.get("skill_hand", ()) if item.get("instance_id") in allowed]
            if owned:
                chosen = self.random.choice(owned)
                parameters = {}
                number = chosen.get("skill_number")
                if number == 1:
                    if skill_window.get("phase") != "BEFORE_BID":
                        return self._request(
                            ActionType.SKIP_SKILL,
                            {"window_id": view.get("action_window")},
                            view,
                            include_state_revision=False,
                        )
                elif number in {2, 3}:
                    targets = skill_window.get("allowed_targets", ())
                    if targets:
                        parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                    else:
                        return self._request(
                            ActionType.SKIP_SKILL,
                            {"window_id": view.get("action_window")},
                            view,
                            include_state_revision=False,
                        )
                elif number == 5:
                    counts = skill_window.get("allowed_counts", (1,))
                    parameters["count"] = self.random.choice(tuple(counts))
                elif number == 4:
                    if skill_window.get("phase") != "BEFORE_PLAY":
                        return self._request(ActionType.SKIP_SKILL, {"window_id": view.get("action_window")}, view, include_state_revision=False)
                elif number in {6, 9}:
                    targets = skill_window.get(f"allowed_targets_{number:02d}", ())
                    if not targets:
                        return self._request(
                            ActionType.SKIP_SKILL,
                            {"window_id": view.get("action_window")},
                            view,
                            include_state_revision=False,
                        )
                    parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                elif number == 8:
                    if skill_window.get("phase") != "BEFORE_PLAY":
                        return self._request(ActionType.SKIP_SKILL, {"window_id": view.get("action_window")}, view, include_state_revision=False)
                elif number == 10:
                    targets = skill_window.get("allowed_targets_10", ())
                    if not targets:
                        return self._request(ActionType.SKIP_SKILL, {"window_id": view.get("action_window")}, view, include_state_revision=False)
                    parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                elif number == 11:
                    cards = view.get("own_hand", ())
                    if not cards:
                        return self._request(ActionType.SKIP_SKILL, {"window_id": view.get("action_window")}, view, include_state_revision=False)
                    parameters["card"] = self.random.choice(tuple(cards))
                elif number == 14:
                    trumps = skill_window.get("allowed_trumps", self.STRAINS)
                    parameters["trump"] = self.random.choice(tuple(trumps))
                elif number == 18:
                    parameters["level"] = 1
                    parameters["strain"] = "clubs"
                elif number in {15, 23, 24}:
                    pass
                elif number in {12, 25}:
                    targets = skill_window.get(
                        f"allowed_targets_{number:02d}",
                        skill_window.get("allowed_targets", ()),
                    )
                    if not targets:
                        return self._request(
                            ActionType.SKIP_SKILL,
                            {"window_id": view["action_window"]},
                            view,
                            include_state_revision=False,
                        )
                    parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                elif number == 22:
                    targets = skill_window.get("allowed_targets_22", ())
                    # Flash deliberately removes suit/rank from own_hand and
                    # leaves only opaque selection tokens.  A prediction is
                    # an ordinary card value, not a selection token; use a
                    # fixed legal card when the private hand is masked.
                    cards = [
                        {"suit": item.get("suit"), "rank": item.get("rank")}
                        for item in view.get("own_hand", ())
                        if item.get("suit") is not None and item.get("rank") is not None
                    ]
                    if not targets or not cards:
                        if not targets:
                            return self._request(
                                ActionType.SKIP_SKILL,
                                {"window_id": view["action_window"]},
                                view,
                                include_state_revision=False,
                            )
                        cards = [{"suit": "Clubs", "rank": 14}]
                    parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                    parameters["card"] = self.random.choice(tuple(cards))
                elif number == 19:
                    pass
                elif number == 21:
                    suits = skill_window.get("allowed_suits", self.STRAINS[:4])
                    parameters["suit"] = self.random.choice(tuple(suits))
                elif number == 20:
                    targets = skill_window.get("allowed_targets_20", ())
                    if not targets:
                        return self._request(
                            ActionType.SKIP_SKILL,
                            {"window_id": view.get("action_window")},
                            view,
                            include_state_revision=False,
                        )
                    parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                elif chosen.get("skill_number") == 16:
                    targets = skill_window.get("allowed_targets_16", ())
                    if not targets:
                        return self._request(
                            ActionType.SKIP_SKILL,
                            {"window_id": view.get("action_window")},
                            view,
                            include_state_revision=False,
                        )
                    parameters["target_player_id"] = self.random.choice(targets)["player_id"]
                return self._request(
                    ActionType.USE_SKILL,
                    {
                        "window_id": view.get("action_window"),
                        "instance_id": chosen.get("instance_id"),
                        "skill_parameters": parameters,
                    },
                    view,
                    include_state_revision=False,
                )
            if "SKIP_SKILL" in view.get("skill_actions", ()):
                return self._request(
                    ActionType.SKIP_SKILL,
                    {"window_id": view.get("action_window")},
                    view,
                    include_state_revision=False,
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
                ActionType.REPLAY_CARD if view.get("pending_replay") is not None else ActionType.PLAY_CARD,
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
