"""Trusted, reproducible Phase 6A/6B skill play scenarios.

The setup hook only runs inside a locally-created :class:`GameServer`; normal
remote clients cannot alter hands, ownership, or the skill pool.
"""

import argparse
from collections import Counter
import random
import threading

from bridge_game.cards.card import Card, Rank, Suit
from bridge_game.network.server import GameServer
from bridge_game.skills.instance import SkillLocation
from bridge_game.testing.bot_client import BotClient
from bridge_game.testing.bot_policy import BotPolicy


SCENARIOS = {
    "scenario_13": {"owners": {13: "P1"}},
    "scenario_07": {"owners": {7: "P1"}},
    "scenario_05": {"owners": {5: "P1"}},
    "scenario_02": {"owners": {2: "P1"}},
    "scenario_02_05": {"owners": {2: "P1", 5: "P2"}},
    "scenario_01": {"owners": {1: "P1"}},
    "scenario_01_end": {"owners": {1: "P4"}},
    "scenario_03": {"owners": {3: "P1"}},
    "scenario_02_03": {"owners": {2: "P1", 3: "P2"}},
    "scenario_17_02_03": {"owners": {17: "P3", 2: "P1", 3: "P2"}},
    "scenario_03_20": {"owners": {3: "P1", 20: "P2"}},
    "scenario_08": {"owners": {8: "P1"}},
    "scenario_08_13": {"owners": {8: "P1", 13: "P1"}},
    "scenario_08_16": {"owners": {8: "P1", 16: "P2"}},
    "scenario_10": {"owners": {10: "P1", 25: "P2"}},
    "scenario_10_trap": {"owners": {10: "P1", 17: "P2"}},
    "scenario_11": {"owners": {11: "P1"}},
    "scenario_17": {"owners": {17: "P1"}},
    "scenario_17_05": {"owners": {17: "P1", 5: "P2"}},
    "scenario_17_02": {"owners": {17: "P1", 2: "P2"}},
    "scenario_20": {"owners": {20: "P1"}},
    "scenario_20_target": {"owners": {20: "P2"}},
    "scenario_02_20": {"owners": {2: "P1", 20: "P2"}},
    "scenario_17_02_20": {"owners": {17: "P1", 2: "P2", 20: "P4"}},
    "scenario_16": {"owners": {16: "P1"}},
    "scenario_16_05": {"owners": {16: "P1", 5: "P2"}},
    "scenario_16_final": {"owners": {16: "P1"}},
    "scenario_17_16_final": {"owners": {17: "P1", 16: "P2"}},
    "scenario_17_20": {"owners": {17: "P1", 20: "P2"}},
    "scenario_04": {"owners": {4: "P1"}},
    "scenario_04_02": {"owners": {4: "P1", 2: "P2"}},
    "scenario_06": {"owners": {6: "P1"}},
    "scenario_06_05": {"owners": {6: "P1", 5: "P2"}},
    "scenario_06_04": {"owners": {6: "P1", 4: "P2"}},
    "scenario_06_20": {"owners": {6: "P1", 20: "P2"}},
    "scenario_09": {"owners": {9: "P1"}},
    "scenario_09_04": {"owners": {9: "P1", 4: "P2"}},
    "scenario_09_05": {"owners": {9: "P1", 5: "P2"}},
    "scenario_09_16": {"owners": {9: "P1", 16: "P2"}},
    "scenario_14": {"owners": {14: "P1"}},
    "scenario_14_nt": {"owners": {14: "P1"}},
    "scenario_14_02": {"owners": {14: "P1", 2: "P2"}},
    "scenario_19": {"owners": {19: "P1"}},
    "scenario_19_16": {"owners": {19: "P1", 16: "P2"}},
    "scenario_21": {"owners": {21: "P1"}},
    "scenario_19_21": {"owners": {19: "P1", 21: "P2"}},
    "scenario_14_21": {"owners": {14: "P1", 21: "P2"}},
    "scenario_21_05": {"owners": {21: "P1", 5: "P2"}},
    "scenario_14_19_21": {"owners": {14: "P1", 19: "P2", 21: "P3"}},
    "scenario_15": {"owners": {15: "P1"}},
    "scenario_15_02": {"owners": {15: "P1", 2: "P2"}},
    "scenario_15_21": {"owners": {15: "P1", 21: "P2"}},
    "scenario_15_04": {"owners": {15: "P1", 4: "P2"}},
    "scenario_15_05": {"owners": {15: "P1", 5: "P2"}},
    "scenario_15_06": {"owners": {15: "P1", 6: "P2"}},
    "scenario_15_09": {"owners": {15: "P1", 9: "P2"}},
    "scenario_15_20": {"owners": {15: "P1", 20: "P2"}},
    "scenario_17_15": {"owners": {17: "P2", 15: "P1"}},
    "scenario_18": {"owners": {18: "P1"}},
    "scenario_18_pass": {"owners": {18: "P1"}},
    "scenario_18_13": {"owners": {18: "P1", 13: "P1"}},
    "scenario_23": {"owners": {23: "P1"}},
    "scenario_24": {"owners": {24: "P1"}},
    "scenario_23_20": {"owners": {23: "P1", 20: "P2"}},
    "scenario_23_24": {"owners": {23: "P1", 24: "P1"}},
    "scenario_all_multipliers": {"owners": {13: "P1", 18: "P1", 23: "P1", 24: "P1"}},
    "scenario_12": {"owners": {12: "P1"}},
    "scenario_12_fallback": {"owners": {12: "P1"}},
    "scenario_12_14": {"owners": {12: "P1", 14: "P2"}},
    "scenario_12_17": {"owners": {12: "P1", 17: "P2"}},
    "scenario_22": {"owners": {22: "P1"}},
    # The trusted post-selection hook grants 20 to P1 as a second held card;
    # the normal three-choice window still selects 22 through the Action API.
    "scenario_22_20": {"owners": {22: "P1"}},
    "scenario_22_17": {"owners": {22: "P1", 17: "P2"}},
    "scenario_12_22": {"owners": {12: "P1", 22: "P2"}},
    "scenario_12_23": {"owners": {12: "P1", 23: "P2"}},
    "scenario_22_24": {"owners": {22: "P1", 24: "P2"}},
    "scenario_25": {"owners": {25: "P1"}},
    "scenario_25_05": {"owners": {25: "P1", 5: "P2"}},
    "scenario_25_16": {"owners": {25: "P1", 16: "P2"}},
    "scenario_16_25": {"owners": {16: "P1", 25: "P2"}},
    "scenario_25_19": {"owners": {25: "P1", 19: "P2"}},
    "scenario_25_final": {"owners": {25: "P1"}},
}


