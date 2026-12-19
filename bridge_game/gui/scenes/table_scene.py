"""The Phase 8A read-only overhead table scene."""

import json

from bridge_game.gui.layout import (
    HAND,
    OPERATION,
    PRIVATE_QUERY_STATUS,
    SIDE_INFO,
    SKILLS,
    TABLE,
    TOPBAR,
    adaptive_hand_rects,
    player_panel_rects,
    trick_card_rects,
    trick_pile_rects,
    floating_panel_rect,
)
from bridge_game.gui.view_model import GuiViewModel, card_label
from bridge_game.gui.widgets import draw_card, draw_panel, draw_text, draw_wrapped_text
from bridge_game.gui.widgets.panel import ellipsize
from bridge_game.gui.widgets.button import Button
from bridge_game.gui.widgets.skill_card import draw_skill_card, draw_skill_tooltip, skill_card_rect
from bridge_game.gui.skill_schema import schema_for
from bridge_game.gui.selection import (
    CardSelectionController,
    card_selection_key,
    skill_selection_key,
)
from bridge_game.gui.animations import (
    AnimationManager,
    AnimationMode,
    CardMotion,
    NotificationAnimation,
    PulseAnimation,
    TrickCollectionMotion,
)
from bridge_game.gui.skill_feedback import (
    SKILL_FEEDBACK_SPECS,
    SkillFeedbackState,
    build_skill_feedback,
    event_feedback_text,
    skill_card_for_event,
    safe_event_text,
)


PHASE_NAMES = {
    "skill_selection": "功能牌三選一",
    "bidding": "叫牌",
    "before_bid": "叫牌前技能",
    "pre_bidding": "叫牌前",
    "post_bidding": "合約後技能",
    "before_play": "出牌前技能",
    "player_turn": "出牌",
    "round_settlement": "輪末結算",
    "post_round": "輪末處理",
    "game_end": "遊戲結束",
}


