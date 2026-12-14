"""Composable animations driven by explicit delta time.

These classes have no knowledge of GameState, PlayerView or Action API.  They
only manage visual progress and therefore cannot advance a game on their own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable

from .easing import linear


class Animation:
    """Base animation with deterministic update/cancel semantics."""

    def __init__(self, duration=0.0, *, on_complete=None):
        self.duration = max(0.0, float(duration))
        self.elapsed = 0.0
        self.cancelled = False
        self.finished = self.duration == 0.0
        self.on_complete = on_complete

    @property
    def progress(self):
        if self.duration <= 0:
            return 1.0
        return linear(self.elapsed / self.duration)

    def update(self, delta_seconds):
        if self.finished or self.cancelled:
            return self.finished
        self.elapsed = min(self.duration, self.elapsed + max(0.0, float(delta_seconds)))
        self.apply(self.progress)
        if self.elapsed >= self.duration:
            self.finished = True
            if self.on_complete is not None:
                self.on_complete()
        return self.finished

    def scale_duration(self, factor):
        """Scale this animation without changing its current progress."""
        factor = max(0.0, float(factor))
        self.duration *= factor
        if self.duration == 0.0:
            self.elapsed = 0.0
            self.finished = True
        else:
            self.elapsed = min(self.elapsed, self.duration)
        return self

    def apply(self, progress):
        """Apply a progress value; subclasses may update visual state."""

    def cancel(self):
        self.cancelled = True

    def draw(self, surface):
        """Optional visual layer hook."""


class Tween(Animation):
    def __init__(self, start, end, duration, setter: Callable, *, easing=linear, on_complete=None):
        super().__init__(duration, on_complete=on_complete)
        self.start = start
        self.end = end
        self.setter = setter
        self.easing = easing
        self.value = start
        self.setter(start)

    def apply(self, progress):
        eased = self.easing(progress)
        if isinstance(self.start, (tuple, list)):
            self.value = tuple(a + (b - a) * eased for a, b in zip(self.start, self.end))
        else:
            self.value = self.start + (self.end - self.start) * eased
        self.setter(self.value)


class Sequence(Animation):
    def __init__(self, animations: Iterable[Animation]):
        self.animations = list(animations)
        self.index = 0
        self.cancelled = False
        self.finished = not self.animations
        self.duration = sum(item.duration for item in self.animations)
        self.elapsed = 0.0
        self.on_complete = None

    def update(self, delta_seconds):
        if self.finished or self.cancelled:
            return self.finished
        remaining = max(0.0, float(delta_seconds))
        while self.index < len(self.animations):
            current = self.animations[self.index]
            before = current.elapsed
            current.update(remaining)
            consumed = max(0.0, current.elapsed - before)
            self.elapsed += consumed
            remaining = max(0.0, remaining - consumed)
            if not current.finished:
                break
            self.index += 1
            if remaining <= 0:
                break
        if self.index >= len(self.animations):
            self.finished = True
        return self.finished

    def scale_duration(self, factor):
        for animation in self.animations:
            animation.scale_duration(factor)
        self.duration = sum(item.duration for item in self.animations)
        if self.duration == 0.0:
            self.finished = True
        return self

    def cancel(self):
        self.cancelled = True
        if self.index < len(self.animations):
            self.animations[self.index].cancel()

    def draw(self, surface):
        for animation in self.animations:
            animation.draw(surface)


class Parallel(Animation):
    def __init__(self, animations: Iterable[Animation]):
        self.animations = list(animations)
        self.cancelled = False
        self.finished = not self.animations
        self.duration = max((item.duration for item in self.animations), default=0.0)
        self.elapsed = 0.0
        self.on_complete = None

    def update(self, delta_seconds):
        if self.finished or self.cancelled:
            return self.finished
        self.elapsed += max(0.0, float(delta_seconds))
        for animation in self.animations:
            animation.update(delta_seconds)
        self.finished = all(item.finished or item.cancelled for item in self.animations)
        if self.finished and self.on_complete is not None:
            callback = self.on_complete
            self.on_complete = None
            callback()
        return self.finished

    def scale_duration(self, factor):
        for animation in self.animations:
            animation.scale_duration(factor)
        self.duration = max((item.duration for item in self.animations), default=0.0)
        if self.duration == 0.0:
            self.finished = True
        return self

    def cancel(self):
        self.cancelled = True
        for animation in self.animations:
            animation.cancel()

    def draw(self, surface):
        for animation in self.animations:
            animation.draw(surface)
