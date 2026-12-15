"""Optional media services for the Pygame presentation layer.

The game state never depends on these services.  They are deliberately
best-effort: a missing decoder or audio device selects the existing visual
fallback instead of preventing the network client from starting.
"""

from __future__ import annotations

from pathlib import Path
import time


class VideoPlayer:
    """Small, main-thread video frame pump with optional decoder backends.

    ``imageio-ffmpeg`` is preferred because its wheel carries the FFmpeg
    executable on supported desktop platforms.  PyAV remains supported when a
    caller injects it (useful to downstream builds).  Both backends are
    imported lazily so headless tests and installations that omit the optional
    media extra remain fully playable. Frames are decoded only when the
    presentation clock advances; no worker thread or unbounded frame list is
    created.
    """

    def __init__(self, pygame_module, path: str | Path, *, decoder=None, loop=True):
        self.pygame = pygame_module
        self.path = Path(path) if path is not None else Path("")
        self.decoder = decoder
        self.loop = bool(loop)
        self.container = None
        self.stream = None
        self._frames = None
        self._backend = None
        self._imageio_size = None
        self._frame_surface = None
        self._frame_period = 1.0 / 24.0
        self._elapsed = 0.0
        self._opened = False
        self._failed = False

    @property
    def available(self):
        return self._opened and self._frame_surface is not None and not self._failed

    @property
    def failed(self):
        return self._failed

    def open(self):
        if self._opened:
            return self.available
        self._opened = True
        if not self.path.is_file():
            self._failed = True
            return False
        try:
            if self.decoder is not None:
                self._open_pyav(self.decoder)
            else:
                try:
                    import imageio_ffmpeg

                    self._open_imageio(imageio_ffmpeg)
                except Exception:
                    # Keep PyAV as a supported fallback for environments that
                    # provide it through an application bundle.
                    import av

                    self._open_pyav(av)
            self._decode_next()
            return self.available
        except Exception:
            self._failed = True
            self._release_decoder()
            self._opened = True
            self._failed = True
            return False

    def _open_pyav(self, decoder):
        self.decoder = decoder
        self.container = decoder.open(str(self.path))
        self.stream = next(stream for stream in self.container.streams if stream.type == "video")
        rate = getattr(self.stream, "average_rate", None) or getattr(self.stream, "base_rate", None)
        if rate:
            self._frame_period = 1.0 / max(1.0, float(rate))
        self._backend = "pyav"
        self._frames = self.container.decode(self.stream)

    def _open_imageio(self, decoder):
        self.decoder = decoder
        self._frames = decoder.read_frames(str(self.path), pix_fmt="rgb24")
        metadata = next(self._frames)
        self._imageio_size = tuple(int(value) for value in metadata["size"])
        fps = float(metadata.get("fps") or 0.0)
        if fps > 0:
            self._frame_period = 1.0 / fps
        self._backend = "imageio"

    def _release_decoder(self):
        frames = self._frames
        self._frames = None
        if frames is not None and hasattr(frames, "close"):
            try:
                frames.close()
            except Exception:
                pass
        if self.container is not None:
            try:
                self.container.close()
            except Exception:
                pass
        self.container = None
        self.stream = None
        self._backend = None
        self._imageio_size = None

    def _decode_next(self):
        if self._frames is None:
            return False
        try:
            frame = next(self._frames)
        except StopIteration:
            if not self.loop:
                return False
            self._restart()
            try:
                frame = next(self._frames)
            except StopIteration:
                return False
        if self._backend == "imageio":
            try:
                width, height = self._imageio_size
                expected = width * height * 3
                if len(frame) != expected:
                    return False
                surface = self.pygame.image.frombuffer(frame, (width, height), "RGB").copy()
                self._frame_surface = surface
                return True
            except Exception:
                return False
        try:
            rgb = frame.reformat(format="rgb24")
            width, height = int(rgb.width), int(rgb.height)
            row_bytes = width * 3
            raw = bytes(rgb.planes[0])
            stride = int(rgb.planes[0].line_size)
            packed = b"".join(raw[offset:offset + row_bytes] for offset in range(0, stride * height, stride))
            surface = self.pygame.image.frombuffer(packed, (width, height), "RGB").copy()
            display = getattr(getattr(self.pygame, "display", None), "get_surface", lambda: None)()
            if display is not None and hasattr(surface, "convert"):
                surface = surface.convert()
            self._frame_surface = surface
            return True
        except Exception:
            return False

    def _restart(self):
        if self._backend == "imageio":
            self._frames = self.decoder.read_frames(str(self.path), pix_fmt="rgb24")
            next(self._frames)
            return
        if self.container is not None:
            try:
                self.container.seek(0)
            except Exception:
                try:
                    self.container.close()
                except Exception:
                    pass
                self.container = self.decoder.open(str(self.path))
                self.stream = next(stream for stream in self.container.streams if stream.type == "video")
        self._frames = self.container.decode(self.stream) if self.container is not None else None

    def update(self, delta_seconds):
        if not self.open() or self._frames is None:
            return False
        self._elapsed += max(0.0, float(delta_seconds))
        # The cap avoids a long pause causing a burst of expensive decoding.
        steps = min(8, int(self._elapsed / self._frame_period))
        if steps <= 0:
            return True
        self._elapsed -= steps * self._frame_period
        for _ in range(steps):
            if not self._decode_next():
                if not self.loop:
                    return False
        return True

    def draw(self, surface, rect=None):
        if not self.available:
            return False
        target = surface.get_rect() if rect is None else self.pygame.Rect(rect)
        image = self._frame_surface
        if image.get_size() != target.size:
            image = self.pygame.transform.smoothscale(image, target.size)
        surface.blit(image, target)
        return True

    def close(self):
        self._release_decoder()
        self._frame_surface = None
        self._opened = False
        self._failed = False


