def draw_panel(surface, pygame_module, rect, theme, title=None, accent=None):
    pygame_module.draw.rect(surface, theme.shadow, rect.move(0, 3), border_radius=theme.radius)
    pygame_module.draw.rect(surface, theme.panel, rect, border_radius=theme.radius)
    pygame_module.draw.rect(
        surface,
        accent or theme.border,
        rect,
        width=1,
        border_radius=theme.radius,
    )
    if title:
        draw_text(surface, pygame_module, title, rect.x + 12, rect.y + 8, theme, 16, bold=True)


def draw_text(surface, pygame_module, text, x, y, theme, size=16, color=None, bold=False):
    font = getattr(theme, "font_book", None).get(size, bold=bold)
    image = font.render(str(text), True, color or theme.white)
    surface.blit(image, (int(x), int(y)))
    return image.get_rect(topleft=(int(x), int(y)))


def draw_wrapped_text(surface, pygame_module, text, rect, theme, size=13, color=None, line_gap=3):
    font = getattr(theme, "font_book", None).get(size)
    lines = wrap_text(font, text, rect.width)
    y = rect.y
    for line in lines:
        image = font.render(line, True, color or theme.muted)
        surface.blit(image, (rect.x, y))
        y += image.get_height() + line_gap
        if y > rect.bottom:
            break


def wrap_text(font, text, max_width):
    """Wrap CJK and Latin text using the actual rendered glyph widths."""
    lines = []
    current = ""
    for character in str(text or ""):
        if character == "\n":
            lines.append(current.rstrip())
            current = ""
            continue
        candidate = current + character
        if current and font.size(candidate)[0] > max_width:
            lines.append(current.rstrip())
            current = character.lstrip()
        elif not current and font.size(character)[0] > max_width:
            lines.append(character)
            current = ""
        else:
            current = candidate
    if current or not lines:
        lines.append(current.rstrip())
    return lines


def ellipsize(font, text, max_width):
    """Return one rendered-width-safe line with a Unicode ellipsis."""
    value = str(text or "")
    if font.size(value)[0] <= max_width:
        return value
    suffix = "…"
    while value and font.size(value + suffix)[0] > max_width:
        value = value[:-1]
    return value.rstrip() + suffix


def draw_tooltip(surface, pygame_module, theme, anchor_rect, title, body):
    """Draw a clamped tooltip above/below an anchor, after sibling widgets."""
    margin = 10
    max_width = min(320, surface.get_width() - margin * 2)
    title_font = theme.font_book.get(14, bold=True)
    body_font = theme.font_book.get(12)
    title_line = ellipsize(title_font, title, max_width - 20)
    body_lines = wrap_text(body_font, body, max_width - 20)
    line_height = body_font.get_linesize()
    height = 14 + title_font.get_linesize() + 5 + min(len(body_lines), 6) * line_height + 10
    width = min(max_width, max(190, title_font.size(title_line)[0] + 20))
    width = max(width, min(max_width, max((body_font.size(line)[0] for line in body_lines[:6]), default=0) + 20))
    x = max(margin, min(anchor_rect.centerx - width // 2, surface.get_width() - width - margin))
    above_y = anchor_rect.top - height - 8
    y = above_y if above_y >= margin else anchor_rect.bottom + 8
    y = max(margin, min(y, surface.get_height() - height - margin))
    rect = pygame_module.Rect(int(x), int(y), int(width), int(height))
    pygame_module.draw.rect(surface, theme.shadow, rect.move(0, 3), border_radius=theme.radius)
    pygame_module.draw.rect(surface, theme.panel_alt, rect, border_radius=theme.radius)
    pygame_module.draw.rect(surface, theme.gold, rect, width=1, border_radius=theme.radius)
    draw_text(surface, pygame_module, title_line, rect.x + 10, rect.y + 8, theme, 14, color=theme.cream, bold=True)
    text_y = rect.y + 8 + title_font.get_linesize() + 4
    for line in body_lines[:6]:
        draw_text(surface, pygame_module, line, rect.x + 10, text_y, theme, 12, color=theme.muted)
        text_y += line_height
    return rect
