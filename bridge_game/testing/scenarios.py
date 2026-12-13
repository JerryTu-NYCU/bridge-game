"""Trusted, reproducible Phase 6A/6B skill play scenarios.

The setup hook only runs inside a locally-created :class:`GameServer`; normal
remote clients cannot alter hands, ownership, or the skill pool.
"""

import argparse
from collections import Counter
import random
import threading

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
        raise ValueError(f"Unknown Phase 6A scenario: {scenario_name}") from error
    if not engine.skills_enabled or engine.phase.value != "skill_selection":
        raise ValueError("Scenario setup requires a skill-enabled selection window")

    window = engine.skill_engine.windows.active_secret_window
    pool = engine.skill_engine.pool
    for number, owner_id in spec["owners"].items():
        desired = _instance_for_number(engine, number)
        current_owner = desired.offer_player_id if desired.location == SkillLocation.OFFER else None
        if desired.location == SkillLocation.REWARD:
            replacement_id = next(
                item.instance_id
                for item in pool.all_instances
                if item.location == SkillLocation.POOL
            )
            pool._move(replacement_id, SkillLocation.REWARD, reward_round=desired.reward_round)
            engine.skill_engine.reward_instance_id = replacement_id
            pool._move(desired.instance_id, SkillLocation.POOL)
            current_owner = None
        if current_owner == owner_id:
            continue
        old_id = window.allowed_choices[owner_id][0]
        target_choices = list(window.allowed_choices[owner_id])
        target_choices[0] = desired.instance_id
        if current_owner is not None:
            source_choices = [
                item for item in window.allowed_choices[current_owner]
                if item != desired.instance_id
            ]
            source_choices.append(old_id)
            pool._move(old_id, SkillLocation.OFFER, offer_player_id=current_owner)
            window.allowed_choices[current_owner] = tuple(source_choices)
        else:
            pool._move(old_id, SkillLocation.POOL)
        pool._move(desired.instance_id, SkillLocation.OFFER, offer_player_id=owner_id)
        window.allowed_choices[owner_id] = tuple(target_choices)
    pool.assert_conservation()


class ScenarioBotPolicy(BotPolicy):
    def __init__(self, desired_numbers=(), scenario_name=None, seed=None):
        super().__init__(seed=seed)
        self.desired_numbers = tuple(desired_numbers)
        self.scenario_name = scenario_name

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
        if window.get("phase") == "BEFORE_PLAY" and window.get("player_id") == view.get("player_id"):
            available = {
                item.get("skill_number"): item
                for item in view.get("skill_hand", ())
                if item.get("instance_id") in window.get("allowed_skill_ids", ())
            }
            if self.scenario_name == "scenario_07" and 7 in available and view.get("trick_number", 1) <= 1:
                return self._request("SKIP_SKILL", {"window_id": view["action_window"]}, view, include_state_revision=False)
            if self.scenario_name in {
                "scenario_17_05", "scenario_02_05", "scenario_16_05"
            } and 5 in available:
                return self._request(
                    "USE_SKILL",
                    {"window_id": view["action_window"], "instance_id": available[5]["instance_id"], "skill_parameters": {"count": 1}},
                    view,
                    include_state_revision=False,
                )
            if self.scenario_name in {
                "scenario_17", "scenario_17_05", "scenario_17_02",
                "scenario_17_02_20", "scenario_17_16_final",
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
            if 20 in available:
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
        action = super().choose_action(view)
        return action


def _policy_for(player_id, scenario_name, seed):
    desired = [number for number, owner in SCENARIOS[scenario_name]["owners"].items() if owner == player_id]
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


def run_external_scenario_bots(scenario_name, host="127.0.0.1", port=8765, seed=42, timeout=None):
    """Attach three scenario-aware bots after a human has taken P1."""
    if scenario_name not in SCENARIOS:
        raise ValueError(f"Unknown Phase 6A scenario: {scenario_name}")
    bots = [
        BotClient(
            host=host,
            port=port,
            name=f"Scenario-Bot-{player_id}",
            policy=_policy_for(player_id, scenario_name, seed * 100 + index),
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
    parser = argparse.ArgumentParser(description="Phase 6A/6B trusted skill scenarios")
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
            print(f"Phase 6A 情境：{args.scenario}；請先連入一位真人，再執行同情境的 --bots 連入三個 Bot。")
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
            f"disc_cancellations={len(result.skill_cancellations)}"
        )
    used = Counter()
    resolved = Counter()
    failed = Counter()
    cancelled = Counter()
    seen_used = set()
    seen_resolved = set()
    seen_failed = set()
    seen_cancelled = set()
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
    print(
        "技能統計："
        + "；".join(
            f"#{number:02d} 使用{used[number]} 成功{resolved[number]} "
            f"自然失效{failed[number]} 被DISC抵銷{cancelled[number]}"
            for number in sorted(set(used) | set(resolved) | set(failed) | set(cancelled))
        )
    )
    return 0 if all(result.completed for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
