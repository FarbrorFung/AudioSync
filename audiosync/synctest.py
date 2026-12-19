"""Sync test: a square that fills up between beats and flashes on each click.

The click is generated sample-accurately inside a live audio stream, and the
picture is driven by that stream's own clock (not by frame counting), so the
square is full and flashes exactly when the click *would* be heard with zero
latency; the fill level shows how far away the next beat is, so you can judge
the rhythm and not just the instant of the click.  Whatever skew you still perceive is the delay of your display /
terminal path versus your audio path - nudge the click until it feels
simultaneous and the screen tells you which side to delay.
"""
from __future__ import annotations

import time
from collections import deque

import numpy as np
from rich.console import Group
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Header, Static

VIDEO = "#4cc9f0"
AUDIO = "#ffb703"
GOOD = "#2ecc71"
WARN = "#f1c40f"
BAD = "#ef476f"
DIM = "#6b7280"
HIT_S = 0.060  # how long the "contact" state is shown after each beat
PERIODS = (0.5, 1.0, 2.0)  # <= 2 flashes per second
FPS = 60


class Beacon:
    """Audio stream that clicks once per period, plus a clock aligned to what is audible."""

    CLICK_S = 0.025

    def __init__(self, period: float = 1.0, volume: float = 0.5):
        self.period = period
        self.volume = volume
        self.offset_ms = 0.0  # click time relative to the visual beat (+ = click later)
        self.muted = False
        self.sr = 48000
        self.stream = None
        self.error: str | None = None
        self.device = "no audio"
        self.latency_ms = 0.0
        self._pos = 0  # next sample to be generated
        self._t0s: deque[float] = deque(maxlen=600)
        self._t0 = time.monotonic()  # fallback clock until the stream reports in

    # ---------------------------------------------------------------- audio
    def _click(self) -> np.ndarray:
        n = int(self.CLICK_S * self.sr)
        t = np.arange(n) / self.sr
        env = np.minimum(t / 0.0005, 1.0) * np.exp(-t / 0.008)  # 0.5 ms attack, sharp onset
        return (np.sin(2 * np.pi * 2000 * t) * env).astype(np.float32)

    def render(self, s0: int, n: int) -> np.ndarray:
        """Mono samples [s0, s0+n): a click at every k*period + offset."""
        out = np.zeros(n, dtype=np.float32)
        if self.muted:
            return out
        click = self._click()
        ps = int(round(self.period * self.sr))
        ds = int(round(self.offset_ms / 1000 * self.sr))
        k0 = (s0 - ds - len(click)) // ps + 1
        k1 = (s0 + n - 1 - ds) // ps
        for k in range(k0, k1 + 1):
            start = k * ps + ds - s0
            lo, hi = max(start, 0), min(start + len(click), n)
            if hi > lo:
                out[lo:hi] += click[lo - start: hi - start]
        return out * self.volume

    def _callback(self, outdata, frames, time_info, status) -> None:
        outdata[:] = self.render(self._pos, frames)[:, None]
        ahead = time_info.outputBufferDacTime - time_info.currentTime
        if not 0 < ahead < 1:
            ahead = self.latency_ms / 1000
        # when would sample 0 have played?  Callback jitter only makes this later,
        # so the minimum over recent callbacks is the best estimate.
        self._t0s.append(time.monotonic() + ahead - self._pos / self.sr)
        self._t0 = min(self._t0s)
        self._pos += frames

    def start(self) -> None:
        try:
            import sounddevice as sd
            info = sd.query_devices(kind="output")
            self.sr = int(info["default_samplerate"])
            self.device = info["name"]
            self.stream = sd.OutputStream(samplerate=self.sr, channels=2, dtype="float32",
                                          latency="low", callback=self._callback)
            self.latency_ms = self.stream.latency * 1000
            self.stream.start()
        except Exception as e:  # no device, no PortAudio, ...
            self.stream = None
            self.error = f"{type(e).__name__}: {e}".splitlines()[0]

    def stop(self) -> None:
        if self.stream is not None:
            self.stream.close()
            self.stream = None

    # ---------------------------------------------------------------- clock
    def position(self) -> float:
        """Seconds of test signal currently coming out of the speaker."""
        return time.monotonic() - self._t0


