"""Application scenes for the Phase 8E GUI shell.

These scenes are deliberately thin: they own navigation and presentation
state, while ``GuiGameSession`` owns sockets/servers and ``TableScene`` remains
the authorized PlayerView renderer.
"""

from dataclasses import dataclass

from bridge_game.gui.actions import (
    GuiActionController,
    GuiInputError,
    resume_deferred_gui_intent,
    submit_gui_intent,
)
from bridge_game.gui.preview import preview_view
from bridge_game.gui.settings import BOT_SPEEDS, WINDOW_SIZES, GuiSettings, SettingsStore
from bridge_game.gui.widgets.button import Button
from bridge_game.gui.widgets.panel import draw_panel, draw_text, draw_wrapped_text, wrap_text
from bridge_game.gui.widgets.skill_card import draw_skill_card
from bridge_game.gui.practice import practice_combinations, practice_scenarios
from bridge_game.network.diagnostics import user_message_for_error, validate_host_port
from bridge_game.skills.registry import build_default_registry


LOGICAL_SIZE = (1280, 720)


class SceneManager:
    """One-window scene stack; scenes never create their own Pygame loop."""

    def __init__(self, pygame_module, theme, fonts, context):
        self.pygame = pygame_module
        self.theme = theme
        self.fonts = fonts
        self.context = context
        self.current = None
        self.stack = []
        self.closed = False

    def switch(self, scene):
        if isinstance(scene, type):
            scene = scene(self.pygame, self.theme, self.fonts, self.context, self)
        old = self.current
        if old is not None and hasattr(old, "on_exit"):
            old.on_exit()
        self.current = scene
        if hasattr(scene, "on_enter"):
            scene.on_enter()
        return scene

    def push(self, scene):
        if self.current is not None:
            self.stack.append(self.current)
        return self.switch(scene)

    def pop(self):
        if not self.stack:
            return self.switch(MainMenuScene)
        return self.switch(self.stack.pop())

    def draw(self, surface):
        if self.current is not None:
            self.current.draw(surface)

    def handle_event(self, event):
        if self.current is not None:
            return self.current.handle_event(event)
        return None

    def update(self, delta):
        if self.current is not None and hasattr(self.current, "update"):
            self.current.update(delta)

    def cleanup(self):
        self.context["session"].close()
        self.closed = True


