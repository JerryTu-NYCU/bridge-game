"""Reusable skill-card drawing and tooltip layout."""

from bridge_game.gui.widgets.panel import draw_text, draw_tooltip, ellipsize, wrap_text


def skill_card_layout(fonts, rect, card):
    """Return text lines shared by drawing and boundary tests."""
    title_font = fonts.get(13, bold=True)
    body_font = fonts.get(11)
    content_width = max(1, rect.width - 16)
    text_width = max(1, content_width - 34)
    full_title = f"#{card.get('skill_number', '?')} {card.get('name', '功能牌')}"
    title_lines = wrap_text(
        title_font,
        full_title,
        text_width,
    )[:2]
    if len(wrap_text(title_font, full_title, content_width)) > len(title_lines) and title_lines:
        title_lines[-1] = ellipsize(title_font, title_lines[-1] + "…", text_width)
    strength_line = ellipsize(
        fonts.get(12),
        f"強度 {'★' * int(card.get('strength', 0))}",
        content_width,
    )
    summary_lines = wrap_text(
        body_font,
        card.get("effect_summary", "效果尚未開放"),
        content_width,
    )
    return {
        "content_width": content_width,
        "text_width": text_width,
        "illustration_rect": (rect.right - 34, rect.y + 6, 26, 26),
        "title_lines": title_lines,
        "strength_line": strength_line,
        "summary_lines": summary_lines,
    }


def draw_skill_card(
    surface,
    pygame_module,
    rect,
    theme,
    card,
    *,
    selected=False,
    enabled=False,
    hovered=False,
):
    trap = card.get("public_or_trap") == "trap"
    fill = (83, 58, 44) if trap else (56, 76, 81)
    if enabled:
        fill = (73, 105, 83) if not trap else (112, 78, 46)
    if selected:
        fill = theme.gold
    border = theme.blue if hovered else theme.gold if selected else theme.border
    pygame_module.draw.rect(surface, fill, rect, border_radius=theme.card_radius)
    pygame_module.draw.rect(surface, border, rect, width=2, border_radius=theme.card_radius)

    layout = skill_card_layout(theme.font_book, rect, card)
    title_font = theme.font_book.get(13, bold=True)
    body_font = theme.font_book.get(11)
    title_color = theme.black if selected else theme.cream
    illustration_rect = pygame_module.Rect(layout["illustration_rect"])
    assets = getattr(theme, "assets", None)
    illustration = (
        assets.load_skill_illustration(int(card.get("skill_number", 0) or 0), illustration_rect.size)
        if assets is not None and card.get("skill_number") is not None
        else None
    )
    if illustration is not None:
        surface.blit(illustration, illustration_rect)
        pygame_module.draw.rect(surface, theme.gold, illustration_rect, width=1, border_radius=4)
    else:
        pygame_module.draw.circle(surface, theme.gold if not selected else theme.black, illustration_rect.center, 12)
        icon_font = theme.font_book.get(11, bold=True)
        icon = icon_font.render(str(card.get("skill_number", "?")), True, theme.black if not selected else theme.gold)
        surface.blit(icon, icon.get_rect(center=illustration_rect.center))
    y = rect.y + 7
    for line in layout["title_lines"]:
        draw_text(surface, pygame_module, line, rect.x + 8, y, theme, 13, color=title_color, bold=True)
        y += title_font.get_linesize()
    strength_y = rect.y + 7 + len(layout["title_lines"]) * title_font.get_linesize() + 2
    draw_text(surface, pygame_module, layout["strength_line"], rect.x + 8, strength_y, theme, 12, color=theme.warning)

    summary_y = strength_y + body_font.get_linesize() + 3
    available_lines = max(1, (rect.bottom - 6 - summary_y) // max(1, body_font.get_linesize()))
    summary_lines = layout["summary_lines"][:available_lines]
    if len(layout["summary_lines"]) > available_lines and summary_lines:
        summary_lines[-1] = ellipsize(body_font, summary_lines[-1] + "…", layout["content_width"])
    for line in summary_lines:
        draw_text(surface, pygame_module, line, rect.x + 8, summary_y, theme, 11, color=theme.muted)
        summary_y += body_font.get_linesize()


def draw_skill_tooltip(surface, pygame_module, theme, anchor_rect, card):
    title = f"#{card.get('skill_number', '?')} {card.get('name', '功能牌')}"
    body = (
        f"強度 {'★' * int(card.get('strength', 0))}\n"
        f"{card.get('effect_summary', '效果尚未開放')}"
    )
    return draw_tooltip(surface, pygame_module, theme, anchor_rect, title, body)