def _instance_for_number(engine, number):
    matches = [item for item in engine.skill_engine.pool.all_instances if item.skill_number == number]
    if len(matches) != 1 and number != 13:
        raise ValueError(f"Scenario expected one physical card for skill {number:02d}")
    return matches[0]


def configure_scenario(engine, scenario_name):
    """Put the requested physical cards into deterministic round-one offers."""
    try:
        spec = SCENARIOS[scenario_name]
    except KeyError as error:
        raise ValueError(f"Unknown skill scenario: {scenario_name}") from error
    if not engine.skills_enabled or engine.phase.value != "skill_selection":
        raise ValueError("Scenario setup requires a skill-enabled selection window")

    window = engine.skill_engine.windows.active_secret_window
    pool = engine.skill_engine.pool
    desired_by_owner = {}
    for number, owner_id in spec["owners"].items():
        desired_by_owner.setdefault(owner_id, []).append(_instance_for_number(engine, number).instance_id)

    # Rebuild only the trusted round-one OFFER layout.  This also handles two
    # requested cards belonging to the same owner without accidentally
    # removing the first card when replacing the same candidate slot twice.
    for instance_id in tuple(pool.ids_at(SkillLocation.OFFER)):
        pool._move(instance_id, SkillLocation.POOL)
    available = list(pool.ids_at(SkillLocation.POOL))
    desired_ids = {instance_id for ids in desired_by_owner.values() for instance_id in ids}
    for instance_id in desired_ids:
        desired = pool.get(instance_id)
        if desired.location == SkillLocation.REWARD:
            replacement_id = next(
                item.instance_id
                for item in pool.all_instances
                if item.location == SkillLocation.POOL and item.instance_id != instance_id
            )
            pool._move(replacement_id, SkillLocation.REWARD, reward_round=desired.reward_round)
            engine.skill_engine.reward_instance_id = replacement_id
            # ``available`` was captured before the replacement was moved.
            # Remove it so a reward card cannot be placed into an OFFER and
            # returned to POOL while reward_instance_id still points to it.
            if replacement_id in available:
                available.remove(replacement_id)
            pool._move(instance_id, SkillLocation.POOL)
            available.append(instance_id)
    for instance_id in desired_ids:
        if instance_id not in available:
            raise ValueError(f"Scenario card {instance_id} is not available")
        available.remove(instance_id)
    new_choices = {}
    for owner_id in window.participant_ids:
        choices = list(desired_by_owner.get(owner_id, ()))
        while len(choices) < 3:
            choices.append(available.pop(0))
        new_choices[owner_id] = tuple(choices)
        for instance_id in choices:
            pool._move(instance_id, SkillLocation.OFFER, offer_player_id=owner_id)
    window.allowed_choices = new_choices
    pool.assert_conservation()
    if scenario_name in {"scenario_23", "scenario_24"}:
        return lambda configured_engine: _configure_parity_hands(
            configured_engine, scenario_name
        )
    if scenario_name in {"scenario_12", "scenario_12_fallback", "scenario_12_14", "scenario_12_17"}:
        return lambda configured_engine: _configure_duel_hands(configured_engine)
    if scenario_name in {"scenario_22", "scenario_22_17", "scenario_12_22", "scenario_12_23", "scenario_22_24"}:
        return lambda configured_engine: _configure_prediction_hands(
            configured_engine,
            scenario_name,
        )
    if scenario_name == "scenario_22_20":
        return lambda configured_engine: _configure_prediction_and_replay_hands(
            configured_engine
        )
    if scenario_name == "scenario_all_multipliers":
        return lambda configured_engine: _configure_all_multiplier_cards(
            configured_engine
        )


