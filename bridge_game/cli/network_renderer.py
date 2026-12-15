"""Read-only overhead table renderer for a serialized ``PlayerView``.

The layout intentionally follows the original single-player terminal table:
four players surround one central trick, while only the local hand is shown.
"""

from bridge_game.cli.table_renderer import center_text, display_width
from bridge_game.skills.registry import skill_name_for_number


ABSOLUTE_SEATS = ("north", "east", "south", "west")
RELATIVE_SEATS = ("north", "west", "east", "south")
SUIT_ORDER = ("clubs", "diamonds", "hearts", "spades")
SUIT_SYMBOLS = {"clubs": "♣", "diamonds": "♦", "hearts": "♥", "spades": "♠"}
SUIT_NAMES = {"clubs": "梅花", "diamonds": "方塊", "hearts": "紅心", "spades": "黑桃"}
RANK_SYMBOLS = {11: "J", 12: "Q", 13: "K", 14: "A"}
PHASE_NAMES = {
    "bidding": "叫牌",
    "skill_selection": "選擇功能牌",
    "post_bidding": "合約後技能",
    "before_bid": "叫牌前技能",
    "before_play": "出牌前技能",
    "skill_activation": "使用功能牌",
    "player_turn": "出牌",
    "trick_end": "墩結算",
    "round_settlement": "輪末結算",
    "post_round": "輪末處理",
    "game_end": "遊戲結束",
}