class TableScene:
    def __init__(self, pygame_module, theme, fonts):
        self.pygame = pygame_module
        self.theme = theme
        self.fonts = fonts
        self.view_model = None
        self.hovered_card = None
        self.hovered_skill = None
        self.selected_card = None
        self.selected_skill = None
        self.preview_intents = []
        self._hand_rects = []
        self._hand_draw_rects = []
        self._skill_rects = []
        self._skill_indexes = []
        self._player_rects = {}
        self._action_buttons = {}
        self._control_buttons = {}
        self.command_text = ""
        self.action_status = ""
        self.debug_input = False
        self.selected_cards = set()
        self.selected_target = None
        self.selected_parameters = {}
        self.skill_scroll = 0
        self.modal = None
        self.pending = False
        self.history_open = False
        self.history_scroll = 0
        self.skill_log_open = False
        self.skill_log_scroll = 0
        self.bidding_history_open = False
        self.bidding_history_scroll = 0
        self.result_open = False
        self.private_query_open = False
        self._info_buttons = {}
        self._modal_buttons = {}
        self._last_action_window = None
        self._last_state_revision = None
        self._pending_action_type = None
        self._pending_action_window = None
        self._pending_request_id = None
        self._action_acknowledged = False
        self.animations = AnimationManager()
        self._seen_visual_plays = set()
        self._seen_trick_animations = set()
        self._active_trick_collections = set()
        self._trick_piles = {}
        self._pile_rects = {}
        self.expanded_pile_player_id = None
        self._seen_event_ids = set()
        self._skill_event_log = []
        # Short-lived announcements and long-lived status are separate. A
        # later PlayerView must not erase a status it still authorizes.
        self._persistent_statuses = {}
        self.selection = CardSelectionController()
        self._deferred_intent = None
        self._deferred_action_window = None
        self._deferred_state_revision = None
        self._deferred_skip_acknowledged = False
        self._private_query_results = []
        self._private_query_round = None
        self.audio = None
        self._seen_deal_events = set()
        self._pending_deal_events = {}
        self.feedback_state = SkillFeedbackState()

    def set_audio(self, audio):
        """Inject the optional presentation audio service."""
        self.audio = audio

    def _play_button_sound(self):
        if self.audio is not None:
            self.audio.play_sfx("audio.sfx.button_click", min_interval=0.035)

    def set_view(self, view):
        previous = self.view_model.raw if self.view_model is not None else None
        self.view_model = GuiViewModel.from_player_view(view)
        self.feedback_state = build_skill_feedback(self.view_model.raw)
        self._sync_skill_event_log(self.view_model.raw)
        if self._pending_deal_events:
            pending = tuple(self._pending_deal_events.values())
            self._pending_deal_events.clear()
            for pending_event in pending:
                self._maybe_start_deal_animation(pending_event)
        action_window = (view or {}).get("action_window")
        revision = (view or {}).get("state_revision")
        window_changed = (
            self._last_action_window is not None
            and action_window != self._last_action_window
        )
        revision_changed = (
            self._last_state_revision is not None
            and revision != self._last_state_revision
        )
        if (
            self.pending
            and self._pending_action_window is not None
            and action_window != self._pending_action_window
        ):
            # The authoritative view has moved past the window that accepted
            # this request.  This also covers a View that arrived before its
            # ACTION_RESULT was drained by the GUI loop.
            if self._deferred_intent and self._pending_action_type == "SKIP_SKILL":
                self._clear_visual_selection()
            else:
                self.clear_selection()
        if self.pending and self._action_acknowledged and (window_changed or revision_changed):
            # SELECT_SKILL and SUBMIT_SECRET_CHOICE are shared windows.  A
            # different participant can advance the revision while this
            # player's accepted choice is still waiting for completion; keep
            # that input latched until the shared window actually closes.
            shared_action = self._pending_action_type in {
                "SELECT_SKILL",
                "SUBMIT_SECRET_CHOICE",
            }
            if window_changed or not shared_action:
                if self._deferred_intent and self._pending_action_type == "SKIP_SKILL":
                    self._clear_visual_selection()
                    self.pending = False
                    self.selection.clear_pending()
                else:
                    self.clear_selection()
        if window_changed and not self._deferred_intent:
            self.pending = False
            self.selection.clear_pending()
        if self._last_action_window is not None and (
            action_window != self._last_action_window
            or (revision_changed and (view or {}).get("current_phase") == "player_turn")
        ):
            self.selected_card = None
            self.selected_skill = None
            self.selected_parameters = {}
            self.selected_target = None
        self._last_action_window = action_window
        self._last_state_revision = revision
        self.selection.refresh(
            view,
            {
                "skill_candidate": tuple(
                    skill_selection_key(card) for card in self.view_model.skill_candidates
                ),
                "skill_use": tuple(
                    skill_selection_key(card) for card in self.view_model.skill_cards
                    if card.get("instance_id") in ((view or {}).get("skill_window") or {}).get("allowed_skill_ids", ())
                ),
                "ordinary_card": tuple(
                    card_selection_key(card, index)
                    for index, card in enumerate(self.view_model.own_cards)
                ),
            },
        )
        if self.selection.binding is None and not window_changed:
            # A no-selection action such as Pass/Skip is released when its
            # authoritative window advances, while a selected item remains
            # pending until it disappears or the server rejects it.
            self.selection.clear_pending()
        self._sync_selection_fields()
        self._enqueue_authoritative_card_motions(previous, self.view_model.raw)
        self._sync_trick_piles(previous, self.view_model.raw)
        self._enqueue_authoritative_trick_collections(previous, self.view_model.raw)
        self._sync_persistent_statuses(self.view_model.raw)
        self._sync_private_query_results(self.view_model.raw)
        # A new action window is authoritative.  Discard parameters that no
        # longer belong to it, while retaining a multi-player secret choice
        # selection until that shared window closes.
        window = (view or {}).get("skill_window") or {}
        # Keep a multi-player selection while other participants submit to
        # the *same* shared window, but never carry selected cards into a new
        # exchange window (including the next round).
        if window.get("phase") != "SKILL_EXCHANGE" or window_changed:
            self.selected_cards.clear()
        if self.modal and self.modal.get("action_window") != (view or {}).get("action_window"):
            self.modal = None
            self.selected_target = None
            self.selected_parameters = {}
            self.selected_skill = None

    def set_animation_speed(self, mode):
        self.animations.set_mode(AnimationMode(mode))

    def update_animations(self, delta_seconds):
        """Advance visual state only; it never changes the authoritative view."""
        self.animations.update(delta_seconds)

    def handle_server_event(self, event):
        """Turn an already authorized EVENT into a safe visual cue.

        Explicit event IDs are deduplicated.  Events without IDs are treated as
        separate deliveries because identical text can represent distinct game
        events; the server remains responsible for their identity.
        """
        event = dict(event or {})
        event_key = event.get("event_id")
        if event_key is None:
            # The current protocol does not require an event_id.  Use the
            # structured event envelope as a fallback identity, never the
            # rendered notification text.  Effect/trick identifiers in the
            # payload keep two real events distinct while duplicate delivery
            # of the same authorized event is ignored.
            event_key = (
                event.get("event_type"),
                json.dumps(event.get("payload") or {}, sort_keys=True, default=str),
            )
        if event_key in self._seen_event_ids:
            return False
        self._seen_event_ids.add(event_key)
        self._append_skill_event(event)
        event_type = event.get("event_type")
        if event_type in {"ROUND_STARTED", "SKILL_SELECTION_FINISHED", "CARDS_REDEALT"}:
            self._maybe_start_deal_animation(event)
        private_query_text = self._record_private_query_event(event)
        text = private_query_text or event_feedback_text(event, self.view_model.raw if self.view_model else {})
        if text:
            event_type = event.get("event_type")
            payload = event.get("payload") or {}
            try:
                skill_number = int(payload.get("skill_number"))
            except (TypeError, ValueError):
                skill_number = None
            feedback = SKILL_FEEDBACK_SPECS.get(skill_number or -1, {})
            if event_type == "SKILL_ACTIVATED":
                duration = feedback.get("activation_seconds", 1.8)
            elif event_type in {"SKILL_CARD_LOCATION_RESULT", "SKILL_CARD_QUERY_FAILED"}:
                # The query result is a private, useful answer rather than a
                # short activation flash.  Keep its announcement readable
                # even when the next Bot immediately advances the table; the
                # durable purple result record below remains the source of
                # truth after this notification expires.
                duration = max(6.0, feedback.get("notification_seconds", 3.8))
            elif event_type and event_type.startswith("SKILL_"):
                duration = feedback.get("notification_seconds", 3.8)
            else:
                duration = 2.6
            lane = min(3, self.animations.active_in_group("notification"))
            self.animations.add(
                NotificationAnimation(
                    self.pygame,
                    self.fonts.get(16, bold=True),
                    self.theme,
                    text,
                    duration=duration,
                    highlight_rect=TABLE if (event_type and event_type.startswith("SKILL_")) or event_type == "CARD_RETRACTED" else None,
                    y=84 + lane * 40,
                    skill_card=skill_card_for_event(event),
                ),
                group="notification",
            )
        if event_type in {"SKILL_DUEL_ESTABLISHED", "SKILL_SEATS_SWAPPED", "SKILL_SEAT_TEAM_SWAPPED"}:
            for relative, rect in self._player_rects.items():
                self.animations.add(PulseAnimation(self.pygame, rect, self.theme.gold), group=f"event:{event_type}")
        if event_type in {
            "SKILL_HANDS_REDEALT",
            "SKILL_HAND_DISPLAY_SHUFFLED",
            "SKILL_FLASH_APPLIED",
            "SKILL_EXCHANGE_COMPLETED",
            "CARD_RETRACTED",
        }:
            self.animations.add(PulseAnimation(self.pygame, HAND, self.theme.blue), group=f"hand:{event_type}")
        if event_type == "CARD_PLAYED" and self.audio is not None:
            self.audio.play_sfx("audio.sfx.card_play", min_interval=0.035, volume=0.65)
        elif event_type == "TRICK_COMPLETED" and self.audio is not None:
            self.audio.play_sfx("audio.sfx.trick_collect", min_interval=0.15)
        return True

    def _event_log_key(self, event):
        return (
            event.get("event_id"),
            event.get("event_type"),
            json.dumps(event.get("payload") or {}, sort_keys=True, default=str),
        )

    def _append_skill_event(self, event, visibility=None):
        """Keep a bounded, authorized review log separate from animations."""
        event = dict(event or {})
        event_type = str(event.get("event_type", ""))
        if not (event_type.startswith("SKILL_") or event_type in {"CARD_RETRACTED", "TRICK_COMPLETED", "ROUND_COMPLETED"}):
            return
        key = self._event_log_key(event)
        if any(item["key"] == key for item in self._skill_event_log):
            return
        self._skill_event_log.append({
            "key": key,
            "visibility": visibility or event.get("visibility", "public"),
            "event": event,
        })
        self._skill_event_log = self._skill_event_log[-24:]

    def _sync_skill_event_log(self, raw):
        raw = raw or {}
        for event in raw.get("public_events") or ():
            self._append_skill_event(event, "public")
        for event in raw.get("private_events") or ():
            self._append_skill_event(event, "private")
        for event in raw.get("private_skill_events") or ():
            self._append_skill_event(event, "private")

    def _maybe_start_deal_animation(self, event):
        """Start one visual deal only for an authoritative deal event.

        A scenario that intentionally opens in the middle of a trick is not
        treated as a new deal.  The event is still recorded for de-duplication
        so a repeated TCP delivery cannot replay 52 cards.
        """
        payload = event.get("payload") or {}
        round_number = payload.get("round_number")
        key = (event.get("event_type"), round_number)
        if key in self._seen_deal_events:
            return
        phase = (self.view_model.raw if self.view_model is not None else {}).get("current_phase")
        if phase is None:
            self._pending_deal_events[key] = event
            return
        self._seen_deal_events.add(key)
        allowed_phases = {
            "ROUND_STARTED": {"pre_bidding", "bidding"},
            "SKILL_SELECTION_FINISHED": {"skill_selection", "pre_bidding", "bidding"},
            "CARDS_REDEALT": {"pre_bidding", "bidding"},
        }
        if phase not in allowed_phases.get(event.get("event_type"), set()):
            return
        self.start_deal_animation(round_number, event.get("event_type"))

    def start_deal_animation(self, round_number=None, reason="ROUND_STARTED"):
        """Animate backs from the centre to authorized relative seat anchors."""
        self.animations.cancel_group("deal")
        speed = self.animations.settings.mode
        if speed == AnimationMode.OFF:
            return
        if self.view_model is None:
            return
        from bridge_game.gui.animations import CardMotion

        panel_rects = player_panel_rects(TABLE)
        hand_rects = adaptive_hand_rects(HAND, 13, card_size=(70, 88))
        order = ("top", "right", "bottom", "left")
        deck_center = self.pygame.Rect(TABLE).center
        sent_counts = {relative: 0 for relative in order}
        for index in range(52):
            relative = order[index % 4]
            destination = panel_rects[relative]
            count = sent_counts[relative]
            sent_counts[relative] += 1
            if relative == "bottom" and count < len(hand_rects):
                end = self.pygame.Rect(hand_rects[count]).center
            else:
                end = self.pygame.Rect(destination).center
                offset = min(count, 12) - 6
                end = (end[0] + offset * 2, end[1] + offset * 2)
            self.animations.add(
                CardMotion(
                    self.pygame,
                    self.theme,
                    None,
                    deck_center,
                    end,
                    face_down=True,
                    duration=0.235,
                    delay=index * 0.028,
                ),
                group="deal",
            )

    @property
    def deferred_intent(self):
        return self._deferred_intent

    @property
    def deferred_skip_acknowledged(self):
        return self._deferred_skip_acknowledged

    def defer_normal_intent(self, intent, view):
        deferred = dict(intent)
        if deferred.get("type") == "CONFIRM_CARD":
            index = deferred.get("index")
            hand = (view or {}).get("own_hand") or ()
            if isinstance(index, int) and 0 <= index < len(hand):
                card = hand[index]
                # Keep only the server-authorized identity needed to find the
                # same selected physical card after a View refresh.  This is
                # not a second hand ledger and never exposes another player's
                # information.
                deferred["_card_identity"] = (
                    "token", card.get("token")
                ) if card.get("token") is not None else (
                    "face", card.get("suit"), card.get("rank")
                )
        self._deferred_intent = deferred
        self._deferred_action_window = (view or {}).get("action_window")
        self._deferred_state_revision = (view or {}).get("state_revision")
        self._deferred_skip_acknowledged = False

    def clear_deferred_intent(self):
        self._deferred_intent = None
        self._deferred_action_window = None
        self._deferred_state_revision = None
        self._deferred_skip_acknowledged = False

    def deferred_view_has_advanced(self, view):
        return (
            view.get("action_window") != self._deferred_action_window
            or view.get("state_revision") != self._deferred_state_revision
        )

    def _clear_visual_selection(self):
        self.selection.clear()
        self.selected_card = None
        self.selected_skill = None
        self.selected_target = None
        self.selected_parameters = {}
        self.modal = None

    def _sync_private_query_results(self, raw):
        raw = raw or {}
        round_number = raw.get("round_number")
        if self._private_query_round is not None and round_number != self._private_query_round:
            self._private_query_results.clear()
        self._private_query_round = round_number
        for event in raw.get("private_skill_events") or ():
            self._record_private_query_event(event, raw=raw)

    def _record_private_query_event(self, event, raw=None):
        event = event or {}
        event_type = event.get("event_type")
        if event_type not in {"SKILL_CARD_LOCATION_RESULT", "SKILL_CARD_QUERY_FAILED"}:
            return None
        payload = dict(event.get("payload") or {})
        raw = raw or (self.view_model.raw if self.view_model else {})
        record_key = (
            event.get("event_id"),
            event_type,
            json.dumps(payload, sort_keys=True, default=str),
        )
        if not any(item["key"] == record_key for item in self._private_query_results):
            self._private_query_results.append({
                "key": record_key,
                "event_type": event_type,
                "payload": payload,
                "round_number": raw.get("round_number"),
                "trick_number": raw.get("trick_number"),
            })
            self._private_query_results = self._private_query_results[-8:]
        return self._private_query_text(event_type, payload, raw)

    def _private_query_text(self, event_type, payload, raw):
        if event_type == "SKILL_CARD_QUERY_FAILED":
            return f"隱者之紫・查詢失效：{payload.get('reason', '目前墩桌面')}"
        card = card_label(payload.get("card"))
        when = f"第 {raw.get('round_number', '?')} 輪／第 {raw.get('trick_number', '?')} 墩"
        if payload.get("location") == "player_hand":
            owner = _player_name(raw, payload.get("player_id"))
            return f"隱者之紫・私人查詢：{card} 目前在 {owner} 的手牌中（{when}）"
        if payload.get("location") == "trick_history":
            return f"隱者之紫・私人查詢：{card} 已在本輪牌海（{when}）"
        return f"隱者之紫・私人查詢：{card}（{when}）"

    def _sync_persistent_statuses(self, raw):
        """Project currently authorized continuous effects into small badges.

        Trap names are shown only when the authorized view includes them in a
        public effect summary or this client's private active-effect list.
        """
        raw = raw or {}
        statuses = {}
        if raw.get("flash_active"):
            statuses["flash"] = ("Flash：白牌與亂序", self.theme.warning)
        elif raw.get("hand_display_shuffled"):
            statuses["shuffle"] = ("月讀：手牌維持亂序", self.theme.blue)
        if raw.get("private_history_access") or raw.get("private_trick_history"):
            statuses["history"] = ("牌海查看權限", self.theme.green)
        multiplier = raw.get("personal_round_multiplier")
        bonus = raw.get("personal_round_bonus", 0)
        if multiplier not in (None, "1", 1, "1.0") or bonus:
            statuses["score"] = (f"本輪倍率 ×{multiplier}  加分 +{bonus}", self.theme.gold)
        for effect in tuple(raw.get("public_skill_effects") or ()) + tuple(raw.get("private_active_effects") or ()):
            number = effect.get("skill_number")
            name = effect.get("name") or (f"#{number}" if number is not None else "功能牌")
            key = f"effect:{effect.get('effect_id', number)}"
            statuses[key] = (f"生效中：{name}", self.theme.green)
        self._persistent_statuses = statuses

    def start_animation_preview(self, name):
        """Start a visual-only preview from the current authorized snapshot."""
        self.animations.clear()
        if name == "deal":
            self.start_deal_animation(round_number=self.view_model.raw.get("round_number") if self.view_model else None, reason="preview")
        elif name in {"play_card", "trick_win"}:
            rects = trick_card_rects(TABLE)
            start = player_panel_rects(TABLE)["bottom"]
            card = (self.view_model.own_cards[0] if self.view_model and self.view_model.own_cards else {"suit": "Clubs", "rank": 2})
            self.animations.add(CardMotion(self.pygame, self.theme, card, self.pygame.Rect(start).center, self.pygame.Rect(rects["bottom"]).center, duration=0.24), group="preview-card")
        elif name in {"flash", "skill_flash"}:
            self.animations.add(NotificationAnimation(self.pygame, self.fonts.get(16, bold=True), self.theme, "Flash：白牌位置模式"), group="notification")
        elif name in {"round_result", "score"}:
            self.animations.add(NotificationAnimation(self.pygame, self.fonts.get(16, bold=True), self.theme, "本輪結算完成"), group="notification")
        else:
            self.animations.add(NotificationAnimation(self.pygame, self.fonts.get(16, bold=True), self.theme, str(name)), group="notification")

    def _enqueue_authoritative_card_motions(self, previous, current):
        if not previous or not current:
            return
        old_trick = previous.get("current_trick") or {}
        new_trick = current.get("current_trick") or {}
        old_keys = {
            (item.get("player_id"), repr(item.get("card")))
            for item in old_trick.get("plays", ())
        }
        seat_map = self.view_model.relative_players
        player_to_relative = {
            player.get("player_id"): relative
            for relative, player in seat_map.items()
            if player
        }
        target_rects = trick_card_rects(TABLE)
        panel_rects = player_panel_rects(TABLE)
        for play in new_trick.get("plays", ()):
            key = (play.get("player_id"), repr(play.get("card")))
            if key in old_keys or key in self._seen_visual_plays:
                continue
            self._seen_visual_plays.add(key)
            relative = player_to_relative.get(play.get("player_id"))
            if relative not in target_rects or relative not in panel_rects:
                continue
            self.animations.add(
                CardMotion(
                    self.pygame,
                    self.theme,
                    play.get("card"),
                    self.pygame.Rect(panel_rects[relative]).center,
                    self.pygame.Rect(target_rects[relative]).center,
                    duration=0.22,
                ),
                group="card-motion",
            )

    @staticmethod
    def _trick_key(trick, round_number):
        return (int(round_number or 0), int(trick.get("trick_number", 0) or 0), trick.get("winner_id"))

    def _history_by_trick(self, view):
        return {
            int(item.get("trick_number", 0) or 0): item
            for item in (view or {}).get("private_trick_history", ())
            if item.get("trick_number") is not None
        }

    def _sync_trick_piles(self, previous, current):
        """Project authorized completed-trick summaries into visual piles.

        ``completed_tricks`` only contains winner/count information for an
        ordinary viewer.  Full four-card data is joined only when the server
        supplied ``private_trick_history`` for this client.
        """
        current = current or {}
        history = self._history_by_trick(current)
        piles = {
            player.get("player_id"): []
            for player in (current.get("players") or ())
            if player.get("player_id") is not None
        }
        for summary in current.get("completed_tricks", ()):
            winner = summary.get("winner_id")
            if winner is None:
                continue
            detail = history.get(int(summary.get("trick_number", 0) or 0))
            item = dict(detail or summary)
            item["trick_number"] = summary.get("trick_number")
            item["winner_id"] = winner
            piles.setdefault(winner, []).append(item)
        self._trick_piles = piles
        if previous and previous.get("round_number") != current.get("round_number"):
            self._seen_trick_animations.clear()
            self._active_trick_collections.clear()
            self.expanded_pile_player_id = None

    def _enqueue_authoritative_trick_collections(self, previous, current):
        if not previous or not current:
            return
        previous_keys = {
            self._trick_key(item, previous.get("round_number"))
            for item in previous.get("completed_tricks", ())
        }
        current_keys = {
            self._trick_key(item, current.get("round_number"))
            for item in current.get("completed_tricks", ())
        }
        if current.get("round_number") != previous.get("round_number"):
            previous_keys = set()
        details = self._history_by_trick(current)
        pile_rects = trick_pile_rects(TABLE)
        player_to_relative = {
            player.get("player_id"): relative
            for relative, player in self.view_model.relative_players.items()
            if player
        }
        for summary in current.get("completed_tricks", ()):
            key = self._trick_key(summary, current.get("round_number"))
            if key in previous_keys or key in self._seen_trick_animations:
                continue
            self._seen_trick_animations.add(key)
            relative = player_to_relative.get(summary.get("winner_id"))
            if relative not in pile_rects:
                continue
            trick = details.get(int(summary.get("trick_number", 0) or 0), summary)
            start = self.pygame.Rect(trick_card_rects(TABLE)["bottom"]).center
            end = self.pygame.Rect(pile_rects[relative]).center
            motion = TrickCollectionMotion(
                    self.pygame,
                    self.theme,
                    trick,
                    start,
                    end,
                    revealed=bool(current.get("private_history_access") or current.get("private_trick_history")),
            )
            self._active_trick_collections.add(key)
            motion.on_complete = lambda completed_key=key: self._active_trick_collections.discard(completed_key)
            self.animations.add(
                motion,
                group=f"trick-collection:{key[0]}:{key[1]}",
            )
            if motion.cancelled or motion.finished:
                self._active_trick_collections.discard(key)

    def update_hover(self, logical_point):
        """Update hover state from logical-canvas coordinates.

        The scene deliberately keeps this as presentation state.  It does not
        infer legality or submit an action; the view model already contains
        the server-authorized legal markers.
        """
        # Later cards are painted above earlier cards in an overlap layout.
        # Hit testing walks the same order, so a visible edge never selects a
        # card hidden underneath it.
        self.hovered_card = next(
            (index for index in reversed(range(len(self._hand_rects)))
             if self._hand_hit_rect(index).collidepoint(logical_point)),
            None,
        )
        self.hovered_skill = None
        if self.hovered_card is None:
            self.hovered_skill = next(
                (index for index, rect in reversed(tuple(zip(self._skill_indexes, self._skill_rects)))
                 if rect.collidepoint(logical_point)),
                None,
            )
        return self.hovered_card

    def _hand_hit_rect(self, index):
        rect = self._hand_rects[index]
        if index == self.hovered_card or index == self.selected_card:
            return rect.move(0, -10)
        return rect

    def _sync_selection_fields(self):
        """Keep legacy drawing fields as a projection of shared selection."""
        binding = self.selection.binding
        self.selected_card = None
        self.selected_skill = None
        if binding is None:
            return
        if binding.scope == "ordinary_card":
            self.selected_card = binding.index
        elif binding.scope in {"skill_candidate", "skill_use"}:
            self.selected_skill = binding.index

    def clear_selection(self):
        self._clear_visual_selection()
        self.clear_deferred_intent()
        self.pending = False
        self._pending_action_type = None
        self._pending_action_window = None
        self._pending_request_id = None
        self._action_acknowledged = False

    def mark_action_pending(self, action_type=None, action_window=None, request_id=None):
        self.pending = True
        self._pending_action_type = action_type
        self._pending_action_window = action_window
        self._pending_request_id = request_id
        self._action_acknowledged = False
        self.selection.mark_pending()

    def handle_action_result(self, payload):
        """Latch an action acknowledgement until its next authoritative View.

        The action result is deliberately not treated as game state.  It only
        tells the local two-click controller whether it may release its input
        latch.  Shared selection windows keep the latch while other players
        submit against the same window; a normal action may release it when
        the next View advances the revision or window.
        """
        payload = payload or {}
        request_id = payload.get("request_id")
        if (
            self.pending
            and self._pending_request_id is not None
            and request_id is not None
            and request_id != self._pending_request_id
        ):
            # A delayed result for an older click must not clear or confirm the
            # currently selected action.
            return
        if payload.get("accepted"):
            if self._deferred_intent and self._pending_action_type == "SKIP_SKILL":
                self._deferred_skip_acknowledged = True
                self._action_acknowledged = True
                if self.view_model is not None and self.deferred_view_has_advanced(self.view_model.raw):
                    self.pending = False
                    self.selection.clear_pending()
                return
            if (
                self.view_model is not None
                and self._pending_action_window is not None
                and self.view_model.raw.get("action_window") != self._pending_action_window
            ):
                self.clear_selection()
                return
            self._action_acknowledged = True
            return
        self.clear_selection()
        self.action_status = payload.get("error_message") or payload.get("message") or "操作被拒絕，可重新操作。"

    def _skill_index_at(self, logical_point):
        return next(
            (index for index, rect in reversed(tuple(zip(self._skill_indexes, self._skill_rects)))
             if rect.collidepoint(logical_point)),
            None,
        )

    def handle_mouse(self, logical_point, pressed=False):
        """Return presentation intents; the network adapter submits actions."""
        if not self.view_model:
            return None
        if self.pending and pressed and not self._local_overlay_open():
            return None
        self.update_hover(logical_point)
        if pressed:
            for name, button in self._modal_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    self._play_button_sound()
                    self._close_local_overlay(name)
                    return {"type": "LOCAL_PANEL", "panel": name}
            if self._local_overlay_open():
                # The log/history controls remain addressable while the
                # modal is open so clicking the same entry button is a true
                # toggle.  No event is allowed to reach cards underneath the
                # overlay.
                for name in ("skill_log", "bidding_history"):
                    button = self._info_buttons.get(name)
                    if button and button.contains(logical_point) and button.enabled:
                        self._play_button_sound()
                        self._close_local_overlay(name)
                        return {"type": "LOCAL_PANEL", "panel": name}
                if not self._modal_rect().collidepoint(logical_point):
                    self._play_button_sound()
                    self._close_local_overlay("close_overlay")
                    return {"type": "LOCAL_PANEL", "panel": "close_overlay"}
                return None
            for name, button in self._info_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    self._play_button_sound()
                    if name == "game_menu":
                        return {"type": "LOCAL_PANEL", "panel": "game_menu"}
                    if name == "history":
                        self.history_open = True
                    elif name == "result":
                        self.result_open = True
                    elif name == "private_query":
                        self.private_query_open = True
                    elif name == "skill_log":
                        self.skill_log_open = not self.skill_log_open
                    elif name == "bidding_history":
                        self.bidding_history_open = not self.bidding_history_open
                    return {"type": "LOCAL_PANEL", "panel": name}
            if self.modal:
                intent = self._handle_modal_click(logical_point)
                if intent is not None:
                    self.preview_intents.append(intent)
                    return intent
            for name, button in self._control_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    self._play_button_sound()
                    intent = self._control_intent(name)
                    if intent is not None:
                        self.preview_intents.append(intent)
                        return intent
                    # A parameter/selection control may only update local
                    # presentation state.  It still consumed this click;
                    # do not let the fall-through blank-area handler clear
                    # the value immediately afterwards.
                    return None
            for name, button in self._action_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    if name == "send":
                        return {"type": "COMMAND", "command": self.command_text}
                    if name == "clear":
                        self.command_text = ""
                        return {"type": "CLEAR_COMMAND"}
                    if name == "pass":
                        return {"type": "PASS"}
                    if name == "skip":
                        return {"type": "SKIP_SKILL"}
            pile_player = self._pile_hit(logical_point)
            if pile_player is not None:
                self.expanded_pile_player_id = pile_player
                return {"type": "LOCAL_PANEL", "panel": "pile_detail", "player_id": pile_player}
            if self._player_target_hit(logical_point):
                return self._select_target_intent(logical_point)
            if self.hovered_card is None:
                if self.hovered_skill is None:
                    self.clear_selection()
                    return None
                index = self.hovered_skill
                cards = self.view_model.skill_candidates if self.view_model.raw.get("current_phase") == "skill_selection" else self.view_model.skill_cards
                card = cards[index] if index < len(cards) else {}
                if self.view_model.raw.get("current_phase") == "skill_selection":
                    result = self.selection.click(
                        scope="skill_candidate",
                        key=skill_selection_key(card),
                        index=index,
                        view=self.view_model.raw,
                    )
                    self._sync_selection_fields()
                    intent_type = "CONFIRM_SKILL_SELECTION" if result == "confirmed" else "SELECT_SKILL_CARD"
                else:
                    if card.get("instance_id") not in (self.view_model.raw.get("skill_window") or {}).get("allowed_skill_ids", ()):
                        return None
                    result = self.selection.click(
                        scope="skill_use",
                        key=skill_selection_key(card),
                        index=index,
                        view=self.view_model.raw,
                    )
                    self._sync_selection_fields()
                    if result in {"selected", "switched"}:
                        self.modal = None
                        intent_type = "SELECT_SKILL_CARD"
                    elif schema_for(int(card.get("skill_number", 0) or 0)).mode == "confirm":
                        intent_type = "CONFIRM_SKILL"
                    else:
                        self.modal = self._skill_modal(card)
                        intent_type = "OPEN_SKILL_PARAMETERS"
                intent = {
                    "type": intent_type,
                    "index": index,
                    "instance_id": card.get("instance_id"),
                }
            else:
                index = self.hovered_card
                if self._exchange_mode():
                    if index in self.selected_cards:
                        self.selected_cards.remove(index)
                    else:
                        expected = int((self.view_model.raw.get("skill_window") or {}).get("choice_count", 0))
                        if len(self.selected_cards) < expected:
                            self.selected_cards.add(index)
                    intent = {"type": "SELECT_EXCHANGE_CARD", "index": index, "selected": sorted(self.selected_cards)}
                else:
                    card = self.view_model.own_cards[index]
                    result = self.selection.click(
                        scope="ordinary_card",
                        key=card_selection_key(card, index),
                        index=index,
                        view=self.view_model.raw,
                    )
                    self._sync_selection_fields()
                    if result == "confirmed":
                        if not self._card_can_be_confirmed(card):
                            self.action_status = "此牌目前不能出，請選擇標示為合法的牌。"
                            return {"type": "LOCAL_STATUS", "message": self.action_status}
                        intent = {"type": "CONFIRM_CARD", "index": index}
                    else:
                        if not self._card_can_be_selected(card):
                            self.action_status = "此牌目前不能出；可查看但不會送出出牌操作。"
                        intent = {"type": "SELECT_CARD", "index": index}
            self.preview_intents.append(intent)
            return intent
        if pressed:
            self.clear_selection()
            intent = {"type": "CANCEL_SELECTION"}
            self.preview_intents.append(intent)
            return intent
        return None

    def _auto_skip_normal_window(self):
        raw = self.view_model.raw if self.view_model else {}
        window = raw.get("skill_window") or {}
        return (
            window.get("phase") in {"BEFORE_PLAY", "BEFORE_BID"}
            and "SKIP_SKILL" in raw.get("skill_actions", ())
        )

    def _card_can_be_selected(self, card):
        return self._auto_skip_normal_window() or self.view_model.card_is_legal(card)

    def _card_can_be_confirmed(self, card):
        return self._auto_skip_normal_window() or self.view_model.card_is_legal(card)

    def handle_scroll(self, logical_point, amount):
        """Scroll only presentation panels; never submit a game action."""
        if self.history_open:
            self.history_scroll = max(0, self.history_scroll - int(amount))
            return True
        if self.skill_log_open:
            self.skill_log_scroll = max(0, self.skill_log_scroll - int(amount))
            return True
        if self.bidding_history_open:
            self.bidding_history_scroll = max(0, self.bidding_history_scroll - int(amount))
            return True
        if self.pygame.Rect(SKILLS).collidepoint(logical_point):
            count = len(self.view_model.skill_cards) if self.view_model else 0
            self.skill_scroll = max(0, min(max(0, count - 3), self.skill_scroll - int(amount)))
            return True
        return False

    def _exchange_mode(self):
        return bool(self.view_model and (self.view_model.raw.get("skill_window") or {}).get("phase") == "SKILL_EXCHANGE")

    def _pile_hit(self, point):
        """Return a pile owner only when this PlayerView grants history access."""
        if not self.view_model or not self.view_model.history_access:
            return None
        for relative, rect in self._pile_rects.items():
            player = self.view_model.relative_players.get(relative)
            player_id = player.get("player_id") if player else None
            if rect.collidepoint(point) and player_id and self._trick_piles.get(player_id):
                return player_id
        return None

    def _player_target_hit(self, point):
        if not self.modal or self.modal.get("kind") not in {"target", "target_card"}:
            return False
        for relative, rect in self._player_rects.items():
            if rect.collidepoint(point):
                player = self.view_model.relative_players.get(relative)
                if player and player.get("player_id") in self.modal.get("targets", {}):
                    return True
        return False

    def _select_target_intent(self, point):
        for relative, rect in self._player_rects.items():
            if rect.collidepoint(point):
                player = self.view_model.relative_players.get(relative)
                if player and player.get("player_id") in self.modal.get("targets", {}):
                    self.selected_target = player.get("player_id")
                    self.modal["target"] = self.selected_target
                    return {"type": "SELECT_TARGET", "player_id": self.selected_target}
        return None

    def _skill_modal(self, card):
        number = int(card.get("skill_number", 0) or 0)
        window = self.view_model.raw.get("skill_window") or {}
        schema = schema_for(number)
        if schema.mode in {"target", "target_card"}:
            if number in {2, 3}:
                key = "allowed_targets"
            elif number in {6, 9}:
                key = f"allowed_targets_{number:02d}"
            else:
                key = f"allowed_targets_{number}"
            targets = {item.get("player_id"): item.get("name", item.get("player_id")) for item in window.get(key, ())}
            return {"kind": "target_card" if number == 22 else "target", "skill": card, "targets": targets, "action_window": self.view_model.raw.get("action_window")}
        return {"kind": "parameters", "skill": card, "action_window": self.view_model.raw.get("action_window")}

    def _control_intent(self, name):
        if name == "confirm_card" and self.selected_card is not None:
            return {"type": "CONFIRM_CARD", "index": self.selected_card}
        if name == "cancel_selection":
            self.selected_card = None
            self.selected_cards.clear()
            return {"type": "CANCEL_SELECTION"}
        if name == "confirm_exchange" and self._exchange_mode():
            return {"type": "CONFIRM_EXCHANGE", "indexes": sorted(self.selected_cards)}
        if name == "confirm_skill" and self.modal:
            return {"type": "CONFIRM_SKILL", "instance_id": self.modal["skill"].get("instance_id"), "skill_number": self.modal["skill"].get("skill_number"), "parameters": dict(self.selected_parameters, target_player_id=self.selected_target) if self.selected_target else dict(self.selected_parameters)}
        if name == "skip_skill":
            return {"type": "SKIP_SKILL"}
        if name.startswith("bid_level:"):
            self.selected_parameters["level"] = int(name.split(":", 1)[1])
            return None
        if name.startswith("bid_strain:"):
            self.selected_parameters["strain"] = name.split(":", 1)[1]
            return None
        if name == "confirm_bid":
            return {"type": "CONFIRM_BID", "level": self.selected_parameters.get("level"), "strain": self.selected_parameters.get("strain")}
        if name == "pass":
            return {"type": "PASS"}
        if name.startswith("param:"):
            key, value = name.split(":", 2)[1:]
            self.selected_parameters[key] = value
            return None
        return None

    def _handle_modal_click(self, point):
        for name, button in self._control_buttons.items():
            if button.contains(point) and button.enabled:
                return self._control_intent(name)
        return self._select_target_intent(point)

    def handle_text_input(self, text):
        """Append printable GUI text without invoking blocking ``input()``."""
        if text:
            self.command_text += str(text)

    def handle_key(self, key):
        """Handle editing keys and return a submit intent on Enter."""
        if key == self.pygame.K_ESCAPE and self._local_overlay_open():
            self._close_local_overlay("close_overlay")
            return {"type": "LOCAL_PANEL", "panel": "close_overlay"}
        if key == self.pygame.K_BACKSPACE:
            self.command_text = self.command_text[:-1]
        elif key in {self.pygame.K_RETURN, self.pygame.K_KP_ENTER}:
            return {"type": "COMMAND", "command": self.command_text}
        elif key == self.pygame.K_ESCAPE:
            self.command_text = ""
            return {"type": "CLEAR_COMMAND"}
        return None

    def _local_overlay_open(self):
        return bool(
            self.history_open
            or self.skill_log_open
            or self.bidding_history_open
            or self.expanded_pile_player_id is not None
            or self.result_open
            or self.private_query_open
        )

    def _modal_rect(self):
        return self.pygame.Rect(210, 80, 860, 560)

    def _close_local_overlay(self, reason="close_overlay"):
        if reason in {"close_history", "history"}:
            self.history_open = False
        elif reason in {"close_skill_log", "skill_log"}:
            self.skill_log_open = False
        elif reason in {"close_bidding_history", "bidding_history"}:
            self.bidding_history_open = False
        elif reason in {"close_pile", "pile_detail"}:
            self.expanded_pile_player_id = None
        elif reason in {"close_result", "result"}:
            self.result_open = False
        elif reason in {"close_private_query", "private_query"}:
            self.private_query_open = False
        else:
            self.history_open = False
            self.skill_log_open = False
            self.bidding_history_open = False
            self.expanded_pile_player_id = None
            self.result_open = False
            self.private_query_open = False

    def set_action_status(self, text):
        self.action_status = str(text or "")

    def draw(self, surface):
        vm = self.view_model or GuiViewModel.from_player_view({})
        self._fill(surface)
        self._draw_table(surface, vm)
        # The table is the single felt surface.  Paint the small top-left
        # information line after the felt so the table background cannot
        # cover round/contract/trump data.
        self._draw_topbar(surface, vm)
        self._draw_persistent_statuses(surface, vm)
        self._draw_hand(surface, vm)
        self._draw_skills(surface, vm)
        self._draw_side_info(surface, vm)
        self._draw_private_query_status(surface, vm)
        self._draw_action_panel(surface, vm)
        self.animations.draw(surface)
        self._draw_local_modals(surface, vm)
        if self.hovered_skill is not None and self.hovered_skill in self._skill_indexes:
            cards = vm.skill_candidates if vm.raw.get("current_phase") == "skill_selection" else vm.skill_cards
            position = self._skill_indexes.index(self.hovered_skill)
            draw_skill_tooltip(surface, self.pygame, self.theme, self._skill_rects[position], cards[self.hovered_skill])

    def _fill(self, surface):
        assets = getattr(self.theme, "assets", None)
        background = assets.load_image("background.table", surface.get_size(), fit="cover") if assets is not None else None
        if background is not None:
            surface.blit(background, (0, 0))
        else:
            surface.fill(self.theme.background)
            # The fallback is intentionally a complete tabletop, not a small
            # board surrounded by application chrome.
            self.pygame.draw.rect(surface, self.theme.felt_dark, surface.get_rect())
            self.pygame.draw.rect(surface, (11, 18, 20), surface.get_rect(), width=8)
            self.pygame.draw.rect(surface, self.theme.gold, surface.get_rect().inflate(-18, -18), width=2, border_radius=18)

    def _draw_topbar(self, surface, vm):
        rect = self.pygame.Rect(TOPBAR)
        raw = vm.raw
        contract = raw.get("contract") or {}
        contract_text = "尚未成立"
        if contract:
            contract_text = f"{contract.get('level', '?')}{_strain_label(contract.get('strain'))}"
        current = raw.get("current_trick") or {}
        phase = PHASE_NAMES.get(raw.get("current_phase"), raw.get("current_phase", "等待"))
        round_text = f"第 {raw.get('round_number', '-')} 輪 / 4    第 {raw.get('trick_number', '-')} 墩 / 13"
        menu_rect = self.pygame.Rect(rect.right - 104, rect.y + 5, 104, 28)
        text_width = max(120, menu_rect.x - rect.x - 12)
        draw_text(
            surface, self.pygame,
            ellipsize(self.fonts.get(16, bold=True), round_text, text_width),
            rect.x, rect.y, self.theme, 16, bold=True,
        )
        scores = "   ".join(
            f"{team.get('name', team.get('team_id'))}: {raw.get('team_scores', {}).get(team.get('team_id'), 0)}分"
            for team in raw.get("teams", ())
        )
        contract_trump = _suit_label(contract.get("original_trump"))
        actual_trump = _suit_label(current.get("actual_trump", current.get("trump")))
        info_font = self.fonts.get(11)
        bidding_phase = raw.get("current_phase") in {"pre_bidding", "bidding", "before_bid"}
        if bidding_phase:
            highest = _highest_bid(raw)
            current_bid = _bid_text(highest["bid"]) if highest else "尚無"
            bidder = _player_name(raw, highest["player_id"]) if highest else "-"
            actor = _player_name(raw, raw.get("current_player_id"))
            bid_line = f"當前叫牌：{current_bid}    叫牌者：{bidder}    目前行動：{actor}"
            draw_text(
                surface, self.pygame, ellipsize(info_font, bid_line, text_width),
                rect.x, rect.y + 29, self.theme, 11, color=self.theme.gold,
                bold=True,
            )
            contract_line = f"合約：尚未成立    叫牌階段：{phase}"
        else:
            contract_line = (
                f"合約：{contract_text}    莊家：{_player_name(raw, contract.get('bidder_id'))}    "
                f"合約王牌：{contract_trump}    本墩王牌：{actual_trump}"
            )
        draw_text(
            surface, self.pygame, ellipsize(info_font, contract_line, text_width),
            rect.x, rect.y + 50 if bidding_phase else rect.y + 29,
            self.theme, 11, color=self.theme.cream,
        )
        draw_text(
            surface, self.pygame,
            ellipsize(info_font, f"首引：{_suit_label(current.get('lead_suit'))}    階段：{phase}", text_width),
            rect.x, rect.y + (72 if bidding_phase else 72), self.theme, 11, color=self.theme.muted,
        )
        draw_text(
            surface, self.pygame,
            ellipsize(info_font, f"隊伍分數：{scores or '等待玩家加入'}", text_width),
            rect.x, rect.y + 93, self.theme, 11, color=self.theme.gold, bold=True,
        )
        self._info_buttons = {}
        menu = Button(menu_rect, "遊戲選單", enabled=True)
        menu.draw(surface, self.pygame, self.fonts.get(11), self.theme)
        self._info_buttons["game_menu"] = menu

    def _draw_table(self, surface, vm):
        rect = self.pygame.Rect(TABLE)
        self.pygame.draw.rect(surface, self.theme.felt_dark, rect, border_radius=18)
        inner = rect.inflate(-12, -12)
        self.pygame.draw.rect(surface, self.theme.felt, inner, border_radius=15)
        self.pygame.draw.rect(surface, self.theme.gold, inner, width=2, border_radius=15)
        self._player_rects = {}
        for relative, position in player_panel_rects(tuple(rect)).items():
            self._player_rects[relative] = self.pygame.Rect(position)
            self._draw_player_panel(surface, vm, relative, self.pygame.Rect(position))
        self._draw_public_exposures(surface, vm)
        self._draw_trick_piles(surface, vm, rect)
        self._draw_trick(surface, vm, rect)

    def _draw_public_exposures(self, surface, vm):
        """Show only Server-authorized public cards beside their owner."""
        grouped = {}
        for item in vm.raw.get("public_hand_exposures") or ():
            player_id = item.get("player_id")
            if player_id is None:
                continue
            if item.get("cards"):
                grouped.setdefault(player_id, []).extend(item.get("cards") or ())
            elif item.get("card"):
                grouped.setdefault(player_id, []).append(item.get("card"))
        player_to_relative = {
            player.get("player_id"): relative
            for relative, player in vm.relative_players.items()
            if player
        }
        for player_id, cards in grouped.items():
            relative = player_to_relative.get(player_id)
            anchor = self._player_rects.get(relative)
            if anchor is None:
                continue
            if relative == "top":
                x, y = anchor.x, anchor.bottom + 6
            elif relative == "bottom":
                x, y = anchor.x, anchor.y - 48
            elif relative == "left":
                x, y = anchor.right + 8, anchor.y + 4
            else:
                x, y = anchor.x - 42 * min(3, len(cards)) - 8, anchor.y + 4
            draw_text(surface, self.pygame, "公開牌", x, y - 15, self.theme, 9, color=self.theme.gold, bold=True)
            for index, card in enumerate(cards[:3]):
                draw_card(
                    surface,
                    self.pygame,
                    self.pygame.Rect(x + index * 36, y, 32, 44),
                    self.theme,
                    card,
                    compact=True,
                )

    def _draw_trick_piles(self, surface, vm, table_rect):
        """Draw small, growing won-trick piles from authorized summaries."""
        self._pile_rects = {
            relative: self.pygame.Rect(rect)
            for relative, rect in trick_pile_rects(tuple(table_rect)).items()
        }
        player_to_relative = {
            player.get("player_id"): relative
            for relative, player in vm.relative_players.items()
            if player
        }
        revealed = vm.history_access
        for player_id, tricks in self._trick_piles.items():
            relative = player_to_relative.get(player_id)
            if relative not in self._pile_rects:
                continue
            anchor = self._pile_rects[relative]
            # Four cards are one completed trick.  A few offset groups make
            # growth visible without trying to paint all 52 cards at once.
            visible_tricks = [
                trick for trick in tricks
                if self._trick_key(trick, vm.raw.get("round_number")) not in self._active_trick_collections
            ]
            visible_groups = min(len(visible_tricks), 5)
            for group_index in range(visible_groups):
                trick = visible_tricks[-visible_groups + group_index]
                group_x = anchor.x + min(group_index * 4, max(0, anchor.width - 44))
                group_rect = self.pygame.Rect(group_x, anchor.y + group_index * 2, 42, 54)
                plays = tuple(trick.get("plays", ()))
                card = plays[0].get("card") if plays and revealed else None
                draw_card(
                    surface,
                    self.pygame,
                    group_rect,
                    self.theme,
                    card,
                    face_down=not revealed,
                    compact=True,
                )
            if tricks:
                label = f"墩堆 {len(tricks)}/13"
                draw_text(surface, self.pygame, label, anchor.x, anchor.bottom + 2, self.theme, 10, color=self.theme.gold, bold=True)
                if revealed:
                    draw_text(surface, self.pygame, "可查看", anchor.x + 48, anchor.bottom + 2, self.theme, 9, color=self.theme.green)

    def _draw_player_panel(self, surface, vm, relative, rect):
        player = vm.relative_players.get(relative)
        if not player:
            return
        raw = vm.raw
        active = raw.get("current_player_id") == player.get("player_id")
        eligible = player.get("player_id") in raw.get("winner_eligible_player_ids", ())
        targetable = bool(
            self.modal and self.modal.get("kind") in {"target", "target_card"}
            and player.get("player_id") in self.modal.get("targets", {})
        )
        affected = player.get("player_id") in self.feedback_state.target_player_ids
        selected_target = player.get("player_id") == self.selected_target
        border = (
            self.theme.gold if selected_target else self.theme.blue if targetable
            else self.theme.warning if affected
            else self.theme.gold if active else self.theme.green if eligible else self.theme.border
        )
        # Player identity is an anchored tabletop label, not a fourth set of
        # application panels.  The thin underline and avatar ring preserve
        # hit testing/target feedback without painting a card-sized block.
        self.pygame.draw.line(surface, border, (rect.x, rect.bottom + 2), (rect.right, rect.bottom + 2), 2)
        name = player.get("name", player.get("player_id", "玩家"))
        marker = " ▶" if active else ""
        title = ellipsize(self.fonts.get(14, bold=True), f"{name}{marker}", max(40, rect.width - 46))
        avatar_center = (rect.x + 17, rect.y + 17)
        avatar_key = {
            "P1": "icons.avatar.p1",
            "P2": "icons.avatar.p2",
            "P3": "icons.avatar.p3",
            "P4": "icons.avatar.p4",
        }.get(str(player.get("player_id")), "icons.avatar.default")
        avatar = self.theme.assets.load_image(avatar_key, (28, 28), fit="contain") if self.theme.assets is not None else None
        if avatar is not None:
            surface.blit(avatar, avatar.get_rect(center=avatar_center))
        else:
            self.pygame.draw.circle(surface, self.theme.gold if active else self.theme.blue, avatar_center, 11)
            avatar_font = self.fonts.get(11, bold=True)
            avatar_text = avatar_font.render(str(name)[:1] or "?", True, self.theme.black)
            surface.blit(avatar_text, avatar_text.get_rect(center=avatar_center))
        self.pygame.draw.circle(surface, self.theme.gold if active else self.theme.border, avatar_center, 15, width=1)
        draw_text(surface, self.pygame, title, rect.x + 33, rect.y + 7, self.theme, 14, color=self.theme.gold if active else self.theme.white, bold=True)
        team_label = _team_name(raw, player.get("team_id"))
        seat_team = f"座位 {player.get('seat_id', '-')}  {team_label}"
        round_tricks = player.get("round_trick_count", player.get("trick_count"))
        if round_tricks is None:
            round_tricks = sum(
                1 for trick in raw.get("completed_tricks", ())
                if trick.get("winner_id") == player.get("player_id")
            )
        stats = (
            f"手牌 {player.get('hand_count', 0)}  本輪墩 {round_tricks}  "
            f"累積 {player.get('score', 0)}分"
        )
        team_key = "icons.team_t0" if str(player.get("team_id")) in {"T0", "t0", "0"} else "icons.team_t1"
        team_icon = self.theme.assets.load_image(team_key, (18, 18), fit="contain") if self.theme.assets is not None else None
        if team_icon is not None:
            surface.blit(team_icon, (rect.x + 33, rect.y + 27))
            team_x = rect.x + 55
        else:
            team_x = rect.x + 33
        draw_text(surface, self.pygame, seat_team, team_x, rect.y + 29, self.theme, 10, color=self.theme.muted)
        draw_text(surface, self.pygame, stats, rect.x + 8, rect.y + 44, self.theme, 10, color=self.theme.muted)
        if raw.get("current_phase") in {"pre_bidding", "bidding", "before_bid"}:
            latest = _latest_bid(raw, player.get("player_id"))
            bid_label = _bid_text(latest["bid"]) if latest else "尚未叫牌"
            draw_text(
                surface, self.pygame, f"最近叫牌：{bid_label}",
                rect.x + 8, rect.y + 57, self.theme, 10,
                color=self.theme.gold if latest and latest.get("bid") else self.theme.muted,
                bold=bool(latest and latest.get("bid")),
            )
        if player.get("player_id") == raw.get("player_id") and vm.history_access:
            draw_text(surface, self.pygame, "牌海查看權限", rect.right - 88, rect.y + 29, self.theme, 9, color=self.theme.green)
        if eligible:
            draw_text(surface, self.pygame, "✓", rect.right - 20, rect.y + 7, self.theme, 14, color=self.theme.green, bold=True)
        if affected and not targetable:
            draw_text(surface, self.pygame, "受影響", rect.right - 48, rect.y + 29, self.theme, 9, color=self.theme.warning, bold=True)

    def _draw_trick(self, surface, vm, table_rect):
        current = vm.current_trick or {}
        last = vm.last_completed_trick or {}
        last_key = self._trick_key(last, vm.raw.get("round_number")) if last.get("trick_number") else None
        collecting = last_key in self._active_trick_collections if last_key else False
        trick = current if current.get("plays") or not collecting else last
        if not trick:
            return
        label = "目前牌桌" if current.get("plays") else "收牌中"
        draw_text(surface, self.pygame, label, table_rect.centerx - 35, table_rect.centery - 96, self.theme, 13, color=self.theme.cream, bold=True)
        by_relative = {relative: None for relative in ("top", "left", "right", "bottom")}
        seat_map = vm.relative_players
        player_to_relative = {
            player.get("player_id"): relative
            for relative, player in seat_map.items()
            if player
        }
        for play in trick.get("plays", ()):
            relative = player_to_relative.get(play.get("player_id"))
            if relative in by_relative:
                by_relative[relative] = play.get("card")
        for relative, card in by_relative.items():
            draw_card(
                surface,
                self.pygame,
                self.pygame.Rect(*trick_card_rects(tuple(table_rect))[relative]),
                self.theme,
                card,
                empty=card is None,
                compact=True,
            )
        winner_id = trick.get("winner_id")
        if winner_id:
            draw_text(surface, self.pygame, f"勝者：{_player_name(vm.raw, winner_id)}", table_rect.centerx - 38, table_rect.bottom - 25, self.theme, 11, color=self.theme.gold, bold=True)

    def _draw_hand(self, surface, vm):
        rect = self.pygame.Rect(HAND)
        cards = vm.own_cards
        self._hand_rects = []
        self._hand_draw_rects = []
        if not cards:
            draw_text(surface, self.pygame, "尚未取得手牌", rect.x + 16, rect.y + 55, self.theme, 15, color=self.theme.muted)
            return
        visible_cards = list(cards[:13])
        card_rects = adaptive_hand_rects(tuple(rect), len(visible_cards), card_size=(70, 88))
        for index, card in enumerate(visible_cards):
            card_rect = self.pygame.Rect(card_rects[index])
            self._hand_rects.append(card_rect)
            draw_rect = card_rect.move(0, -10) if index in {self.hovered_card, self.selected_card} else card_rect
            self._hand_draw_rects.append(draw_rect)
            legal = vm.card_is_legal(card)
            hidden = vm.flash_active or bool(card.get("hidden"))
            draw_card(
                surface,
                self.pygame,
                draw_rect,
                self.theme,
                card if not hidden else None,
                hidden=hidden,
                legal=legal,
                selected=self.selected_card == index or index in self.selected_cards,
                compact=True,
            )
            draw_text(surface, self.pygame, str(index + 1), draw_rect.x + 4, draw_rect.bottom - 17, self.theme, 11, color=self.theme.black if not hidden else self.theme.felt_dark, bold=True)

    def _draw_skills(self, surface, vm):
        selecting = vm.raw.get("current_phase") == "skill_selection"
        rect = self.pygame.Rect(floating_panel_rect("skill_selection")) if selecting else self.pygame.Rect(SKILLS)
        if selecting:
            overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 82))
            surface.blit(overlay, (0, 0))
            draw_text(surface, self.pygame, "本輪候選功能牌", 320, 177, self.theme, 18, color=self.theme.gold, bold=True)
        cards = vm.skill_candidates if selecting else vm.skill_cards
        self._skill_rects = []
        self._skill_indexes = []
        if not cards:
            if selecting:
                draw_text(surface, self.pygame, "等待其他玩家完成候選選擇…", rect.x + 24, rect.y + 58, self.theme, 13, color=self.theme.muted)
            return
        if selecting:
            columns = min(len(cards), 3)
            card_width, card_height = (170, 212)
        else:
            # Held skills are portrait cards beside the player's hand.  Three
            # remain readable at once; the existing wheel control pages a
            # larger inventory without shrinking the typography.
            columns = 3
            card_width, card_height = (70, 88)
        visible = list(enumerate(cards))[self.skill_scroll:self.skill_scroll + (3 if selecting else 3)]
        for column, (index, card) in enumerate(visible):
            if selecting:
                gap = 35
                start_x = 640 - (columns * card_width + (columns - 1) * gap) // 2
                card_rect = self.pygame.Rect(start_x + column * (card_width + gap), 215, card_width, card_height)
            else:
                gap = 8
                total_width = columns * card_width + (columns - 1) * gap
                start_x = rect.centerx - total_width // 2
                card_rect = self.pygame.Rect(start_x + column * (card_width + gap), rect.y + 8, card_width, card_height)
            card_rect = skill_card_rect(card_rect)
            self._skill_rects.append(card_rect)
            self._skill_indexes.append(index)
            if vm.raw.get("current_phase") == "skill_selection":
                enabled = "SELECT_SKILL" in vm.raw.get("skill_actions", ())
            else:
                enabled = card.get("instance_id") in (vm.raw.get("skill_window") or {}).get("allowed_skill_ids", ())
            draw_skill_card(
                surface,
                self.pygame,
                card_rect,
                self.theme,
                card,
                selected=self.selected_skill == index,
                enabled=enabled,
                hovered=self.hovered_skill == index,
            )
        if selecting:
            hint = "第一次點擊選取，再點擊同一張確認" if "SELECT_SKILL" in vm.raw.get("skill_actions", ()) else "已送出或等待其他玩家完成選擇"
            draw_text(surface, self.pygame, hint, 640 - self.fonts.get(12).size(hint)[0] // 2, 442, self.theme, 12, color=self.theme.muted)

    def _draw_side_info(self, surface, vm):
        rect = self.pygame.Rect(SIDE_INFO)
        raw = vm.raw
        y = rect.y
        reward = raw.get("skill_reward")
        reward_name = (reward or {}).get("name", "尚未公開")
        draw_text(surface, self.pygame, "公開獎勵", rect.x, y, self.theme, 11, color=self.theme.gold, bold=True)
        reward_rect = None
        if reward:
            reward_rect = skill_card_rect(self.pygame.Rect(rect.right - 50, rect.y + 18, 46, 58))
            draw_skill_card(
                surface, self.pygame, reward_rect, self.theme,
                {
                    "skill_number": reward.get("skill_number"),
                    "name": reward_name,
                    "strength": reward.get("strength", 0),
                    "effect_summary": reward.get("effect_summary", ""),
                },
                enabled=False,
            )
            draw_wrapped_text(surface, self.pygame, reward_name, self.pygame.Rect(rect.x, y + 20, 150, 42), self.theme, 10, self.theme.cream)
        else:
            draw_text(surface, self.pygame, reward_name, rect.x, y + 20, self.theme, 10, color=self.theme.muted)
        # Events are placed below the reward row, not at the same y coordinate
        # as the reward text/card.  Keep them compact so they stay above the
        # top player anchor even when skill names are long.
        reward_bottom = reward_rect.bottom if reward_rect is not None else rect.y + 54
        y = max(rect.y + 82, reward_bottom + 6)
        events = raw.get("public_events", ())[-2:]
        if not events:
            draw_text(surface, self.pygame, "最近事件：尚無", rect.x, y, self.theme, 10, color=self.theme.muted)
        for event in events:
            payload = event.get("payload", {})
            text = _event_label(event.get("event_type", "事件"))
            if payload.get("skill_name"):
                text += f": {payload['skill_name']}"
            font = self.fonts.get(9)
            draw_text(surface, self.pygame, ellipsize(font, text, rect.width), rect.x, y, self.theme, 9, color=self.theme.muted)
            y += font.get_linesize() + 1
        bidding_phase = raw.get("current_phase") in {"pre_bidding", "bidding", "before_bid"}
        if bidding_phase or raw.get("bidding_history"):
            bid_button = Button(
                self.pygame.Rect(rect.x, rect.bottom - 25, 100, 22),
                "叫牌紀錄", enabled=True, style="compact",
            )
            bid_button.draw(surface, self.pygame, self.fonts.get(10), self.theme)
            self._info_buttons["bidding_history"] = bid_button
        if vm.raw.get("skills_enabled") or self._skill_event_log:
            log_button = Button(
                self.pygame.Rect(rect.right - 100, rect.bottom - 25, 100, 22),
                "技能紀錄", enabled=True, style="compact",
            )
            log_button.draw(surface, self.pygame, self.fonts.get(10), self.theme)
            self._info_buttons["skill_log"] = log_button
        if vm.raw.get("private_trick_history"):
            button = Button(self.pygame.Rect(rect.x, rect.bottom + 6, 122, 24), "查看私人牌海", enabled=True, style="standard")
            button.draw(surface, self.pygame, self.fonts.get(11), self.theme)
            self._info_buttons["history"] = button
        if vm.raw.get("round_result") or vm.raw.get("final_result"):
            button = Button(self.pygame.Rect(rect.x + 132, rect.bottom + 6, 100, 24), "查看結算", enabled=True, style="standard")
            button.draw(surface, self.pygame, self.fonts.get(11), self.theme)
            self._info_buttons["result"] = button
        if self._private_query_results:
            button = Button(self.pygame.Rect(rect.x, rect.bottom + 36, 122, 24), "查看隱者之紫", enabled=True, style="standard")
            button.draw(surface, self.pygame, self.fonts.get(11), self.theme)
            self._info_buttons["private_query"] = button

    def _draw_private_query_status(self, surface, vm):
        """Keep the authorized one-card lookup visible beyond animations.

        This is deliberately plain text on the felt.  The detailed private
        history remains available through its dedicated local view, while the
        latest answer is not allowed to become another permanent panel.
        """
        if not self._private_query_results:
            return
        rect = self.pygame.Rect(PRIVATE_QUERY_STATUS)
        latest = self._private_query_results[-1]
        text = self._private_query_text(
            latest["event_type"], latest["payload"],
            {
                "round_number": latest.get("round_number") or vm.raw.get("round_number"),
                "trick_number": latest.get("trick_number") or vm.raw.get("trick_number"),
                "players": vm.raw.get("players", ()),
            },
        )
        draw_wrapped_text(surface, self.pygame, text, rect, self.theme, 11, color=self.theme.cream)

    def _draw_persistent_statuses(self, surface, vm):
        """Draw compact authoritative status text between table and hand."""
        if not self._persistent_statuses:
            return
        x, y = HAND[0], HAND[1] - 22
        for text, color in self._persistent_statuses.values():
            font = self.fonts.get(11, bold=True)
            width = min(220, font.size(text)[0])
            if x + width > HAND[0] + HAND[2]:
                x, y = HAND[0], y - 23
            draw_text(surface, self.pygame, text, x, y, self.theme, 11, color=color, bold=True)
            x += width + 14

    def _draw_local_modals(self, surface, vm):
        self._modal_buttons = {}
        if self.history_open:
            self._draw_history_modal(surface, vm)
        elif self.skill_log_open:
            self._draw_skill_log_modal(surface, vm)
        elif self.bidding_history_open:
            self._draw_bidding_history_modal(surface, vm)
        elif self.expanded_pile_player_id is not None:
            self._draw_pile_detail_modal(surface, vm)
        elif getattr(self, "result_open", False):
            self._draw_result_modal(surface, vm)
        elif getattr(self, "private_query_open", False):
            self._draw_private_query_modal(surface, vm)
        elif vm.raw.get("current_phase") in {"round_settlement", "post_round"} and vm.raw.get("round_result"):
            self._draw_settlement_overlay(surface, vm)

    def _modal_frame(self, surface, title, close_key=None):
        overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 125))
        surface.blit(overlay, (0, 0))
        rect = self._modal_rect()
        draw_panel(surface, self.pygame, rect, self.theme, title=title, accent=self.theme.gold)
        close = Button(self.pygame.Rect(rect.right - 52, rect.y + 10, 36, 28), "×", enabled=True, style="compact")
        close.draw(surface, self.pygame, self.fonts.get(11), self.theme)
        self._modal_buttons[close_key or ("close_history" if title == "本輪私人牌海" else "close_result")] = close
        return rect

    def _draw_skill_log_modal(self, surface, vm):
        """Show a reviewable event list without occupying the tabletop."""
        rect = self._modal_frame(surface, "功能牌／事件紀錄", close_key="close_skill_log")
        entries = list(reversed(self._skill_event_log))
        visible = entries[self.skill_log_scroll:self.skill_log_scroll + 9]
        y = rect.y + 55
        for item in visible:
            event = item["event"]
            text = event_feedback_text(event, vm.raw) or safe_event_text(event) or "授權事件"
            visibility = "公開" if item["visibility"] == "public" else "私人"
            draw_wrapped_text(
                surface, self.pygame, f"[{visibility}] {text}",
                self.pygame.Rect(rect.x + 20, y, rect.width - 40, 42),
                self.theme, 13, color=self.theme.cream,
            )
            y += 48
        if not visible:
            draw_text(surface, self.pygame, "目前沒有可查看的功能牌紀錄。", rect.x + 20, y, self.theme, 14, color=self.theme.muted)
        draw_text(surface, self.pygame, "只顯示這個 PlayerView 被授權收到的公開／私人事件。", rect.x + 20, rect.bottom - 35, self.theme, 11, color=self.theme.muted)

    def _draw_bidding_history_modal(self, surface, vm):
        rect = self._modal_frame(surface, "完整叫牌紀錄", close_key="close_bidding_history")
        history = list(vm.raw.get("bidding_history") or ())
        visible = history[self.bidding_history_scroll:self.bidding_history_scroll + 12]
        y = rect.y + 58
        if not visible:
            draw_text(surface, self.pygame, "本輪尚無叫牌紀錄。", rect.x + 20, y, self.theme, 14, color=self.theme.muted)
        for index, item in enumerate(visible, start=self.bidding_history_scroll + 1):
            player_id = item.get("player_id")
            bid = item.get("bid")
            line = f"{index:>2}. {_player_name(vm.raw, player_id)}：{_bid_text(bid)}"
            draw_text(surface, self.pygame, line, rect.x + 28, y, self.theme, 14, color=self.theme.cream)
            y += 34
        draw_text(surface, self.pygame, "叫牌順序與 Pass 均來自 Server 授權的 PlayerView。", rect.x + 20, rect.bottom - 35, self.theme, 11, color=self.theme.muted)

    def _draw_history_modal(self, surface, vm):
        rect = self._modal_frame(surface, "本輪私人牌海")
        history = list(vm.raw.get("private_trick_history") or ())
        visible = history[self.history_scroll:self.history_scroll + 8]
        y = rect.y + 55
        for trick in visible:
            plays = "  ".join(f"{item.get('player_id')}: {card_label(item.get('card'))}" for item in trick.get("plays", ()))
            winner = trick.get("winner_id", "-")
            draw_wrapped_text(surface, self.pygame, f"第 {trick.get('trick_number', '?')} 墩｜勝者 {winner}\n{plays}", self.pygame.Rect(rect.x + 20, y, rect.width - 40, 48), self.theme, 13, color=self.theme.cream)
            y += 62
        if not visible:
            draw_text(surface, self.pygame, "目前沒有已完成的牌墩", rect.x + 20, y, self.theme, 14, color=self.theme.muted)
        draw_text(surface, self.pygame, "滑鼠滾輪查看較早牌墩；內容僅來自 Server 授權牌海。", rect.x + 20, rect.bottom - 35, self.theme, 11, color=self.theme.muted)

    def _draw_result_modal(self, surface, vm):
        rect = self._modal_frame(surface, "結算結果")
        result = vm.raw.get("final_result") or vm.raw.get("round_result") or {}
        draw_wrapped_text(surface, self.pygame, _result_summary(result), self.pygame.Rect(rect.x + 20, rect.y + 58, rect.width - 40, rect.height - 100), self.theme, 14, color=self.theme.cream)

    def _draw_private_query_modal(self, surface, vm):
        rect = self._modal_frame(surface, "隱者之紫・本輪查詢紀錄", close_key="close_private_query")
        y = rect.y + 56
        for item in reversed(self._private_query_results):
            text = self._private_query_text(
                item["event_type"], item["payload"],
                {
                    "round_number": item.get("round_number") or vm.raw.get("round_number"),
                    "trick_number": item.get("trick_number") or vm.raw.get("trick_number"),
                    "players": vm.raw.get("players", ()),
                },
            )
            draw_wrapped_text(surface, self.pygame, text, self.pygame.Rect(rect.x + 20, y, rect.width - 40, 48), self.theme, 13, color=self.theme.cream)
            y += 55
            if y > rect.bottom - 55:
                break
        draw_text(surface, self.pygame, "結果只代表查詢當下，不會追蹤後續重洗或交換。", rect.x + 20, rect.bottom - 34, self.theme, 11, color=self.theme.muted)

    def _draw_pile_detail_modal(self, surface, vm):
        rect = self._modal_frame(surface, "已完成牌海（Server 授權）", close_key="close_pile")
        player_id = self.expanded_pile_player_id
        title = _player_name(vm.raw, player_id)
        draw_text(surface, self.pygame, f"{title} 的贏墩牌堆", rect.x + 20, rect.y + 48, self.theme, 15, color=self.theme.gold, bold=True)
        tricks = self._trick_piles.get(player_id, ())
        if not vm.history_access:
            draw_text(surface, self.pygame, "目前沒有這項牌海查看權限。", rect.x + 20, rect.y + 88, self.theme, 14, color=self.theme.warning)
            return
        # The expanded view is still card-shaped.  It never synthesizes card
        # faces: only plays present in the authorized private history are
        # rendered face-up.
        x, y = rect.x + 24, rect.y + 92
        for trick in tricks:
            draw_text(surface, self.pygame, f"第 {trick.get('trick_number', '?')} 墩", x, y, self.theme, 11, color=self.theme.muted)
            y += 22
            plays = tuple(trick.get("plays", ()))
            for index, play in enumerate(plays[:4]):
                card_rect = self.pygame.Rect(x + index * 70, y, 58, 72)
                draw_card(surface, self.pygame, card_rect, self.theme, play.get("card"), compact=True)
            y += 82
            if y > rect.bottom - 68:
                break
        draw_text(surface, self.pygame, "關閉後仍保留牌桌上的授權翻面牌堆。", rect.x + 20, rect.bottom - 34, self.theme, 11, color=self.theme.muted)

    def _draw_settlement_overlay(self, surface, vm):
        """Non-blocking round result overlay; Server remains the authority."""
        rect = self.pygame.Rect(floating_panel_rect("settlement"))
        overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 84))
        surface.blit(overlay, (0, 0))
        draw_panel(surface, self.pygame, rect, self.theme, title="本輪結算", accent=self.theme.gold)
        result = vm.raw.get("round_result") or {}
        draw_wrapped_text(surface, self.pygame, _result_summary(result), self.pygame.Rect(rect.x + 20, rect.y + 52, rect.width - 40, rect.height - 70), self.theme, 13, color=self.theme.cream)

    def _draw_action_panel(self, surface, vm):
        """Render compact controls directly on the lower-right felt.

        The method name is retained for the existing scene lifecycle, but it
        no longer draws an action panel.  Normal table states use one concise
        prompt and individually painted buttons in ``OPERATION``.  The center
        is therefore reserved for the trick and its animations.
        """
        self._action_buttons = {}
        self._control_buttons = {}
        phase = vm.raw.get("current_phase")
        window = vm.raw.get("skill_window") or {}
        own_window = vm.is_my_turn
        if phase == "skill_selection":
            own_window = "SELECT_SKILL" in vm.raw.get("skill_actions", ())
        elif window.get("phase") == "SKILL_EXCHANGE":
            own_window = "SUBMIT_SECRET_CHOICE" in vm.raw.get("skill_actions", ())
        elif window.get("player_id") is not None:
            own_window = window.get("player_id") == vm.raw.get("player_id")
        skill_phase = window.get("phase")
        rect = self.pygame.Rect(OPERATION)
        feedback = self.feedback_state
        prompt = "處理中…" if self.pending else self._prompt(vm, own_window)
        if not self.pending and feedback.action_required and (
            feedback.action_kind != "play" or feedback.skill_number in {2, 3, 21}
        ):
            prompt = feedback.message
        elif not self.pending and feedback.waiting_for_others and window:
            prompt = feedback.message
        prompt_color = self.theme.warning if self.pending else (self.theme.cream if own_window else self.theme.muted)
        draw_text(surface, self.pygame, ellipsize(self.fonts.get(12, bold=True), prompt, rect.width), rect.x, rect.y, self.theme, 12, color=prompt_color, bold=True)
        y = rect.y + 23
        # Keep the established control geometry stable.  The primary
        # instruction is in ``prompt`` and ROOM's selection counter is drawn
        # below; the full explanatory detail remains available in the
        # authorized feedback state and skill log without pushing buttons over
        # the hand/skill hit regions.
        if own_window and phase in {"bidding", "BEFORE_BID", "before_bid"}:
            self._draw_bid_controls(surface, vm, rect, y)
        elif own_window and window.get("phase") == "SKILL_EXCHANGE":
            count = int(window.get("choice_count", 0))
            draw_text(surface, self.pygame, f"已選擇 {len(self.selected_cards)}/{count} 張", rect.x, y, self.theme, 10, color=self.theme.warning)
            y += 19
            button_width = (rect.width - 8) // 2
            self._add_button(surface, rect, "confirm_exchange", "確認交換", y, len(self.selected_cards) == count and "SUBMIT_SECRET_CHOICE" in vm.raw.get("skill_actions", ()), button_width, rect.x)
            self._add_button(surface, rect, "cancel_selection", "清除", y, bool(self.selected_cards), button_width, rect.x + button_width + 8)
        elif own_window and self.selected_skill is not None and phase != "player_turn" and not self.modal:
            cards = vm.skill_candidates if phase == "skill_selection" else vm.skill_cards
            selected = cards[self.selected_skill] if self.selected_skill < len(cards) else {}
            draw_text(surface, self.pygame, f"#{selected.get('skill_number', '?')} {selected.get('name', '功能牌')}", rect.x, y, self.theme, 10, color=self.theme.warning)
        elif own_window and self.selected_card is not None and phase == "player_turn":
            selected = vm.own_cards[self.selected_card] if self.selected_card < len(vm.own_cards) else {}
            label = "已選取白牌" if selected.get("hidden") else f"已選取 {card_label(selected)}"
            draw_text(surface, self.pygame, label, rect.x, y, self.theme, 10, color=self.theme.warning)
            y += 19
            button_width = (rect.width - 8) // 2
            self._add_button(surface, rect, "confirm_card", "確認出牌", y, True, button_width, rect.x)
            self._add_button(surface, rect, "cancel_selection", "取消", y, True, button_width, rect.x + button_width + 8)
        elif own_window and self.modal:
            skill = self.modal.get("skill", {})
            draw_text(surface, self.pygame, f"#{skill.get('skill_number', '?')} {skill.get('name', '功能牌')}", rect.x, y, self.theme, 10, color=self.theme.gold)
            y += 19
            self._draw_skill_controls(surface, vm, rect, y)
        elif own_window and window.get("phase") in {"PRE_BIDDING", "POST_BIDDING"}:
            self._add_button(surface, rect, "skip_skill", "跳過", y, "SKIP_SKILL" in vm.raw.get("skill_actions", ()), rect.width, rect.x)
        if self.debug_input:
            input_rect = self.pygame.Rect(rect.x, rect.bottom - 28, rect.width, 24)
            self.pygame.draw.rect(surface, self.theme.panel_alt, input_rect, border_radius=5)
            draw_text(surface, self.pygame, self.command_text or "Debug 指令", input_rect.x + 6, input_rect.y + 6, self.theme, 10, color=self.theme.muted)
        if self.action_status:
            status = self._short_status(self.action_status)
            draw_text(surface, self.pygame, ellipsize(self.fonts.get(10), status, rect.width), rect.x, rect.bottom - 15, self.theme, 10, color=self.theme.warning)

    def _draw_floating_control_backdrop(self, surface, rect):
        """Deprecated no-op retained for old preview callers."""
        return None

    @staticmethod
    def _short_status(text):
        value = str(text or "")
        if "等待伺服器" in value or "正在跳過技能" in value or "正常操作已送出" in value:
            return "處理中…"
        return value

    def _prompt(self, vm, own_window):
        feedback = self.feedback_state
        if feedback.message and own_window and (
            feedback.action_kind != "play" or feedback.skill_number in {2, 3, 21}
        ):
            return feedback.message
        if not own_window:
            return "等待其他玩家…"
        phase = vm.raw.get("current_phase")
        if phase == "skill_selection":
            return "選擇功能牌"
        if phase in {"bidding", "BEFORE_BID", "before_bid"}:
            return "叫牌"
        if (vm.raw.get("skill_window") or {}).get("phase") == "SKILL_EXCHANGE":
            return "選擇交換牌"
        if vm.raw.get("pending_replay"):
            return "重新出牌"
        if self.modal:
            return "選擇目標" if self.modal.get("kind") in {"target", "target_card"} else "選擇參數"
        if self.selected_card is not None:
            return "再次點擊確認"
        if self.selected_skill is not None:
            return "再次點擊確認"
        return "選牌出牌"

    def _add_button(self, surface, panel, name, label, y, enabled=True, width=None, x=None, font_size=11, height=25, selected=False):
        width = width or panel.width - 20
        x = panel.x + 10 if x is None else x
        button = Button(self.pygame.Rect(x, y, width, height), label, enabled=bool(enabled), selected=selected, style="compact")
        button.draw(surface, self.pygame, self.fonts.get(font_size), self.theme, hovered=False)
        self._control_buttons[name] = button
        return y + height + 4

    def _draw_bid_controls(self, surface, vm, rect, y):
        legal = "BID" in vm.raw.get("legal_actions", ())
        authorized = vm.raw.get("legal_bids")
        legal_keys = {
            (int(item.get("level")), item.get("strain"))
            for item in authorized or ()
            if item.get("level") is not None and item.get("strain") is not None
        }
        small = 28
        for index, level in enumerate(range(1, 8)):
            level_enabled = legal and (
                not authorized or any(key[0] == level for key in legal_keys)
            )
            self._add_button(
                surface, rect, f"bid_level:{level}", str(level), y, level_enabled,
                small, rect.x + index * 30, font_size=15, height=28,
                selected=self.selected_parameters.get("level") == level,
            )
        y += 32
        strains = (("clubs", "♣"), ("diamonds", "♦"), ("hearts", "♥"), ("spades", "♠"), ("no_trump", "NT"))
        width = (rect.width - 16) // 5
        for index, (key, label) in enumerate(strains):
            selected_level = self.selected_parameters.get("level")
            strain_enabled = legal and (
                not authorized
                or any(
                    strain == key and (
                        selected_level is None or level == selected_level
                    )
                    for level, strain in legal_keys
                )
            )
            self._add_button(
                surface, rect, f"bid_strain:{key}", label, y, strain_enabled,
                width, rect.x + index * (width + 4), font_size=14, height=28,
                selected=self.selected_parameters.get("strain") == key,
            )
        y += 32
        selected = None
        if self.selected_parameters.get("level") and self.selected_parameters.get("strain"):
            selected = {
                "level": self.selected_parameters["level"],
                "strain": self.selected_parameters["strain"],
            }
        contract = _bid_text(selected) if selected else "–"
        selected_is_legal = selected is not None and (
            not authorized
            or (selected["level"], selected["strain"]) in legal_keys
        )
        draw_text(surface, self.pygame, f"合約：{contract}", rect.x, y, self.theme, 12, color=self.theme.muted)
        y += 22
        button_width = (rect.width - 8) // 2
        self._add_button(surface, rect, "confirm_bid", "確認", y, legal and selected_is_legal, button_width, rect.x, font_size=12, height=28)
        self._add_button(surface, rect, "pass", "Pass", y, "PASS" in vm.raw.get("legal_actions", ()), button_width, rect.x + button_width + 8, font_size=12, height=28)

    def _draw_skill_controls(self, surface, vm, rect, y):
        modal = self.modal or {}
        if modal.get("kind") in {"target", "target_card"}:
            draw_text(surface, self.pygame, f"目標：{self.selected_target or '點擊玩家'}", rect.x, y, self.theme, 10, color=self.theme.muted)
            y += 20
            if modal.get("kind") == "target_card":
                for index, value in enumerate(("AS", "KH", "QD", "JC")):
                    width = (rect.width - 8) // 4
                    self._add_button(surface, rect, f"param:card:{value}", value, y, True, width, rect.x + index * (width + 3), font_size=9, height=22)
                y += 26
        else:
            number = int(modal.get("skill", {}).get("skill_number", 0) or 0)
            values = self._parameter_options(vm, number)
            columns = 13 if number in {11, 22} else min(6, max(1, len(values)))
            gap = 2
            width = max(14, (rect.width - (columns - 1) * gap) // columns)
            for index, (key, value) in enumerate(values):
                column = index % columns
                row = index // columns
                self._add_button(
                    surface, rect, f"param:{key}:{value}", _parameter_label(value),
                    y + row * 16, True, width, rect.x + column * (width + gap),
                    font_size=8 if number in {11, 22} else 9, height=14,
                )
            y += ((len(values) + columns - 1) // columns) * 16
        number = int(modal.get("skill", {}).get("skill_number", 0) or 0)
        enabled = bool(self.selected_target) if modal.get("kind") == "target" else self._skill_ready(number)
        if modal.get("kind") == "target_card":
            enabled = bool(self.selected_target and self.selected_parameters.get("card"))
        button_width = (rect.width - 8) // 2
        self._add_button(surface, rect, "confirm_skill", "確認使用", min(y, rect.bottom - 24), enabled, button_width, rect.x, height=22)
        self._add_button(surface, rect, "cancel_selection", "取消", min(y, rect.bottom - 24), True, button_width, rect.x + button_width + 8, height=22)

    def _draw_parameter_modal(self, surface, vm):
        # Parameter controls are rendered by ``_draw_skill_controls`` in the
        # lower-right operation anchor.  Keep this method as a harmless API
        # shim for older preview callers; it must never create a central pane.
        return None

    def _parameter_options(self, vm, number):
        window = vm.raw.get("skill_window") or {}
        if number == 5:
            return [("count", str(value)) for value in window.get("allowed_counts", (1, 2, 3))]
        if number == 14:
            return [("trump", value) for value in window.get("allowed_trumps", ("clubs", "diamonds", "hearts", "spades", "no_trump"))]
        if number == 21:
            return [("suit", value) for value in window.get("allowed_suits", ("clubs", "diamonds", "hearts", "spades"))]
        if number == 18:
            return [("level", str(value)) for value in range(1, 8)] + [("strain", value) for value in ("clubs", "diamonds", "hearts", "spades", "no_trump")]
        if number == 11:
            return [("card", f"{rank}{suit}") for suit in ("C", "D", "H", "S") for rank in ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")]
        if number == 22:
            return [("card", f"{rank}{suit}") for suit in ("C", "D", "H", "S") for rank in ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")]
        return []

    def _skill_ready(self, number):
        return all(key in self.selected_parameters for key in schema_for(number).parameter_keys)


def _player_name(view, player_id):
    if player_id is None:
        return "-"
    for player in view.get("players", ()):
        if player.get("player_id") == player_id:
            return player.get("name", str(player_id))
    return str(player_id)


def _bid_text(bid):
    """Format one authorized bid, preserving Pass as a history entry."""
    if not bid:
        return "Pass"
    return f"{bid.get('level', '?')} {_strain_label(bid.get('strain'))}"


def _latest_bid(view, player_id):
    for item in reversed(tuple(view.get("bidding_history") or ())):
        if item.get("player_id") == player_id:
            return item
    return None


def _highest_bid(view):
    for item in reversed(tuple(view.get("bidding_history") or ())):
        if item.get("bid"):
            return item
    return None


def _team_name(view, team_id):
    for team in view.get("teams", ()):
        if team.get("team_id") == team_id:
            return f"隊伍 {team.get('name', team_id)}"
    return f"隊伍 {team_id or '-'}"


def _suit_label(value):
    return {"clubs": "梅花", "diamonds": "方塊", "hearts": "紅心", "spades": "黑桃", "no_trump": "NT", "Clubs": "梅花", "Diamonds": "方塊", "Hearts": "紅心", "Spades": "黑桃"}.get(value, "-")


def _strain_label(value):
    return {"clubs": "♣", "diamonds": "♦", "hearts": "♥", "spades": "♠", "no_trump": "NT"}.get(value, str(value or "?"))


def _parameter_label(value):
    return {"clubs": "♣ 梅花", "diamonds": "♦ 方塊", "hearts": "♥ 紅心", "spades": "♠ 黑桃", "no_trump": "NT"}.get(value, str(value))


def _event_label(event_type):
    return {
        "SKILL_EFFECT_RESOLVED": "功能牌效果生效",
        "SKILL_ACTIVATED": "功能牌已使用",
        "TRICK_COMPLETED": "一墩完成",
        "ROUND_COMPLETED": "本輪結算完成",
        "GAME_COMPLETED": "遊戲完成",
        "BID_MADE": "玩家完成叫牌",
        "PLAYER_PASSED": "玩家 Pass",
        "CARD_PLAYED": "玩家出牌",
        "SKILL_EFFECT_FAILED": "功能牌自然失效",
        "SKILL_CANCELLED": "功能牌被抵銷",
    }.get(event_type, "遊戲事件")


def _result_summary(result):
    if not result:
        return "目前沒有結算資料。"
    lines = []
    contract = result.get("contract") or {}
    if contract:
        lines.append(f"合約：{contract.get('level', '?')}{_strain_label(contract.get('strain'))}")
    if "contract_met" in result:
        lines.append(f"合約結果：{'達成' if result.get('contract_met') else '未達成'}")
    for key, label in (("player_trick_counts", "個人墩數"), ("player_round_scores", "本輪得分"), ("team_scores", "隊伍分數")):
        values = result.get(key)
        if values:
            lines.append(f"{label}：" + "、".join(f"{name} {value}" for name, value in values.items()))
    if result.get("contract_bonus_awarded"):
        lines.append(f"合約獎勵：{result['contract_bonus_awarded']}")
    return "\n".join(lines) or "Server 尚未提供可顯示的結算明細。"
