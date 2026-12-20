"""Build the narrated demo video (submission/demo.mp4) following the official submission-kit.

    python scripts/make_demo_video.py

* Narration: ``submission/narration.json`` (one sentence = one subtitle line,
  single "-합니다" register). Audio is synthesized per scene to
  ``submission/audio/<scene>.mp3`` with the ``speech`` command when missing.
* Screens: the real screens in ``docs/shots/*.jpg`` (rendered from the actual CLI
  output and run artifacts by ``scripts/make_screens.py``).
* Each sentence shows its own screen; an amber laser outline and pointer dot mark
  the area the narration is talking about. A persistent badge says what was
  replayed ("실행 기록 재생 · 로컬 정책 모델").
* Output: 1152 x 648, 8 fps, H.264 + AAC mono, under 3 minutes and under 2 MB.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
NARRATION = ROOT / "submission" / "narration.json"
OUT = ROOT / "submission" / "demo.mp4"
SHOTS = ROOT / "docs" / "shots"

W, H = 1152, 648
FPS = 8
TAIL = 0.35           # silence after each scene (well under one second)
MAX_SILENCE = 0.55    # any internal pause longer than this is shortened
SILENCE_RATE = 24000
SIZE_LIMIT = 1_950_000
DURATION_LIMIT = 180.0

FONT_BOLD = "/workspace/.local/share/fonts/Pretendard-Bold.otf"
FONT_SEMI = "/workspace/.local/share/fonts/Pretendard-SemiBold.otf"
FONT_REG = "/workspace/.local/share/fonts/Pretendard-Regular.otf"

INC = (251, 191, 36)
WHITE = (248, 250, 252)
BAND = (7, 12, 22)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ensure_audio(scene: dict, voice: str) -> Path:
    path = ROOT / scene["audio"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return path
    speech = shutil.which("speech") or "/opt/pickle-cli/speech"
    if not Path(speech).exists():
        raise SystemExit(f"speech command not found; cannot synthesize {path.name}")
    tmp = ROOT / ".tts_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    text_file = tmp / f"{scene['id']}.txt"
    text_file.write_text(" ".join(scene["sentences"]), encoding="utf-8")
    proc = run([speech, "--file", str(text_file), "--voice", voice, "--out", str(path)], timeout=300)
    shutil.rmtree(tmp, ignore_errors=True)
    if not path.exists():
        raise SystemExit(f"TTS failed for {scene['id']}: {proc.stdout} {proc.stderr}")
    return path


def process_audio(mp3: Path, out_wav: Path, sr: int = SILENCE_RATE, max_internal: float = MAX_SILENCE, edge: float = 0.12) -> Path:
    """Trim edge silence to 0.12 s and shorten any internal pause longer than 0.55 s.

    The submission-kit asks for no silent stretch longer than about a second;
    the TTS voice leaves pauses of 1.0-1.4 s between some sentences, so they are
    shortened here before the subtitles are timed on the processed audio.
    """
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(mp3), "-ar", str(sr), "-ac", "1", "-f", "s16le", "-"],
        capture_output=True,
    ).stdout
    samples = np.frombuffer(raw, dtype=np.int16)
    frame = int(sr * 0.01)
    frames = len(samples) // frame
    if frames == 0:
        raise SystemExit(f"empty audio: {mp3}")
    block = samples[: frames * frame].astype(np.float32).reshape(frames, frame)
    rms = np.sqrt((block ** 2).mean(axis=1))
    silent = rms < 32768 * (10 ** (-45 / 20))
    keep = np.ones(len(samples), dtype=bool)
    i = 0
    while i < frames:
        if not silent[i]:
            i += 1
            continue
        j = i
        while j < frames and silent[j]:
            j += 1
        start, end = i * frame, min(len(samples), j * frame)
        dur = (end - start) / sr
        touches_start = i == 0
        touches_end = j >= frames - 1
        cap = edge if (touches_start or touches_end) else max_internal
        if dur > cap:
            keep_len = int(cap * sr)
            if touches_start:
                keep[start + keep_len:end] = False
            elif touches_end:
                keep[start:max(start, end - keep_len)] = False
            else:
                half = keep_len // 2
                keep[start + half:max(start + half, end - half)] = False
        i = j
    out = samples[keep]
    with wave.open(str(out_wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(out.tobytes())
    return out_wav


def probe_duration(path: Path) -> float:
    proc = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ])
    return float(proc.stdout.strip())


def sentence_windows(scene: dict, audio_path: Path, duration: float) -> list[tuple[float, float]]:
    """Start/end of each narration sentence inside the scene audio."""
    sentences = scene["sentences"]
    n = len(sentences)
    if n == 1:
        return [(0.0, duration + TAIL)]
    weights = [max(4, len(s)) for s in sentences]
    total = sum(weights)
    targets, acc = [], 0
    for w in weights[:-1]:
        acc += w
        targets.append(duration * acc / total)

    # Snap each proportional boundary to the nearest short pause the TTS left.
    proc = run(["ffmpeg", "-hide_banner", "-i", str(audio_path), "-af", "silencedetect=noise=-35dB:d=0.12", "-f", "null", "-"])
    silences = []
    start = None
    for line in proc.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            end = float(m.group(1))
            silences.append(((start + end) / 2, end - start))
            start = None
    cuts = []
    for target in targets:
        best = None
        if silences:
            best = min(silences, key=lambda s: abs(s[0] - target))
            if abs(best[0] - target) > 1.4:
                best = None
        cuts.append(best[0] if best else target)
    cuts = sorted(cuts)
    # keep cuts strictly inside the audio
    cuts = [min(max(0.2, c), duration - 0.15) for c in cuts]
    starts = [0.0] + cuts
    ends = cuts + [duration + TAIL]
    return list(zip(starts, ends))


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split(" ")
    lines, line = [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def rounded_pill(draw: ImageDraw.ImageDraw, xy, text, font, fill_bg=(15, 23, 42, 205), outline=(51, 65, 85, 255), color=(226, 232, 240, 255)):
    x, y = xy
    w = int(draw.textlength(text, font=font)) + 22
    h = 28
    draw.rounded_rectangle([x - w, y, x, y + h], radius=14, fill=fill_bg, outline=outline, width=1)
    draw.text((x - w + 11, y + 5), text, font=font, fill=color)
    return w


class Renderer:
    def __init__(self, narration: dict):
        self.narration = narration
        self.badge_font = ImageFont.truetype(FONT_SEMI, 13)
        self.sub_font = ImageFont.truetype(FONT_BOLD, 23)
        self.base_cache: dict[str, Image.Image] = {}
        self.timeline: list[dict] = []
        self.t = 0.0
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="sw-video-"))
        for scene in narration["scenes"]:
            audio = ensure_audio(scene, narration["voice"])
            processed = process_audio(audio, self.tmp_dir / f"{scene['id']}.wav")
            dur = probe_duration(processed)
            windows = sentence_windows(scene, processed, dur)
            scene_dur = dur + TAIL
            self.timeline.append({"scene": scene, "audio": processed, "dur": dur, "windows": windows, "start": self.t, "end": self.t + scene_dur})
            self.t += scene_dur
        self.total = self.t

    def base(self, name: str) -> Image.Image:
        if name not in self.base_cache:
            img = Image.open(SHOTS / f"{name}.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
            self.base_cache[name] = img
        return self.base_cache[name]

    def draw_frame(self, t: float) -> bytes:
        entry = next(e for e in self.timeline if e["start"] <= t < e["end"] or e is self.timeline[-1])
        scene = entry["scene"]
        local = t - entry["start"]
        windows = entry["windows"]
        idx = len(windows) - 1
        for i, (s, e) in enumerate(windows):
            if s <= local < e:
                idx = i
                break
        shot_name = scene["shots"][min(idx, len(scene["shots"]) - 1)]
        frame = self.base(shot_name).copy()

        # fade in / out at scene edges (cheap black blend)
        fade = 1.0
        if local < 0.25:
            fade = local / 0.25
        elif entry["end"] - t < 0.25:
            fade = max(0.0, (entry["end"] - t) / 0.25)

        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        # laser outline + pointer dot for the current sentence
        box = scene["lasers"][min(idx, len(scene["lasers"]) - 1)]
        if box:
            bx, by, bw, bh = (box[0] * W, box[1] * H, box[2] * W, box[3] * H)
            seg_start = windows[idx][0]
            seg_end = min(windows[idx][1], entry["dur"])
            prog = max(0.0, min(1.0, (local - seg_start) / max(0.4, seg_end - seg_start)))
            pulse = 150 + int(70 * math.sin(prog * math.pi * 4))
            draw.rounded_rectangle([bx - 5, by - 5, bx + bw + 5, by + bh + 5], radius=12, outline=(251, 191, 36, 70), width=7)
            draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=9, outline=INC + (255,), width=3)
            dot_x = bx + bw * (0.12 + 0.76 * prog)
            dot_y = by - 4
            draw.ellipse([dot_x - 11, dot_y - 11, dot_x + 11, dot_y + 11], fill=(251, 191, 36, 70))
            draw.ellipse([dot_x - 6, dot_y - 6, dot_x + 6, dot_y + 6], fill=(255, 255, 255, 255))

        # persistent honesty badge (top right)
        rounded_pill(draw, (W - 16, 12), self.narration["badge"], self.badge_font)

        # subtitle band: the narration sentence itself
        sentence = scene["sentences"][min(idx, len(scene["sentences"]) - 1)]
        lines = wrap_text(draw, sentence, self.sub_font, W - 150)
        band_h = 74 + (len(lines) - 1) * 34
        band_top = H - band_h
        draw.rectangle([0, band_top, W, H], fill=BAND + (238,))
        draw.line([0, band_top, W, band_top], fill=(51, 65, 85, 255), width=1)
        y = band_top + 18 - (len(lines) - 1) * 4
        for line in lines:
            tw = draw.textlength(line, font=self.sub_font)
            draw.text(((W - tw) / 2, y), line, font=self.sub_font, fill=WHITE + (255,))
            y += 34

        # thin timeline progress bar
        bar_w = int(W * (t / self.total))
        draw.rectangle([0, H - 3, bar_w, H], fill=(129, 140, 248, 220))

        frame = Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")
        if fade < 1.0:
            frame = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), frame, fade)
        return frame.tobytes()

    def build_audio(self, out_wav: Path) -> None:
        pcm = bytearray()
        for entry in self.timeline:
            with wave.open(str(entry["audio"]), "rb") as handle:
                assert handle.getframerate() == SILENCE_RATE and handle.getnchannels() == 1 and handle.getsampwidth() == 2
                pcm.extend(handle.readframes(handle.getnframes()))
            pcm.extend(b"\x00\x00" * int(SILENCE_RATE * TAIL))
        with wave.open(str(out_wav), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(SILENCE_RATE)
            handle.writeframes(bytes(pcm))

    def encode(self, audio_wav: Path, crf: int, out_path: Path) -> None:
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
            "-i", str(audio_wav),
            "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "48k", "-ac", "1", "-ar", str(SILENCE_RATE),
            "-movflags", "+faststart", "-shortest", str(out_path),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        frames = int(round(self.total * FPS))
        for i in range(frames):
            proc.stdin.write(self.draw_frame(i / FPS))
        proc.stdin.close()
        if proc.wait() != 0:
            raise SystemExit("ffmpeg encode failed")

    def run(self) -> None:
        print(f"narration: {self.total:.1f}s · {len(self.timeline)} scenes")
        if self.total > DURATION_LIMIT - 5:
            print(f"WARNING duration {self.total:.1f}s is close to the {DURATION_LIMIT:.0f}s limit")
        tmp = self.tmp_dir
        wav = tmp / "audio.wav"
        self.build_audio(wav)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        for crf in (27, 29, 31, 33, 35):
            self.encode(wav, crf, OUT)
            size = OUT.stat().st_size
            print(f"crf {crf}: {size:,} bytes")
            if size <= SIZE_LIMIT:
                break
        shutil.rmtree(tmp, ignore_errors=True)
        dur = probe_duration(OUT)
        info = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(OUT)])
        print(f"video: {OUT.relative_to(ROOT)} — {dur:.1f}s · {OUT.stat().st_size:,} bytes · streams: {info.stdout.split()}")


def main() -> None:
    narration = json.loads(NARRATION.read_text(encoding="utf-8"))
    Renderer(narration).run()


if __name__ == "__main__":
    main()