def configure_custom_scenario(engine, assignments):
    """Configure a trusted GUI practice offer from explicit skill ownership.

    ``assignments`` is a mapping of fixed Player IDs (P1..P4) to skill
    numbers.  It only changes the first-round offer window and therefore uses
    the same SkillPool conservation path as the named scenarios.  It is
    intentionally callable only through a locally-created ``GameServer``.
    """
    if not engine.skills_enabled or engine.phase.value != "skill_selection":
        raise ValueError("Custom scenario setup requires skill selection")
    if not isinstance(assignments, dict):
        raise TypeError("assignments must be a mapping")
    player_ids = {player.player_id for player in engine.players}
    normalized = {}
    for player_id, numbers in assignments.items():
        if player_id not in player_ids:
            raise ValueError(f"Unknown custom scenario player: {player_id}")
        values = tuple(int(number) for number in (numbers or ()))
        if len(values) > 3:
            raise ValueError("Each custom practice player may receive at most three cards")
        normalized[player_id] = values

    pool = engine.skill_engine.pool
    window = engine.skill_engine.windows.active_secret_window
    for instance_id in tuple(pool.ids_at(SkillLocation.OFFER)):
        pool._move(instance_id, SkillLocation.POOL)

    desired_by_owner = {}
    selected_instance_ids = set()
    for owner_id, numbers in normalized.items():
        desired_by_owner[owner_id] = []
        for number in numbers:
            candidates = [
                item for item in pool.all_instances
                if item.skill_number == number
                and item.location in {SkillLocation.POOL, SkillLocation.REWARD}
                and item.instance_id not in selected_instance_ids
            ]
            if not candidates:
                raise ValueError(f"No available physical skill card for #{number:02d}")
            instance = candidates[0]
            if instance.location == SkillLocation.REWARD:
                replacement = next(
                    item for item in pool.all_instances
                    if item.location == SkillLocation.POOL
                    and item.instance_id not in {
                        selected for values in desired_by_owner.values() for selected in values
                    }
                )
                pool._move(replacement.instance_id, SkillLocation.REWARD, reward_round=instance.reward_round)
                engine.skill_engine.reward_instance_id = replacement.instance_id
                pool._move(instance.instance_id, SkillLocation.POOL)
            desired_by_owner[owner_id].append(instance.instance_id)
            selected_instance_ids.add(instance.instance_id)

    desired_ids = {item for values in desired_by_owner.values() for item in values}
    available = [
        item.instance_id for item in pool.all_instances
        if item.location == SkillLocation.POOL and item.instance_id not in desired_ids
    ]
    new_choices = {}
    for owner_id in window.participant_ids:
        choices = list(desired_by_owner.get(owner_id, ()))
        while len(choices) < 3:
            if not available:
                raise ValueError("Not enough physical skill cards for custom offers")
            choices.append(available.pop(0))
        new_choices[owner_id] = tuple(choices)
        for instance_id in choices:
            pool._move(instance_id, SkillLocation.OFFER, offer_player_id=owner_id)
    window.allowed_choices = new_choices
    pool.assert_conservation()


class AssignedScenarioBotPolicy(BotPolicy):
    """Choose assigned cards when offered, then use the normal view policy."""

    def __init__(self, desired_numbers=(), seed=None):
        super().__init__(seed=seed)
        self.desired_numbers = tuple(int(number) for number in desired_numbers)

    def choose_action(self, view):
        if view.get("current_phase") == "skill_selection":
            candidates = view.get("skill_candidates", ())
            for candidate in candidates:
                if candidate.get("skill_number") in self.desired_numbers:
                    return self._request(
                        "SELECT_SKILL",
                        {
                            "window_id": view.get("action_window"),
                            "instance_id": candidate.get("instance_id"),
                        },
                        view,
                        include_state_revision=True,
                    )
        return super().choose_action(view)


def run_external_assigned_bots(assignments, host="127.0.0.1", port=8765, seed=42, timeout=None, action_delay=0.0):
    """Attach three ordinary TCP bots for a trusted custom practice setup."""
    if not isinstance(assignments, dict):
        raise TypeError("assignments must be a mapping")
    bots = []
    for index, player_id in enumerate(("P2", "P3", "P4"), 2):
        bots.append(
            BotClient(
                host=host,
                port=port,
                name=f"Practice-Bot-{index - 1}",
                policy=AssignedScenarioBotPolicy(assignments.get(player_id, ()), seed=seed * 100 + index),
                action_delay=max(0.0, float(action_delay)),
            )
        )
    threads = [threading.Thread(target=bot.run, kwargs={"timeout": timeout}, daemon=True) for bot in bots]
    try:
        for bot, thread in zip(bots, threads):
            thread.start()
            while bot.result.player_id is None:
                if bot.result.error:
                    raise RuntimeError(bot.result.error)
                threading.Event().wait(0.01)
        for thread in threads:
            thread.join(None if timeout is None else timeout + 2)
        return [bot.result for bot in bots]
    finally:
        for bot in bots:
            bot.stop()
        for thread in threads:
            thread.join(1)


