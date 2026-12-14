"""The Phase 8A read-only overhead table scene."""

import json

from bridge_game.gui.layout import (
    HAND,
    SIDE_INFO,
    SKILLS,
    TABLE,
    TOPBAR,
    adaptive_hand_rects,
    player_panel_rects,
    trick_card_rects,
)
from bridge_game.gui.view_model import GuiViewModel, card_label
from bridge_game.gui.widgets import draw_card, draw_panel, draw_text, draw_wrapped_text
from bridge_game.gui.widgets.panel import ellipsize
from bridge_game.gui.widgets.button import Button
from bridge_game.gui.widgets.skill_card import draw_skill_card, draw_skill_tooltip
from bridge_game.gui.skill_schema import schema_for
from bridge_game.gui.animations import AnimationManager, AnimationMode, CardMotion, NotificationAnimation, PulseAnimation
from bridge_game.gui.skill_feedback import safe_event_text


PHASE_NAMES = {
    "skill_selection": "功能牌三選一",
    "bidding": "叫牌",
    "before_bid": "叫牌前技能",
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
        self.result_open = False
        self._info_buttons = {}
        self._modal_buttons = {}
        self._last_action_window = None
        self._last_state_revision = None
        self.animations = AnimationManager()
        self._seen_visual_plays = set()
        self._seen_event_ids = set()

    def set_view(self, view):
        previous = self.view_model.raw if self.view_model is not None else None
        self.view_model = GuiViewModel.from_player_view(view)
        self.pending = False
        action_window = (view or {}).get("action_window")
        revision = (view or {}).get("state_revision")
        if self._last_action_window is not None and (
            action_window != self._last_action_window
            or (revision != self._last_state_revision and (view or {}).get("current_phase") == "player_turn")
        ):
            self.selected_card = None
            self.selected_skill = None
            self.selected_parameters = {}
            self.selected_target = None
        self._last_action_window = action_window
        self._last_state_revision = revision
        self._enqueue_authoritative_card_motions(previous, self.view_model.raw)
        # A new action window is authoritative.  Discard parameters that no
        # longer belong to it, while retaining a multi-player secret choice
        # selection until that shared window closes.
        window = (view or {}).get("skill_window") or {}
        if window.get("phase") != "SKILL_EXCHANGE":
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
        text = safe_event_text(event)
        if text:
            self.animations.add(
                NotificationAnimation(self.pygame, self.fonts.get(16, bold=True), self.theme, text),
                group="notification",
            )
        event_type = event.get("event_type")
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
        return True

    def start_animation_preview(self, name):
        """Start a visual-only preview from the current authorized snapshot."""
        self.animations.clear()
        if name in {"play_card", "deal", "trick_win"}:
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
        if self.pending and pressed:
            return None
        self.update_hover(logical_point)
        if pressed:
            for name, button in self._modal_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    if name == "close_history":
                        self.history_open = False
                    elif name == "close_result":
                        self.result_open = False
                    return {"type": "LOCAL_PANEL", "panel": name}
            for name, button in self._info_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    if name == "history":
                        self.history_open = True
                    elif name == "result":
                        self.result_open = True
                    return {"type": "LOCAL_PANEL", "panel": name}
            if self.modal:
                intent = self._handle_modal_click(logical_point)
                if intent is not None:
                    self.preview_intents.append(intent)
                    return intent
            for name, button in self._control_buttons.items():
                if button.contains(logical_point) and button.enabled:
                    intent = self._control_intent(name)
                    if intent is not None:
                        self.preview_intents.append(intent)
                        return intent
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
            if self._player_target_hit(logical_point):
                return self._select_target_intent(logical_point)
            if self.hovered_card is None:
                if self.hovered_skill is None:
                    return None
                index = self.hovered_skill
                cards = self.view_model.skill_candidates if self.view_model.raw.get("current_phase") == "skill_selection" else self.view_model.skill_cards
                card = cards[index] if index < len(cards) else {}
                if self.view_model.raw.get("current_phase") == "skill_selection":
                    self.selected_skill = index
                    intent_type = "SELECT_SKILL"
                else:
                    if card.get("instance_id") not in (self.view_model.raw.get("skill_window") or {}).get("allowed_skill_ids", ()):
                        return None
                    self.selected_skill = index
                    self.modal = self._skill_modal(card)
                    intent_type = "SELECT_SKILL_CARD"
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
                    self.selected_card = None if self.selected_card == index else index
                    intent = {"type": "SELECT_CARD", "index": index}
            self.preview_intents.append(intent)
            return intent
        return None

    def handle_scroll(self, logical_point, amount):
        """Scroll only presentation panels; never submit a game action."""
        if self.history_open:
            self.history_scroll = max(0, self.history_scroll - int(amount))
            return True
        if self.pygame.Rect(SKILLS).collidepoint(logical_point):
            count = len(self.view_model.skill_cards) if self.view_model else 0
            self.skill_scroll = max(0, min(max(0, count - 4), self.skill_scroll - int(amount)))
            return True
        return False

    def _exchange_mode(self):
        return bool(self.view_model and (self.view_model.raw.get("skill_window") or {}).get("phase") == "SKILL_EXCHANGE")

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
        if key == self.pygame.K_BACKSPACE:
            self.command_text = self.command_text[:-1]
        elif key in {self.pygame.K_RETURN, self.pygame.K_KP_ENTER}:
            return {"type": "COMMAND", "command": self.command_text}
        elif key == self.pygame.K_ESCAPE:
            self.command_text = ""
            return {"type": "CLEAR_COMMAND"}
        return None

    def set_action_status(self, text):
        self.action_status = str(text or "")

    def draw(self, surface):
        vm = self.view_model or GuiViewModel.from_player_view({})
        self._fill(surface)
        self._draw_topbar(surface, vm)
        self._draw_table(surface, vm)
        self._draw_hand(surface, vm)
        self._draw_skills(surface, vm)
        self._draw_side_info(surface, vm)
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
            self.pygame.draw.rect(surface, (11, 18, 20), (0, 0, surface.get_width(), surface.get_height()), width=8)

    def _draw_topbar(self, surface, vm):
        rect = self.pygame.Rect(TOPBAR)
        draw_panel(surface, self.pygame, rect, self.theme, accent=self.theme.gold)
        raw = vm.raw
        contract = raw.get("contract") or {}
        contract_text = "尚未成立"
        if contract:
            contract_text = f"{contract.get('level', '?')}{_strain_label(contract.get('strain'))}"
        current = raw.get("current_trick") or {}
        phase = PHASE_NAMES.get(raw.get("current_phase"), raw.get("current_phase", "等待"))
        info = f"第 {raw.get('round_number', '-')} 輪  ·  第 {raw.get('trick_number', '-')} 墩  ·  {phase}"
        draw_text(surface, self.pygame, info, rect.x + 14, rect.y + 8, self.theme, 16, bold=True)
        scores = "  ".join(
            f"{team.get('name', team.get('team_id'))}: {raw.get('team_scores', {}).get(team.get('team_id'), 0)}分"
            for team in raw.get("teams", ())
        )
        score_font = self.fonts.get(12)
        draw_text(surface, self.pygame, ellipsize(score_font, scores or "等待玩家加入", 280), rect.right - 294, rect.y + 10, self.theme, 12, color=self.theme.gold, bold=True)
        details = (
            f"合約 {contract_text} · 莊家 {_player_name(raw, contract.get('bidder_id'))} · "
            f"合約王牌 {_suit_label(contract.get('original_trump'))} · "
            f"本墩王牌 {_suit_label(current.get('actual_trump', current.get('trump')))} · "
            f"首引 {_suit_label(current.get('lead_suit'))}"
        )
        draw_text(surface, self.pygame, ellipsize(self.fonts.get(11), details, rect.width - 28), rect.x + 14, rect.y + 35, self.theme, 11, color=self.theme.muted)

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
        self._draw_trick(surface, vm, rect)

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
        selected_target = player.get("player_id") == self.selected_target
        border = (
            self.theme.gold if selected_target else self.theme.blue if targetable
            else self.theme.gold if active else self.theme.green if eligible else self.theme.border
        )
        draw_panel(surface, self.pygame, rect, self.theme, accent=border)
        name = player.get("name", player.get("player_id", "玩家"))
        marker = " ▶" if active else ""
        title = ellipsize(self.fonts.get(14, bold=True), f"{name}{marker}", max(40, rect.width - 46))
        avatar_center = (rect.x + 17, rect.y + 17)
        self.pygame.draw.circle(surface, self.theme.gold if active else self.theme.blue, avatar_center, 11)
        avatar_font = self.fonts.get(11, bold=True)
        avatar_text = avatar_font.render(str(name)[:1] or "?", True, self.theme.black)
        surface.blit(avatar_text, avatar_text.get_rect(center=avatar_center))
        draw_text(surface, self.pygame, title, rect.x + 33, rect.y + 7, self.theme, 14, color=self.theme.gold if active else self.theme.white, bold=True)
        team_label = _team_name(raw, player.get("team_id"))
        seat_team = f"座位 {player.get('seat_id', '-')}  {team_label}"
        stats = (
            f"手牌 {player.get('hand_count', 0)}  本輪墩 {player.get('round_trick_count', player.get('trick_count', 0))}  "
            f"累積 {player.get('score', 0)}分"
        )
        draw_text(surface, self.pygame, seat_team, rect.x + 33, rect.y + 29, self.theme, 10, color=self.theme.muted)
        draw_text(surface, self.pygame, stats, rect.x + 8, rect.y + 44, self.theme, 10, color=self.theme.muted)
        if eligible:
            draw_text(surface, self.pygame, "✓", rect.right - 20, rect.y + 7, self.theme, 14, color=self.theme.green, bold=True)

    def _draw_trick(self, surface, vm, table_rect):
        trick = vm.current_trick if vm.current_trick and vm.current_trick.get("plays") else vm.last_completed_trick
        label = "目前牌桌" if vm.current_trick and vm.current_trick.get("plays") else "上一墩結果"
        draw_text(surface, self.pygame, label, table_rect.centerx - 35, table_rect.centery - 96, self.theme, 13, color=self.theme.cream, bold=True)
        if not trick:
            draw_text(surface, self.pygame, "尚未出牌", table_rect.centerx - 30, table_rect.centery - 5, self.theme, 13, color=self.theme.muted)
            return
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
        draw_panel(surface, self.pygame, rect, self.theme, title="我的普通手牌", accent=self.theme.gold)
        cards = vm.own_cards
        self._hand_rects = []
        self._hand_draw_rects = []
        if not cards:
            draw_text(surface, self.pygame, "尚未取得手牌", rect.x + 16, rect.y + 55, self.theme, 15, color=self.theme.muted)
            return
        visible_cards = list(cards[:13])
        card_rects = adaptive_hand_rects(tuple(rect), len(visible_cards))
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
        rect = self.pygame.Rect(SKILLS)
        selecting = vm.raw.get("current_phase") == "skill_selection"
        title = "本輪功能牌三選一（候選）" if selecting else "我的功能牌"
        draw_panel(surface, self.pygame, rect, self.theme, title=title, accent=self.theme.gold if selecting else self.theme.blue)
        cards = vm.skill_candidates if selecting else vm.skill_cards
        self._skill_rects = []
        self._skill_indexes = []
        if not cards:
            message = "等待其他玩家完成候選選擇…" if selecting else "目前沒有已授權的功能牌"
            draw_text(surface, self.pygame, message, rect.x + 16, rect.y + 55, self.theme, 13, color=self.theme.muted)
            return
        width = min(180, max(120, (rect.width - 30) // min(len(cards), 4) - 8))
        visible = list(enumerate(cards))[self.skill_scroll:self.skill_scroll + 4]
        for column, (index, card) in enumerate(visible):
            card_rect = self.pygame.Rect(rect.x + 12 + column * (width + 8), rect.y + 34, width, 84)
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
            hint = "點擊一張候選功能牌即可送出選擇" if "SELECT_SKILL" in vm.raw.get("skill_actions", ()) else "已送出或等待其他玩家完成選擇"
            draw_text(surface, self.pygame, hint, rect.right - 300, rect.bottom - 22, self.theme, 11, color=self.theme.muted)

    def _draw_side_info(self, surface, vm):
        rect = self.pygame.Rect(SIDE_INFO)
        draw_panel(surface, self.pygame, rect, self.theme, title="公開資訊", accent=self.theme.green)
        raw = vm.raw
        y = rect.y + 42
        reward = raw.get("skill_reward")
        draw_text(surface, self.pygame, "公開獎勵", rect.x + 12, y, self.theme, 13, color=self.theme.gold, bold=True)
        y += 20
        draw_text(surface, self.pygame, (reward or {}).get("name", "尚未公開"), rect.x + 12, y, self.theme, 12, color=self.theme.muted)
        y += 34
        draw_text(surface, self.pygame, "公開技能事件", rect.x + 12, y, self.theme, 13, color=self.theme.gold, bold=True)
        y += 22
        events = raw.get("public_events", ())[-5:]
        if not events:
            draw_text(surface, self.pygame, "尚無事件", rect.x + 12, y, self.theme, 12, color=self.theme.muted)
            y += 25
        for event in events:
            payload = event.get("payload", {})
            text = _event_label(event.get("event_type", "事件"))
            if payload.get("skill_name"):
                text += f": {payload['skill_name']}"
            draw_wrapped_text(surface, self.pygame, text, self.pygame.Rect(rect.x + 12, y, rect.width - 24, 32), self.theme, 11)
            y += 30
        self._info_buttons = {}
        if vm.raw.get("private_trick_history"):
            button = Button(self.pygame.Rect(rect.x + 10, rect.bottom - 140, rect.width - 20, 25), "查看私人牌海", enabled=True)
            button.draw(surface, self.pygame, self.fonts.get(11), self.theme)
            self._info_buttons["history"] = button
        if vm.raw.get("round_result") or vm.raw.get("final_result"):
            button = Button(self.pygame.Rect(rect.x + 10, rect.bottom - 110, rect.width - 20, 25), "查看結算", enabled=True)
            button.draw(surface, self.pygame, self.fonts.get(11), self.theme)
            self._info_buttons["result"] = button
        y = rect.bottom - 78
        draw_text(surface, self.pygame, "私人資訊", rect.x + 12, y, self.theme, 13, color=self.theme.gold, bold=True)
        y += 21
        draw_text(surface, self.pygame, f"本輪倍率 ×{raw.get('personal_round_multiplier', '1')}", rect.x + 12, y, self.theme, 12, color=self.theme.muted)
        y += 19
        draw_text(surface, self.pygame, f"本輪加分 +{raw.get('personal_round_bonus', 0)}", rect.x + 12, y, self.theme, 12, color=self.theme.muted)
        if vm.flash_active:
            draw_text(surface, self.pygame, "Flash：白牌位置模式", rect.x + 12, rect.bottom - 22, self.theme, 11, color=self.theme.warning)

    def _draw_local_modals(self, surface, vm):
        self._modal_buttons = {}
        if self.history_open:
            self._draw_history_modal(surface, vm)
        elif getattr(self, "result_open", False):
            self._draw_result_modal(surface, vm)

    def _modal_frame(self, surface, title):
        overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 125))
        surface.blit(overlay, (0, 0))
        rect = self.pygame.Rect(210, 80, 860, 560)
        draw_panel(surface, self.pygame, rect, self.theme, title=title, accent=self.theme.gold)
        close = Button(self.pygame.Rect(rect.right - 130, rect.y + 10, 110, 28), "關閉", enabled=True)
        close.draw(surface, self.pygame, self.fonts.get(11), self.theme)
        self._modal_buttons["close_history" if title == "本輪私人牌海" else "close_result"] = close
        return rect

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

    def _draw_action_panel(self, surface, vm):
        """Render mouse controls from the current authorized action window."""
        from bridge_game.gui.layout import ACTION_PANEL

        rect = self.pygame.Rect(ACTION_PANEL)
        draw_panel(surface, self.pygame, rect, self.theme, title="操作", accent=self.theme.blue)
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
        prompt = self._prompt(vm, own_window)
        draw_wrapped_text(surface, self.pygame, prompt, self.pygame.Rect(rect.x + 10, rect.y + 30, rect.width - 20, 30), self.theme, 11, color=self.theme.cream)
        y = rect.y + 61
        if own_window and phase == "bidding":
            self._draw_bid_controls(surface, vm, rect, y)
        elif own_window and window.get("phase") == "SKILL_EXCHANGE":
            count = int(window.get("choice_count", 0))
            draw_text(surface, self.pygame, f"秘密交換：{len(self.selected_cards)}/{count} 張", rect.x + 10, y, self.theme, 11, color=self.theme.warning)
            y += 22
            self._add_button(surface, rect, "confirm_exchange", "確認交換", y, len(self.selected_cards) == count and "SUBMIT_SECRET_CHOICE" in vm.raw.get("skill_actions", ()))
            self._add_button(surface, rect, "cancel_selection", "清除選取", y + 29, bool(self.selected_cards))
        elif own_window and self.selected_card is not None and phase == "player_turn":
            selected = vm.own_cards[self.selected_card] if self.selected_card < len(vm.own_cards) else {}
            label = "已選取白牌" if selected.get("hidden") else f"已選取 {card_label(selected)}"
            draw_text(surface, self.pygame, label, rect.x + 10, y, self.theme, 11, color=self.theme.warning)
            y += 22
            self._add_button(surface, rect, "confirm_card", "確認出牌", y, True)
            self._add_button(surface, rect, "cancel_selection", "取消選取", y + 29, True)
        elif own_window and self.modal:
            skill = self.modal.get("skill", {})
            draw_wrapped_text(surface, self.pygame, f"#{skill.get('skill_number', '?')} {skill.get('name', '功能牌')}", self.pygame.Rect(rect.x + 10, y, rect.width - 20, 26), self.theme, 11, color=self.theme.gold)
            y += 28
            self._draw_skill_controls(surface, vm, rect, y)
        elif own_window and window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}:
            self._add_button(surface, rect, "skip_skill", "跳過技能", y, "SKIP_SKILL" in vm.raw.get("skill_actions", ()))
        else:
            draw_wrapped_text(surface, self.pygame, "等待其他玩家完成操作…", self.pygame.Rect(rect.x + 10, y, rect.width - 20, 35), self.theme, 11, color=self.theme.muted)
        if self.debug_input:
            input_rect = self.pygame.Rect(rect.x + 10, rect.bottom - 42, rect.width - 20, 28)
            self.pygame.draw.rect(surface, self.theme.panel_alt, input_rect, border_radius=5)
            draw_text(surface, self.pygame, self.command_text or "Debug 指令", input_rect.x + 6, input_rect.y + 6, self.theme, 10, color=self.theme.muted)
        if self.action_status:
            draw_wrapped_text(surface, self.pygame, self.action_status, self.pygame.Rect(rect.x + 10, rect.bottom - 77, rect.width - 20, 30), self.theme, 10, color=self.theme.warning)
        if self.modal and (self.modal.get("kind") == "parameters" or (self.modal.get("kind") == "target_card" and self.selected_target)):
            self._draw_parameter_modal(surface, vm)

    def _prompt(self, vm, own_window):
        if not own_window:
            return "等待其他玩家…"
        phase = vm.raw.get("current_phase")
        if phase == "skill_selection":
            return "請選擇一張候選功能牌" if own_window else "等待其他玩家完成選擇"
        if phase == "bidding":
            return "輪到你叫牌"
        if (vm.raw.get("skill_window") or {}).get("phase") == "SKILL_EXCHANGE":
            return "請選擇交換牌"
        if vm.raw.get("pending_replay"):
            return "敗者食塵：請重新出牌"
        if self.modal:
            return "請完成技能參數"
        return "請選擇手牌並確認"

    def _add_button(self, surface, panel, name, label, y, enabled=True, width=None, x=None):
        width = width or panel.width - 20
        x = panel.x + 10 if x is None else x
        button = Button(self.pygame.Rect(x, y, width, 25), label, enabled=bool(enabled))
        button.draw(surface, self.pygame, self.fonts.get(11), self.theme, hovered=False)
        self._control_buttons[name] = button
        return y + 29

    def _draw_bid_controls(self, surface, vm, rect, y):
        legal = "BID" in vm.raw.get("legal_actions", ())
        small = 22
        for index, level in enumerate(range(1, 8)):
            self._add_button(surface, rect, f"bid_level:{level}", str(level), y, legal, small, rect.x + 10 + index * 25)
        y += 29
        strains = (("clubs", "♣"), ("diamonds", "♦"), ("hearts", "♥"), ("spades", "♠"), ("no_trump", "NT"))
        width = (rect.width - 28) // 2
        for index, (key, label) in enumerate(strains):
            self._add_button(surface, rect, f"bid_strain:{key}", label, y + (index // 2) * 29, legal, width, rect.x + 10 + (index % 2) * (width + 8))
        y += 87
        draw_text(surface, self.pygame, f"合約：{self.selected_parameters.get('level', '–')} {self.selected_parameters.get('strain', '–')}", rect.x + 10, y, self.theme, 10, color=self.theme.muted)
        y += 17
        self._add_button(surface, rect, "confirm_bid", "確認叫牌", y, legal and all(key in self.selected_parameters for key in ("level", "strain")), width)
        self._add_button(surface, rect, "pass", "Pass", y, "PASS" in vm.raw.get("legal_actions", ()), width, rect.x + 10 + width + 8)

    def _draw_skill_controls(self, surface, vm, rect, y):
        modal = self.modal or {}
        if modal.get("kind") in {"target", "target_card"}:
            draw_text(surface, self.pygame, f"目標：{self.selected_target or '請點擊桌上玩家'}", rect.x + 10, y, self.theme, 10, color=self.theme.muted)
            y += 20
            if modal.get("kind") == "target_card":
                for index, value in enumerate(("AS", "KH", "QD", "JC")):
                    self._add_button(surface, rect, f"param:card:{value}", value, y + (index // 2) * 25, True, (rect.width - 28) // 2, rect.x + 10 + (index % 2) * ((rect.width - 28) // 2 + 8))
                y += 50
        else:
            number = int(modal.get("skill", {}).get("skill_number", 0) or 0)
            window = vm.raw.get("skill_window") or {}
            if number == 5:
                values = [("count", str(value)) for value in window.get("allowed_counts", (1, 2, 3))]
            elif number in {14, 21}:
                values = [("trump" if number == 14 else "suit", value) for value in window.get("allowed_trumps" if number == 14 else "allowed_suits", ())]
            elif number == 18:
                values = [("level", str(level)) for level in range(1, 8)] + [("strain", value) for value in ("clubs", "diamonds", "hearts", "spades", "no_trump")]
            elif number == 11:
                values = [("card", f"{rank}{suit}") for suit in ("C", "D", "H", "S") for rank in ("A", "K", "Q")]
            elif number == 22:
                values = [("card", value) for value in ("AS", "KH", "QD")]
            else:
                values = []
            width = (rect.width - 28) // 2
            for index, (key, value) in enumerate(values[:8]):
                self._add_button(surface, rect, f"param:{key}:{value}", value, y + (index // 2) * 25, True, width, rect.x + 10 + (index % 2) * (width + 8))
            y += ((min(8, len(values)) + 1) // 2) * 25
        number = int(modal.get("skill", {}).get("skill_number", 0) or 0)
        enabled = bool(self.selected_target) if modal.get("kind") == "target" else self._skill_ready(number)
        if modal.get("kind") == "target_card":
            enabled = bool(self.selected_target and self.selected_parameters.get("card"))
        self._add_button(surface, rect, "confirm_skill", "確認使用", y, enabled)
        self._add_button(surface, rect, "cancel_selection", "取消", y + 29, True)

    def _draw_parameter_modal(self, surface, vm):
        overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 110))
        surface.blit(overlay, (0, 0))
        rect = self.pygame.Rect(260, 145, 760, 390)
        draw_panel(surface, self.pygame, rect, self.theme, title="功能牌參數", accent=self.theme.gold)
        skill = self.modal.get("skill", {})
        target_note = f"目標：{self.selected_target}" if self.selected_target else ""
        draw_wrapped_text(surface, self.pygame, f"#{skill.get('skill_number', '?')} {skill.get('name', '功能牌')}\n{target_note} {skill.get('effect_summary', '')}", self.pygame.Rect(rect.x + 18, rect.y + 42, rect.width - 36, 48), self.theme, 13, color=self.theme.cream)
        values = self._parameter_options(vm, int(skill.get("skill_number", 0) or 0))
        columns = 13 if int(skill.get("skill_number", 0) or 0) == 11 else 5
        width = max(42, (rect.width - 36 - (columns - 1) * 4) // columns)
        y = rect.y + 112
        for index, (key, value) in enumerate(values):
            x = rect.x + 18 + (index % columns) * (width + 4)
            row = index // columns
            self._add_button(surface, rect, f"param:{key}:{value}", _parameter_label(value), y + row * 28, True, width, x)
        rows = (len(values) + columns - 1) // columns
        confirm_y = min(rect.bottom - 60, y + rows * 28 + 8)
        number = int(skill.get("skill_number", 0) or 0)
        ready = self._skill_ready(number)
        if number == 22:
            ready = bool(self.selected_target and self.selected_parameters.get("card"))
        self._add_button(surface, rect, "confirm_skill", "確認使用", confirm_y, ready, 120, rect.right - 260)
        self._add_button(surface, rect, "cancel_selection", "取消", confirm_y, True, 120, rect.right - 130)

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
