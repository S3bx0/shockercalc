"""Frost background widget for the mobile UI."""

import math

from kivy.clock import Clock
from kivy.graphics import Color, Line, Quad, Rectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.widget import Widget


class FrostBackground(Widget):
    """A quiet gradient with two depths of falling, six-armed ice crystals."""

    # Keep the facets inside the content area, even on short landscape screens.
    _FACETS = (
        (0, 0.88, 0.17, 1, 0.31, 1, 0, 0.77),
        (0.63, 1, 0.78, 1, 1, 0.84, 1, 0.73),
        (0, 0.29, 0.34, 0, 0.21, 0, 0, 0.18),
        (0.68, 0, 1, 0.22, 1, 0.13, 0.81, 0),
    )
    # A few flakes travel in the exposed margins beside the opaque cards.
    _LANES = (0, 0.63, 1, 0.24, 0.82, 1, 0.42, 0, 0.74, 1, 0.33, 0, 0.54, 0.16)

    def __init__(self, *, animate=True, **kwargs):
        super().__init__(**kwargs)
        self._elapsed = 0.0
        self._dark = None
        self._animation_event = None
        self._paused = False
        self._particles = [
            {
                "x": lane,
                "y": (index + 0.5) / len(self._LANES),
                "speed": dp((12 if index % 2 else 7) + index % 3),
                "phase": index * 1.73,
                "size": dp(4.0 if index % 2 else 2.6),
                "opacity": 1 if index % 2 else 0.6,
            }
            for index, lane in enumerate(self._LANES if animate else ())
        ]

        self._gradient_texture = Texture.create(size=(1, 96), colorfmt="rgba")
        self._gradient_texture.mag_filter = "linear"
        self._gradient_texture.min_filter = "linear"
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._background = Rectangle(
                pos=self.pos, size=self.size, texture=self._gradient_texture
            )
            self._band_colors = []
            self._bands = []
            for _ in self._FACETS:
                self._band_colors.append(Color(1, 1, 1, 0.04))
                self._bands.append(Quad())

        self._particle_graphics = []
        with self.canvas:
            for _particle in self._particles:
                color = Color(1, 1, 1, 0)
                lines = [Line(width=dp(0.6)) for _ in range(3)]
                self._particle_graphics.append((color, *lines))

        self.bind(
            pos=self._sync_background,
            size=self._sync_background,
            parent=self._sync_motion,
            opacity=self._sync_motion,
        )
        self.set_dark(True)
        self._gradient_texture.add_reload_observer(self._upload_gradient)

    def set_paused(self, paused: bool):
        self._paused = paused
        self._sync_motion()

    def _sync_motion(self, *_args):
        visible = self.parent is not None and self.opacity > 0 and min(self.size) > 0
        if self._particles and visible and not self._paused:
            if self._animation_event is None:
                self._animation_event = Clock.schedule_interval(self._animate_particles, 1.0 / 15)
        elif self._animation_event is not None:
            self._animation_event.cancel()
            self._animation_event = None

    def _upload_gradient(self, texture):
        texture.blit_buffer(self._gradient_pixels, colorfmt="rgba", bufferfmt="ubyte")

    def set_dark(self, dark: bool):
        if self._dark == bool(dark):
            return
        self._dark = bool(dark)
        top = (5, 20, 38) if self._dark else (233, 247, 253)
        bottom = (7, 45, 70) if self._dark else (199, 230, 245)
        pixels = bytearray()
        for row in range(96):
            fraction = row / 95.0
            eased = fraction * fraction * (3.0 - 2.0 * fraction)
            pixels.extend(
                int(bottom[channel] * (1.0 - eased) + top[channel] * eased) for channel in range(3)
            )
            pixels.append(255)
        self._gradient_pixels = bytes(pixels)
        self._upload_gradient(self._gradient_texture)
        for color, *_lines in self._particle_graphics:
            color.rgb = (0.62, 0.94, 1.0) if self._dark else (0.12, 0.48, 0.68)
        band_palette = (
            [
                (0.12, 0.58, 0.82, 0.045),
                (0.04, 0.74, 0.80, 0.03),
                (1.00, 1.00, 1.00, 0.02),
                (0.25, 0.72, 1.00, 0.025),
            ]
            if self._dark
            else [
                (0.11, 0.59, 0.82, 0.06),
                (0.03, 0.70, 0.78, 0.045),
                (1.00, 1.00, 1.00, 0.10),
                (0.16, 0.58, 0.94, 0.04),
            ]
        )
        for color, rgba in zip(self._band_colors, band_palette):
            color.rgba = rgba
        self._sync_background()

    def _sync_background(self, *_args):
        self._background.pos = self.pos
        self._background.size = self.size
        self._position_bands()
        self._position_particles()
        self._sync_motion()

    def _position_bands(self):
        for band, coords in zip(self._bands, self._FACETS):
            band.points = [
                self.pos[i % 2] + fraction * self.size[i % 2] for i, fraction in enumerate(coords)
            ]

    def _animate_particles(self, dt):
        if self.height <= 0:
            return
        step = min(float(dt), 0.15)
        self._elapsed += step
        for particle in self._particles:
            particle["y"] = (particle["y"] - particle["speed"] * step / self.height) % 1.0
        self._position_particles()

    def _position_particles(self):
        margin = min(dp(8), self.width / 2)
        amplitude = min(dp(2.5), margin / 2)
        alpha = 0.18 if self._dark else 0.15
        for particle, graphics in zip(self._particles, self._particle_graphics):
            color, vertical, rising, falling = graphics
            radius = min(particle["size"], margin / 2, self.height / 2)
            drift = math.sin(self._elapsed * 0.45 + particle["phase"]) * amplitude
            x = self.x + margin + particle["x"] * (self.width - 2 * margin) + drift
            fraction = particle["y"]
            y = self.y + radius + fraction * (self.height - 2 * radius)
            fade = min(1.0, fraction * 16, (1 - fraction) * 16)
            color.a = alpha * particle["opacity"] * fade if radius > 0 else 0.0
            dx, dy = radius * math.sqrt(3) / 2, radius / 2
            vertical.points = [x, y - radius, x, y + radius]
            rising.points = [x - dx, y - dy, x + dx, y + dy]
            falling.points = [x - dx, y + dy, x + dx, y - dy]
