"""AudioSync: a TUI sync test - a square that fills up between beats and flashes with a click."""
from __future__ import annotations

from textual.app import App

from .synctest import SyncTest


class AudioSyncApp(App):
    TITLE = "AudioSync"

    def on_mount(self) -> None:
        self.push_screen(SyncTest(), lambda _: self.exit())


def main() -> int:
    AudioSyncApp().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
