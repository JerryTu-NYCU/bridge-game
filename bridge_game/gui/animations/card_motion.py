"""Card movement overlay used for authoritative card transitions."""

from __future__ import annotations

from .animation import Animation
from .easing import ease_out_cubic
from ..widgets.card import draw_card


class CardMotion(Animation):
    def __init__(self, pygame_module, theme, card, start, end, *, hidden=False, legal=False, duration=0.22):
        super().__init__(duration)
        self.pygame = pygame_module
        self.theme = theme
        self.card = card
        self.start = tuple(start)
        self.end = tuple(end)
        self.position = self.start
        self.hidden = hidden
        self.legal = legal

    def apply(self, progress):
        eased = ease_out_cubic(progress)
        self.position = tuple(a + (b - a) * eased for a, b in zip(self.start, self.end))

    def draw(self, surface):
        rect = self.pygame.Rect(0, 0, 54, 70)
        rect.center = (round(self.position[0]), round(self.position[1]))
        draw_card(
            surface,
            self.pygame,
            rect,
            self.theme,
            self.card if not self.hidden else None,
            hidden=self.hidden,
            legal=self.legal,
            compact=True,
        )
