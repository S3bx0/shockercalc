"""Exercise the frost canvas and scheduling without starting a Kivy window."""

import math
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest


@pytest.fixture
def frost(monkeypatch):
    class Widget:
        parent = None
        opacity = 1
        x, y = pos = (12, 24)
        width, height = size = (360, 540)

        def __init__(self, **kwargs):
            self.canvas = MagicMock()
            self.events = {}

        def bind(self, **events):
            self.events.update(events)

    clock = Mock()
    clock.schedule_interval.side_effect = lambda *_: Mock()
    graphics = SimpleNamespace(
        Color=lambda *_: SimpleNamespace(),
        Line=SimpleNamespace,
        Quad=SimpleNamespace,
        Rectangle=SimpleNamespace,
    )
    modules = {
        "kivy.clock": SimpleNamespace(Clock=clock),
        "kivy.graphics": graphics,
        "kivy.graphics.texture": SimpleNamespace(Texture=Mock()),
        "kivy.metrics": SimpleNamespace(dp=float),
        "kivy.uix.widget": SimpleNamespace(Widget=Widget),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    path = Path(__file__).parents[1] / "tpof/mobile/widgets/frost.py"
    return runpy.run_path(str(path))["FrostBackground"], clock


def test_frost_only_schedules_one_visible_foreground_layer(frost):
    background, clock = frost
    root = background(animate=False)
    root.parent = object()
    root.events["parent"]()
    tab = background()
    clock.schedule_interval.assert_not_called()
    tab.parent = object()
    tab.events["parent"]()
    tab.set_paused(False)
    clock.schedule_interval.assert_called_once()
    timer = tab._animation_event
    tab.set_paused(True)
    timer.cancel.assert_called_once()
    tab.opacity = 0
    tab.events["opacity"]()
    tab.set_paused(False)
    assert tab._animation_event is None
    tab.opacity = 1
    tab.events["opacity"]()
    assert clock.schedule_interval.call_count == 2
    timer = tab._animation_event
    tab.parent = None
    tab.events["parent"]()
    timer.cancel.assert_called_once()


def test_frost_draws_six_even_arms_and_falls_without_a_resume_jump(frost):
    background, _ = frost
    tab = background()
    _, *lines = tab._particle_graphics[0]
    arms = []
    for line in lines:
        x1, y1, x2, y2 = line.points
        arms.append((x2 - x1, y2 - y1))
    assert len(arms) == 3
    length = math.hypot(*arms[0])
    assert length > 0
    for i, (x, y) in enumerate(arms):
        assert math.hypot(x, y) == pytest.approx(length)
        dx, dy = arms[i - 1]
        assert abs(dx * x + dy * y) == pytest.approx(length**2 / 2)
    before = lines[0].points[1]
    tab._animate_particles(12.0)
    assert 0 < before - lines[0].points[1] < 4


def test_frost_reuses_gradient_when_switching_tabs_and_themes(frost):
    background, _ = frost
    tab = background()
    texture = tab._background.texture
    first = texture.blit_buffer.call_args.args[0]
    tab.set_dark(True)
    texture.blit_buffer.assert_called_once()
    tab.set_dark(False)
    assert tab._background.texture is texture
    light = texture.blit_buffer.call_args.args[0]
    assert light != first
    reload_texture = texture.add_reload_observer.call_args.args[0]
    replacement = Mock()
    reload_texture(replacement)
    assert replacement.blit_buffer.call_args.args[0] == light


def test_frost_fades_while_wrapping_and_stays_inside_resized_content(frost):
    background, _ = frost
    tab = background()
    tab.width, tab.height = tab.size = (640, 144)
    tab.events["size"]()
    tab._particles[0]["y"] = 0.001
    tab._animate_particles(0.05)
    assert tab._particles[0]["y"] > 0.99
    assert tab._particle_graphics[0][0].a < 0.01
    shapes = tab._bands + [line for _, *lines in tab._particle_graphics for line in lines]
    for shape in shapes:
        assert all(tab.x <= x <= tab.x + tab.width for x in shape.points[::2])
        assert all(tab.y <= y <= tab.y + tab.height for y in shape.points[1::2])
