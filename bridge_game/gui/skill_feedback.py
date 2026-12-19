"""Data-only mapping from authorized views/events to safe visual feedback.

The GUI used to have a short event-to-string mapping here.  Phase 8F.4 keeps
that API, but adds a small presentation contract for the *current* skill
state.  It is intentionally derived on every authorized ``PlayerView``; it is
not a client-side copy of ``SkillEngine`` state.
"""

from dataclasses import dataclass, field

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


# This is the reviewable 25-card presentation matrix.  The values describe
# what the renderer may communicate when the server has already authorized the
# corresponding event/view.  They do not define a skill rule or its lifetime.
_VISUAL_CONTRACT = {
    1: ("強制 Pass", "告知受影響玩家必須 Pass", "bid", False),
    2: ("強制出牌", "請使用 Server 指定的合法牌", "play", False),
    3: ("強制出牌", "請使用 Server 指定的合法牌", "play", False),
    4: ("手牌重洗", "手牌已由伺服器重新整理", "none", True),
    5: ("ROOM 交換", "請選擇指定張數的手牌進行交換", "exchange", True),
    6: ("公開手牌", "目標玩家的授權手牌已公開", "none", True),
    7: ("牌海查看權", "已取得授權的贏墩牌堆可查看", "history", True),
    8: ("持續加分", "本輪加分與牌海權限依授權狀態保留", "none", True),
    9: ("月讀亂序", "手牌顯示順序依伺服器授權維持", "none", True),
    10: ("功能牌轉移", "功能牌轉移結果只顯示給授權玩家", "none", False),
    11: ("私人查詢", "請選擇要查詢的牌", "query", True),
    12: ("贏墩資格", "目前牌墩的合法贏墩資格已標記", "none", True),
    13: ("個人倍率", "本輪倍率會保留至正式結算", "none", True),
    14: ("臨時王牌", "下一墩王牌變更依授權狀態顯示", "trump", True),
    15: ("Flash 白牌", "只能依 Server 提供的 opaque token 選牌", "play", True),
    16: ("換隊換位", "座位與隊伍交換結果依 Player ID 顯示", "none", True),
    17: ("DISC 抵銷", "技能被取消，不代表原技能成功", "none", False),
    18: ("合約預測", "請輸入或確認預測的合約", "contract", True),
    19: ("首引轉移", "Server 判定的新首引玩家已標記", "none", True),
    20: ("重新出牌", "撤回後請重新選擇合法手牌", "play", False),
    21: ("首引限制", "請選擇 Server 授權的指定花色", "play", True),
    22: ("預測命中", "預測結果與贏墩資格依授權狀態顯示", "prediction", True),
    23: ("偶數倍率", "觸發結果與倍率依 Server 狀態顯示", "none", True),
    24: ("奇數倍率", "觸發結果與倍率依 Server 狀態顯示", "none", True),
    25: ("換位", "只交換座位，隊伍保持不變", "none", True),
}


@dataclass(frozen=True)
class SkillFeedbackState:
    """Authorized, render-ready description of the current skill interaction."""

    stage: str = "idle"
    title: str = ""
    message: str = ""
    detail: str = ""
    skill_number: int | None = None
    skill_name: str | None = None
    actor_player_id: object | None = None
    target_player_ids: tuple = ()
    action_required: bool = False
    action_kind: str | None = None
    selected_count: int = 0
    required_count: int | None = None
    submitted_count: int = 0
    participant_count: int = 0
    persistent: bool = False
    status_key: str | None = None
    authorized_cards: tuple = ()
    legal_cards: tuple = ()
    statuses: tuple = field(default_factory=tuple)

    @property
    def waiting_for_others(self):
        return self.stage == "waiting_other"

    @property
    def progress_text(self):
        if self.required_count is None:
            if self.participant_count:
                return f"{self.submitted_count}/{self.participant_count}"
            return ""
        return f"{self.selected_count}/{self.required_count}"


def _skill_number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _player_name(view, player_id):
    for player in (view or {}).get("players", ()):
        if player.get("player_id") == player_id:
            return player.get("name", str(player_id))
    return str(player_id) if player_id is not None else ""


def _skill_name(number, card=None):
    if card and card.get("name"):
        return card["name"]
    if number is None:
        return None
    try:
        return build_default_registry().by_number(number).name
    except KeyError:
        return None


def _skill_from_effects(view):
    effects = tuple(view.get("private_active_effects") or ())
    effects += tuple(view.get("public_skill_effects") or ())
    return next((item for item in effects if _skill_number(item.get("skill_number"))), None)