def _configure_parity_hands(engine, scenario_name):
    """Trusted post-selection setup for deterministic parity TCP scenarios."""
    suit_hands = {
        Suit.CLUBS: list(Rank),
        Suit.DIAMONDS: list(Rank),
        Suit.HEARTS: list(Rank),
        Suit.SPADES: list(Rank),
    }
    for player, suit in zip(engine.players, Suit):
        player.hand.cards[:] = [Card(suit, rank) for rank in suit_hands[suit]]


def _assign_prefix_hands(engine, prefixes):
    all_cards = [Card(suit, rank) for suit in Suit for rank in Rank]
    used = {card for cards in prefixes.values() for card in cards}
    if len(used) != sum(len(cards) for cards in prefixes.values()):
        raise ValueError("Scenario prefix hands contain duplicate cards")
    remaining = [card for card in all_cards if card not in used]
    hands = {player_id: list(cards) for player_id, cards in prefixes.items()}
    for player in engine.players:
        cards = hands.setdefault(player.player_id, [])
        while len(cards) < 13:
            cards.append(remaining.pop(0))
    if remaining or any(len(cards) != 13 for cards in hands.values()):
        raise ValueError("Scenario prefix hand allocation did not use a full deck")
    for player in engine.players:
        player.hand.cards[:] = hands[player.player_id]


def _configure_duel_hands(engine):
    # P1 and P3 have no eligible lead/trump card; A-spade beats Q-diamond
    # under skill 12's special fallback comparison.  Other cards remain a
    # complete 52-card deck so the scenario can continue normally.
    _assign_prefix_hands(
        engine,
        {
            "P1": [Card(Suit.SPADES, Rank.ACE)],
            "P2": [Card(Suit.CLUBS, Rank.KING)],
            "P3": [Card(Suit.DIAMONDS, Rank.QUEEN)],
            "P4": [Card(Suit.HEARTS, Rank.ACE)],
        },
    )


def _configure_prediction_hands(engine, scenario_name):
    predicted_rank = Rank.KING if scenario_name == "scenario_22_20" else Rank.ACE
    target_id = "P3" if scenario_name == "scenario_12_22" else "P2"
    prefixes = {
        "P1": [
            Card(Suit.CLUBS, Rank.ACE),
            Card(Suit.SPADES, Rank.TWO),
        ],
        "P2": [
            Card(Suit.CLUBS, Rank.TWO),
            Card(Suit.SPADES, Rank.THREE if target_id == "P3" else predicted_rank),
        ],
        "P3": [Card(Suit.CLUBS, Rank.THREE)],
        "P4": [Card(Suit.CLUBS, Rank.FOUR), Card(Suit.SPADES, Rank.FOUR)],
    }
    if target_id == "P3":
        prefixes[target_id].append(Card(Suit.SPADES, predicted_rank))
    _assign_prefix_hands(
        engine,
        prefixes,
    )


def _configure_prediction_and_replay_hands(engine):
    _configure_prediction_hands(engine, "scenario_22_20")
    replay_instance = _instance_for_number(engine, 20)
    engine.skill_engine.pool._move(
        replay_instance.instance_id,
        SkillLocation.HELD,
        owner_player_id="P1",
    )
    engine.skill_engine.pool.assert_conservation()


def _configure_all_multiplier_cards(engine):
    """Trusted setup for exercising all four score multipliers together."""
    _configure_parity_hands(engine, "scenario_all_multipliers")
    for number in (18, 23, 24):
        instance = _instance_for_number(engine, number)
        if instance.location != SkillLocation.HELD:
            engine.skill_engine.pool._move(
                instance.instance_id,
                SkillLocation.HELD,
                owner_player_id="P1",
            )
    engine.skill_engine.pool.assert_conservation()


