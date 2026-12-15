"""Translate GUI intents into the existing ActionRequest protocol objects."""

import uuid

from bridge_game.game.actions import ActionRequest, ActionType


class GuiInputError(ValueError):
    """A local command cannot be converted without guessing game state."""


class GuiActionController:
    """Build actions from authorized PlayerView data only.

    This class does not decide legal bids, cards, targets, or skill effects.
    It maps a click or a short command to the existing Action API; the Server
    remains responsible for all validation.
    """

    def __init__(self, request_prefix="gui"):
        self.request_prefix = request_prefix
        self._request_number = 0

    def from_intent(self, intent, view):
        if not intent:
            return None
        kind = intent.get("type")
        if kind == "SELECT_CARD":
            return self._card_action(view, intent.get("index"))
        if kind == "SELECT_SKILL":
            clicked = intent.get("instance_id")
            return self._skill_click(view, {"instance_id": clicked} if clicked else intent.get("index"))
        if kind == "CONFIRM_SKILL_SELECTION":
            return self._confirm_skill_selection(view, intent.get("instance_id"))
        if kind == "SELECT_SKILL_CARD":
            # Parameter selection is local until the confirmation button.
            return None
        if kind == "OPEN_SKILL_PARAMETERS":
            return None
        if kind == "CONFIRM_CARD":
            return self._card_action(view, intent.get("index"))
        if kind == "CONFIRM_EXCHANGE":
            return self._exchange_indexes(view, intent.get("indexes", ()))
        if kind == "CONFIRM_BID":
            if intent.get("level") is None or not intent.get("strain"):
                raise GuiInputError("請先選擇階級及花色")
            return self._request(ActionType.BID, {"level": intent["level"], "strain": intent["strain"]}, view)
        if kind == "CONFIRM_SKILL":
            return self._use_skill_instance(view, intent.get("instance_id"), intent.get("parameters") or {})
        if kind in {"SELECT_TARGET", "SELECT_EXCHANGE_CARD", "CANCEL_SELECTION"}:
            return None
        if kind == "USE_SKILL":
            return self._use_skill(view, intent.get("index"), {})
        if kind == "COMMAND":
            return self.command(intent.get("command", ""), view)
        if kind == "SKIP_SKILL":
            return self._skip(view)
        if kind == "PASS":
            return self._request(ActionType.PASS, {}, view)
        raise GuiInputError(f"不支援的 GUI 操作：{kind}")

    def command(self, raw, view):
        text = str(raw or "").strip()
        if not text:
            raise GuiInputError("請輸入操作")
        parts = text.replace(",", " , ").split()
        lowered = parts[0].lower()
        phase = view.get("current_phase")
        skill_window = view.get("skill_window") or {}

        if phase == "skill_selection":
            if lowered in {"skip", "s"}:
                raise GuiInputError("三選一必須選擇一張候選功能牌")
            index = _one_based_index(parts[0], len(view.get("skill_candidates", ())))
            return self._request(
                ActionType.SELECT_SKILL,
                {"window_id": view.get("action_window"), "instance_id": view["skill_candidates"][index]["instance_id"]},
                view,
            )

        if skill_window.get("phase") == "SKILL_EXCHANGE":
            if lowered in {"skip", "s"}:
                raise GuiInputError("秘密交換尚未完成，請依提示選牌")
            return self._exchange(parts, view)

        if phase in {"bidding", "before_bid"}:
            if lowered in {"pass", "p"}:
                return self._request(ActionType.PASS, {}, view)
            if len(parts) != 2:
                raise GuiInputError("叫牌格式：階級 花色，例如 3 hearts")
            try:
                level = int(parts[0])
            except ValueError as error:
                raise GuiInputError("叫牌階級必須是數字") from error
            return self._request(ActionType.BID, {"level": level, "strain": parts[1]}, view)

        if skill_window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}:
            if lowered in {"skip", "s"}:
                return self._skip(view)
            try:
                number = int(parts[0])
            except ValueError as error:
                raise GuiInputError("功能牌操作格式不正確") from error
            return self._skill_command(number, parts[1:], view)

        if phase == "player_turn":
            index = _one_based_index(parts[-1], len(view.get("own_hand", ())))
            return self._card_action(view, index)
        raise GuiInputError("目前不是可操作的視窗")

    def _card_action(self, view, index):
        hand = view.get("own_hand", ())
        if not isinstance(index, int) or not 0 <= index < len(hand):
            raise GuiInputError("手牌編號超出範圍")
        action_type = ActionType.REPLAY_CARD if view.get("pending_replay") is not None else ActionType.PLAY_CARD
        # ``own_hand`` is a presentation view.  Flash entries additionally
        # carry the server-authorized ``legal`` marker used for rendering;
        # that marker is not part of the Action API.  Send only the opaque
        # token (never a face or a position-derived identifier) while keeping
        # the normal suit/rank payload unchanged.
        return self._request(action_type, {"card": _action_card_payload(hand[index])}, view)

    def _skill_click(self, view, index):
        if view.get("current_phase") == "skill_selection":
            candidates = view.get("skill_candidates", ())
            if isinstance(index, dict):
                instance_id = index.get("instance_id")
                index = next((position for position, item in enumerate(candidates) if item.get("instance_id") == instance_id), None)
            if not isinstance(index, int) or not 0 <= index < len(candidates):
                raise GuiInputError("候選功能牌編號超出範圍")
            return self._request(
                ActionType.SELECT_SKILL,
                {"window_id": view.get("action_window"), "instance_id": candidates[index].get("instance_id")},
                view,
            )
        instance_id = None
        # The scene includes all held cards in its visual row, while the
        # server may authorize only a subset for this window.  Prefer the
        # identity attached to the click over a positional assumption.
        if isinstance(index, dict):
            instance_id = index.get("instance_id")
        if instance_id is not None:
            cards = self._allowed_skill_cards(view)
            selected = next((card for card in cards if card.get("instance_id") == instance_id), None)
            if selected is None:
                raise GuiInputError("功能牌目前不可在此窗口使用")
            return self._use_skill_card(view, selected, {})
        return self._use_skill(view, index, {})

    def _confirm_skill_selection(self, view, instance_id):
        candidates = view.get("skill_candidates", ())
        selected = next(
            (item for item in candidates if item.get("instance_id") == instance_id),
            None,
        )
        if selected is None:
            raise GuiInputError("候選功能牌目前不可選擇")
        return self._request(
            ActionType.SELECT_SKILL,
            {
                "window_id": view.get("action_window"),
                "instance_id": selected.get("instance_id"),
            },
            view,
        )

    def _use_skill(self, view, index, parameters):
        cards = self._allowed_skill_cards(view)
        if not isinstance(index, int) or not 0 <= index < len(cards):
            raise GuiInputError("功能牌編號超出範圍")
        card = cards[index]
        return self._use_skill_card(view, card, parameters)

    def _use_skill_card(self, view, card, parameters):
        return self._request(
            ActionType.USE_SKILL,
            {
                "window_id": view.get("action_window"),
                "instance_id": card.get("instance_id"),
                "skill_parameters": parameters,
            },
            view,
        )

    def _skill_command(self, number, args, view):
        cards = self._allowed_skill_cards(view)
        selected = next((card for card in cards if int(card.get("skill_number", -1)) == number), None)
        if selected is None:
            raise GuiInputError(f"功能牌 {number:02d} 目前不可使用")
        parameters = _skill_parameters(number, args)
        return self._request(
            ActionType.USE_SKILL,
            {
                "window_id": view.get("action_window"),
                "instance_id": selected.get("instance_id"),
                "skill_parameters": parameters,
            },
            view,
        )

    def _exchange(self, parts, view):
        raw_indexes = [part for part in parts if part != ","]
        count = int((view.get("skill_window") or {}).get("choice_count", 0))
        if len(raw_indexes) != count:
            raise GuiInputError(f"請選擇恰好 {count} 張牌，例如 1,3")
        indexes = [_one_based_index(item, len(view.get("own_hand", ()))) for item in raw_indexes]
        if len(set(indexes)) != len(indexes):
            raise GuiInputError("不能重複選擇同一張牌")
        return self._exchange_indexes(view, indexes)

    def _exchange_indexes(self, view, indexes):
        count = int((view.get("skill_window") or {}).get("choice_count", 0))
        indexes = list(indexes)
        if len(indexes) != count:
            raise GuiInputError(f"請選擇恰好 {count} 張牌")
        if any(not isinstance(index, int) or not 0 <= index < len(view.get("own_hand", ())) for index in indexes):
            raise GuiInputError("交換牌位置超出範圍")
        if len(set(indexes)) != len(indexes):
            raise GuiInputError("不能重複選擇同一張牌")
        cards = [_action_card_payload(view["own_hand"][index]) for index in indexes]
        return self._request(
            ActionType.SUBMIT_SECRET_CHOICE,
            {"window_id": view.get("action_window"), "cards": cards},
            view,
            include_state_revision=False,
        )

    def _use_skill_instance(self, view, instance_id, parameters):
        card = next((item for item in self._allowed_skill_cards(view) if item.get("instance_id") == instance_id), None)
        if card is None:
            raise GuiInputError("功能牌目前不可使用")
        number = int(card.get("skill_number", 0) or 0)
        normalized = dict(parameters)
        if number in {2, 3, 6, 9, 10, 12, 16, 20, 25} and "target_player_id" not in normalized:
            raise GuiInputError("請先選擇合法目標")
        if number == 5 and "count" in normalized:
            normalized["count"] = int(normalized["count"])
        if number in {11, 22} and isinstance(normalized.get("card"), str):
            normalized["card"] = parse_card(normalized["card"])
        if number == 18 and "level" in normalized:
            normalized["level"] = int(normalized["level"])
            normalized["strain"] = str(normalized.get("strain", "")).lower().replace("nt", "no_trump")
        if number == 14 and "trump" in normalized:
            normalized["trump"] = str(normalized["trump"]).lower().replace("nt", "no_trump")
        return self._use_skill_card(view, card, normalized)

    def _skip(self, view):
        return self._request(ActionType.SKIP_SKILL, {"window_id": view.get("action_window")}, view)

    def _allowed_skill_cards(self, view):
        window = view.get("skill_window") or {}
        allowed = set(window.get("allowed_skill_ids", ()))
        return [card for card in view.get("skill_hand", ()) if card.get("instance_id") in allowed]

    def _request(self, action_type, parameters, view, include_state_revision=True):
        self._request_number += 1
        return ActionRequest(
            request_id=f"{self.request_prefix}-{self._request_number}-{uuid.uuid4().hex[:8]}",
            action_type=action_type,
            parameters=parameters,
            expected_action_window=view.get("action_window"),
            expected_state_revision=view.get("state_revision") if include_state_revision else None,
        )