class AudioManager:
    """Cached music/SFX facade that safely degrades without an audio device."""

    def __init__(self, pygame_module, assets, *, enabled=True, clock=None):
        self.pygame = pygame_module
        self.assets = assets
        self.enabled = bool(enabled)
        self.available = False
        self.muted = False
        self.music_volume = 0.32
        self.sfx_volume = 0.55
        self.voice_volume = 0.7
        self.current_music = None
        self.requested_music = None
        self._sounds = {}
        self._voices = {}
        self._last_sfx: dict[str, float] = {}
        self._last_voice: dict[str, float] = {}
        self._clock = clock or time.monotonic
        if self.enabled:
            self._init_mixer()

    def _init_mixer(self):
        try:
            mixer = self.pygame.mixer
            if not mixer.get_init():
                mixer.init()
            self.available = True
            mixer.music.set_volume(self.music_volume)
        except Exception:
            self.available = False

    def set_volumes(self, *, music=None, sfx=None, voice=None, muted=None):
        if music is not None:
            self.music_volume = max(0.0, min(1.0, float(music)))
        if sfx is not None:
            self.sfx_volume = max(0.0, min(1.0, float(sfx)))
        if voice is not None:
            self.voice_volume = max(0.0, min(1.0, float(voice)))
        if muted is not None:
            self.muted = bool(muted)
        if self.available:
            try:
                self.pygame.mixer.music.set_volume(0.0 if self.muted else self.music_volume)
                for sound in self._sounds.values():
                    sound.set_volume(0.0 if self.muted else self.sfx_volume)
                for sound in self._voices.values():
                    sound.set_volume(0.0 if self.muted else self.voice_volume)
                if not self.muted and self.requested_music and self.current_music != self.requested_music:
                    self._start_music(self.requested_music, loops=-1, fade_ms=150)
            except Exception:
                pass

    def play_music(self, key: str, *, loops=-1, fade_ms=250):
        self.requested_music = key
        if not self.available or self.muted or self.current_music == key:
            return False
        return self._start_music(key, loops=loops, fade_ms=fade_ms)

    def _start_music(self, key: str, *, loops=-1, fade_ms=250):
        path = self.assets.path_for(key) if self.assets is not None else None
        if path is None or not path.is_file():
            return False
        try:
            music = self.pygame.mixer.music
            music.load(str(path))
            music.set_volume(self.music_volume)
            music.play(loops=loops, fade_ms=max(0, int(fade_ms)))
            self.current_music = key
            return True
        except Exception:
            return False

    def stop_music(self, fade_ms=150):
        if self.available:
            try:
                self.pygame.mixer.music.fadeout(max(0, int(fade_ms)))
            except Exception:
                pass
        self.current_music = None
        self.requested_music = None

    def play_sfx(self, key: str, *, min_interval=0.0, volume=None):
        return self._play_cached_sound(
            key,
            self._sounds,
            self._last_sfx,
            self.sfx_volume if volume is None else volume,
            min_interval,
        )

    def play_voice(self, key: str, *, min_interval=0.0, volume=None):
        """Future voice hook; absent voice assets remain a safe no-op."""
        return self._play_cached_sound(
            key,
            self._voices,
            self._last_voice,
            self.voice_volume if volume is None else volume,
            min_interval,
        )

    def _play_cached_sound(self, key, cache, timestamps, default_volume, min_interval):
        if not self.available or self.muted:
            return False
        now = self._clock()
        if now - timestamps.get(key, -float("inf")) < max(0.0, float(min_interval)):
            return False
        sound = cache.get(key)
        if sound is None:
            path = self.assets.path_for(key) if self.assets is not None else None
            if path is None or not path.is_file():
                return False
            try:
                sound = self.pygame.mixer.Sound(str(path))
                cache[key] = sound
            except Exception:
                return False
        try:
            sound.set_volume(max(0.0, min(1.0, float(default_volume))))
            sound.play()
            timestamps[key] = now
            return True
        except Exception:
            return False

    def shutdown(self):
        self.stop_music(fade_ms=0)
        self._sounds.clear()
        self._voices.clear()
        self._last_sfx.clear()
        self._last_voice.clear()
        if self.available:
            try:
                self.pygame.mixer.quit()
            except Exception:
                pass
        self.available = False
