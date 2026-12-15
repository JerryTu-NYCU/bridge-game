"""Card movement overlay used for authoritative card transitions."""

from __future__ import annotations

from .animation import Animation
from .easing import ease_out_cubic
from ..widgets.card import draw_card


class CardMotion(Animation):
    def __init__(self, pygame_module, theme, card, start, end, *, hidden=False, face_down=False, legal=False, duration=0.22, delay=0.0):
        super().__init__(duration)
        self.pygame = pygame_module
        self.theme = theme
        self.card = card
        self.start = tuple(start)
        self.end = tuple(end)
        self.position = self.start
        self.hidden = hidden
        self.face_down = face_down
        self.legal = legal
        self.delay = max(0.0, float(delay))
        self.started = self.delay == 0.0

    def update(self, delta_seconds):
        if self.finished or self.cancelled:
            return self.finished
        remaining = max(0.0, float(delta_seconds))
        if self.delay > 0.0:
            consumed = min(self.delay, remaining)
            self.delay -= consumed
            remaining -= consumed
            if self.delay > 0.0:
                return False
            self.started = True
        return super().update(remaining)

    def scale_duration(self, factor):
        super().scale_duration(factor)
        self.delay *= max(0.0, float(factor))
        self.started = self.delay == 0.0
        return self

    def apply(self, progress):
        eased = ease_out_cubic(progress)
        self.position = tuple(a + (b - a) * eased for a, b in zip(self.start, self.end))

    def draw(self, surface):
        if not self.started:
            return
        rect = self.pygame.Rect(0, 0, 54, 70)
        rect.center = (round(self.position[0]), round(self.position[1]))
        draw_card(
            surface,
            self.pygame,
            rect,
            self.theme,
            self.card if not self.hidden else None,
            hidden=self.hidden,
            face_down=self.face_down,
            legal=self.legal,
            compact=True,
        )


class TrickCollectionMotion(Animation):
    """Move the four authoritative cards into a player's visual pile.

    This is intentionally a presentation object.  It receives an already
    authorized trick snapshot and never decides a winner or mutates a hand.
    When the viewer has no history permission the cards are rendered as
    backs, so the animation cannot become an information side channel.
    """

    def __init__(
        self,
        pygame_module,
        theme,
        trick,
        start,
        end,
        *,
        revealed=False,
        duration=0.32,
    ):
        super().__init__(duration)
        self.pygame = pygame_module
        self.theme = theme
        self.trick = dict(trick or {})
        self.start = tuple(start)
        self.end = tuple(end)
        self.position = self.start
        self.revealed = bool(revealed)

    def apply(self, progress):
        eased = ease_out_cubic(progress)
        self.position = tuple(a + (b - a) * eased for a, b in zip(self.start, self.end))

    def draw(self, surface):
        plays = tuple(self.trick.get("plays", ()))
        if not plays:
            plays = ({"card": None},) * 4
        for index, play in enumerate(plays[:4]):
            rect = self.pygame.Rect(0, 0, 42, 56)
            offset = (index - 1.5) * 3
            rect.center = (round(self.position[0] + offset), round(self.position[1] + offset))
            card = play.get("card") if self.revealed else None
            draw_card(
                surface,
                self.pygame,
                rect,
                self.theme,
                card,
                face_down=not self.revealed,
                compact=True,
            )