def submit_gui_intent(network_session, controller, scene, intent):
    """Dispatch one GUI intent through the existing NetworkClient boundary.

    ``run_network`` and the application ``NetworkTableScene`` must share this
    small adapter.  Local selection intents update presentation state in
    ``TableScene``; only intents that represent a complete operation are
    translated into and sent as an ``ActionRequest``.
    """
    if not intent:
        return None
    kind = intent.get("type")
    if kind == "CLEAR_COMMAND":
        network_session.status = "輸入已清除"
        scene.set_action_status("輸入已清除")
        return None
    if kind in {
        "SELECT_CARD", "SELECT_SKILL_CARD", "SELECT_TARGET",
        "OPEN_SKILL_PARAMETERS", "SELECT_EXCHANGE_CARD", "CANCEL_SELECTION",
        "LOCAL_PANEL", "LOCAL_STATUS",
    }:
        if kind == "CANCEL_SELECTION":
            if hasattr(scene, "clear_selection"):
                scene.clear_selection()
            else:
                scene.modal = None
                scene.selected_target = None
                scene.selected_parameters = {}
        return None
    view = network_session.latest_view
    if not view:
        network_session.status = "尚未收到伺服器 PlayerView"
        scene.set_action_status(network_session.status)
        return None
    try:
        if _needs_normal_action_skill_skip(view, intent):
            # The first click remains local and the second click arrives here
            # as the confirmed normal intent.  Only now do we send the
            # separately-authorized SKIP_SKILL request.  The normal action is
            # resumed from the next PlayerView by ``resume_deferred...``;
            # requests are never sent speculatively back-to-back.
            if getattr(scene, "deferred_intent", None) or getattr(scene, "pending", False):
                return None
            if hasattr(scene, "defer_normal_intent"):
                scene.defer_normal_intent(intent, view)
            action = controller.from_intent({"type": "SKIP_SKILL"}, view)
            network_session.send_action(action)
            if hasattr(scene, "mark_action_pending"):
                _mark_action_pending(scene, action)
            else:
                scene.pending = True
            scene.command_text = ""
            scene.set_action_status("已確認正常操作，正在跳過技能窗口…")
            return action
        action = controller.from_intent(intent, view)
        if action is not None:
            network_session.send_action(action)
            if hasattr(scene, "mark_action_pending"):
                _mark_action_pending(scene, action)
            else:
                scene.pending = True
            scene.command_text = ""
            scene.set_action_status(network_session.status)
        return action
    except (GuiInputError, ConnectionError, OSError, ValueError) as error:
        if getattr(scene, "deferred_intent", None):
            _cancel_deferred(scene, f"操作錯誤：{error}")
        network_session.status = f"操作錯誤：{error}"
        scene.set_action_status(network_session.status)
        return None


