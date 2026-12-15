"""Reusable, aspect-safe skill-card drawing and tooltip layout.

The supplied skill frames are portrait cards (4:5).  Every scene uses the
helpers in this module so a card may be rendered at a different size without
ever changing that shape or duplicating typography rules.
"""

from bridge_game.gui.widgets.panel import draw_text, draw_tooltip, ellipsize, wrap_text


SKILL_CARD_ASPECT = 4 / 5


def fit_skill_card_rect(rect):
    """Fit a portrait skill card inside ``rect`` without cropping it.

    The returned rectangle is the real painted and clickable card rectangle.
    Callers should use it for hit testing rather than the original container.
    """
    width = max(1, int(rect.width))
    height = max(1, int(rect.height))
    if width / height > SKILL_CARD_ASPECT:
        height = min(height, max(1, int(round(width / SKILL_CARD_ASPECT))))
        width = int(round(height * SKILL_CARD_ASPECT))
    else:
        width = min(width, max(1, int(round(height * SKILL_CARD_ASPECT))))
        height = int(round(width / SKILL_CARD_ASPECT))
    result = rect.copy()
    result.size = (max(1, width), max(1, height))
    result.center = rect.center
    return result


def skill_card_rect(container, *, width=None, height=None):
    """Return a portrait card centered in a container.

    ``width`` and ``height`` are maximum dimensions, not permission to
    distort the card.  This keeps layout and hit testing identical across the
    table, gallery, selection screen, and practice tools.
    """
    rect = container.copy()
    if width is not None:
        rect.width = min(rect.width, int(width))
    if height is not None:
        rect.height = min(rect.height, int(height))
    rect.center = container.center
    return fit_skill_card_rect(rect)


def skill_card_style(skill_number):
    """Presentation-only style mapping; game rules never consume this."""
    try:
        return "gold" if int(skill_number) <= 13 else "silver"
    except (TypeError, ValueError):
        return "neutral"


def _title_font_and_lines(fonts, title, width, height):
    """Find the largest readable font that contains the complete title."""
    for size in (22, 20, 18, 16, 14, 13, 12, 11, 10, 9, 8):
        font = fonts.get(size, bold=True)
        lines = wrap_text(font, title, width)
        if sum(font.get_linesize() for _ in lines) <= height:
            return font, lines
    font = fonts.get(8, bold=True)
    return font, wrap_text(font, title, width)


def skill_card_layout(fonts, rect, card):
    """Return aspect-safe, centered typography shared by every card view."""
    content_width = max(1, rect.width - 14)
    full_title = str(card.get("name", "功能牌"))
    title_font, title_lines = _title_font_and_lines(
        fonts,
        full_title,
        content_width,
        max(1, int(rect.height * 0.42)),
    )
    strength_line = "★" * max(0, int(card.get("strength", 0)))
    strength_size = max(8, min(18, int(round(rect.height * 0.072))))
    strength_font = fonts.get(strength_size, bold=True)
    while strength_size > 8 and strength_font.size(strength_line)[0] > content_width:
        strength_size -= 1
        strength_font = fonts.get(strength_size, bold=True)
    title_height = len(title_lines) * title_font.get_linesize()
    star_height = strength_font.get_linesize()
    title_zone_top = rect.y + int(rect.height * 0.27)
    title_zone_height = max(1, int(rect.height * 0.40))
    title_y = title_zone_top + max(0, (title_zone_height - title_height) // 2)
    strength_y = max(title_y + title_height + 3, rect.y + int(rect.height * 0.70))
    if strength_y + star_height > rect.bottom - 5:
        strength_y = rect.bottom - 5 - star_height
    summary_lines = wrap_text(
        fonts.get(11), card.get("effect_summary", "效果尚未開放"), content_width
    )
    return {
        "rect": rect,
        "content_width": content_width,
        "title_font": title_font,
        "strength_font": strength_font,
        "title_lines": title_lines,
        "strength_line": strength_line,
        "summary_lines": summary_lines,
        "title_y": title_y,
        "strength_y": strength_y,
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
    rect = fit_skill_card_rect(rect)
    layout = skill_card_layout(theme.font_book, rect, card)
    title_font = layout["title_font"]
    # The supplied metal frames are dark in both variants.  Keep the title
    # cream even when selected; selection is communicated by the gold outline
    # so the text remains readable on every official frame.
    title_color = theme.cream
    assets = getattr(theme, "assets", None)
    style = skill_card_style(card.get("skill_number"))
    frame = assets.load_image(f"cards.frame.skill.{style}", rect.size, fit="contain") if assets is not None else None
    if frame is not None:
        surface.blit(frame, rect)
    else:
        fill = theme.gold if selected else theme.panel_alt
        border = theme.blue if hovered else theme.gold if selected else theme.border
        pygame_module.draw.rect(surface, fill, rect, border_radius=theme.card_radius)
        pygame_module.draw.rect(surface, border, rect, width=2, border_radius=theme.card_radius)
    y = layout["title_y"]
    for line in layout["title_lines"]:
        line_rect = layout["title_font"].render(line, True, title_color).get_rect(
            centerx=rect.centerx, top=y
        )
        surface.blit(layout["title_font"].render(line, True, title_color), line_rect)
        y += title_font.get_linesize()
    strength_color = theme.gold if style == "gold" else theme.cream if style == "silver" else theme.muted
    strength_image = layout["strength_font"].render(layout["strength_line"], True, strength_color)
    surface.blit(strength_image, strength_image.get_rect(centerx=rect.centerx, top=layout["strength_y"]))
    if selected:
        pygame_module.draw.rect(surface, theme.gold, rect, width=2, border_radius=theme.card_radius)
    elif hovered:
        pygame_module.draw.rect(surface, theme.blue, rect, width=2, border_radius=theme.card_radius)


def draw_skill_tooltip(surface, pygame_module, theme, anchor_rect, card):
    title = f"#{card.get('skill_number', '?')} {card.get('name', '功能牌')}"
    body = (
        f"強度 {'★' * int(card.get('strength', 0))}\n"
        f"{card.get('effect_summary', '效果尚未開放')}"
    )
    return draw_tooltip(surface, pygame_module, theme, anchor_rect, title, body)
