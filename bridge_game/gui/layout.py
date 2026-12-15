"""Logical-coordinate layout and window-to-canvas conversion.

The table scene deliberately gets all of its geometry from this module.  The
GUI may draw a different visual skin later, but hit testing, animation targets
and painting must continue to share the same logical rectangles.
"""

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


# The felt is one logical tabletop.  These rectangles are anchors for text,
# cards and hit testing; they are not permanent panel backgrounds.  Keeping
# the names public preserves the Phase 8A helper API while the renderer now
# paints every game element directly on the same tabletop.
TOPBAR = (48, 24, 1168, 116)
TABLE = (24, 20, 1232, 680)
HAND = (112, 535, 824, 122)
SKILLS = (950, 535, 290, 160)
SIDE_INFO = (872, 28, 240, 116)
# A compact, client-private query result anchor.  It is deliberately outside
# the central trick cross and above the right-side player anchor; it is a
# status/detail affordance, not a permanent operation panel.
PRIVATE_QUERY_STATUS = (964, 240, 272, 78)
# Compact operation anchor.  It is an invisible geometry region: the scene
# paints text and individual buttons directly on the felt, never a wrapper
# panel.  It sits below the right player identity and above held skills.
OPERATION = (1020, 398, 220, 132)
# Kept as a public compatibility name for layout consumers; it no longer
# describes a drawable central panel.
ACTION_PANEL = OPERATION


@dataclass(frozen=True)
class TableLayout:
    """All logical regions belonging to one overhead table.

    Rectangles are tuples instead of pygame.Rect instances so this module is
    usable by headless tests and remains independent of Pygame.
    """

    topbar: tuple = TOPBAR
    table: tuple = TABLE
    hand: tuple = HAND
    skills: tuple = SKILLS
    public_info: tuple = SIDE_INFO
    private_query: tuple = PRIVATE_QUERY_STATUS
    operation: tuple = OPERATION
    action: tuple = OPERATION

    def player_panels(self):
        return player_panel_rects(self.table)

    def trick_cards(self):
        return trick_card_rects(self.table)

    def trick_piles(self):
        return trick_pile_rects(self.table)

    def floating(self, kind="action"):
        return floating_panel_rect(kind)

    def operation_rect(self):
        return self.operation


DEFAULT_LAYOUT = TableLayout()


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
    panel_width = min(300, width // 3)
    panel_height = 54
    side_width = min(210, width // 5)
    side_height = 58
    # The bottom identity line sits above the hand anchors.  It is deliberately
    # not attached to the bottom edge of the felt, because the hand and skill
    # cards share that same felt area rather than living in a lower panel.
    bottom_offset = min(442, max(250, height - 220))
    return {
        # Leave the top-left/right text anchors unobstructed.  This is still
        # one centralized relative-table calculation, so seat changes do not
        # change the identity-to-position mapping.
        "top": (center_x - panel_width // 2, y + 130, panel_width, panel_height),
        "left": (x + 15, center_y - side_height // 2, side_width, side_height),
        "right": (x + width - 15 - side_width, center_y - side_height // 2, side_width, side_height),
        "bottom": (center_x - panel_width // 2, y + bottom_offset, panel_width, panel_height),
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


def trick_pile_rects(table_rect=TABLE, pile_size=(76, 54)):
    """Return the four player-owned won-trick pile anchors.

    A pile is placed between its player's information panel and the central
    cross.  It is an anchor, not a card-list rectangle; the renderer expands
    a few stacked backs/faces around this point without changing hit testing.
    """
    x, y, width, height = table_rect
    pile_width, pile_height = pile_size
    center_x = x + width // 2
    center_y = y + height // 2
    panel = player_panel_rects(table_rect)
    return {
        # Keep each pile beside, rather than underneath, its information
        # panel and the central cross.  The asymmetric offsets leave room for
        # the four-card cross even at the compact 1280x720 canvas.
        "top": (center_x - 190, panel["top"][1] + panel["top"][3] + 8, pile_width, pile_height),
        "left": (panel["left"][0] + panel["left"][2] + 20, center_y + 28, pile_width, pile_height),
        "right": (panel["right"][0] - pile_width - 20, center_y + 28, pile_width, pile_height),
        # The bottom pile is beside the identity anchor, above the hand
        # anchors and outside the central bottom card.
        "bottom": (panel["bottom"][2] + panel["bottom"][0] + 20, panel["bottom"][1] + 4, pile_width, pile_height),
    }


def floating_panel_rect(kind="action"):
    """Return a special-screen rectangle, not a normal action panel.

    ``action`` remains an API alias for older callers, but normal table
    controls use :attr:`TableLayout.operation` and never draw this rectangle.
    """
    return {
        "action": OPERATION,
        "bid": (382, 250, 516, 210),
        "skill_selection": (196, 132, 888, 430),
        "parameters": (260, 145, 760, 390),
        "settlement": (278, 170, 724, 380),
        "pile_detail": (164, 84, 952, 552),
    }.get(kind, ACTION_PANEL)


def table_region_rects(layout=DEFAULT_LAYOUT):
    """Expose the main regions for collision and screenshot regression tests."""
    return {
        "topbar": layout.topbar,
        "table": layout.table,
        "hand": layout.hand,
        "skills": layout.skills,
        "public_info": layout.public_info,
        "private_query": layout.private_query,
        "operation": layout.operation,
        "action": layout.action,
        "player_panels": layout.player_panels(),
        "trick_cards": layout.trick_cards(),
        "trick_piles": layout.trick_piles(),
    }