def resume_deferred_gui_intent(network_session, controller, scene):
    """Resume one confirmed bid/play intent after an accepted skill skip.

    The authoritative PlayerView is the only trigger.  This deliberately does
    not predict the next revision or action window: effects such as 02/03/21
    may change the legal card set while the server closes BEFORE_PLAY.
    """
    intent = getattr(scene, "deferred_intent", None)
    if not intent or getattr(scene, "pending", False):
        return None
    if not getattr(scene, "deferred_skip_acknowledged", False):
        return None
    view = network_session.latest_view
    if not view:
        return None
    if hasattr(scene, "deferred_view_has_advanced") and not scene.deferred_view_has_advanced(view):
        return None
    skill_window = view.get("skill_window") or {}
    if skill_window.get("phase") in {"BEFORE_PLAY", "BEFORE_BID"} and "SKIP_SKILL" in view.get("skill_actions", ()):
        return None

    # Revalidate the selected ordinary card against the new authorized view.
    # A changed delayed effect must cancel the original intent, never choose a
    # different card on the player's behalf.
    action_intent = dict(intent)
    if intent.get("type") == "CONFIRM_CARD":
        cards = view.get("own_hand") or ()
        index = _find_deferred_card_index(intent, cards)
        if index is None:
            _cancel_deferred(scene, "原本選取的手牌已不在目前手牌中，請重新選擇。")
            return None
        if not _view_card_is_legal(view, cards[index]):
            _cancel_deferred(scene, "技能窗口結束後，此牌已不再合法；請重新選擇合法手牌。")
            return None
        action_intent["index"] = index
    try:
        action = controller.from_intent(action_intent, view)
        if action is None:
            _cancel_deferred(scene, "正常操作已失效，請重新操作。")
            return None
        if hasattr(scene, "clear_deferred_intent"):
            scene.clear_deferred_intent()
        network_session.send_action(action)
        if hasattr(scene, "mark_action_pending"):
            _mark_action_pending(scene, action)
        else:
            scene.pending = True
        scene.set_action_status("正常操作已送出，等待伺服器確認")
        return action
    except (GuiInputError, ConnectionError, OSError, ValueError) as error:
        _cancel_deferred(scene, f"操作錯誤：{error}")
        return None


