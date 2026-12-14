"""Small reusable visual effects; all updates happen on the GUI thread."""

from __future__ import annotations

from .animation import Animation
from .easing import pulse


class PulseAnimation(Animation):
    def __init__(self, pygame_module, rect, color, *, duration=0.55, width=3):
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
    def __init__(self, pygame_module, font, theme, text, *, duration=0.9):
        super().__init__(duration)
        self.pygame = pygame_module
        self.font = font
        self.theme = theme
        self.text = str(text)
        self.alpha = 0

    def apply(self, progress):
        self.alpha = int(255 * min(1.0, progress * 5, (1.0 - progress) * 5))

    def draw(self, surface):
        if self.alpha <= 0:
            return
        text = self.font.render(self.text, True, self.theme.cream)
        panel = self.pygame.Surface((text.get_width() + 28, text.get_height() + 16), self.pygame.SRCALPHA)
        panel.fill((*self.theme.panel, self.alpha))
        panel.blit(text, (14, 8))
        surface.blit(panel, ((surface.get_width() - panel.get_width()) // 2, 84))
