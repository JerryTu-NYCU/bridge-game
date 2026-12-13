"""CLI and helpers for real-TCP bot games and stress runs."""

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
import random
import threading
import time

from bridge_game.network.server import GameServer
from bridge_game.testing.bot_client import BotClient


IMPLEMENTED_SKILL_NUMBERS = tuple(range(1, 26))
IMPLEMENTED_SKILL_NUMBERS = tuple(
    number for number in IMPLEMENTED_SKILL_NUMBERS if number not in {0}
)


@dataclass
class SimulationGameResult:
    game_number: int
    seed: int
    completed: bool
    rounds: int
    tricks: int
    errors: list[str] = field(default_factory=list)
    timed_out: bool = False
    final_results_match: bool = False
    skill_stats: dict = field(default_factory=dict)


def _skill_number(event):
    number = event.get("skill_number")
    if number is not None:
        return int(number)
    skill_id = str(event.get("skill_id", ""))
    suffix = skill_id.rsplit("_", 1)[-1]
    return int(suffix) if suffix.isdigit() else None


def _collect_skill_stats(results):
    stats = defaultdict(lambda: {
        "used": 0,
        "resolved": 0,
        "natural_failed": 0,
        "disc_cancelled": 0,
        "disc_cancellations": 0,
        "rejected": 0,
    })
    seen = {
        "used": set(),
        "resolved": set(),
        "natural_failed": set(),
        "disc_cancelled": set(),
        "rejected": set(),
    }

    for result in results:
        for event in result.skill_activations:
            number = _skill_number(event)
            key = event.get("effect_id") or (
                event.get("instance_id"),
                event.get("activation_sequence"),
            )
            if number is not None and key not in seen["used"]:
                seen["used"].add(key)
                stats[number]["used"] += 1
        for event in result.skill_resolutions:
            number = _skill_number(event)
            key = event.get("effect_id")
            if number is not None and key not in seen["resolved"]:
                seen["resolved"].add(key)
                stats[number]["resolved"] += 1
        for event in result.skill_failures:
            number = _skill_number(event)
            key = event.get("effect_id")
            if number is not None and key not in seen["natural_failed"]:
                seen["natural_failed"].add(key)
                stats[number]["natural_failed"] += 1
        for event in result.skill_cancellations:
            target_number = _skill_number(event)
            key = (event.get("effect_id"), event.get("disc_effect_id"))
            if key in seen["disc_cancelled"]:
                continue
            seen["disc_cancelled"].add(key)
            if target_number is not None:
                stats[target_number]["disc_cancelled"] += 1
            disc_number = event.get("disc_skill_number", 17)
            stats[int(disc_number)]["disc_cancellations"] += 1
        for event in result.skill_rejections:
            number = _skill_number(event)
            key = (result.name, event.get("request_id"))
            if number is not None and key not in seen["rejected"]:
                seen["rejected"].add(key)
                stats[number]["rejected"] += 1
    for number in IMPLEMENTED_SKILL_NUMBERS:
        stats[number]
    return {number: dict(values) for number, values in stats.items()}


def run_bot_game(
    host="127.0.0.1",
    port=0,
    seed=42,
    names=None,
    action_delay=0.0,
    timeout=60.0,
    skills_enabled=False,
):
    """Run four BotClients against a newly-created real TCP GameServer."""
    names = tuple(names or ("Bot-A", "Bot-B", "Bot-C", "Bot-D"))
    if len(names) != 4:
        raise ValueError("A complete bot game requires exactly four names")

    server = GameServer(
        host=host,
        port=port,
        random_source=random.Random(seed),
        skills_enabled=skills_enabled,
    )
    server.start()
    connect_host = "127.0.0.1" if host in {"0.0.0.0", "localhost"} else host
    bots = [
        BotClient(
            host=connect_host,
            port=server.port,
            name=name,
            seed=seed * 100 + index,
            action_delay=action_delay,
        )
        for index, name in enumerate(names)
    ]
    threads = [
        threading.Thread(target=bot.run, kwargs={"timeout": timeout}, daemon=True)
        for bot in bots
    ]
    started = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=max(0.1, timeout + 1.0))
    elapsed = time.monotonic() - started
    for bot in bots:
        bot.stop()
    for thread in threads:
        thread.join(timeout=1.0)
        if thread.is_alive():
            bot_errors = "Bot thread did not stop before cleanup"
            break
    else:
        bot_errors = None
    try:
        results = [bot.result for bot in bots]
        errors = [
            f"{result.name}: {result.error}"
            for result in results
            if result.error is not None
        ]
        if bot_errors is not None:
            errors.append(bot_errors)
        final_results = [result.final_result for result in results if result.final_result is not None]
        rounds = max((len(result.round_results) for result in results), default=0)
        tricks = max((result.trick_count for result in results), default=0)
        completed = bool(results) and all(result.completed for result in results)
        return SimulationGameResult(
            game_number=1,
            seed=seed,
            completed=completed,
            rounds=rounds,
            tricks=tricks,
            errors=errors,
            timed_out=any(
                result.error is not None and "timed out" in result.error
                for result in results
            ),
            final_results_match=bool(final_results)
            and len(final_results) == 4
            and all(result == final_results[0] for result in final_results),
            skill_stats=_collect_skill_stats(results) if skills_enabled else {},
        )
    finally:
        server.stop()


