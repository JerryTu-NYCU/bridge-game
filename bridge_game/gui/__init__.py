"""Phase 8A Pygame presentation layer.

The GUI package is a read-only client foundation.  It consumes serialized
``PlayerView`` dictionaries and produces drawing/interaction intents; it does
not own game rules or authoritative state.
"""

__all__ = ["main"]


def main(argv=None):
    from bridge_game.gui.app import main as run

    return run(argv)