def _status_badges(view):
    """Return compact badges from fields the current client is authorized to see."""
    badges = []
    if view.get("flash_active"):
        badges.append(("flash", "Flash：白牌位置", "persistent"))
    if view.get("hand_display_shuffled"):
        badges.append(("shuffle", "月讀：手牌亂序", "persistent"))
    if view.get("private_history_access") or view.get("private_trick_history"):
        badges.append(("history", "牌海查看權", "persistent"))
    multiplier = view.get("personal_round_multiplier")
    bonus = view.get("personal_round_bonus", 0)
    if multiplier not in (None, "1", 1, "1.0") or bonus:
        badges.append(("score", f"倍率 ×{multiplier}  加分 +{bonus}", "persistent"))
    for effect in tuple(view.get("public_skill_effects") or ()) + tuple(view.get("private_active_effects") or ()):
        number = _skill_number(effect.get("skill_number"))
        name = effect.get("name") or _skill_name(number) or "功能牌"
        key = f"effect:{effect.get('effect_id', number)}"
        badges.append((key, f"生效中：{name}", "persistent"))
    return tuple(badges)


def build_skill_feedback(view):
    """Build the current player-facing guidance from one authorized view.

    The function only reads fields already whitelisted by ``PlayerView``.  In
    particular, it never uses another player's hand, trap parameters, or
    client-side guesses about which effect should be active.
    """
    view = dict(view or {})
    window = dict(view.get("skill_window") or {})
    actions = set(view.get("skill_actions") or ())
    phase = view.get("current_phase")
    statuses = _status_badges(view)
    skill_card = None
    number = None
    name = None

    if phase == "skill_selection":
        own = "SELECT_SKILL" in actions
        return SkillFeedbackState(
            stage="action_required" if own else "waiting_other",
            title="功能牌三選一",
            message="請選擇一張候選功能牌，再次點擊確認" if own else "等待其他玩家完成候選選擇",
            detail="候選功能牌只對你可見" if own else "伺服器會在所有玩家完成後繼續",
            action_required=own,
            action_kind="skill_selection" if own else None,
            participant_count=int(window.get("participant_count", 0) or 0),
            submitted_count=int(window.get("submitted_count", 0) or 0),
            persistent=own,
            status_key="skill-selection",
            statuses=statuses,
        )

    if window.get("phase") == "SKILL_EXCHANGE":
        count = int(window.get("choice_count", 0) or 0)
        submitted = int(window.get("submitted_count", 0) or 0)
        participants = int(window.get("participant_count", 0) or 0)
        submitted_by_me = bool(window.get("submitted_by_me"))
        own = "SUBMIT_SECRET_CHOICE" in actions and not submitted_by_me
        if own:
            message = f"ROOM 生效：請選擇 {count} 張要交換的手牌"
            detail = f"已選擇 0/{count}；點擊手牌選取或取消，再按確認交換"
            stage = "action_required"
        elif submitted_by_me:
            message = "你已完成選擇，等待其他玩家完成交換"
            detail = f"交換進度（伺服器公開）：{submitted}/{participants}"
            stage = "waiting_other"
        else:
            message = f"等待其他玩家完成交換（{submitted}/{participants}）"
            detail = f"ROOM：每位玩家選擇 {count} 張；其他人的牌面不會公開"
            stage = "waiting_other"
        allowed = tuple(window.get("allowed_cards") or ()) if own else ()
        return SkillFeedbackState(
            stage=stage,
            title="ROOM 交換",
            message=message,
            detail=detail,
            skill_number=5,
            skill_name="ROOM",
            action_required=own,
            action_kind="exchange" if own else None,
            selected_count=len(window.get("my_choice") or ()) if submitted_by_me else 0,
            required_count=count,
            submitted_count=submitted,
            participant_count=participants,
            persistent=True,
            status_key=f"room:{window.get('window_id', '')}",
            authorized_cards=allowed,
            statuses=statuses,
        )

    if window.get("player_id") is not None:
        own = window.get("player_id") == view.get("player_id") and bool(actions & {"USE_SKILL", "SKIP_SKILL"})
        allowed_ids = set(window.get("allowed_skill_ids") or ())
        cards = tuple(item for item in view.get("skill_hand", ()) if item.get("instance_id") in allowed_ids)
        skill_card = cards[0] if len(cards) == 1 else None
        number = _skill_number(skill_card.get("skill_number")) if skill_card else None
        name = _skill_name(number, skill_card)
        title = f"{name or '功能牌'}操作窗口"
        message = "請選擇要使用的功能牌，或按跳過" if own else "等待其他玩家完成技能操作"
        return SkillFeedbackState(
            stage="action_required" if own else "waiting_other",
            title=title,
            message=message,
            detail="技能演出結束後仍會保留操作提示" if own else "目前不需要你操作",
            skill_number=number,
            skill_name=name,
            actor_player_id=window.get("player_id"),
            action_required=own,
            action_kind="skill_activation" if own else None,
            persistent=own,
            status_key=f"window:{window.get('window_id', '')}",
            statuses=statuses,
        )

    effect = _skill_from_effects(view)
    number = _skill_number(effect.get("skill_number")) if effect else None
    name = _skill_name(number, effect)
    target_ids = tuple((effect or {}).get("target_player_ids") or ())
    if phase == "player_turn" and view.get("pending_replay") is not None:
        own = view.get("current_player_id") == view.get("player_id")
        return SkillFeedbackState(
            stage="action_required" if own else "waiting_other",
            title="敗者食塵・重新出牌",
            message="請重新選擇一張合法手牌" if own else "等待玩家重新出牌",
            detail="被撤回的牌不會再由畫面猜測；合法標記以 Server View 為準",
            skill_number=20,
            skill_name="敗者食塵",
            target_player_ids=target_ids,
            action_required=own,
            action_kind="replay" if own else None,
            persistent=own,
            status_key="replay",
            legal_cards=tuple(view.get("legal_cards") or ()),
            statuses=statuses,
        )

    if phase == "player_turn":
        own = view.get("current_player_id") == view.get("player_id")
        if own and number in {2, 3, 21}:
            message = "請使用下方高亮的合法手牌"
            detail = "這是 Server 授權的限制牌，不要依畫面自行推測"
        elif own:
            message = "請選擇一張合法手牌出牌"
            detail = "第一次點擊選取，再次點擊同一張確認"
        else:
            message = "等待其他玩家出牌"
            detail = "目前出牌權由 Server 指定"
        return SkillFeedbackState(
            stage="action_required" if own else "waiting_other",
            title="出牌",
            message=message,
            detail=detail,
            skill_number=number,
            skill_name=name,
            target_player_ids=target_ids,
            action_required=own,
            action_kind="play" if own else None,
            persistent=bool(number in {2, 3, 15, 20, 21}),
            status_key="play-window",
            legal_cards=tuple(view.get("legal_cards") or ()),
            statuses=statuses,
        )

    if view.get("current_player_id") is not None and view.get("current_player_id") != view.get("player_id"):
        return SkillFeedbackState(stage="waiting_other", title="等待遊戲更新", message="等待其他玩家完成操作", statuses=statuses)
    return SkillFeedbackState(statuses=statuses)


