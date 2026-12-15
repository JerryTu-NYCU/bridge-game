from dataclasses import dataclass

from bridge_game.gui.widgets.panel import ellipsize

BUTTON_STYLES = ("decorative", "standard", "compact")


@dataclass
class Button:
    rect: object
    label: str
    enabled: bool = True
    selected: bool = False
    style: str = "standard"

    def contains(self, point):
        return self.rect.collidepoint(point)

    def draw(self, surface, pygame_module, font, theme, hovered=False):
        style = self.style if self.style in BUTTON_STYLES else "standard"
        radius = max(4, min(theme.radius, self.rect.height // (3 if style == "compact" else 2)))
        # The supplied decorative PNGs have transparent rounded corners.  A
        # full-size opaque shadow underneath them produced the old black
        # rectangle.  Keep any shadow inside the button silhouette instead.
        if style != "compact":
            shadow = pygame_module.Surface(self.rect.size, pygame_module.SRCALPHA)
            shadow_rect = pygame_module.Rect(3, 2, max(1, self.rect.width - 6), max(1, self.rect.height - 4))
            pygame_module.draw.rect(shadow, (*theme.shadow, 72 if style == "decorative" else 48), shadow_rect, border_radius=radius)
            surface.blit(shadow, self.rect.topleft)

        color = _button_fill(theme, style, self.enabled, hovered, self.selected)
        assets = getattr(theme, "assets", None)
        state = "disabled" if not self.enabled else "pressed" if self.selected else "hover" if hovered else "normal"
        image = (
            assets.load_image(f"ui.button.{state}", self.rect.size, fit="nine_slice")
            if style == "decorative" and assets is not None
            else None
        )
        if image is not None:
            surface.blit(image, self.rect)
        else:
            pygame_module.draw.rect(surface, color, self.rect, border_radius=radius)
            border = _button_border(theme, style, self.enabled, hovered, self.selected)
            pygame_module.draw.rect(surface, border, self.rect, width=2 if hovered or self.selected else 1, border_radius=radius)
        if not self.enabled:
            text_color = theme.muted
        elif self.selected:
            text_color = theme.cream
        elif hovered:
            text_color = theme.white
        else:
            text_color = theme.cream
        # Compact controls such as bidding levels are intentionally narrow;
        # reserve only a small horizontal safety inset so a one-character
        # label is not replaced by an ellipsis.
        text_inset = 6 if style == "compact" else 22
        label = ellipsize(font, self.label, max(1, self.rect.width - text_inset))
        text = font.render(label, True, text_color)
        surface.blit(text, text.get_rect(center=self.rect.center))


def _button_fill(theme, style, enabled, hovered, selected):
    if not enabled:
        return (58, 69, 73)
    if selected:
        return (102, 76, 39) if style == "compact" else theme.gold
    if hovered:
        return (38, 91, 122)
    if style == "compact":
        return (20, 43, 59)
    return (25, 57, 77)


def _button_border(theme, style, enabled, hovered, selected):
    if selected:
        return theme.gold
    if hovered and enabled:
        return theme.cream
    if not enabled:
        return (107, 119, 119)
    return theme.blue if style == "compact" else theme.border