def _needs_normal_action_skill_skip(view, intent):
    if not intent or intent.get("type") not in {"CONFIRM_CARD", "CONFIRM_BID", "PASS"}:
        return False
    skill_window = (view or {}).get("skill_window") or {}
    return (
        skill_window.get("phase") in {"BEFORE_PLAY", "BEFORE_BID"}
        and "SKIP_SKILL" in (view or {}).get("skill_actions", ())
    )


def _view_card_is_legal(view, card):
    if not isinstance(card, dict):
        return False
    token = card.get("token")
    legal = view.get("legal_cards") or ()
    if token is not None:
        return any(item.get("token") == token for item in legal if isinstance(item, dict))
    return any(
        item.get("suit") == card.get("suit") and item.get("rank") == card.get("rank")
        for item in legal
        if isinstance(item, dict)
    )


def _find_deferred_card_index(intent, cards):
    """Find the originally selected physical card in the latest own View."""
    identity = intent.get("_card_identity")
    if identity is None:
        index = intent.get("index")
        return index if isinstance(index, int) and 0 <= index < len(cards) else None
    if identity[0] == "token":
        return next(
            (index for index, card in enumerate(cards)
             if isinstance(card, dict) and card.get("token") == identity[1]),
            None,
        )
    return next(
        (index for index, card in enumerate(cards)
         if isinstance(card, dict)
         and card.get("suit") == identity[1]
         and card.get("rank") == identity[2]),
        None,
    )


