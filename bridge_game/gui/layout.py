"""Logical-coordinate layout and window-to-canvas conversion."""

from dataclasses import dataclass

from bridge_game.gui.theme import LOGICAL_SIZE


@dataclass(frozen=True)
class Viewport:
    window_size: tuple[int, int]
    logical_size: tuple[int, int] = LOGICAL_SIZE

    @property
    def scale(self):
        return min(
            self.window_size[0] / self.logical_size[0],
            self.window_size[1] / self.logical_size[1],
        )

    @property
    def offset(self):
        width = self.logical_size[0] * self.scale
        height = self.logical_size[1] * self.scale
        return ((self.window_size[0] - width) / 2, (self.window_size[1] - height) / 2)

    def to_window(self, point):
        return (
            int(self.offset[0] + point[0] * self.scale),
            int(self.offset[1] + point[1] * self.scale),
        )

    def to_logical(self, point):
        if self.scale <= 0:
            return (0, 0)
        return (
            (point[0] - self.offset[0]) / self.scale,
            (point[1] - self.offset[1]) / self.scale,
        )

    def rect(self, x, y, width, height):
        left, top = self.to_window((x, y))
        return (
            left,
            top,
            max(1, int(width * self.scale)),
            max(1, int(height * self.scale)),
        )


TOPBAR = (24, 18, 1232, 58)
TABLE = (242, 92, 796, 330)
HAND = (24, 438, 796, 122)
SKILLS = (24, 570, 796, 132)
SIDE_INFO = (1054, 92, 202, 610)
# The narrow gap between the main board and the public-information column is
# reserved for network controls.  It does not touch the hand or skill panels.
ACTION_PANEL = (824, 438, 202, 264)


def adaptive_hand_rects(hand_rect=HAND, count=0, card_size=(68, 78)):
    """Return centered, width-safe card rectangles in server order.

    The card remains large enough to read; only the horizontal reveal step is
    reduced when a hand is crowded.  This is deliberately a layout helper,
    not a sorting or game-rule operation.
    """
    x, y, width, height = hand_rect
    count = max(0, int(count))
    if count == 0:
        return []
    card_width, card_height = card_size
    inner_left = x + 14
    inner_right = x + width - 14
    usable_width = max(card_width, inner_right - inner_left)
    if count == 1:
        step = 0
        start = inner_left + max(0, (usable_width - card_width) // 2)
    else:
        normal_step = card_width + 6
        step = min(normal_step, (usable_width - card_width) / (count - 1))
        start = inner_left
    top = y + 34
    return [
        (int(round(start + index * step)), top, card_width, card_height)
        for index in range(count)
    ]


def player_panel_rects(table_rect=TABLE):
    """Return the four perimeter panels for a table rectangle.

    The trick geometry is intentionally calculated separately below.  Keeping
    both maps here gives the scene and its collision tests one source of truth
    and prevents a player panel from being used as a card-layer placeholder.
    """
    x, y, width, height = table_rect
    center_x = x + width // 2
    center_y = y + height // 2
    panel_width = min(260, width // 3)
    panel_height = 58
    side_width = min(190, width // 4)
    side_height = 70
    return {
        "top": (center_x - panel_width // 2, y + 10, panel_width, panel_height),
        "left": (x + 15, center_y - side_height // 2, side_width, side_height),
        "right": (x + width - 15 - side_width, center_y - side_height // 2, side_width, side_height),
        "bottom": (center_x - panel_width // 2, y + height - panel_height - 6, panel_width, panel_height),
    }


def trick_card_rects(table_rect=TABLE, card_size=(54, 64)):
    """Return a non-overlapping cross for the four central trick cards."""
    x, y, width, height = table_rect
    card_width, card_height = card_size
    center_x = x + width // 2
    center_y = y + height // 2
    return {
        "top": (center_x - card_width // 2, center_y - 77, card_width, card_height),
        "left": (center_x - 88, center_y - 32, card_width, card_height),
        "right": (center_x + 34, center_y - 32, card_width, card_height),
        "bottom": (center_x - card_width // 2, center_y + 34, card_width, card_height),
    }