class ScenarioBotPolicy(BotPolicy):
    TARGETED_SCENARIOS = {
        "scenario_12", "scenario_12_fallback", "scenario_12_14", "scenario_12_17",
        "scenario_22", "scenario_22_20", "scenario_22_17", "scenario_12_22",
        "scenario_12_23", "scenario_22_24", "scenario_25", "scenario_25_05",
        "scenario_25_16", "scenario_16_25", "scenario_25_19", "scenario_25_final",
    }

    def __init__(self, desired_numbers=(), scenario_name=None, seed=None):
        super().__init__(seed=seed)
        self.desired_numbers = tuple(desired_numbers)
        self.scenario_name = scenario_name
        self._full_pass_completed = False

    def choose_action(self, view):
        if view.get("current_phase") == "skill_selection":
            candidates = view.get("skill_candidates", ())
            for candidate in candidates:
                if candidate.get("skill_number") in self.desired_numbers:
                    return self._request(
                        "SELECT_SKILL",
                        {"window_id": view.get("action_window"), "instance_id": candidate["instance_id"]},
                        view,
                        include_state_revision=True,
                    )
        window = view.get("skill_window") or {}
        if view.get("current_phase") == "player_turn" and self.scenario_name in {"scenario_23", "scenario_24", "scenario_all_multipliers"}:
            if self.scenario_name == "scenario_all_multipliers":
                target_ranks = {
                    2: {"P1": Rank.TWO.value, "P2": Rank.FOUR.value, "P3": Rank.SIX.value, "P4": Rank.EIGHT.value},
                    3: {"P1": Rank.ACE.value, "P2": Rank.THREE.value, "P3": Rank.FIVE.value, "P4": Rank.SEVEN.value},
                }.get(view.get("trick_number"), {})
                chosen_rank = target_ranks.get(view.get("player_id"))
            else:
                target_ranks = (
                    (Rank.TWO.value, Rank.FOUR.value)
                    if self.scenario_name == "scenario_23"
                    else (Rank.TWO.value, Rank.THREE.value)
                )
                trick_number = view.get("trick_number", 1)
                chosen_rank = target_ranks[trick_number - 1] if 1 <= trick_number <= 2 else None
            trick_number = view.get("trick_number", 1)
            if chosen_rank is not None:
                legal = view.get("legal_cards", ())
                candidates = [item for item in legal if item.get("rank") == chosen_rank]
                if candidates:
                    return self._request(
                        "PLAY_CARD",
                        {"card": candidates[0]},
                        view,
                    )
        if view.get("current_phase") == "player_turn" and self.scenario_name in {"scenario_22", "scenario_22_20", "scenario_12_22"}:
            trick_number = view.get("trick_number", 1)
            player_id = view.get("player_id")
            predicted_rank = 13 if self.scenario_name == "scenario_22_20" else 14
            # In the combined scenario, the BEFORE_PLAY window must deploy
            # skill 20 before P1 submits the deterministic second-trick card.
            # The normal skill-window branch below owns that action.
            if self.scenario_name == "scenario_12_22" and trick_number == 1:
                desired = None
            elif self.scenario_name == "scenario_22_20" and trick_number == 2:
                skill_window = view.get("skill_window") or {}
                if skill_window.get("phase") == "BEFORE_PLAY":
                    available_numbers = {
                        item.get("skill_number")
                        for item in view.get("skill_hand", ())
                        if item.get("instance_id") in skill_window.get("allowed_skill_ids", ())
                    }
                    if 20 in available_numbers:
                        pass
                    else:
                        skill_window = {}
                if skill_window.get("phase") == "BEFORE_PLAY":
                    # Let the skill-window handler below submit USE_SKILL.
                    desired = None
                else:
                    desired = {
                        (1, "P1"): ("Clubs", 14),
                        (1, "P2"): ("Clubs", 2),
                        (1, "P3"): ("Clubs", 3),
                        (1, "P4"): ("Clubs", 4),
                        (2, "P1"): ("Spades", 2),
                        (2, "P2"): ("Spades", predicted_rank),
                        (2, "P3"): ("Spades", 3),
                        (2, "P4"): ("Spades", 4),
                    }.get((trick_number, player_id))
            else:
                desired = {
                    (1, "P1"): ("Clubs", 14),
                    (1, "P2"): ("Clubs", 2),
                    (1, "P3"): ("Clubs", 3),
                    (1, "P4"): ("Clubs", 4),
                    (2, "P1"): ("Spades", 2),
                    (2, "P2"): ("Spades", predicted_rank if self.scenario_name != "scenario_12_22" else 3),
                    (2, "P3"): ("Spades", predicted_rank if self.scenario_name == "scenario_12_22" else 3),
                    (2, "P4"): ("Spades", 4),
                }.get((trick_number, player_id))
            if desired is not None:
                legal = view.get("legal_cards", ())
                candidates = [
                    item for item in legal
                    if item.get("suit") == desired[0] and item.get("rank") == desired[1]
                ]
                if candidates:
                    return self._request("PLAY_CARD", {"card": candidates[0]}, view)
        if window.get("phase") == "PRE_BIDDING" and window.get("player_id") == view.get("player_id"):
            available = {
                item.get("skill_number"): item
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }
            if 18 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[18]["instance_id"],
                        "skill_parameters": {"level": 1, "strain": "clubs"},
                    },
                    view,
                    include_state_revision=False,
                )
        if window.get("phase") == "POST_BIDDING" and window.get("player_id") == view.get("player_id"):
            available = {
                item.get("skill_number"): item
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }
            if self.scenario_name in {"scenario_all_multipliers"} and 13 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[13]["instance_id"],
                        "skill_parameters": {},
                    },
                    view,
                    include_state_revision=False,
                )
        if view.get("current_phase") == "bidding" and self.scenario_name in {"scenario_18", "scenario_18_13", "scenario_all_multipliers"}:
            if not any(item.get("bid") for item in view.get("bidding_history", ())):
                return self._request(
                    "BID",
                    {"level": 1, "strain": "clubs"},
                    view,
                )
        if view.get("current_phase") == "bidding" and self.scenario_name == "scenario_18_pass":
            if not self._full_pass_completed:
                if not any(item.get("bid") for item in view.get("bidding_history", ())):
                    self._full_pass_completed = True
                return self._request("PASS", {}, view)
            if not any(item.get("bid") for item in view.get("bidding_history", ())):
                return self._request("BID", {"level": 1, "strain": "clubs"}, view)
        if window.get("phase") == "BEFORE_BID" and window.get("player_id") == view.get("player_id"):
            available = {
                item.get("skill_number"): item
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }
            if self.scenario_name in {"scenario_01", "scenario_01_end"} and 1 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[1]["instance_id"],
                        "skill_parameters": {},
                    },
                    view,
                    include_state_revision=False,
                )
        if window.get("phase") == "BEFORE_PLAY" and window.get("player_id") == view.get("player_id"):
            available = {
                item.get("skill_number"): item
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }
            if self.scenario_name in self.TARGETED_SCENARIOS:
                desired_available = set(self.desired_numbers) & {
                    item.get("skill_number") for item in available.values()
                }
                if not desired_available:
                    return self._request(
                        "SKIP_SKILL",
                        {"window_id": view["action_window"]},
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {"scenario_12", "scenario_12_fallback", "scenario_12_14", "scenario_12_17", "scenario_12_22", "scenario_12_23"} and 12 in available:
                if self.scenario_name == "scenario_12_22" and view.get("trick_number", 1) == 1:
                    return self._request(
                        "SKIP_SKILL",
                        {"window_id": view["action_window"]},
                        view,
                        include_state_revision=False,
                    )
                targets = window.get("allowed_targets_12", ())
                if targets:
                    target_id = next(
                        (item["player_id"] for item in targets if item["player_id"] == "P3"),
                        targets[0]["player_id"],
                    )
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[12]["instance_id"],
                            "skill_parameters": {"target_player_id": target_id},
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {"scenario_22", "scenario_22_20", "scenario_22_17", "scenario_12_22", "scenario_22_24"} and 22 in available:
                targets = window.get("allowed_targets_22", ())
                if targets:
                    prediction_rank = 13 if self.scenario_name == "scenario_22_20" else 14
                    prediction_target = "P3" if self.scenario_name == "scenario_12_22" else "P2"
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[22]["instance_id"],
                            "skill_parameters": {
                                "target_player_id": prediction_target,
                                "card": {"suit": "Spades", "rank": prediction_rank},
                            },
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {"scenario_25", "scenario_25_05", "scenario_25_16", "scenario_16_25", "scenario_25_19", "scenario_25_final"} and 25 in available:
                targets = window.get("allowed_targets_25", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[25]["instance_id"],
                            "skill_parameters": {"target_player_id": targets[0]["player_id"]},
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name == "scenario_07" and 7 in available and view.get("trick_number", 1) <= 1:
                return self._request("SKIP_SKILL", {"window_id": view["action_window"]}, view, include_state_revision=False)
            if (
                self.scenario_name in {
                "scenario_17_05", "scenario_02_05", "scenario_16_05",
                "scenario_06_05", "scenario_09_05", "scenario_21_05", "scenario_15_05",
                }
                and 5 in available
            ):
                return self._request(
                    "USE_SKILL",
                    {"window_id": view["action_window"], "instance_id": available[5]["instance_id"], "skill_parameters": {"count": 1}},
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {
                "scenario_17", "scenario_17_05", "scenario_17_02",
                "scenario_17_02_20", "scenario_17_16_final", "scenario_17_02_03",
            } and 17 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[17]["instance_id"],
                        "skill_parameters": {},
                    },
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_14", "scenario_14_nt", "scenario_14_02", "scenario_14_21", "scenario_14_19_21"} and 14 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[14]["instance_id"],
                        "skill_parameters": {"trump": "no_trump" if self.scenario_name == "scenario_14_nt" else "hearts"},
                    },
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {
                "scenario_15", "scenario_15_02", "scenario_15_21", "scenario_15_04",
                "scenario_15_05", "scenario_15_06", "scenario_15_09", "scenario_15_20",
                "scenario_17_15",
            } and 15 in available:
                return self._request(
                    "USE_SKILL",
                    {"window_id": view["action_window"], "instance_id": available[15]["instance_id"], "skill_parameters": {}},
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_23", "scenario_23_20", "scenario_23_24", "scenario_all_multipliers"} and 23 in available:
                return self._request(
                    "USE_SKILL",
                    {"window_id": view["action_window"], "instance_id": available[23]["instance_id"], "skill_parameters": {}},
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_24", "scenario_all_multipliers"} and 24 in available:
                return self._request(
                    "USE_SKILL",
                    {"window_id": view["action_window"], "instance_id": available[24]["instance_id"], "skill_parameters": {}},
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_19", "scenario_19_16", "scenario_19_21", "scenario_14_19_21"} and 19 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[19]["instance_id"],
                        "skill_parameters": {},
                    },
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_21", "scenario_19_21", "scenario_14_21", "scenario_21_05", "scenario_14_19_21", "scenario_15_21"} and 21 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[21]["instance_id"],
                        "skill_parameters": {"suit": "hearts"},
                    },
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_14_02", "scenario_14_19_21", "scenario_15_02"} and 2 in available:
                targets = window.get("allowed_targets", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[2]["instance_id"],
                            "skill_parameters": {"target_player_id": targets[0]["player_id"]},
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {
                "scenario_04", "scenario_04_02", "scenario_06_04", "scenario_09_04", "scenario_15_04"
            } and 4 in available:
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[4]["instance_id"],
                        "skill_parameters": {},
                    },
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {
                "scenario_06", "scenario_06_05", "scenario_06_04", "scenario_06_20", "scenario_15_06"
            } and 6 in available:
                targets = window.get("allowed_targets_06", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[6]["instance_id"],
                            "skill_parameters": {
                                "target_player_id": targets[0]["player_id"]
                            },
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {
                "scenario_09", "scenario_09_04", "scenario_09_05", "scenario_09_16", "scenario_15_09"
            } and 9 in available:
                targets = window.get("allowed_targets_09", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[9]["instance_id"],
                            "skill_parameters": {
                                "target_player_id": targets[0]["player_id"]
                            },
                        },
                        view,
                        include_state_revision=False,
                    )
            if 20 in available and self.scenario_name in {"scenario_20", "scenario_20_target", "scenario_02_20", "scenario_17_02_20", "scenario_03_20", "scenario_17_20", "scenario_15_20", "scenario_23_20", "scenario_22_20"}:
                targets = window.get("allowed_targets_20", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[20]["instance_id"],
                            "skill_parameters": {
                                "target_player_id": targets[0]["player_id"]
                            },
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {"scenario_08", "scenario_08_13", "scenario_08_16"} and 8 in available:
                return self._request(
                    "USE_SKILL",
                    {"window_id": view["action_window"], "instance_id": available[8]["instance_id"], "skill_parameters": {}},
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_10", "scenario_10_trap"} and 10 in available:
                targets = window.get("allowed_targets_10", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[10]["instance_id"],
                            "skill_parameters": {"target_player_id": targets[0]["player_id"]},
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name == "scenario_11" and 11 in available and view.get("own_hand"):
                return self._request(
                    "USE_SKILL",
                    {
                        "window_id": view["action_window"],
                        "instance_id": available[11]["instance_id"],
                        "skill_parameters": {"card": view["own_hand"][0]},
                    },
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {"scenario_03", "scenario_02_03", "scenario_17_02_03", "scenario_03_20"} and 3 in available:
                targets = window.get("allowed_targets", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[3]["instance_id"],
                            "skill_parameters": {"target_player_id": targets[0]["player_id"]},
                        },
                        view,
                        include_state_revision=False,
                    )
            if 16 in available:
                if self.scenario_name in {"scenario_16_final", "scenario_17_16_final"} and view.get("trick_number", 1) < 13:
                    return self._request(
                        "SKIP_SKILL",
                        {"window_id": view["action_window"]},
                        view,
                        include_state_revision=False,
                    )
                targets = window.get("allowed_targets_16", ())
                if targets:
                    return self._request(
                        "USE_SKILL",
                        {
                            "window_id": view["action_window"],
                            "instance_id": available[16]["instance_id"],
                            "skill_parameters": {
                                "target_player_id": targets[0]["player_id"]
                            },
                        },
                        view,
                        include_state_revision=False,
                    )
            if self.scenario_name in {"scenario_23", "scenario_24"}:
                return self._request(
                    "SKIP_SKILL",
                    {"window_id": view["action_window"]},
                    view,
                    include_state_revision=False,
                )
        action = super().choose_action(view)
        return action


def _policy_for(player_id, scenario_name, seed):
    desired = [number for number, owner in SCENARIOS[scenario_name]["owners"].items() if owner == player_id]
    if scenario_name == "scenario_22_20" and player_id == "P1":
        desired = [22, 20]
    return ScenarioBotPolicy(desired, scenario_name=scenario_name, seed=seed)


def run_scenario(scenario_name, host="127.0.0.1", port=0, seed=42, timeout=60.0):
    """Run one deterministic four-Bot TCP scenario and return Bot results."""
    if scenario_name not in SCENARIOS:
        raise ValueError(f"Unknown Phase 6A scenario: {scenario_name}")
    server = GameServer(
        host=host,
        port=port,
        random_source=random.Random(seed),
        skills_enabled=True,
        scenario_setup=lambda engine: configure_scenario(engine, scenario_name),
    )
    server.start()
    bots = [
        BotClient(
            port=server.port,
            name=f"Scenario-{player_id}",
            policy=_policy_for(player_id, scenario_name, seed * 100 + index),
        )
        for index, player_id in enumerate(("P1", "P2", "P3", "P4"))
    ]
    threads = [threading.Thread(target=bot.run, kwargs={"timeout": timeout}, daemon=True) for bot in bots]
    try:
        for index, thread in enumerate(threads):
            thread.start()
            # Preserve P1/P2/P3/P4 assignment for the trusted scenario
            # policies.  The real clients are still ordinary TCP clients.
            while bots[index].result.player_id is None:
                if bots[index].result.error:
                    raise RuntimeError(bots[index].result.error)
                threading.Event().wait(0.01)
        for thread in threads:
            thread.join(timeout + 2)
        return [bot.result for bot in bots]
    finally:
        for bot in bots:
            bot.stop()
        for thread in threads:
            thread.join(1)
        server.stop()


def run_external_scenario_bots(scenario_name, host="127.0.0.1", port=8765, seed=42, timeout=None, action_delay=0.0):
    """Attach three scenario-aware bots after a human has taken P1."""
    if scenario_name not in SCENARIOS:
        raise ValueError(f"Unknown Phase 6A scenario: {scenario_name}")
    bots = [
        BotClient(
            host=host,
            port=port,
            name=f"Scenario-Bot-{player_id}",
            policy=_policy_for(player_id, scenario_name, seed * 100 + index),
            action_delay=max(0.0, float(action_delay)),
        )
        for index, player_id in enumerate(("P2", "P3", "P4"), 2)
    ]
    threads = [threading.Thread(target=bot.run, kwargs={"timeout": timeout}, daemon=True) for bot in bots]
    try:
        for bot, thread in zip(bots, threads):
            thread.start()
            while bot.result.player_id is None:
                if bot.result.error:
                    raise RuntimeError(bot.result.error)
                threading.Event().wait(0.01)
        for thread in threads:
            thread.join(None if timeout is None else timeout + 2)
        return [bot.result for bot in bots]
    finally:
        for bot in bots:
            bot.stop()
        for thread in threads:
            thread.join(1)


def build_argument_parser():
    parser = argparse.ArgumentParser(description="Trusted Phase 6A/6B/7A/7B/7C skill scenarios")
    parser.add_argument("--scenario", choices=tuple(SCENARIOS))
    parser.add_argument("--server", action="store_true", help="Start a scenario server for one human plus three bots")
    parser.add_argument("--bots", action="store_true", help="Attach three scenario-aware bots to an existing scenario server")
    parser.add_argument("--all-bots", action="store_true", help="Run four scripted Bot Clients with an in-process scenario server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--timeout", type=float, default=60.0)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    if not args.scenario or sum((args.server, args.bots, args.all_bots)) != 1:
        print("請指定 --scenario 及 --server、--bots 或 --all-bots")
        return 2
    if args.server:
        server = GameServer(
            host=args.host,
            port=args.port,
            random_source=random.Random(args.seed),
            skills_enabled=True,
            scenario_setup=lambda engine: configure_scenario(engine, args.scenario),
        )
        try:
            server.start()
            print(server.startup_message())
            print(f"技能情境：{args.scenario}；請先連入一位真人，再執行同情境的 --bots 連入三個 Bot。")
            server.wait_until_stopped()
        except KeyboardInterrupt:
            pass
        finally:
            server.stop()
        return 0
    if args.bots:
        results = run_external_scenario_bots(
            args.scenario,
            args.host,
            args.port,
            args.seed,
            timeout=None if args.timeout <= 0 else args.timeout,
        )
    else:
        results = run_scenario(args.scenario, args.host, args.port, args.seed, args.timeout)
    for result in results:
        print(
            f"{result.name}: completed={result.completed} rounds={len(result.round_results)} "
            f"tricks={result.trick_count} error={result.error} "
            f"skill_activations={len(result.skill_activations)} "
            f"resolved={len(result.skill_resolutions)} "
            f"natural_failures={len(result.skill_failures)} "
            f"disc_cancellations={len(result.skill_cancellations)} "
            f"rejected={len(result.skill_rejections)}"
        )
    used = Counter()
    resolved = Counter()
    failed = Counter()
    cancelled = Counter()
    rejected = Counter()
    seen_used = set()
    seen_resolved = set()
    seen_failed = set()
    seen_cancelled = set()
    seen_rejected = set()
    for result in results:
        for event in result.skill_activations:
            key = (
                event.get("effect_id") or event.get("instance_id"),
                event.get("skill_id"),
                event.get("activation_sequence"),
            )
            if key in seen_used:
                continue
            seen_used.add(key)
            number = event.get("skill_number") or str(event.get("skill_id", "")).split("_")[-1]
            if not str(number).isdigit():
                continue
            used[int(number)] += 1
        for event in result.skill_resolutions:
            number = event.get("skill_number") or str(event.get("skill_id", "")).split("_")[-1]
            key = event.get("effect_id") or (event.get("skill_id"), event.get("status"))
            if key in seen_resolved:
                continue
            seen_resolved.add(key)
            if not str(number).isdigit():
                continue
            resolved[int(number)] += 1
        for event in result.skill_failures:
            number = event.get("skill_number") or str(event.get("skill_id", "")).split("_")[-1]
            key = event.get("effect_id") or (event.get("skill_id"), event.get("status"))
            if key in seen_failed:
                continue
            seen_failed.add(key)
            if not str(number).isdigit():
                continue
            failed[int(number)] += 1
        for event in result.skill_cancellations:
            number = event.get("skill_number") or str(event.get("skill_id", "")).split("_")[-1]
            key = (event.get("effect_id"), event.get("disc_effect_id"))
            if key in seen_cancelled:
                continue
            seen_cancelled.add(key)
            if not str(number).isdigit():
                continue
            cancelled[int(number)] += 1
            disc_number = event.get("disc_skill_number", 17)
            cancelled[int(disc_number)] += 1
        for event in result.skill_rejections:
            number = event.get("skill_number")
            key = (result.name, event.get("request_id"))
            if key in seen_rejected or not str(number).isdigit():
                continue
            seen_rejected.add(key)
            rejected[int(number)] += 1
    print(
        "技能統計："
        + "；".join(
            f"#{number:02d} 使用{used[number]} 成功{resolved[number]} "
            f"自然失效{failed[number]} 被DISC抵銷{cancelled[number]} 拒絕{rejected[number]}"
            for number in sorted(set(used) | set(resolved) | set(failed) | set(cancelled) | set(rejected))
        )
    )
    return 0 if all(result.completed for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
