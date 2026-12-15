"""Non-blocking, presentation-only animations for the Pygame client."""

from .animation import Animation, Parallel, Sequence, Tween
from .card_motion import CardMotion, TrickCollectionMotion
from .effects import NotificationAnimation, PulseAnimation
from .manager import AnimationManager, AnimationMode, AnimationSettings

__all__ = [
    "Animation",
    "AnimationManager",
    "AnimationMode",
    "AnimationSettings",
    "CardMotion",
    "TrickCollectionMotion",
    "NotificationAnimation",
    "Parallel",
    "PulseAnimation",
    "Sequence",
    "Tween",
]