def run_external_bots(
    host="127.0.0.1",
    port=8765,
    bot_count=3,
    seed=42,
    action_delay=0.0,
    timeout=None,
):
    """Connect three bots to an already-running server for human play."""
    if bot_count != 3:
        raise ValueError("External-server mode is intended for exactly three bots")
    bots = [
        BotClient(
            host=host,
            port=port,
            name=f"Bot-{index + 1}",
            seed=seed * 100 + index,
            action_delay=action_delay,
        )
        for index in range(bot_count)
    ]
    threads = [
        threading.Thread(target=bot.run, kwargs={"timeout": timeout}, daemon=True)
        for bot in bots
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        if timeout is None:
            thread.join()
        else:
            thread.join(timeout=max(0.1, timeout + 1.0))
    for bot in bots:
        bot.stop()
    return [bot.result for bot in bots]


def run_stress(
    games=10,
    seed=42,
    host="127.0.0.1",
    port=0,
    timeout=60.0,
    skills_enabled=False,
):
    """Run independent four-bot games and return per-game reports."""
    if games < 1:
        raise ValueError("games must be at least 1")
    reports = []
    for game_number in range(1, games + 1):
        game_seed = seed + game_number - 1
        report = run_bot_game(
            host=host,
            port=port,
            seed=game_seed,
            timeout=timeout,
            skills_enabled=skills_enabled,
        )
        report.game_number = game_number
        reports.append(report)
    return reports


def _print_game_report(report):
    status = "PASS" if report.completed else "FAIL"
    print(
        f"Game {report.game_number}: {status} | seed={report.seed} | "
        f"rounds={report.rounds} | tricks={report.tricks} | "
        f"final_results_match={report.final_results_match}"
    )
    for error in report.errors:
        print(f"  error: {error}")
    if report.skill_stats:
        print("  skills: " + "; ".join(
            f"#{number:02d} used={values['used']} resolved={values['resolved']} "
            f"natural_failed={values['natural_failed']} disc_cancelled={values['disc_cancelled']} "
            f"disc_cancellations={values['disc_cancellations']} rejected={values['rejected']}"
            for number, values in sorted(report.skill_stats.items())
        ))


def build_argument_parser():
    parser = argparse.ArgumentParser(description="Bridge Game bot and stress simulation")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--bots", type=int, choices=(3, 4), default=4)
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--delay", type=float, default=0.0, help="Bot action delay in seconds")
    parser.add_argument(
        "--timeout",
        type=float,
        default=0.0,
        help=(
            "Automated game deadline in seconds. For --bots 3, 0 means no "
            "deadline while waiting for the human; automated games default to 60s."
        ),
    )
    parser.add_argument(
        "--skills",
        action="store_true",
        help="Enable the Phase 6A/6B/7A-1/7A-2/7B-1 implemented skill effects",
    )
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    if args.games < 1:
        print("--games must be at least 1")
        return 2
    if args.bots == 3:
        if args.games != 1:
            print("--bots 3 attaches to one existing server and supports only one game")
            return 2
        host = args.host or "127.0.0.1"
        port = args.port if args.port is not None else 8765
        print(f"Connecting three bots to existing server {host}:{port}")
        results = run_external_bots(
            host=host,
            port=port,
            seed=args.seed,
            action_delay=args.delay,
            timeout=None if args.timeout <= 0 else args.timeout,
        )
        for result in results:
            print(
                f"{result.name}: completed={result.completed} "
                f"rounds={len(result.round_results)} tricks={result.trick_count} "
                f"error={result.error}"
            )
        return 0 if all(result.completed for result in results) else 1

    host = args.host or "127.0.0.1"
    port = args.port if args.port is not None else 0
    started = time.monotonic()
    reports = run_stress(
        games=args.games,
        seed=args.seed,
        host=host,
        port=port,
        timeout=args.timeout if args.timeout > 0 else 60.0,
        skills_enabled=args.skills,
    )
    for report in reports:
        _print_game_report(report)
    elapsed = time.monotonic() - started
    successful = sum(report.completed for report in reports)
    failed = len(reports) - successful
    print(
        f"Summary: games={len(reports)} successful={successful} failed={failed} "
        f"rounds={sum(report.rounds for report in reports)} "
        f"tricks={sum(report.tricks for report in reports)} "
        f"timeouts={sum(report.timed_out for report in reports)} "
        f"elapsed={elapsed:.2f}s"
    )
    all_numbers = sorted({number for report in reports for number in report.skill_stats})
    if all_numbers:
        print("Skill summary: " + "; ".join(
            f"#{number:02d} used={sum(report.skill_stats.get(number, {}).get('used', 0) for report in reports)} "
            f"resolved={sum(report.skill_stats.get(number, {}).get('resolved', 0) for report in reports)} "
            f"natural_failed={sum(report.skill_stats.get(number, {}).get('natural_failed', 0) for report in reports)} "
            f"disc_cancelled={sum(report.skill_stats.get(number, {}).get('disc_cancelled', 0) for report in reports)} "
            f"disc_cancellations={sum(report.skill_stats.get(number, {}).get('disc_cancellations', 0) for report in reports)} "
            f"rejected={sum(report.skill_stats.get(number, {}).get('rejected', 0) for report in reports)}"
            for number in sorted(set(all_numbers) | set(IMPLEMENTED_SKILL_NUMBERS))
        ))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
