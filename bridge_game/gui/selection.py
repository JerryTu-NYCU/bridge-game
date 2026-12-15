"""Shared local card-selection state for GUI two-click operations.

The controller is deliberately presentation-only.  It never decides whether
an action is legal and never creates an ``ActionRequest``; it only remembers
which authorized visual item is selected and turns a repeated click into a
confirmation signal for the existing action adapter.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SelectionBinding:
    """The authoritative context in which a visual item was selected."""

    scope: str
    key: object
    index: int | None
    action_window: object
    state_revision: object
    player_id: object


class CardSelectionController:
    """Manage select/switch/confirm without duplicating game state.

    Separate scopes prevent a candidate skill, a held skill, and a normal card
    from accidentally confirming one another.  The binding is refreshed from
    each authorized PlayerView so stale selections are cleared when a window
    changes or the selected item disappears.
    """

    def __init__(self):
        self._binding = None
        self.pending = False

    @property
    def binding(self):
        return self._binding

    @property
    def selected(self):
        return self._binding is not None

    def click(self, *, scope, key, index, view):
        """Return ``selected``, ``switched``, ``confirmed`` or ``pending``."""
        if self.pending:
            return "pending"
        candidate = SelectionBinding(
            scope=scope,
            key=key,
            index=index,
            action_window=(view or {}).get("action_window"),
            state_revision=(view or {}).get("state_revision"),
            player_id=(view or {}).get("player_id"),
        )
        if self._binding == candidate:
            return "confirmed"
        result = "switched" if self._binding is not None else "selected"
        self._binding = candidate
        return result

    def refresh(self, view, valid_keys_by_scope):
        """Keep a selection only while its authorized context remains valid."""
        if self._binding is None:
            return
        view = view or {}
        binding = self._binding
        if binding.action_window != view.get("action_window"):
            self.clear()
            return
        valid = valid_keys_by_scope.get(binding.scope, ())
        if binding.key not in valid:
            self.clear()

    def mark_pending(self):
        self.pending = True

    def clear_pending(self):
        self.pending = False

    def clear(self):
        self._binding = None
        self.pending = False


def card_selection_key(card, index=None):
    """Return the server-authorized identity used for a visual hand item.

    Flash entries use their opaque token.  Normal cards retain the existing
    face-based compatibility payload; this helper never derives a Flash token
    or creates a second card identity.
    """
    if isinstance(card, dict) and card.get("token") is not None:
        return ("token", card["token"])
    if isinstance(card, dict):
        return ("card", card.get("suit"), card.get("rank"), index)
    return ("index", index)


def skill_selection_key(card):
    return (card or {}).get("instance_id")
