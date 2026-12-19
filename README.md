# AudioSync

A terminal app for finding out whether your **audio or your picture needs to be delayed**.

A square fills up from the bottom over each beat, then flashes white at the exact moment a
click plays. Because the square shows how far away the next beat is, you judge the *rhythm*, not
just a single instant. Nudge the click earlier or later until it feels simultaneous with the
flash, and the app tells you which side to delay and by how much.

<p align="center"><img src="docs/screenshot.png" alt="AudioSync: the square filling up between beats, with the readout 'DELAY AUDIO by 80 ms'" width="760"></p>

## Install

Requires a recent Python 3 (developed and tested on 3.14) and the PortAudio library (needed by `sounddevice`; on Arch it's
`portaudio`, on Debian/Ubuntu `libportaudio2`).

```sh
git clone https://github.com/FarbrorFung/AudioSync.git
cd AudioSync
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run

```sh
./audiosync.sh
```

## Keys

| Key | Action |
| --- | --- |
| `→` / `←` | Click later / earlier by 10 ms |
| `.` / `,` | Click later / earlier by 1 ms |
| `Shift` + `→` / `←` | Click later / earlier by 100 ms |
| `0` | Reset the correction |
| `p` | Change the beat period (0.5 s, 1 s, 2 s) |
| `s` | Mute the click |
| `↑` / `↓` | Volume |
| `q` / `Esc` | Quit |

**Click comes before the flash?** Press `→`. **Click comes after the flash?** Press `←`.
When they feel simultaneous, the readout shows the correction.

## How it works

- The click is generated inside a live audio stream at an exact sample position.
- The picture is driven by that stream's own clock rather than by counting frames, so the
  flash lines up with the moment the click would be heard with zero latency. The clock is
  estimated from the audio callbacks and stays within a few milliseconds of real time.
- Whatever skew you still perceive is the delay of your display and terminal path compared with
  your audio path.

## Limits

- The measured offset includes your **terminal's** rendering delay, which can differ from a
  video player's display path. Treat the number as a good starting point for settings such as
  `mpv --audio-delay`, not an exact value.
- Terminal rendering adds some timing noise of its own, around one frame.
- The click plays through the system default output device.
- The flash happens at most twice per second.

## License

[MIT](LICENSE)
