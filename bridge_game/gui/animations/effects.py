"""Small reusable visual effects; all updates happen on the GUI thread."""

from __future__ import annotations

from .animation import Animation
from .easing import pulse


class PulseAnimation(Animation):
    def __init__(self, pygame_module, rect, color, *, duration=1.15, width=3):
        super().__init__(duration)
        self.pygame = pygame_module
        self.rect = self.pygame.Rect(rect)
        self.color = color
        self.width = width
        self.alpha = 0

    def apply(self, progress):
        self.alpha = int(220 * pulse(progress))

    def draw(self, surface):
        overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
        color = (*self.color, self.alpha)
        self.pygame.draw.rect(overlay, color, self.rect, width=self.width, border_radius=8)
        surface.blit(overlay, (0, 0))


class NotificationAnimation(Animation):
    def __init__(self, pygame_module, font, theme, text, *, duration=3.2, highlight_rect=None, y=84, skill_card=None):
        super().__init__(duration)
        self.pygame = pygame_module
        self.font = font
        self.theme = theme
        self.text = str(text)
        self.highlight_rect = pygame_module.Rect(highlight_rect) if highlight_rect is not None else None
        self.y = int(y)
        self.alpha = 0
        # Optional public/authorized card metadata.  This is presentation
        # data only; callers must never pass a real hand card or Flash token.
        self.skill_card = dict(skill_card) if skill_card else None

    def apply(self, progress):
        self.alpha = int(255 * min(1.0, progress * 5, (1.0 - progress) * 5))

    def draw(self, surface):
        if self.alpha <= 0:
            return
        if self.highlight_rect is not None:
            overlay = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
            self.pygame.draw.rect(
                overlay,
                (*self.theme.gold, int(150 * (self.alpha / 255))),
                self.highlight_rect,
                width=2,
                border_radius=16,
            )
            surface.blit(overlay, (0, 0))
        text = self.font.render(self.text, True, self.theme.cream)
        panel = self.pygame.Surface((text.get_width() + 28, text.get_height() + 16), self.pygame.SRCALPHA)
        panel.fill((*self.theme.panel, self.alpha))
        panel.blit(text, (14, 8))
        surface.blit(panel, ((surface.get_width() - panel.get_width()) // 2, self.y))
        if self.skill_card is not None:
            from bridge_game.gui.widgets.skill_card import draw_skill_card, skill_card_rect

            card_layer = self.pygame.Surface(surface.get_size(), self.pygame.SRCALPHA)
            card_rect = skill_card_rect(self.pygame.Rect((surface.get_width() - 132) // 2, self.y + 38, 132, 164))
            draw_skill_card(card_layer, self.pygame, card_rect, self.theme, self.skill_card, enabled=False)
            card_layer.set_alpha(self.alpha)
            surface.blit(card_layer, (0, 0))