class BaseScene:
    def __init__(self, pygame_module, theme, fonts, context, manager):
        self.pygame, self.theme, self.fonts = pygame_module, theme, fonts
        self.context, self.manager = context, manager
        self.buttons = {}
        self.error = ""
        self.hovered_button = None

    def background(self, surface, title, subtitle=None):
        assets = getattr(self.theme, "assets", None)
        background = assets.load_image("background.menu", surface.get_size(), fit="cover") if assets is not None else None
        if background is not None:
            surface.blit(background, (0, 0))
        else:
            surface.fill(self.theme.background)
            for y in range(0, surface.get_height(), 24):
                shade = max(0, 10 - y // 100)
                self.pygame.draw.rect(surface, (18 + shade, 25 + shade, 31 + shade), (0, y, surface.get_width(), 24))
        logo = assets.load_image("logo", (220, 42)) if assets is not None else None
        if logo is not None:
            surface.blit(logo, (58, 28))
        else:
            draw_text(surface, self.pygame, "BRIDGE GAME", 64, 38, self.theme, 18, self.theme.gold, True)
        draw_text(surface, self.pygame, title, 64, 86, self.theme, 32, self.theme.cream, True)
        if subtitle:
            draw_wrapped_text(surface, self.pygame, subtitle, self.pygame.Rect(66, 126, 820, 45), self.theme, 14)

    def button(self, surface, name, rect, label, enabled=True, selected=False):
        item = Button(self.pygame.Rect(rect), label, enabled=enabled, selected=selected)
        item.draw(surface, self.pygame, self.fonts.get(16), self.theme, hovered=self.hovered_button == name)
        self.buttons[name] = item
        return item

    def click(self, point):
        return next((name for name, item in self.buttons.items() if item.enabled and item.contains(point)), None)

    def back_button(self, surface):
        return self.button(surface, "back", (64, 650, 150, 42), "返回")

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEMOTION:
            self.hovered_button = self.click(event.pos)
            return False
        if event.type == self.pygame.KEYDOWN and event.key == self.pygame.K_ESCAPE:
            self.manager.pop()
            return True
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "back":
                self.manager.pop()
                return True
        return False


class TextField:
    def __init__(self, pygame_module, rect, value="", password=False):
        self.pygame, self.rect, self.value, self.password = pygame_module, pygame_module.Rect(rect), str(value), password
        self.focused = False

    def draw(self, surface, fonts, theme, label):
        draw_text(surface, self.pygame, label, self.rect.x, self.rect.y - 24, theme, 13, theme.muted)
        self.pygame.draw.rect(surface, theme.panel_alt, self.rect, border_radius=theme.radius)
        self.pygame.draw.rect(surface, theme.gold if self.focused else theme.border, self.rect, width=2, border_radius=theme.radius)
        value = "•" * len(self.value) if self.password else self.value
        draw_text(surface, self.pygame, value or "請輸入…", self.rect.x + 12, self.rect.y + 9, theme, 16, theme.cream if value else theme.muted)

    def event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(event.pos)
            return self.focused
        if self.focused and hasattr(self.pygame, "TEXTINPUT") and event.type == self.pygame.TEXTINPUT:
            self.value = (self.value + getattr(event, "text", ""))[:64]
            return True
        if self.focused and event.type == self.pygame.KEYDOWN:
            if event.key == self.pygame.K_BACKSPACE:
                self.value = self.value[:-1]
            elif event.key in (self.pygame.K_RETURN, self.pygame.K_KP_ENTER):
                return "submit"
            elif not hasattr(self.pygame, "TEXTINPUT") and event.unicode and event.unicode.isprintable():
                self.value = (self.value + event.unicode)[:64]
        return False


class MainMenuScene(BaseScene):
    def draw(self, surface):
        self.background(surface, "主選單", "選擇遊戲方式。所有正式規則仍由既有 Server-authoritative 遊戲引擎處理。")
        labels = (
            ("host", "建立房間"), ("join", "加入房間"),
            ("practice", "單人練習"), ("rules", "遊戲規則"),
            ("skills", "功能牌圖鑑"), ("settings", "遊戲設定"), ("quit", "離開遊戲"),
        )
        self.buttons = {}
        for index, (name, label) in enumerate(labels):
            column, row = divmod(index, 4)
            self.button(surface, name, (150 + column * 330, 210 + row * 78, 270, 52), label)
        draw_text(surface, self.pygame, "Phase 8E", 1080, 42, self.theme, 14, self.theme.muted)

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "host": self.manager.switch(HostRoomScene)
            elif name == "join": self.manager.switch(JoinRoomScene)
            elif name == "practice": self.manager.switch(PracticeSetupScene)
            elif name == "rules": self.manager.switch(RulesScene)
            elif name == "skills": self.manager.switch(SkillGalleryScene)
            elif name == "settings": self.manager.switch(SettingsScene)
            elif name == "quit": self.context["quit"]()
            return True
        return super().handle_event(event)


class FormScene(BaseScene):
    def draw_form(self, surface, title, subtitle=None):
        self.background(surface, title, subtitle)
        draw_panel(surface, self.pygame, self.pygame.Rect(300, 180, 680, 420), self.theme, accent=self.theme.gold)
        self.buttons = {}

    def handle_fields(self, event, fields):
        for field in fields:
            field.event(event)


class HostRoomScene(FormScene):
    def __init__(self, *args):
        super().__init__(*args)
        settings = self.context["settings"]
        self.name = TextField(self.pygame, (360, 245, 560, 42), settings.player_name)
        self.port = TextField(self.pygame, (360, 325, 250, 42), str(settings.last_port))
        self.skills = False

    def draw(self, surface):
        self.draw_form(surface, "建立 LAN 房間", "房主會在本機啟動既有 Server；其他玩家可使用顯示的 LAN 地址加入。")
        self.name.draw(surface, self.fonts, self.theme, "玩家名稱")
        self.port.draw(surface, self.fonts, self.theme, "Port（1–65535）")
        self.button(surface, "skills", (650, 325, 270, 42), "功能牌模式" if self.skills else "無技能模式", selected=self.skills)
        self.button(surface, "create", (520, 480, 240, 48), "建立房間")
        self.back_button(surface)
        if self.error: draw_wrapped_text(surface, self.pygame, self.error, self.pygame.Rect(330, 540, 620, 45), self.theme, 13, self.theme.warning)

    def _create(self):
        try:
            port = int(self.port.value)
            if not 1 <= port <= 65535: raise ValueError
            self.context["settings"].player_name = self.name.value.strip() or "Human"
            self.context["settings"].last_port = port
            self.context["settings"].animation_speed = self.context["settings"].animation_speed
            self.context["store"].save(self.context["settings"])
            self.context["session"].host_room(self.name.value.strip() or "Human", port, self.skills)
            self.manager.switch(LobbyScene)
        except (ValueError, OSError, ConnectionError) as error:
            self.error = "無法建立房間，請確認 Port 未被占用並檢查輸入。" if not isinstance(error, ValueError) else "Port 必須是 1 到 65535 的整數。"

    def handle_event(self, event):
        self.handle_fields(event, (self.name, self.port))
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "skills": self.skills = not self.skills
            elif name == "create": self._create()
        return super().handle_event(event)


class JoinRoomScene(FormScene):
    def __init__(self, *args):
        super().__init__(*args)
        settings = self.context["settings"]
        self.name = TextField(self.pygame, (360, 225, 560, 42), settings.player_name)
        self.host = TextField(self.pygame, (360, 315, 360, 42), settings.last_host)
        self.port = TextField(self.pygame, (750, 315, 170, 42), str(settings.last_port))

    def draw(self, surface):
        self.draw_form(surface, "加入 LAN 房間", "輸入房主提供的 LAN IPv4 地址與 Port。127.0.0.1 僅適用於同一台電腦。")
        self.name.draw(surface, self.fonts, self.theme, "玩家名稱")
        self.host.draw(surface, self.fonts, self.theme, "房主 IPv4／hostname")
        self.port.draw(surface, self.fonts, self.theme, "Port")
        self.button(surface, "join", (520, 455, 240, 48), "加入房間")
        self.back_button(surface)
        if self.error: draw_wrapped_text(surface, self.pygame, self.error, self.pygame.Rect(330, 530, 620, 55), self.theme, 13, self.theme.warning)

    def _join(self):
        try:
            host, port = validate_host_port(self.host.value, self.port.value)
            self.context["settings"].last_host = host
            self.context["settings"].last_port = port
            self.context["settings"].player_name = self.name.value.strip() or "Human"
            self.context["store"].save(self.context["settings"])
            self.context["session"].begin_join(host, port, self.name.value.strip() or "Human")
            self.manager.switch(ConnectingScene)
        except (ValueError, OSError, ConnectionError) as error:
            self.error = user_message_for_error(error)

    def handle_event(self, event):
        self.handle_fields(event, (self.name, self.host, self.port))
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1 and self.click(event.pos) == "join": self._join()
        return super().handle_event(event)


class PracticeSetupScene(FormScene):
    def __init__(self, *args):
        super().__init__(*args)
        settings = self.context["settings"]
        self.name = TextField(self.pygame, (360, 220, 560, 42), settings.player_name)
        self.seed = TextField(self.pygame, (650, 435, 270, 42), "")
        self.modes = ("normal", "skills", "scenario", "custom")
        self.mode_labels = {
            "normal": "一般練習（無技能）",
            "skills": "功能牌練習（隨機）",
            "scenario": "指定功能牌測試",
            "custom": "自訂功能牌分配",
        }
        self.mode = "skills"
        self.speed_index = BOT_SPEEDS.index(settings.bot_speed) if settings.bot_speed in BOT_SPEEDS else 1
        self.selected_scenario = None
        self.custom_assignments = {player_id: [] for player_id in ("P1", "P2", "P3", "P4")}

    @property
    def skills(self):
        """Compatibility property for existing callers and tests."""
        return self.mode != "normal"

    def on_enter(self):
        selection = self.context.pop("practice_selection", None)
        if selection:
            self.selected_scenario = selection.get("scenario")
            if selection.get("custom_assignments") is not None:
                self.custom_assignments = {
                    player_id: list(numbers)
                    for player_id, numbers in selection["custom_assignments"].items()
                }
                self.mode = "custom"
            elif self.selected_scenario:
                self.mode = "scenario"

    def draw(self, surface):
        self.draw_form(surface, "單人練習", "本機啟動真正 TCP Server 與三個 Bot；選擇的情境只由受信任本機 Server 建立。")
        self.name.draw(surface, self.fonts, self.theme, "玩家名稱")
        self.button(surface, "mode", (360, 315, 560, 42), f"模式：{self.mode_labels[self.mode]}", selected=self.mode != "normal")
        self.button(surface, "speed", (360, 375, 270, 42), f"Bot 速度：{BOT_SPEEDS[self.speed_index]}")
        scenario_label = "選擇 25 種功能牌測試情境"
        if self.selected_scenario:
            scenario_label = f"指定情境：{self.selected_scenario.scenario_id}／#{self.selected_scenario.skill_number:02d} {self.selected_scenario.name}"
        custom_count = sum(len(values) for values in self.custom_assignments.values())
        custom_label = f"自訂分配：已配置 {custom_count} 張（點擊進入設定）"
        self.button(surface, "scenario", (650, 375, 270, 42), scenario_label, enabled=self.mode == "scenario")
        self.button(surface, "custom", (360, 435, 270, 42), custom_label, enabled=self.mode == "custom")
        self.seed.draw(surface, self.fonts, self.theme, "固定 Seed（空白為隨機）")
        # Keep the original practice button centre (640, 504) so existing
        # keyboard/mouse automation and saved instructions remain valid.
        self.button(surface, "start", (520, 480, 240, 48), "開始練習")
        self.back_button(surface)
        if self.error: draw_wrapped_text(surface, self.pygame, self.error, self.pygame.Rect(330, 575, 620, 38), self.theme, 13, self.theme.warning)
        if self.mode == "scenario" and self.selected_scenario:
            draw_wrapped_text(surface, self.pygame, self.selected_scenario.purpose, self.pygame.Rect(370, 485, 540, 24), self.theme, 11, self.theme.muted)

    def handle_event(self, event):
        self.name.event(event)
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "mode":
                self.mode = self.modes[(self.modes.index(self.mode) + 1) % len(self.modes)]
                if self.mode != "scenario": self.selected_scenario = None
            elif name == "scenario":
                self.manager.push(PracticeScenarioScene)
            elif name == "custom":
                self.manager.push(CustomPracticeScene)
            elif name == "speed": self.speed_index = (self.speed_index + 1) % len(BOT_SPEEDS)
            elif name == "start":
                try:
                    settings = self.context["settings"]
                    settings.player_name = self.name.value.strip() or "Human"
                    settings.bot_speed = BOT_SPEEDS[self.speed_index]
                    self.context["store"].save(settings)
                    seed_text = self.seed.value.strip()
                    seed = int(seed_text) if seed_text else None
                    self.context["session"].start_practice(
                        settings.player_name,
                        skills_enabled=self.mode != "normal",
                        seed=seed,
                        bot_delay={"slow": .35, "normal": .15, "fast": .03}[settings.bot_speed],
                        scenario=self.selected_scenario.scenario_id if self.mode == "scenario" and self.selected_scenario else None,
                        custom_assignments=self.custom_assignments if self.mode == "custom" else None,
                        practice_mode=self.mode,
                    )
                    self.manager.switch(LobbyScene)
                except (OSError, ConnectionError, ValueError) as error:
                    self.error = f"無法啟動本機練習：{error}"
        return super().handle_event(event)


class PracticeScenarioScene(BaseScene):
    """Scrollable, data-driven selector for all 25 trusted skill scenarios."""

    def __init__(self, *args):
        super().__init__(*args)
        self.items = practice_scenarios() + practice_combinations()
        self.scroll = 0
        self.selected = None

    def draw(self, surface):
        self.background(surface, "指定功能牌測試", "每張卡連結到既有 trusted Server scenario；後續操作仍由正式 TCP Action API 驗證。")
        list_rect = self.pygame.Rect(40, 160, 820, 450)
        detail_rect = self.pygame.Rect(885, 160, 355, 450)
        draw_panel(surface, self.pygame, list_rect, self.theme, title="25 種功能牌", accent=self.theme.blue)
        draw_panel(surface, self.pygame, detail_rect, self.theme, title="測試說明", accent=self.theme.gold)
        self.buttons = {}
        for index, item in enumerate(self.items):
            x = list_rect.x + 18 + (index % 3) * 258
            y = list_rect.y + 42 + (index // 3) * 94 - self.scroll
            if y < list_rect.y + 36 or y > list_rect.bottom - 82:
                continue
            rect = self.pygame.Rect(x, y, 242, 82)
            card = {
                "skill_number": item.skill_number,
                "name": item.name,
                "strength": item.strength,
                "effect_summary": item.effect_summary,
                "public_or_trap": "trap" if item.skill_number >= 14 else "public",
            }
            if item.skill_number:
                draw_skill_card(surface, self.pygame, rect, self.theme, card, selected=self.selected == item, enabled=True, hovered=self.hovered_button == item.scenario_id)
            else:
                fill = self.theme.gold if self.selected == item else self.theme.panel_alt
                self.pygame.draw.rect(surface, fill, rect, border_radius=self.theme.card_radius)
                self.pygame.draw.rect(surface, self.theme.gold, rect, width=2, border_radius=self.theme.card_radius)
                draw_text(surface, self.pygame, "組合情境", rect.x + 10, rect.y + 10, self.theme, 12, self.theme.muted)
                draw_text(surface, self.pygame, item.name, rect.x + 10, rect.y + 32, self.theme, 13, self.theme.black if self.selected == item else self.theme.cream, True)
            self.buttons[item.scenario_id] = Button(rect, item.name)
        if self.selected:
            draw_wrapped_text(surface, self.pygame, f"情境：{self.selected.scenario_id}\n目的：{self.selected.purpose}\n操作：{self.selected.operation_hint}", self.pygame.Rect(905, 215, 315, 185), self.theme, 14, self.theme.cream)
            self.button(surface, "choose", (930, 485, 265, 44), "使用此測試情境", selected=True)
        else:
            draw_wrapped_text(surface, self.pygame, "點擊一張功能牌查看測試目的與建議操作。選定後回到單人練習設定頁開始。", self.pygame.Rect(905, 215, 315, 150), self.theme, 14, self.theme.cream)
        self.button(surface, "scroll_hint", (905, 425, 265, 32), "滾輪查看更多", enabled=False)
        self.back_button(surface)

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEWHEEL:
            self.scroll = max(0, min(700, self.scroll - event.y * 70))
            return True
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            selected = next((item for item in self.items if item.scenario_id == name), None)
            if selected:
                self.selected = selected
                return True
            if name == "choose" and self.selected:
                self.context["practice_selection"] = {"scenario": self.selected}
                self.manager.pop()
                return True
        return super().handle_event(event)


class CustomPracticeScene(BaseScene):
    """Small trusted assignment editor; cards are only initial offers."""

    def __init__(self, *args):
        super().__init__(*args)
        self.registry = build_default_registry().all()
        self.player_ids = ("P1", "P2", "P3", "P4")
        self.player_index = 0
        self.assignments = {player_id: [] for player_id in self.player_ids}

    def draw(self, surface):
        self.background(surface, "自訂功能牌練習", "設定只建立第一輪的合法技能候選；Server 仍保留 27 張實體牌及完整 SkillPool 守恆。")
        panel = self.pygame.Rect(40, 160, 1200, 450)
        draw_panel(surface, self.pygame, panel, self.theme, title="點擊功能牌加入／移除目前玩家的候選", accent=self.theme.gold)
        self.buttons = {}
        for index, player_id in enumerate(self.player_ids):
            rect = self.pygame.Rect(70 + index * 280, 205, 250, 38)
            self.button(surface, f"player:{player_id}", rect, f"{player_id}（{len(self.assignments[player_id])}/3）", selected=self.player_index == index)
        current = self.player_ids[self.player_index]
        for index, definition in enumerate(self.registry):
            x = 70 + (index % 5) * 224
            y = 270 + (index // 5) * 55
            rect = self.pygame.Rect(x, y, 210, 52)
            selected = definition.skill_number in self.assignments[current]
            self.button(surface, f"card:{definition.skill_number}", rect, f"#{definition.skill_number:02d} {definition.name}", selected=selected, enabled=(selected or len(self.assignments[current]) < 3))
        self.button(surface, "clear", (70, 555, 180, 40), "清空目前玩家")
        self.button(surface, "done", (875, 555, 250, 40), "完成自訂分配", selected=True)
        self.back_button(surface)

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name and name.startswith("player:"):
                self.player_index = self.player_ids.index(name.split(":", 1)[1])
                return True
            if name and name.startswith("card:"):
                number = int(name.split(":", 1)[1])
                values = self.assignments[self.player_ids[self.player_index]]
                if number in values:
                    values.remove(number)
                elif len(values) < 3:
                    # Skill 13 has three physical cards; all other numbers
                    # have one.  Reject duplicates across owners locally.
                    if number != 13 and any(number in owned for owned in self.assignments.values()):
                        return True
                    if number == 13 and sum(13 in owned for owned in self.assignments.values()) >= 3:
                        return True
                    values.append(number)
                return True
            if name == "clear":
                self.assignments[self.player_ids[self.player_index]].clear()
                return True
            if name == "done":
                self.context["practice_selection"] = {"custom_assignments": self.assignments}
                self.manager.pop()
                return True
        return super().handle_event(event)


class ConnectingScene(BaseScene):
    def update(self, delta):
        result = self.context["session"].poll_join()
        if result is True:
            self.manager.switch(LobbyScene)
        elif result is not None:
            self.context["error_message"] = user_message_for_error(result)
            self.manager.switch(DisconnectScene)

    def draw(self, surface):
        self.background(surface, "正在加入房間", "正在建立 TCP 連線，視窗仍可操作；等待逾時或拒絕時會顯示清楚原因。")
        draw_panel(surface, self.pygame, self.pygame.Rect(300, 220, 680, 220), self.theme, accent=self.theme.blue)
        draw_text(surface, self.pygame, "正在連線…", 520, 285, self.theme, 25, self.theme.cream, True)
        draw_text(surface, self.pygame, "等待 Server 回應", 520, 335, self.theme, 16, self.theme.muted)
        self.buttons = {}; self.button(surface, "cancel", (500, 395, 280, 44), "取消連線")

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1 and self.click(event.pos) == "cancel":
            self.context["session"].cancel_join(); self.manager.switch(JoinRoomScene); return True
        return super().handle_event(event)


class LobbyScene(BaseScene):
    def __init__(self, *args):
        super().__init__(*args)
        self.notice = ""

    def update(self, delta):
        session = self.context["session"].network
        if session is None: return
        session.poll()
        if session.latest_view is not None:
            self.manager.switch(NetworkTableScene)
        elif session.last_error and not session.connected:
            self.context["error_message"] = f"加入房間失敗或連線中斷：{session.last_error}"
            self.manager.switch(DisconnectScene)

    def draw(self, surface):
        self.background(surface, "等待大廳", "房間狀態由 TCP Server 的 Lobby_UPDATE 驅動；四位玩家到齊後自動開局。")
        session = self.context["session"]
        info = session.info
        state = session.lobby
        self.buttons = {}
        draw_panel(surface, self.pygame, self.pygame.Rect(180, 190, 920, 420), self.theme, title="房間資訊", accent=self.theme.gold)
        if info and info.mode == "host":
            address = f"Server 監聽：0.0.0.0:{info.port}（此地址不可直接分享）"
        else:
            address = f"房主地址：{info.host if info else '-'}:{info.port if info else '-'}"
        draw_text(surface, self.pygame, address, 220, 245, self.theme, 15, self.theme.cream)
        self.button(surface, "copy_address", (850, 235, 210, 32), "複製地址")
        if info and info.mode == "host":
            endpoints = session.network_endpoints
            if endpoints:
                draw_text(surface, self.pygame, "可分享候選（請由房主確認可達性）：", 220, 300, self.theme, 12, self.theme.warning)
                for index, endpoint in enumerate(endpoints[:3]):
                    draw_text(surface, self.pygame, f"{endpoint.label}：{endpoint.address}:{info.port}", 240, 322 + index * 22, self.theme, 12, self.theme.warning)
            else:
                draw_text(surface, self.pygame, "尚未偵測到可分享地址，請確認本機網路介面。", 220, 300, self.theme, 12, self.theme.warning)
        draw_text(surface, self.pygame, f"模式：{'功能牌' if info and info.skills_enabled else '無技能'}", 220, 278, self.theme, 15, self.theme.muted)
        player_y = 385 if info and info.mode == "host" and session.network_endpoints else 350
        draw_text(surface, self.pygame, f"目前玩家：{state.get('joined_count', 0)}／{state.get('capacity', 4)}", 220, player_y, self.theme, 22, self.theme.gold, True)
        players = {item.get("player_id"): item for item in state.get("players", ())}
        for index in range(4):
            item = tuple(players.values())[index] if index < len(players) else None
            label = f"玩家 {index + 1}：{item.get('player_name', '-')}（{item.get('player_id', '-')}/{item.get('seat_id', '-') }）" if item else f"玩家 {index + 1}：等待加入"
            draw_text(surface, self.pygame, label, 260, player_y + 45 + index * 30, self.theme, 14, self.theme.cream if item else self.theme.muted)
        self.button(surface, "leave", (920, 625, 180, 42), "離開房間")
        if self.notice:
            draw_text(surface, self.pygame, self.notice, 220, 585, self.theme, 12, self.theme.green)

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1 and self.click(event.pos) == "leave":
            self.context["session"].close(); self.manager.switch(MainMenuScene); return True
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1 and self.click(event.pos) == "copy_address":
            session = self.context["session"]
            info = session.info
            host = (
                session.network_endpoints[0].address
                if info and info.mode == "host" and session.network_endpoints
                else (info.host if info else "127.0.0.1")
            )
            try:
                self.pygame.scrap.init()
                self.pygame.scrap.put(self.pygame.SCRAP_TEXT, f"{host}:{info.port if info else ''}".encode("utf-8"))
                self.notice = "地址已複製；若平台不支援剪貼簿，請直接使用畫面上的地址。"
            except (AttributeError, RuntimeError, OSError):
                self.notice = "此平台不支援剪貼簿，請直接使用畫面上的地址。"
            return True
        return super().handle_event(event)


class RulesScene(BaseScene):
    RULES = [
        ("遊戲目標", "四位玩家分成兩隊，進行四輪遊戲；每輪十三墩。Server 依合約、墩數及正式計分規則結算。"),
        ("牌局流程", "每輪先發放普通牌並完成三選一，再進行叫牌、合約、首引與跟牌。每位玩家輪到時只能透過授權 Action 出合法牌。"),
        ("功能牌", "技能牌可在指定窗口使用，部分技能公開、部分技能為秘密陷阱；跨輪持有及獎勵均由 SkillEngine 管理。"),
        ("座位與隊伍", "Player ID、Seat ID、Team ID 分開管理；動態換位或換隊不會改變 GUI 自行推導的玩家身分。"),
        ("勝負", "四輪完成後進入 POST_ROUND，再由 Server GAME_END 提供最終隊伍分數、玩家分數與平手結果。"),
    ]
    def __init__(self, *args): super().__init__(*args); self.scroll = 0
    def draw(self, surface):
        self.background(surface, "遊戲規則", "內容依目前專案規則與 V4.1；尚未確認的規則不在此頁被擅自固定。")
        draw_panel(surface, self.pygame, self.pygame.Rect(140, 175, 1000, 410), self.theme, accent=self.theme.blue)
        y = 200 - self.scroll
        for title, body in self.RULES:
            draw_text(surface, self.pygame, title, 175, y, self.theme, 19, self.theme.gold, True)
            draw_wrapped_text(surface, self.pygame, body, self.pygame.Rect(175, y + 32, 900, 52), self.theme, 14, self.theme.cream)
            y += 105
        self.buttons = {}; self.back_button(surface)
    def handle_event(self, event):
        if event.type == self.pygame.MOUSEWHEEL: self.scroll = max(0, min(220, self.scroll - event.y * 35))
        return super().handle_event(event)


class SkillGalleryScene(BaseScene):
    def __init__(self, *args):
        super().__init__(*args)
        self.scroll = 0
        self.detail_scroll = 0
        self.selected = None

    def draw(self, surface):
        self.background(surface, "功能牌圖鑑", "點擊左側卡片查看完整說明；滑鼠滾輪可分別捲動卡片列表或右側詳細資訊。")
        registry = build_default_registry().all()
        self.buttons = {}
        list_rect = self.pygame.Rect(40, 155, 770, 470)
        detail_rect = self.pygame.Rect(840, 155, 400, 470)
        draw_panel(surface, self.pygame, list_rect, self.theme, title="全部功能牌（25 張）", accent=self.theme.blue)
        draw_panel(surface, self.pygame, detail_rect, self.theme, title="技能詳細資訊", accent=self.theme.gold)
        for index, definition in enumerate(registry):
            x = 58 + (index % 4) * 186
            y = 198 + (index // 4) * 96 - self.scroll
            if y < list_rect.y + 32 or y > list_rect.bottom - 88:
                continue
            name = f"skill:{definition.skill_number}"
            rect = self.pygame.Rect(x, y, 174, 84)
            card = definition.to_dict()
            draw_skill_card(
                surface, self.pygame, rect, self.theme, card,
                selected=self.selected == definition.skill_number,
                enabled=True, hovered=self.hovered_button == name,
            )
            self.buttons[name] = Button(rect, f"#{definition.skill_number:02d} {definition.name}")

        content_height = ((len(registry) + 3) // 4) * 96
        max_scroll = max(0, content_height - (list_rect.height - 58))
        track = self.pygame.Rect(list_rect.right - 13, list_rect.y + 38, 5, list_rect.height - 58)
        self.pygame.draw.rect(surface, self.theme.panel_alt, track, border_radius=3)
        thumb_height = max(24, int(track.height * track.height / max(track.height, content_height)))
        thumb_y = track.y + int((track.height - thumb_height) * self.scroll / max(1, max_scroll))
        self.pygame.draw.rect(surface, self.theme.blue, (track.x, thumb_y, track.width, thumb_height), border_radius=3)
        draw_text(surface, self.pygame, "滾動查看更多", list_rect.x + 14, list_rect.bottom - 25, self.theme, 11, color=self.theme.muted)

        if self.selected:
            definition = build_default_registry().by_number(self.selected)
            card = definition.to_dict()
            draw_skill_card(surface, self.pygame, self.pygame.Rect(detail_rect.x + 18, detail_rect.y + 38, detail_rect.width - 36, 104), self.theme, card, enabled=True)
            body_rect = self.pygame.Rect(detail_rect.x + 18, detail_rect.y + 157, detail_rect.width - 36, 245)
            body = (
                f"技能編號：{definition.skill_number:02d}\n"
                f"正式名稱：{definition.name}\n"
                f"強度：{definition.strength}/5\n"
                f"分類：{'秘密陷阱' if definition.is_trap else '公開功能牌'}\n"
                f"使用時機：{definition.activation_phase}\n\n"
                f"效果：{definition.effect_summary}\n\n"
                f"限制／持續時間：{definition.expiry_rule}"
            )
            self._draw_gallery_detail(surface, body, body_rect)
        else:
            draw_wrapped_text(surface, self.pygame, "選擇左側任一張功能牌查看完整名稱、效果、使用時機與限制。", self.pygame.Rect(detail_rect.x + 20, detail_rect.y + 70, detail_rect.width - 40, 100), self.theme, 15, self.theme.cream)
        self.back_button(surface)

    def _draw_gallery_detail(self, surface, body, rect):
        font = self.fonts.get(13)
        lines = wrap_text(font, body, rect.width - 8)
        line_height = font.get_linesize() + 3
        max_scroll = max(0, len(lines) * line_height - rect.height)
        self.detail_scroll = max(0, min(self.detail_scroll, max_scroll))
        old_clip = surface.get_clip()
        surface.set_clip(rect)
        y = rect.y - self.detail_scroll
        for line in lines:
            draw_text(surface, self.pygame, line, rect.x, y, self.theme, 13, color=self.theme.cream)
            y += line_height
        surface.set_clip(old_clip)
        if max_scroll:
            track = self.pygame.Rect(rect.right - 5, rect.y, 4, rect.height)
            self.pygame.draw.rect(surface, self.theme.panel_alt, track, border_radius=2)
            thumb_height = max(24, int(track.height * rect.height / (rect.height + max_scroll)))
            thumb_y = track.y + int((track.height - thumb_height) * self.detail_scroll / max_scroll)
            self.pygame.draw.rect(surface, self.theme.gold, (track.x, thumb_y, track.width, thumb_height), border_radius=2)
        draw_text(surface, self.pygame, "右側可滾動查看完整說明", rect.x, rect.bottom + 12, self.theme, 11, color=self.theme.muted)

    def handle_event(self, event):
        if event.type == self.pygame.MOUSEWHEEL:
            wheel_pos = getattr(event, "pos", (0, 0))
            if wheel_pos[0] >= 820:
                self.detail_scroll = max(0, self.detail_scroll - event.y * 40)
            else:
                self.scroll = max(0, min(235, self.scroll - event.y * 70))
            return True
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name and name.startswith("skill:"):
                self.selected = int(name.split(":")[1])
                self.detail_scroll = 0
                return True
        return super().handle_event(event)


class SettingsScene(BaseScene):
    def __init__(self, *args):
        super().__init__(*args); self.settings = self.context["settings"]; self.saved = ""
        self.name = TextField(self.pygame, (360, 190, 560, 42), self.settings.player_name)
        self.size_index = WINDOW_SIZES.index(self.settings.window_size) if self.settings.window_size in WINDOW_SIZES else 0
        self.anim_index = ("normal", "fast", "off").index(self.settings.animation_speed)
        self.bot_index = BOT_SPEEDS.index(self.settings.bot_speed) if self.settings.bot_speed in BOT_SPEEDS else 1
    def draw(self, surface):
        self.background(surface, "遊戲設定", "設定只保存本機偏好，不保存 GameState、手牌或其他玩家私人資料。")
        draw_panel(surface, self.pygame, self.pygame.Rect(300, 150, 680, 460), self.theme, accent=self.theme.gold)
        self.name.draw(surface, self.fonts, self.theme, "玩家預設名稱")
        self.buttons = {}
        self.button(surface, "size", (360, 285, 560, 42), f"視窗大小：{WINDOW_SIZES[self.size_index][0]}×{WINDOW_SIZES[self.size_index][1]}")
        self.button(surface, "animation", (360, 355, 560, 42), f"動畫速度：{('normal', 'fast', 'off')[self.anim_index]}")
        self.button(surface, "bot", (360, 425, 560, 42), f"Bot 練習速度：{BOT_SPEEDS[self.bot_index]}")
        self.button(surface, "save", (520, 510, 240, 44), "儲存設定")
        self.back_button(surface)
        if self.saved: draw_text(surface, self.pygame, self.saved, 780, 520, self.theme, 13, self.theme.green)
    def handle_event(self, event):
        self.name.event(event)
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "size": self.size_index = (self.size_index + 1) % len(WINDOW_SIZES)
            elif name == "animation": self.anim_index = (self.anim_index + 1) % 3
            elif name == "bot": self.bot_index = (self.bot_index + 1) % len(BOT_SPEEDS)
            elif name == "save":
                self.settings.player_name = self.name.value.strip() or "Human"
                self.settings.window_width, self.settings.window_height = WINDOW_SIZES[self.size_index]
                self.settings.animation_speed = ("normal", "fast", "off")[self.anim_index]
                self.settings.bot_speed = BOT_SPEEDS[self.bot_index]
                self.context["store"].save(self.settings); self.saved = "已保存"
        return super().handle_event(event)


class DisconnectScene(BaseScene):
    def draw(self, surface):
        self.background(surface, "連線中斷", "目前版本不支援重新連線，請返回主選單後重新建立或加入房間。")
        draw_panel(surface, self.pygame, self.pygame.Rect(240, 210, 800, 230), self.theme, accent=self.theme.red)
        draw_wrapped_text(surface, self.pygame, self.context.get("error_message", "連線已關閉。"), self.pygame.Rect(280, 270, 720, 80), self.theme, 18, self.theme.cream)
        self.buttons = {}; self.button(surface, "menu", (430, 470, 200, 45), "返回主選單"); self.button(surface, "quit", (660, 470, 190, 45), "關閉遊戲")
    def handle_event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "menu": self.context["session"].close(); self.manager.switch(MainMenuScene)
            elif name == "quit": self.context["quit"]()
            return True
        return super().handle_event(event)


class GameResultScene(BaseScene):
    def draw(self, surface):
        self.background(surface, "最終遊戲結果", "結果來自 Server GAME_END；GUI 不重新計算勝負或分數。")
        view = self.context.get("last_view") or {}; result = view.get("final_result") or {}
        draw_panel(surface, self.pygame, self.pygame.Rect(180, 170, 920, 350), self.theme, accent=self.theme.gold)
        winner = result.get("winning_team_id") or "平手"
        draw_text(surface, self.pygame, f"獲勝隊伍：{winner}", 230, 220, self.theme, 24, self.theme.gold, True)
        draw_text(surface, self.pygame, "隊伍分數：" + "  ".join(f"{key} {value}" for key, value in (result.get("team_scores") or {}).items()), 230, 275, self.theme, 17, self.theme.cream)
        y = 330
        names = {p.get("player_id"): p.get("name", p.get("player_id")) for p in view.get("players", ())}
        for player_id, score in (result.get("individual_scores") or {}).items():
            draw_text(surface, self.pygame, f"{names.get(player_id, player_id)}：{score} 分", 250, y, self.theme, 16, self.theme.cream); y += 30
        self.buttons = {}; self.button(surface, "again", (360, 570, 220, 45), "再玩一場"); self.button(surface, "menu", (620, 570, 220, 45), "返回主選單")
    def handle_event(self, event):
        if event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "again": self.manager.switch(PracticeSetupScene)
            elif name == "menu": self.context["session"].close(); self.manager.switch(MainMenuScene)
            return True
        return super().handle_event(event)


class NetworkTableScene(BaseScene):
    """Network wrapper around the existing authoritative TableScene."""
    def __init__(self, *args):
        super().__init__(*args)
        self.table = self.context["table_factory"]()
        self.controller = GuiActionController(request_prefix="gui-app")
        self.rendered_key = None
        self.menu_open = False
        self.context["last_view"] = None

    def update(self, delta):
        session = self.context["session"].network
        if session is None: return
        for message in session.poll():
            if message.get("message_type") == "EVENT": self.table.handle_server_event(message.get("payload") or {})
            elif message.get("message_type") == "ACTION_RESULT": self.table.handle_action_result(message.get("payload") or {})
        if session.last_error and self.table.pending:
            self.table.pending = False
            self.table.clear_selection()
        if session.latest_view is not None:
            self.context["last_view"] = session.latest_view
            key = (session.latest_view.get("state_revision"), session.latest_view.get("action_window"))
            if key != self.rendered_key: self.table.set_view(session.latest_view); self.rendered_key = key
        self.table.set_action_status(session.status)
        resume_deferred_gui_intent(session, self.controller, self.table)
        if session.last_error and not session.connected and not session.finished:
            self.context["error_message"] = f"與房主或其他玩家的連線已中斷：{session.last_error}"
            self.manager.switch(DisconnectScene)
        if session.finished and session.latest_view and session.latest_view.get("final_result") is not None:
            self.manager.switch(GameResultScene)
        self.table.update_animations(delta)

    def draw(self, surface):
        self.table.draw(surface)
        if self.menu_open:
            overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA); overlay.fill((0, 0, 0, 150)); surface.blit(overlay, (0, 0))
            draw_panel(surface, self.pygame, self.pygame.Rect(385, 105, 510, 530), self.theme, title="遊戲選單", accent=self.theme.gold)
            self.buttons = {}
            self.button(surface, "rules", (500, 180, 280, 42), "遊戲規則")
            self.button(surface, "skills", (500, 232, 280, 42), "功能牌圖鑑")
            self.button(surface, "settings", (500, 284, 280, 42), "遊戲設定")
            if self.context["session"].info and self.context["session"].info.mode == "practice":
                self.button(surface, "restart", (500, 336, 280, 42), "重新開始目前情境")
                self.button(surface, "practice_select", (500, 388, 280, 42), "重新選擇測試情境")
            self.button(surface, "resume", (500, 440, 280, 42), "返回遊戲")
            self.button(surface, "leave", (500, 492, 280, 42), "離開遊戲")

    def handle_event(self, event):
        if event.type == self.pygame.KEYDOWN and event.key == self.pygame.K_ESCAPE:
            self.menu_open = not self.menu_open; return True
        if self.menu_open and event.type == self.pygame.MOUSEBUTTONDOWN and event.button == 1:
            name = self.click(event.pos)
            if name == "resume": self.menu_open = False
            elif name == "rules": self.manager.push(RulesScene)
            elif name == "skills": self.manager.push(SkillGalleryScene)
            elif name == "settings": self.manager.push(SettingsScene)
            elif name == "restart":
                try:
                    self.context["session"].restart_practice()
                    self.manager.switch(LobbyScene)
                except (RuntimeError, OSError, ConnectionError) as error:
                    self.context["error_message"] = f"無法重新開始情境：{error}"
                    self.manager.switch(DisconnectScene)
            elif name == "practice_select":
                self.context["session"].close()
                self.manager.switch(PracticeSetupScene)
            elif name == "leave": self.context["session"].close(); self.manager.switch(MainMenuScene)
            return True
        if self.menu_open: return False
        point = getattr(event, "pos", None)
        if point is not None and event.type in (self.pygame.MOUSEMOTION, self.pygame.MOUSEBUTTONDOWN):
            if event.type == self.pygame.MOUSEMOTION: self.table.update_hover(point)
            elif event.button == 1:
                intent = self.table.handle_mouse(point, pressed=True)
                if intent is not None:
                    if intent.get("type") == "LOCAL_PANEL" and intent.get("panel") == "game_menu":
                        self.menu_open = True
                        return True
                    submit_gui_intent(self.context["session"].network, self.controller, self.table, intent)
            return True
        return False


__all__ = [
    "SceneManager", "MainMenuScene", "HostRoomScene", "JoinRoomScene", "ConnectingScene", "LobbyScene",
    "PracticeSetupScene", "RulesScene", "SkillGalleryScene", "SettingsScene",
    "NetworkTableScene", "GameResultScene", "DisconnectScene",
]
