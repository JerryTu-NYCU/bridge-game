"""Data-only mapping from authorized events to safe visual feedback."""

import re

from bridge_game.skills.registry import build_default_registry

SKILL_CUES = {
    1: "Pass 標記",
    2: "強制牌提示",
    3: "強制牌提示",
    4: "牌背重洗",
    5: "順時鐘交換",
    6: "公開手牌更新",
    7: "私人牌海已解鎖",
    8: "本輪加分 +20",
    9: "手牌順序更新",
    10: "功能牌移動",
    11: "私人查詢完成",
    12: "決鬥狀態",
    13: "本輪倍率 ×1.25",
    14: "本墩王牌切換",
    15: "Flash：白牌位置模式",
    16: "座位與隊伍交換",
    17: "DISC 抵銷",
    18: "預測成功：倍率 ×1.25",
    19: "首引權轉移",
    20: "出牌撤回，請重新出牌",
    21: "首引花色限制",
    22: "贏墩資格更新",
    23: "偶數牌墩：倍率 ×1.5",
    24: "奇數牌墩：倍率 ×1.5",
    25: "座位交換",
}

# Reviewable visual contract for all 25 definitions.  These values describe
# presentation timing, not gameplay duration.  Continuous state is rendered
# from PlayerView and therefore survives the short announcement animation.
SKILL_FEEDBACK_SPECS = {
    number: {
        "activation_seconds": 1.8,
        "effect_seconds": 1.15,
        "notification_seconds": 3.8,
        "persistent": number in {6, 7, 8, 9, 13, 14, 15, 19, 21},
        "visibility": "public" if number <= 13 else "authorized-result",
    }
    for number in range(1, 26)
}


def safe_event_text(event):
    """Return a non-secret, human-readable notification for one authorized event.

    Event payloads have already passed the server's visibility filter.  This
    helper deliberately ignores secret parameters, card mappings and private
    card lists even when they happen to be present in an authorized payload.
    """
    event = event or {}
    event_type = event.get("event_type", "")
    payload = event.get("payload") or {}
    number = payload.get("skill_number")
    if number is None:
        match = re.fullmatch(r"skill_(\d{1,2})", str(payload.get("skill_id", "")))
        number = int(match.group(1)) if match else None
    try:
        cue = SKILL_CUES.get(int(number)) if number is not None else None
    except (TypeError, ValueError):
        cue = None
    if event_type == "CARD_RETRACTED":
        return SKILL_CUES[20]
    if event_type in {"SKILL_CANCELLED_BY_DISC", "SKILL_DISC_RESOLVED"}:
        return "DISC：已抵銷一項功能牌效果"
    if event_type in {
        "SKILL_EFFECT_RESOLVED",
        "SKILL_PARITY_RESOLVED",
        "SKILL_PREDICTION_HIT",
        "SKILL_ACTIVATED",
        "SKILL_HANDS_REDEALT",
        "SKILL_HAND_DISPLAY_SHUFFLED",
        "SKILL_FLASH_APPLIED",
        "SKILL_TRUMP_OVERRIDE_APPLIED",
        "SKILL_LEADERSHIP_TRANSFERRED",
        "SKILL_LEAD_SUIT_RESTRICTION_APPLIED",
        "SKILL_DUEL_ESTABLISHED",
        "SKILL_WINNER_ELIGIBILITY_UPDATED",
        "SKILL_SEATS_SWAPPED",
        "SKILL_SEAT_TEAM_SWAPPED",
        "SKILL_HANDS_REDEALT",
        "SKILL_HAND_REVEALED",
        "SKILL_HAND_DISPLAY_SHUFFLED",
        "SKILL_EXCHANGE_COMPLETED",
        "SKILL_EFFECT_FAILED",
    }:
        # A name is only read from an already authorized public/private event;
        # secret deployment envelopes never enter this branch.  Activation
        # events from the public cards carry skill_id, so the registry fills
        # in the canonical player-facing name without duplicating definitions.
        name = payload.get("skill_name")
        if name is None and number is not None and event_type == "SKILL_ACTIVATED":
            try:
                name = build_default_registry().by_number(number).name
            except (KeyError, TypeError, ValueError):
                name = None
        if name and cue:
            return f"{name}：{cue}"
        return cue or "功能牌效果生效"
    if event_type == "SKILL_EFFECT_ENDED":
        return cue or "功能牌效果結束"
    if event_type == "TRICK_COMPLETED":
        return "一墩完成"
    if event_type == "ROUND_COMPLETED":
        return "本輪結算完成"
    return cue if event_type in {"SKILL_FLASH_APPLIED", "SKILL_SEATS_SWAPPED", "SKILL_SEAT_TEAM_SWAPPED"} else None