# Friendly aliases make this boundary easy to use from previews and future
# media adapters without exposing a second state object.
skill_feedback_for_view = build_skill_feedback


def event_feedback_text(event, view=None):
    """Add authorized actor/target context to an existing safe event cue."""
    event = event or {}
    base = safe_event_text(event)
    if not base:
        return None
    payload = event.get("payload") or {}
    view = view or {}
    actor = payload.get("player_id", payload.get("owner_player_id"))
    if actor is not None and event.get("event_type") in {"SKILL_ACTIVATED", "SKILL_EFFECT_RESOLVED", "SKILL_EFFECT_ENDED", "SKILL_CANCELLED_BY_DISC", "SKILL_DISC_RESOLVED"}:
        base = f"{_player_name(view, actor)}：{base}"
    target_ids = payload.get("target_player_ids") or []
    if len(target_ids) == 1 and event.get("event_type") not in {"SKILL_CANCELLED_BY_DISC"}:
        base += f"（目標：{_player_name(view, target_ids[0])}）"
    elif len(target_ids) > 1:
        base += f"（影響 {len(target_ids)} 位玩家）"
    return base


def skill_card_for_event(event):
    """Return non-secret Registry card metadata for an authorized event."""
    event = event or {}
    if not safe_event_text(event):
        return None
    payload = event.get("payload") or {}
    number = _skill_number(payload.get("skill_number"))
    if number is None:
        match = re.fullmatch(r"skill_(\d{1,2})", str(payload.get("skill_id", "")))
        number = int(match.group(1)) if match else None
    if number is None:
        return None
    try:
        definition = build_default_registry().by_number(number)
    except KeyError:
        return None
    return {
        "skill_number": number,
        "name": payload.get("skill_name") or definition.name,
        "strength": definition.strength,
        "effect_summary": definition.effect_summary,
    }

# Reviewable visual contract for all 25 definitions.  These values describe
# presentation timing, not gameplay duration.  Continuous state is rendered
# from PlayerView and therefore survives the short announcement animation.
SKILL_FEEDBACK_SPECS = {
    number: {
        "activation_seconds": 1.8,
        "effect_seconds": 1.15,
        "notification_seconds": 3.8,
        "persistent": contract[3],
        "visibility": "public" if number <= 13 else "authorized-result",
        "stage_label": contract[0],
        "operation_hint": contract[1],
        "action_kind": contract[2],
        "media_key": f"skill_feedback.{number:02d}",
    }
    for number, contract in _VISUAL_CONTRACT.items()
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
    if event_type == "SKILL_EXCHANGE_OPENED":
        return "ROOM：所有玩家選擇指定張數手牌進行交換"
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
        name = payload.get("skill_name") or _skill_name(number)
        return f"{name}：效果自然失效" if name else (cue or "功能牌效果結束")
    if event_type == "TRICK_COMPLETED":
        return "一墩完成"
    if event_type == "ROUND_COMPLETED":
        return "本輪結算完成"
    return cue if event_type in {"SKILL_FLASH_APPLIED", "SKILL_SEATS_SWAPPED", "SKILL_SEAT_TEAM_SWAPPED"} else None
