"""Small asset-sheet renderer used by artists and packaging checks."""

from bridge_game.gui.widgets.card import draw_card
from bridge_game.gui.widgets.panel import draw_panel, draw_text
from bridge_game.gui.widgets.skill_card import draw_skill_card, skill_card_rect
from bridge_game.skills.registry import build_default_registry


SUITS = ("Clubs", "Diamonds", "Hearts", "Spades")
RANKS = tuple(range(2, 15))


def render_asset_sheet(pygame_module, theme, kind, size=(1280, 720)):
    """Render an artist-facing sheet using the same production widgets."""
    surface = pygame_module.Surface(size)
    surface.fill(theme.background)
    draw_text(surface, pygame_module, f"來橋一下 · 資產預覽 · {kind}", 32, 22, theme, 24, theme.gold, True)
    if kind in {"skills", "all"}:
        _draw_skill_sheet(surface, pygame_module, theme)
    elif kind in {"playing", "cards"}:
        _draw_playing_sheet(surface, pygame_module, theme)
    elif kind in {"backs", "fallback"}:
        _draw_back_sheet(surface, pygame_module, theme)
    else:
        _draw_playing_sheet(surface, pygame_module, theme)
    return surface


def _draw_playing_sheet(surface, pygame_module, theme):
    panel = pygame_module.Rect(24, 70, 1232, 620)
    draw_panel(surface, pygame_module, panel, theme, title="52 張普通牌模板（程式 fallback 或可替換圖片）", accent=theme.gold)
    for row, suit in enumerate(SUITS):
        y = panel.y + 42 + row * 140
        for index, rank in enumerate(RANKS):
            rect = pygame_module.Rect(panel.x + 12 + index * 92, y, 82, 108)
            draw_card(surface, pygame_module, rect, theme, {"rank": rank, "suit": suit}, compact=True)
        draw_text(surface, pygame_module, suit, panel.right - 82, y + 112, theme, 10, theme.muted)


def _draw_skill_sheet(surface, pygame_module, theme):
    panel = pygame_module.Rect(24, 70, 1232, 620)
    draw_panel(surface, pygame_module, panel, theme, title="25 張功能牌共用模板（插圖可替換）", accent=theme.blue)
    for index, definition in enumerate(build_default_registry()):
        column, row = index % 5, index // 5
        rect = skill_card_rect(pygame_module.Rect(panel.x + 46 + column * 150, panel.y + 40 + row * 116, 96, 120))
        draw_skill_card(surface, pygame_module, rect, theme, definition.to_dict(), enabled=True)


def _draw_back_sheet(surface, pygame_module, theme):
    panel = pygame_module.Rect(24, 70, 1232, 620)
    draw_panel(surface, pygame_module, panel, theme, title="牌背與缺少素材 fallback", accent=theme.green)
    draw_text(surface, pygame_module, "普通牌背", 250, 145, theme, 16, theme.cream, True)
    draw_card(surface, pygame_module, pygame_module.Rect(180, 190, 150, 210), theme, face_down=True)
    draw_text(surface, pygame_module, "功能牌背／未來素材位置", 700, 145, theme, 16, theme.cream, True)
    draw_skill_card(surface, pygame_module, skill_card_rect(pygame_module.Rect(700, 190, 120, 150)), theme, {"skill_number": 13, "name": "功能牌 fallback", "strength": 2, "effect_summary": "缺少插圖時仍可正常操作"}, enabled=True)
    draw_text(surface, pygame_module, "缺少或損壞圖片時，Renderer 會使用程式繪製 fallback。", 250, 470, theme, 15, theme.muted)