class Stage(Widget):
    """A square that fills from the bottom over one beat period, then flashes white."""
    beacon: Beacon
    EMPTY = "#1d2030"
    EIGHTHS = " ▁▂▃▄▅▆▇█"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._frames: deque[float] = deque(maxlen=60)

    @property
    def fps(self) -> float:
        f = self._frames
        return (len(f) - 1) / (f[-1] - f[0]) if len(f) > 5 and f[-1] > f[0] else 0.0

    def render(self):
        self._frames.append(time.perf_counter())
        w, h = max(self.size.width, 10), max(self.size.height, 4)
        since = self.beacon.position() % self.beacon.period
        hit = since < HIT_S
        level = since / self.beacon.period  # 0 right after a beat, ->1 just before the next
        # a terminal cell is about twice as tall as wide, so 2 columns per row makes a square
        sq_h = max(min(h, w // 2), 2)
        sq_w = sq_h * 2
        left, top = (w - sq_w) // 2, (h - sq_h) // 2
        fill = "#ffffff" if hit else (GOOD if level > 0.92 else VIDEO)
        rows_filled = 1.0 if hit else level * sq_h  # in rows, fractional
        out = []
        for y in range(h):
            if not top <= y < top + sq_h:
                out.append(Text(" " * w))
                continue
            from_bottom = top + sq_h - 1 - y  # 0 = bottom row of the square
            part = float(np.clip(rows_filled - from_bottom, 0, 1))
            if hit:
                part = 1.0
            glyph = self.EIGHTHS[int(part * 8)]
            if part >= 1.0:
                cell = Text("█" * sq_w, style=fill)
            elif part <= 0.0:
                cell = Text(" " * sq_w, style=f"on {self.EMPTY}")
            else:  # partial row: fill colour on top of the empty colour gives a smooth edge
                cell = Text(glyph * sq_w, style=f"{fill} on {self.EMPTY}")
            out.append(Text(" " * left) + cell + Text(" " * (w - left - sq_w)))
        return Group(*out)


class SyncTest(Screen[None]):
    DEFAULT_CSS = """
    SyncTest { background: #11131a; }
    #wrap { padding: 0 1; }
    #help { height: 2; margin-top: 1; color: #9aa0b4; }
    Stage { height: 1fr; border: round #333; margin-top: 1; }
    #readout { height: 5; border: round #444; content-align: center middle; text-align: center; }
    #info { height: 1; color: #6b7280; }
    """
    BINDINGS = [
        Binding("right", "nudge(10)", "Click later"),
        Binding("left", "nudge(-10)", "Click earlier"),
        Binding("shift+right", "nudge(100)", "+100", show=False),
        Binding("shift+left", "nudge(-100)", "−100", show=False),
        Binding("full_stop", "nudge(1)", "+1ms", show=False),
        Binding("comma", "nudge(-1)", "−1ms", show=False),
        Binding("0", "reset", "Reset"),
        Binding("p", "period", "Speed"),
        Binding("s", "mute", "Mute"),
        Binding("up", "volume(0.1)", "Vol+", show=False),
        Binding("down", "volume(-0.1)", "Vol−", show=False),
        Binding("escape,q", "close", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.beacon = Beacon()

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Vertical(id="wrap"):
            yield Static(id="help")
            yield Stage(id="stage")
            yield Static(id="readout")
            yield Static(id="info")
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = "Sync test"
        self.beacon.start()
        stage = self.query_one(Stage)
        stage.beacon = self.beacon
        stage.border_title = "The click lands exactly when the square is full and flashes"
        self.set_interval(1 / FPS, stage.refresh)
        self.set_interval(0.15, self._status)
        self._status()

    def on_unmount(self) -> None:
        self.beacon.stop()

    # -------------------------------------------------------------- actions
    def action_nudge(self, ms: int) -> None:
        lim = min(400.0, self.beacon.period * 500 - 10)
        self.beacon.offset_ms = float(np.clip(self.beacon.offset_ms + ms, -lim, lim))
        self._status()

    def action_reset(self) -> None:
        self.beacon.offset_ms = 0.0
        self._status()

    def action_period(self) -> None:
        b = self.beacon
        b.period = PERIODS[(PERIODS.index(b.period) + 1) % len(PERIODS)]
        self.action_nudge(0)

    def action_mute(self) -> None:
        self.beacon.muted = not self.beacon.muted
        self._status()

    def action_volume(self, delta: float) -> None:
        self.beacon.volume = float(np.clip(self.beacon.volume + delta, 0.05, 1.0))
        self._status()

    def action_close(self) -> None:
        self.dismiss(None)

    # --------------------------------------------------------------- status
    def _status(self) -> None:
        b = self.beacon
        d = b.offset_ms
        self.query_one("#help", Static).update(Text.assemble(
            " Feel the square fill up to the beat; nudge until the click and the flash feel simultaneous.\n ",
            ("Click BEFORE the flash? press →", f"bold {AUDIO}"), "     ",
            ("Click AFTER the flash? press ←", f"bold {AUDIO}"), style=DIM))

        t = Text(justify="center")
        if abs(d) < 0.5:
            t.append("\nNo correction yet", style=f"bold {GOOD}")
            t.append("\nIf picture and sound already feel simultaneous, you are in sync.", style=DIM)
            col = GOOD
        else:
            part, col = ("AUDIO", AUDIO) if d > 0 else ("VIDEO", VIDEO)
            t.append("\nDELAY ", style="bold")
            t.append(f" {part} ", style=f"bold black on {col}")
            t.append(f"  by {abs(d):.0f} ms", style="bold")
            frames = abs(d) / (1000 / 60)
            t.append(f"\n≈ {frames:.1f} frames at 60 Hz   ·   mpv --audio-delay={d / 1000:+.3f}",
                     style=DIM)
        self.query_one("#readout", Static).styles.border = ("round", col)
        self.query_one("#readout", Static).update(t)

        stage = self.query_one(Stage)
        info = Text(style=DIM)
        info.append(f" {b.device} · {b.sr} Hz · stream latency {b.latency_ms:.0f} ms")
        info.append(f" · every {b.period:g} s · vol {b.volume:.0%}")
        info.append(f" · draw {stage.fps:.0f} fps")
        if b.muted:
            info.append(" · MUTED", style=f"bold {WARN}")
        if b.error:
            info.append(f" · NO AUDIO ({b.error})", style=f"bold {BAD}")
        self.query_one("#info", Static).update(info)