def _cancel_deferred(scene, message):
    if hasattr(scene, "clear_deferred_intent"):
        scene.clear_deferred_intent()
    if hasattr(scene, "clear_selection"):
        scene.clear_selection()
    scene.set_action_status(message)


def _mark_action_pending(scene, action):
    """Record the request identity when the scene supports it.

    The two-argument fallback keeps lightweight preview doubles compatible;
    production ``TableScene`` uses the request ID to ignore delayed results
    belonging to an older click.
    """
    try:
        scene.mark_action_pending(
            action.action_type,
            action.expected_action_window,
            action.request_id,
        )
    except TypeError:
        scene.mark_action_pending(action.action_type, action.expected_action_window)


def _one_based_index(value, length):
    try:
        index = int(value) - 1
    except (TypeError, ValueError) as error:
        raise GuiInputError("請輸入數字編號") from error
    if not 0 <= index < length:
        raise GuiInputError("編號超出範圍")
    return index


def _skill_parameters(number, args):
    if number in {2, 3, 6, 9, 10, 12, 16, 20, 22, 25}:
        if len(args) < 1:
            raise GuiInputError(f"{number:02d} 需要輸入目標 Player ID")
        params = {"target_player_id": args[0]}
        if number == 22:
            if len(args) != 2:
                raise GuiInputError("22 需要輸入目標及預測牌面，例如 22 P2 AS")
            params["card"] = parse_card(args[1])
        elif len(args) != 1:
            raise GuiInputError(f"{number:02d} 只需要目標 Player ID")
        return params
    if number == 5:
        if len(args) != 1 or args[0] not in {"1", "2", "3"}:
            raise GuiInputError("05 需要輸入交換張數 1、2 或 3")
        return {"count": int(args[0])}
    if number == 11:
        if len(args) != 1:
            raise GuiInputError("11 需要輸入牌面，例如 AS 或 10H")
        return {"card": parse_card(args[0])}
    if number == 14:
        if len(args) != 1:
            raise GuiInputError("14 需要輸入臨時王牌，例如 hearts 或 nt")
        return {"trump": args[0].lower().replace("nt", "no_trump")}
    if number == 18:
        if len(args) != 2:
            raise GuiInputError("18 需要輸入預測合約，例如 18 3 nt")
        try:
            return {"level": int(args[0]), "strain": args[1].lower().replace("nt", "no_trump")}
        except ValueError as error:
            raise GuiInputError("18 的階級必須是數字") from error
    if number == 21:
        if len(args) != 1:
            raise GuiInputError("21 需要輸入首引花色")
        return {"suit": args[0].lower()}
    if number in {1, 4, 7, 8, 13, 15, 17, 19, 23, 24}:
        if args:
            raise GuiInputError(f"{number:02d} 不需要額外參數")
        return {}
    raise GuiInputError(f"{number:02d} 尚未提供 GUI 參數格式")


def parse_card(value):
    text = str(value).strip().upper()
    if len(text) < 2:
        raise GuiInputError("牌面格式不合法")
    suit = {"C": "Clubs", "D": "Diamonds", "H": "Hearts", "S": "Spades"}.get(text[-1])
    rank = {"J": 11, "Q": 12, "K": 13, "A": 14}.get(text[:-1])
    if rank is None:
        try:
            rank = int(text[:-1])
        except ValueError as error:
            raise GuiInputError("牌面點數不合法") from error
    if suit is None or not 2 <= rank <= 14:
        raise GuiInputError("牌面格式不合法")
    return {"suit": suit, "rank": rank}


def _action_card_payload(card):
    """Strip presentation-only fields before crossing the Action API boundary."""
    if not isinstance(card, dict):
        raise GuiInputError("手牌資料格式不正確")
    if card.get("token") is not None:
        return {"token": card["token"], "hidden": True}
    if "suit" not in card or "rank" not in card:
        raise GuiInputError("手牌資料缺少牌面")
    return {"suit": card["suit"], "rank": card["rank"]}
