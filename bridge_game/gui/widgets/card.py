"""Simple vector-drawn ordinary card component."""


SUIT_SYMBOLS = {"Clubs": "♣", "Diamonds": "♦", "Hearts": "♥", "Spades": "♠"}
RANK_LABELS = {11: "J", 12: "Q", 13: "K", 14: "A"}


def draw_card(
    surface,
    pygame_module,
    rect,
    theme,
    card=None,
    *,
    hidden=False,
    legal=False,
    hovered=False,
    selected=False,
    face_down=False,
    empty=False,
    compact=False,
):
    """Draw a card without requiring its real identity when hidden."""
    border = theme.green if legal else theme.disabled
    if selected:
        border = theme.gold
    if hovered:
        border = theme.blue
    if hidden:
        fill = (213, 218, 211)
        pygame_module.draw.rect(surface, fill, rect, border_radius=theme.card_radius)
        pygame_module.draw.rect(surface, border, rect, width=3, border_radius=theme.card_radius)
        font = theme.font_book.get(16 if compact else 20, bold=True)
        label = font.render("白牌", True, (70, 82, 78))
        surface.blit(label, label.get_rect(center=rect.center))
        return
    if face_down:
        assets = getattr(theme, "assets", None)
        image = assets.load_image("cards.playing.back", rect.size) if assets is not None else None
        if image is not None:
            surface.blit(image, rect)
        else:
            pygame_module.draw.rect(surface, theme.felt_dark, rect, border_radius=theme.card_radius)
            inner = rect.inflate(-10, -10)
            pygame_module.draw.rect(surface, theme.gold, inner, width=1, border_radius=4)
        pygame_module.draw.rect(surface, theme.gold, rect, width=2, border_radius=theme.card_radius)
        return
    if empty:
        pygame_module.draw.rect(surface, theme.felt_dark, rect, border_radius=theme.card_radius)
        pygame_module.draw.rect(surface, theme.disabled, rect, width=1, border_radius=theme.card_radius)
        font = theme.font_book.get(18 if compact else 22, bold=True)
        label = font.render("—", True, theme.muted)
        surface.blit(label, label.get_rect(center=rect.center))
        return
    assets = getattr(theme, "assets", None)
    image = assets.load_playing_card(card, rect.size) if assets is not None and card else None
    if image is not None:
        surface.blit(image, rect)
    else:
        pygame_module.draw.rect(surface, theme.white, rect, border_radius=theme.card_radius)
    pygame_module.draw.rect(surface, border, rect, width=3 if legal or selected else 1, border_radius=theme.card_radius)
    if not card:
        return
    if image is not None:
        # Asset files may be complete card faces. Keep interaction state as
        # additional shape markers instead of altering the supplied artwork.
        if legal:
            pygame_module.draw.circle(surface, theme.green, (rect.right - 10, rect.top + 10), 5)
        if selected:
            pygame_module.draw.line(surface, theme.gold, (rect.left + 8, rect.bottom - 8), (rect.right - 8, rect.bottom - 8), 3)
        return
    suit = card.get("suit")
    rank = card.get("rank", "?")
    value = f"{RANK_LABELS.get(rank, rank)}{SUIT_SYMBOLS.get(suit, '?')}"
    color = theme.red if suit in {"Hearts", "Diamonds"} else theme.black
    font = theme.font_book.get(18 if compact else 24, bold=True)
    image = font.render(value, True, color)
    surface.blit(image, (rect.x + 7, rect.y + 5))
    suit_image = theme.font_book.get(15 if compact else 20).render(SUIT_SYMBOLS.get(suit, "?"), True, color)
    surface.blit(suit_image, suit_image.get_rect(bottomright=(rect.right - 7, rect.bottom - 5)))
