"""Animation queue and speed settings for the GUI main thread."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AnimationMode(str, Enum):
    NORMAL = "normal"
    FAST = "fast"
    OFF = "off"


@dataclass(frozen=True)
class AnimationSettings:
    mode: AnimationMode = AnimationMode.NORMAL
    fast_factor: float = 0.45

    @property
    def duration_factor(self):
        if self.mode == AnimationMode.FAST:
            return self.fast_factor
        if self.mode == AnimationMode.OFF:
            return 0.0
        return 1.0


class AnimationManager:
    """Owns visual animations without creating worker threads or sleeping."""

    def __init__(self, settings=None):
        self.settings = settings or AnimationSettings()
        self._active = []
        self._groups = {}

    @property
    def active_count(self):
        return len(self._active)

    def active_in_group(self, group):
        """Return active presentation items in one named lane/group."""
        return sum(
            1
            for animation in self._groups.get(group, ())
            if animation in self._active and not animation.finished and not animation.cancelled
        )

    def set_mode(self, mode):
        self.settings = AnimationSettings(AnimationMode(mode), self.settings.fast_factor)
        if self.settings.mode == AnimationMode.OFF:
            self.clear()

    def add(self, animation, *, group=None, replace=False):
        if self.settings.mode == AnimationMode.OFF:
            animation.cancel()
            return animation
        if replace and group is not None:
            self.cancel_group(group)
        factor = self.settings.duration_factor
        if factor != 1.0:
            animation.scale_duration(factor)
        self._active.append(animation)
        if group is not None:
            self._groups.setdefault(group, set()).add(animation)
        return animation

    def cancel_group(self, group):
        for animation in tuple(self._groups.get(group, ())):
            animation.cancel()
            if animation in self._active:
                self._active.remove(animation)
        self._groups.pop(group, None)

    def clear(self):
        for animation in self._active:
            animation.cancel()
        self._active.clear()
        self._groups.clear()

    def update(self, delta_seconds):
        for animation in tuple(self._active):
            animation.update(delta_seconds)
            if animation.finished or animation.cancelled:
                self._active.remove(animation)
                for group, members in tuple(self._groups.items()):
                    members.discard(animation)
                    if not members:
                        self._groups.pop(group, None)

    def draw(self, surface):
        for animation in tuple(self._active):
            animation.draw(surface)
