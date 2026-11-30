"""A song's recordings (1.1.5, Nigel 29 Nov 2026): the audio files in the song folder's Recordings, one of them marked
as the master (the card's "master" field, a file name), and a player that streams a file from disk so a long master
never has to fit in memory. Playback uses sounddevice (PortAudio), the same output as Samples' audition."""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass

AUDIO_EXT = (".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg")


@dataclass
class Recording:
    name: str                  # file name in Recordings
    path: str
    size: int
    mtime: float
    seconds: float | None      # None when the file can't be read
    rate: int = 0
    channels: int = 0
    master: bool = False


def folder_of(card) -> str:
    return os.path.join(card.folder, "Recordings") if getattr(card, "folder", "") else ""


def list_recordings(folder: str, master: str = "") -> list[Recording]:
    """Audio files in folder: the master first, then newest first."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    for n in os.listdir(folder):
        p = os.path.join(folder, n)
        if not os.path.isfile(p) or not n.lower().endswith(AUDIO_EXT):
            continue
        st = os.stat(p)
        secs, rate, ch = None, 0, 0
        try:
            import soundfile as sf
            info = sf.info(p)
            secs, rate, ch = info.frames / info.samplerate if info.samplerate else None, info.samplerate, info.channels
        except Exception:  # noqa: BLE001 — unreadable or unsupported: still listed, opens in the Windows player
            pass
        out.append(Recording(n, p, st.st_size, st.st_mtime, secs, rate, ch, master=(n == master)))
    out.sort(key=lambda r: (not r.master, -r.mtime, r.name.lower()))
    return out


def time_text(seconds) -> str:
    if seconds is None:
        return "—"
    s = int(round(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class RecPlayer:
    """One file at a time: open(path), play(), pause(), stop(), seek(seconds); position and duration in seconds.
    The audio callback reads the file block by block on PortAudio's thread."""

    def __init__(self):
        self.error = None
        try:
            import sounddevice as sd
            self._sd = sd
        except Exception as e:  # noqa: BLE001 — no PortAudio, no device
            self._sd = None
            self.error = f"Audio output unavailable: {e}"
        self._lock = threading.Lock()
        self._file = None
        self._stream = None
        self.path = ""
        self.rate = 0
        self.frames = 0
        self._pos = 0                 # frames played
        self.playing = False
        self.finished = False

    @property
    def available(self) -> bool:
        return self._sd is not None

    @property
    def duration(self) -> float:
        return self.frames / self.rate if self.rate else 0.0

    @property
    def position(self) -> float:
        return self._pos / self.rate if self.rate else 0.0

    def open(self, path: str):
        """Load a file ready to play (stops the one before). Raises on an unreadable file."""
        import soundfile as sf
        self.close()
        f = sf.SoundFile(path)
        with self._lock:
            self._file, self.path = f, path
            self.rate, self.frames, self._pos = f.samplerate, f.frames, 0
            self.finished = False

    def _callback(self, outdata, frames, _time, _status):
        with self._lock:
            f = self._file
            if f is None:
                outdata.fill(0)
                return
            data = f.read(frames, dtype="float32", always_2d=True)
            n = len(data)
            outdata[:n] = data[:, :outdata.shape[1]] if data.shape[1] >= outdata.shape[1] else \
                data.repeat(outdata.shape[1], axis=1)[:, :outdata.shape[1]]
            if n < frames:
                outdata[n:].fill(0)
            self._pos += n
        if n < frames:
            self.finished = True
            raise self._sd.CallbackStop()

    def play(self):
        if not self._sd or self._file is None:
            return
        if self.finished or self._pos >= self.frames:
            self.seek(0)
        self._stop_stream()
        ch = min(2, self._file.channels) or 1
        self._stream = self._sd.OutputStream(samplerate=self.rate, channels=ch, dtype="float32",
                                             callback=self._callback, finished_callback=self._ended)
        self._stream.start()
        self.playing = True

    def _ended(self):
        self.playing = False

    def pause(self):
        self._stop_stream()
        self.playing = False

    def stop(self):
        self.pause()
        self.seek(0)

    def seek(self, seconds: float):
        with self._lock:
            if self._file is None:
                return
            fr = max(0, min(self.frames, int(seconds * self.rate)))
            self._file.seek(fr)
            self._pos = fr
            self.finished = False

    def _stop_stream(self):
        s, self._stream = self._stream, None
        if s is not None:
            try:
                s.stop()
                s.close()
            except Exception:  # noqa: BLE001
                pass

    def close(self):
        self._stop_stream()
        self.playing = False
        with self._lock:
            if self._file is not None:
                try:
                    self._file.close()
                except Exception:  # noqa: BLE001
                    pass
            self._file, self.path, self.frames, self._pos = None, "", 0, 0