class NetworkTableRenderer:
    """Format only authorized PlayerView data; never calculate game rules."""

    TABLE_WIDTH = 78
    SIDE_WIDTH = 18
    CENTER_WIDTH = 38
    CARD_BACK = "[##]"
    EMPTY_CARD = "[  ]"

    def render(self, view, events=()):
        players = self._relative_players(view)
        teams = {str(item.get("team_id")): item for item in view.get("teams", ())}
        lines = [
            self._header(view),
            self._game_info(view),
            self._bid_info(view),
            self._team_info(view, teams),
            "",
            *self._table(view, players, teams),
            "",
            self._hand_section(view),
            *self._skill_section(view),
            *self._public_section(view),
            *self._round_result_section(view),
            *self._event_section(view, events),
            "",
            self._prompt(view),
        ]
        return "\n".join(lines)

    def _header(self, view):
        trick_number = view.get("trick_number", "-")
        if view.get("current_phase") in {"skill_selection", "bidding", "before_bid"} or not trick_number:
            trick_number = "-"
        return self._header_line(
            f"第 {view.get('round_number', '-')} 輪 / 4  |  "
            f"第 {trick_number} 墩 / 13  |  你在下方"
        )

    def _game_info(self, view):
        contract = view.get("contract") or {}
        trick = self._displayed_trick(view)
        current = view.get("current_trick") or {}
        lead = self._trump_text(current.get("lead_suit")) if current.get("plays") else "-"
        actual_trump = self._trump_text(
            current.get("actual_trump", contract.get("trump"))
        )
        phase = PHASE_NAMES.get(str(view.get("current_phase", "")), "等待")
        eligible = view.get("winner_eligible_player_ids") or [
            item.get("player_id") for item in view.get("players", ())
        ]
        eligible_text = ",".join(str(item) for item in eligible)
        return (
            f"遊戲：{phase:<6}  合約：{self._contract_text(contract):<8}  "
            f"合約王牌：{self._trump_text(contract.get('trump')):<3}  "
            f"本墩王牌：{actual_trump:<3}  首引：{lead:<3}  "
            f"本輪加分：{view.get('personal_round_bonus', 0)}  "
            f"你的本輪倍率：{view.get('personal_round_multiplier', '1')}  "
            f"贏墩資格：{eligible_text}"
        )

    def _bid_info(self, view):
        history = view.get("bidding_history", ())
        if not history:
            return "叫牌：尚未開始"
        entries = []
        for item in history[-8:]:
            bid = item.get("bid")
            text = "Pass" if bid is None else self._bid_text(bid)
            entries.append(f"{self._name(view, item.get('player_id'))}:{text}")
        return "叫牌：" + "  ".join(entries)

    @staticmethod
    def _team_info(view, teams):
        scores = view.get("team_scores", {})
        tricks = view.get("team_trick_counts", {})
        parts = [
            f"{item.get('name', item.get('team_id'))} "
            f"{scores.get(item.get('team_id'), 0)}分 / "
            f"{tricks.get(item.get('team_id'), 0)}墩"
            for item in teams.values()
        ]
        return "隊伍：" + ("    ".join(parts) if parts else "-")

    def _relative_players(self, view):
        by_seat = {
            str(item.get("seat_id", "")).lower(): item
            for item in view.get("players", ())
            if item.get("seat_id") is not None
        }
        own = str(view.get("seat_id", "")).lower()
        own = own if own in ABSOLUTE_SEATS else "south"
        index = ABSOLUTE_SEATS.index(own)
        offsets = {
            "south": index,
            "north": (index + 2) % 4,
            "west": (index + 3) % 4,
            "east": (index + 1) % 4,
        }
        return {relative: by_seat.get(ABSOLUTE_SEATS[offset]) for relative, offset in offsets.items()}

    def _table(self, view, players, teams):
        north = self._player_line("north", players["north"], view, teams)
        south = self._player_line("south", players["south"], view, teams)
        cards = self._played_cards(view)
        positions = {
            seat: cards.get((players[seat] or {}).get("player_id"), self.EMPTY_CARD)
            for seat in RELATIVE_SEATS
        }
        center = self._center_lines(positions, view)
        west_rows = self._side_block("west", players["west"], view, teams)
        east_rows = self._side_block("east", players["east"], view, teams)
        lines = [center_text(north, self.TABLE_WIDTH), ""]
        for index in range(len(center)):
            lines.append(
                self._pad(west_rows[index], self.SIDE_WIDTH)
                + center_text(center[index], self.CENTER_WIDTH)
                + self._pad(east_rows[index], self.SIDE_WIDTH, "right")
            )
        lines.extend(["", center_text(south, self.TABLE_WIDTH)])
        return lines

    def _center_lines(self, positions, view):
        title = "上一墩結果" if self._is_completed_display(view) else "目前牌桌"
        winner = ""
        completed = view.get("last_completed_trick") or {}
        if self._is_completed_display(view):
            winner = f"  勝者：{self._name(view, completed.get('winner_id'))}"
        border = "┌" + "─" * 34 + "┐"
        bottom = "└" + "─" * 34 + "┘"
        return [
            border,
            f"│{center_text(f'{title}{winner}', 34)}│",
            f"│{center_text('上 ' + positions['north'], 34)}│",
            f"│{center_text('左 ' + positions['west'] + '    右 ' + positions['east'], 34)}│",
            f"│{center_text('下 ' + positions['south'], 34)}│",
            bottom,
        ]

    def _player_line(self, relative, player, view, teams):
        label = relative.upper()
        if player is None:
            return f"[{label}] -- 空位 --"
        player_id = player.get("player_id")
        team_id = player.get("team_id", "-")
        team = teams.get(str(team_id), {})
        score = view.get("scores", {}).get(player_id, player.get("score", 0))
        marker = " ◀ 目前行動" if player_id == view.get("current_player_id") else ""
        you = " 你" if player_id == view.get("player_id") else ""
        return (
            f"[{label}] {player.get('name', player_id)}{you}{marker} "
            f"座位:{str(player.get('seat_id', '-')).upper()} "
            f"隊伍:{team.get('name', team_id)} 手牌:{player.get('hand_count', '?')} 分數:{score}"
        )

    def _side_block(self, relative, player, view, teams):
        if player is None:
            return [f"[{relative.upper()}] 空位", "", "", "", "", ""]
        player_id = player.get("player_id")
        team_id = player.get("team_id", "-")
        team = teams.get(str(team_id), {})
        team_name = str(team_id)
        turn = " ◀" if player_id == view.get("current_player_id") else ""
        return [
            f"[{relative.upper()}] {player.get('name', player_id)}{turn}",
            f"座位:{str(player.get('seat_id', '-')).upper()}",
            f"隊:{team_name}",
            f"手牌:{player.get('hand_count', '?')}",
            f"分數:{view.get('scores', {}).get(player_id, player.get('score', 0))}",
            "",
        ]

    def _hand_section(self, view):
        cards = list(view.get("own_hand", ()))
        if view.get("flash_active"):
            legal_tokens = {
                item.get("token") for item in view.get("legal_cards", ())
            }
            lines = ["你的手牌（Flash 生效中；白牌位置，* = 合法出牌）"]
            pending = view.get("pending_replay")
            if pending:
                lines.append("敗者食塵：原牌已撤回，請選另一張合法白牌")
            items = [
                (index, {"hidden": True}, "*" if item.get("token") in legal_tokens else "-")
                for index, item in enumerate(cards, 1)
            ]
            return "\n".join(lines + [self._hand_row("白牌", items)])
        legal = {self._card_key(card) for card in view.get("legal_cards", ())}
        if not cards:
            return "你的手牌\n（無手牌）"
        # Preserve the server-provided order inside each suit.  This keeps a
        # future server-controlled display order authoritative while making
        # the normal hand easy to scan by suit.
        groups = {suit: [] for suit in SUIT_ORDER}
        other = []
        for index, card in enumerate(cards, 1):
            suit = str(card.get("suit", "")).lower()
            item = (index, card, "*" if self._card_key(card) in legal else "-")
            (groups[suit] if suit in groups else other).append(item)
        lines = ["你的手牌（* = 合法出牌）"]
        pending = view.get("pending_replay")
        if pending:
            lines.append(
                f"敗者食塵：{self.card_text(pending.get('card', {}))} 已撤回，請選另一張合法牌"
            )
        if view.get("hand_display_shuffled"):
            items = [
                (index, card, "*" if self._card_key(card) in legal else "-")
                for index, card in enumerate(cards, 1)
            ]
            lines.append(f"手牌目前受{skill_name_for_number(9)}影響，依 Server 亂序顯示")
            lines.append(self._hand_row("亂序", items))
            return "\n".join(lines)
        for suit in SUIT_ORDER:
            if groups[suit]:
                lines.append(self._hand_row(SUIT_NAMES[suit], groups[suit]))
        if other:
            lines.append(self._hand_row("其他", other))
        return "\n".join(lines)

    def _hand_row(self, suit_name, cards):
        faces = "  ".join(f"[{self.card_text(card)}]" for _, card, _ in cards)
        numbers = "  ".join(f" {index:^4} " for index, _, _ in cards)
        marks = "  ".join(f" {marker:^4} " for _, _, marker in cards)
        return f"{suit_name:<3}  {faces}\n     {numbers}\n     {marks}"

    def _skill_section(self, view):
        if not view.get("skills_enabled"):
            return ["", "功能牌：未啟用（使用 --skills 啟動技能框架）"]
        lines = ["", "你的功能牌"]
        hand = view.get("skill_hand", ())
        if hand:
            lines.extend(
                f"  #{item.get('skill_number', '?')} {item.get('name', '?')}  "
                f"強度 {item.get('strength', '?')}｜"
                f"{'可使用' if item.get('implemented') else '尚未開放'}"
                for item in hand
            )
        else:
            lines.append("  （目前沒有持有的功能牌）")
        private_effects = view.get("private_active_effects", ())
        if private_effects:
            lines.append("  私人等待中的效果：")
            for effect in private_effects:
                number = effect.get("skill_number", "?")
                if number == 17:
                    status = "等待下一個符合條件的技能首次生效"
                elif number == 20:
                    status = "等待目標第一次合法出牌"
                elif number == 16:
                    status = "等待下一墩開始或輪末處理"
                else:
                    status = effect.get("effect_summary", "等待生效")
                lines.append(f"    #{number:02d} {effect.get('name', '功能牌')}：{status}")
        candidates = view.get("skill_candidates", ())
        if candidates:
            lines.extend(["", "本輪三選一："])
            for index, item in enumerate(candidates, 1):
                description = self._skill_description(item)
                lines.append(
                    f"  {index}. #{item.get('skill_number', '?')} {item.get('name', '?')} "
                    f"強度 {item.get('strength', '?')}｜{description}"
                )
            window = view.get("skill_window") or {}
            if window.get("submitted_by_me"):
                lines.append(
                    f"  已選擇，等待其他玩家（{window.get('submitted_count', 0)}/"
                    f"{window.get('participant_count', 4)}）"
                )
            else:
                lines.append("  請輸入 1、2 或 3 選擇功能牌")
        window = view.get("skill_window") or {}
        if window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}:
            lines.extend(["", "目前可用功能牌："])
            allowed = set(window.get("allowed_skill_ids", ()))
            available = [item for item in hand if item.get("instance_id") in allowed]
            if available:
                lines.extend(
                    f"  #{item.get('skill_number', '?')} {item.get('name', '?')} "
                    f"強度 {item.get('strength', '?')}｜{self._skill_description(item)}"
                    for item in available
                )
                if window.get("phase") == "BEFORE_PLAY" and window.get("allowed_targets"):
                    targets = ", ".join(
                        f"{item.get('player_id')}({item.get('name')})"
                        for item in window["allowed_targets"]
                    )
                    lines.append(f"  02／03 可選目標：{targets}")
                for number, key in ((20, "allowed_targets_20"), (16, "allowed_targets_16")):
                    if window.get(key):
                        targets = ", ".join(
                            f"{item.get('player_id')}({item.get('name')})"
                            for item in window[key]
                        )
                        lines.append(f"  {number:02d} 可選目標：{targets}")
                for number, key in ((12, "allowed_targets_12"), (22, "allowed_targets_22"), (25, "allowed_targets_25")):
                    if window.get(key):
                        targets = ", ".join(
                            f"{item.get('player_id')}({item.get('name')})"
                            for item in window[key]
                        )
                        lines.append(f"  {number:02d} 可選目標：{targets}")
                if window.get("allowed_targets_10"):
                    targets = ", ".join(
                        f"{item.get('player_id')}({item.get('name')})"
                        for item in window["allowed_targets_10"]
                    )
                    lines.append(f"  10 可選目標：{targets}")
                for number, key in ((6, "allowed_targets_06"), (9, "allowed_targets_09")):
                    if window.get(key):
                        targets = ", ".join(
                            f"{item.get('player_id')}({item.get('name')})"
                            for item in window[key]
                        )
                        lines.append(f"  {number:02d} 可選目標：{targets}")
                if any(item.get("skill_number") == 11 for item in available):
                    lines.append("  11 查詢格式：11 AS、11 10H（只回報該牌位置）")
                if window.get("allowed_counts"):
                    lines.append(f"  05 可交換張數：{', '.join(map(str, window['allowed_counts']))}")
                if any(item.get("skill_number") == 18 for item in available):
                    lines.append("  18 預測格式：18 3 nt（只接受 1–7 級正式合約）")
                if any(item.get("skill_number") == 22 for item in available):
                    lines.append("  22 預測格式：22 P2 AS（不會驗證目標是否持有該牌）")
                lines.append("  輸入功能牌編號，或輸入 Skip")
            else:
                lines.append("  （沒有可使用的已實作功能牌）")
        if window.get("phase") == "SKILL_EXCHANGE":
            options = window.get("allowed_cards", ())
            lines.extend(
                [
                    "",
                    f"秘密交換：請選擇 {window.get('choice_count', '?')} 張牌",
                    "  可選牌：" + "  ".join(
                        f"{index + 1}:{'白牌' if card.get('hidden') else self.card_text(card)}"
                        for index, card in enumerate(options)
                    ),
                ]
            )
            if window.get("submitted"):
                lines.append(
                    f"  已提交，等待其他玩家（{window.get('submitted_count', 0)}/"
                    f"{window.get('participant_count', 4)}）"
                )
        return lines

    def _public_section(self, view):
        lines = ["", "公開功能牌資訊"]
        reward = view.get("skill_reward")
        effects = view.get("public_skill_effects", ())
        if reward:
            lines.append(f"  合約獎勵：#{reward.get('skill_number', '?')} {reward.get('name', '?')}")
        else:
            lines.append("  合約獎勵：無")
        if effects:
            lines.append("  公開效果：")
            for effect in effects:
                lines.append(
                    f"    #{effect.get('skill_number', '?')} {effect.get('name', '功能牌')}｜"
                    f"{effect.get('effect_summary', '效果說明待補')}"
                )
        exposures = view.get("public_hand_exposures", ())
        if exposures:
            lines.append("  公開手牌資訊：")
            by_player = {}
            for exposure in exposures:
                by_player.setdefault(exposure.get("player_id"), []).append(
                    self.card_text(exposure.get("card"))
                )
            for player_id, cards in by_player.items():
                lines.append(
                    f"    {self._name(view, player_id)}：{', '.join(cards)}"
                )
        return lines

    def _round_result_section(self, view):
        result = view.get("round_result")
        if not result:
            return []
        lines = ["", f"第 {result.get('round_number', view.get('round_number', '-'))} 輪結算"]
        contract = result.get("contract") or {}
        lines.append(
            f"  合約：{contract.get('bid_level', contract.get('level', '?'))} "
            f"{self._trump_text(contract.get('trump'))}  "
            f"{'成功' if result.get('contract_met') else '未達成'}"
        )
        counts = result.get("player_trick_counts", {})
        scores = result.get("player_round_scores", {})
        for player in view.get("players", ()):
            player_id = player.get("player_id")
            lines.append(
                f"  {player.get('name', player_id)}：{counts.get(player_id, 0)} 墩，"
                f"本輪 {scores.get(player_id, 0)} 分"
            )
        return lines

    def _event_section(self, view, events):
        if not events:
            return ["", "最近事件：無"]
        lines = ["", "最近事件"]
        for event in list(events)[-5:]:
            event_type = event if isinstance(event, str) else event.get("event_type", "事件")
            payload = {} if isinstance(event, str) else event.get("payload", {})
            if event_type == "TRICK_COMPLETED":
                text = f"本墩勝者：{self._name(view, payload.get('winner_id'))}"
            elif event_type == "CARD_PLAYED":
                text = f"{self._name(view, payload.get('player_id'))} 出牌"
            elif event_type == "CARD_RETRACTED":
                text = f"{self._name(view, payload.get('player_id'))} 的牌被撤回，等待重出"
            elif event_type == "SKILL_CANCELLED_BY_DISC":
                text = (
                    f"{payload.get('disc_skill_name', '光碟 DISC')}（"
                    f"{self._name(view, payload.get('disc_owner_id'))}）抵銷 "
                    f"{payload.get('skill_name', '功能牌')}（"
                    f"{self._name(view, payload.get('owner_player_id'))}）"
                )
            elif event_type == "SKILL_EFFECT_RESOLVED":
                target_ids = payload.get("target_player_ids") or []
                target = f"，目標：{', '.join(str(item) for item in target_ids)}" if target_ids else ""
                text = (
                    f"{payload.get('skill_name', payload.get('skill_id', '功能牌'))} "
                    f"由{self._name(view, payload.get('owner_player_id'))}生效{target}"
                )
            elif event_type == "SKILL_SEAT_TEAM_SWAPPED":
                text = f"{skill_name_for_number(16)}：座位與隊伍已交換"
            elif event_type == "SKILL_SEATS_SWAPPED":
                text = "乾坤大挪移：座位已交換，隊伍不變"
            elif event_type == "SKILL_DUEL_ESTABLISHED":
                text = (
                    f"誅伏賜死：{self._name(view, payload.get('owner_player_id'))} 與 "
                    f"{self._name(view, payload.get('target_player_id'))} 決鬥"
                )
            elif event_type == "SKILL_PREDICTION_HIT":
                text = (
                    f"{skill_name_for_number(22)}生效：{self._name(view, payload.get('target_player_id'))} "
                    "本墩失去贏墩資格"
                )
            elif event_type == "SKILL_CARD_LOCATION_RESULT":
                location = payload.get("location")
                if location == "player_hand":
                    text = f"隱者之紫：{self.card_text(payload.get('card'))} 在{self._name(view, payload.get('player_id'))}手中"
                else:
                    text = f"隱者之紫：{self.card_text(payload.get('card'))} 在本輪牌海"
            elif event_type == "SKILL_CARD_QUERY_FAILED":
                text = f"隱者之紫：查詢失效（{payload.get('reason', '目前墩桌面')}）"
            elif event_type == "SKILL_STOLEN_CARD_RECEIVED":
                text = f"怪到積德：你取得 #{payload.get('skill_number', '?')} {payload.get('skill_name', '功能牌')}"
            elif event_type == "SKILL_CARD_STOLEN":
                text = "怪到積德：你的一張未使用功能牌被偷走"
            elif event_type == "SKILL_HAND_REVEALED":
                text = (
                    f"{skill_name_for_number(6)}：{self._name(view, payload.get('target_player_id'))} "
                    "的部分手牌已公開"
                )
            elif event_type == "SKILL_HAND_DISPLAY_SHUFFLED":
                text = (
                    f"{skill_name_for_number(9)}：{self._name(view, payload.get('target_player_id'))} "
                    "的手牌顯示已亂序"
                )
            elif event_type == "SKILL_HANDS_REDEALT":
                text = f"{skill_name_for_number(4)}：尚未出手的普通手牌已重新洗牌"
            elif event_type == "SKILL_TRUMP_OVERRIDE_APPLIED":
                text = (
                    f"我說的蒜：第 {payload.get('trick_number', '?')} 墩實際王牌改為 "
                    f"{self._trump_text(payload.get('actual_trump'))}"
                )
            elif event_type == "SKILL_LEADERSHIP_TRANSFERRED":
                text = (
                    f"換我了啦：{self._name(view, payload.get('owner_player_id'))} "
                    "取得下一墩首引"
                )
            elif event_type == "SKILL_LEAD_SUIT_RESTRICTION_APPLIED":
                text = (
                    f"別天神：{self._name(view, payload.get('target_player_id'))} "
                    f"只能以 {SUIT_NAMES.get(str(payload.get('suit', '')).lower(), payload.get('suit', '?'))} 首引"
                )
            elif event_type == "ROUND_COMPLETED":
                text = "本輪結算完成"
            else:
                text = str(event_type)
            lines.append(f"  {text}")
        return lines

    def _prompt(self, view):
        phase = view.get("current_phase")
        if phase == "skill_selection":
            return "操作：輸入候選功能牌編號"
        window = view.get("skill_window") or {}
        if window.get("phase") == "SKILL_EXCHANGE":
            if window.get("submitted"):
                return "等待：其他玩家完成秘密交換"
            return "操作：輸入要交換的手牌編號（逗號分隔）"
        if window.get("phase") in {"PRE_BIDDING", "BEFORE_BID", "POST_BIDDING", "BEFORE_PLAY"}:
            return "操作：輸入功能牌編號或 Skip"
        if phase == "bidding":
            return "操作：輸入叫牌（例如 1 clubs）或 Pass"
        if view.get("pending_replay"):
            return "操作：敗者食塵生效，請輸入另一張合法手牌編號"
        if view.get("current_player_id") == view.get("player_id"):
            return "操作：輸入手牌下方的編號出牌"
        return f"等待：{self._name(view, view.get('current_player_id'))} 行動"

    @staticmethod
    def _skill_description(item):
        if item.get("effect_summary") and item.get("implemented"):
            return item["effect_summary"]
        trigger = item.get("trigger_condition")
        translations = {
            "next bid turn": "下一位叫牌前",
            "before target play": "目標出牌前",
            "immediately": "立即",
            "after all secret choices": "秘密選牌完成後",
            "contract established": "合約成立後",
            "next trick start": "下一墩開始時",
            "before trick resolve": "本墩結算前",
            "trick end": "本墩結束時",
            "round ends": "本輪結束時",
        }
        return f"觸發：{translations.get(trigger, trigger)}" if trigger else "效果說明待補"

    @classmethod
    def render_private_history(cls, view):
        """Render only the history explicitly authorized in this PlayerView."""
        history = view.get("private_trick_history", ())
        if not history:
            return "牌海：目前沒有可查看的已完成牌墩。"
        lines = ["本輪私人牌海（僅顯示已完成的墩）"]
        for trick in history:
            plays = "  ".join(
                f"{cls._name(view, item.get('player_id'))}:{cls.card_text(item.get('card'))}"
                for item in trick.get("plays", ())
            )
            lines.append(
                f"  第 {trick.get('trick_number', '?')} 墩：{plays}｜"
                f"勝者：{cls._name(view, trick.get('winner_id'))}"
            )
        return "\n".join(lines)

    @staticmethod
    def _is_completed_display(view):
        current = view.get("current_trick") or {}
        return bool(view.get("last_completed_trick") and not current.get("plays")) or len(current.get("plays", ())) == 4

    @staticmethod
    def _name(view, player_id):
        return next((p.get("name", player_id) for p in view.get("players", ()) if p.get("player_id") == player_id), player_id or "-")

    @classmethod
    def card_text(cls, card):
        if not card:
            return "--"
        suit = str(card.get("suit", "")).lower()
        return f"{RANK_SYMBOLS.get(card.get('rank'), card.get('rank', '?'))}{SUIT_SYMBOLS.get(suit, suit)}"

    @classmethod
    def _card_key(cls, card):
        return (card.get("suit"), card.get("rank")) if isinstance(card, dict) else None

    def _played_cards(self, view):
        trick = self._displayed_trick(view)
        return {item.get("player_id"): self.card_text(item.get("card")) for item in trick.get("plays", ())}

    @staticmethod
    def _displayed_trick(view):
        current = view.get("current_trick") or {}
        return current if current.get("plays") else (view.get("last_completed_trick") or current)

    @classmethod
    def _contract_text(cls, contract):
        if not contract:
            return "尚未確定"
        strain = str(contract.get("strain", "?")).lower()
        strain = "無王" if strain == "no_trump" else SUIT_NAMES.get(strain, strain)
        return f"{contract.get('level', '?')} {strain}"

    @classmethod
    def _trump_text(cls, trump):
        if trump in (None, "", "-"):
            return "-"
        value = str(trump).lower()
        return "無王" if value == "no_trump" else SUIT_SYMBOLS.get(value, str(trump))

    @staticmethod
    def _bid_text(bid):
        if not bid:
            return "Pass"
        strain = bid.get("strain", "?")
        if isinstance(strain, dict):
            strain = strain.get("name", "?")
        return f"{bid.get('level', '?')} {str(strain).replace('_', ' ')}"

    @staticmethod
    def _header_line(text):
        return "=" * 78 + "\n" + center_text(text, 78) + "\n" + "=" * 78

    @staticmethod
    def _pad(value, width, align="left"):
        padding = max(width - display_width(value), 0)
        return (" " * padding + str(value)) if align == "right" else str(value) + " " * padding
