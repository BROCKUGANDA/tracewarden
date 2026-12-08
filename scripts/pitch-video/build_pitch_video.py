"""Build the ~75 s pitch cut described in docs/pitch-video/script.md.

Pipeline: edge-tts narration per sentence -> per-shot motion clips (Ken Burns
over the rendered SVG stills, real demo footage for the proof shot) -> concat
-> burned-in captions (ASS) + narration.

Every number and claim on screen comes from the repo's own assets: the SVGs
in docs/pitch-video/svg and the recorded product demo in
scripts/demo-video/out. The script never fabricates network data.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PITCH = ROOT / "docs" / "pitch-video"
SVG = PITCH / "svg"
PNG = PITCH / "png"
OUT = PITCH / "out"
CLIPS = PITCH / "clips"
DEMO = ROOT / "scripts" / "demo-video" / "out" / "tracewarden-demo.mp4"

FPS = 30
W, H = 1920, 1080
VOICE = "en-US-AndrewNeural"
RATE = "-2%"
MONO_FONT = "C:/Windows/Fonts/consola.ttf"


@dataclass
class Shot:
    sid: str
    clip: str
    asset: str
    lines: list[str]
    demo: bool = False
    extra_hold: float = 0.0
    trace_rows: bool = False
    # filled during the build
    start: float = 0.0
    duration: float = 0.0
    captions: list[tuple[float, float, str]] = field(default_factory=list)


SHOTS = [
    Shot(
        "m00", "clip-00-title", "title-card.png", [], extra_hold=0.0
    ),
    Shot(
        "m01", "clip-01-hook", "backplate-glow.png",
        ["An AI agent was denied access to a secrets file - then tried again, and succeeded.",
         "It read your database and shipped it out.",
         "Nothing stopped it."],
        trace_rows=True,
    ),
    Shot(
        "m02", "clip-02-problem", "diagram-problem.png",
        ["After an incident, teams get noisy logs -",
         "or an LLM that sounds confident and cites nothing.",
         "Neither survives an audit."],
    ),
    Shot(
        "m03", "clip-03-pipeline", "diagram-pipeline.png",
        ["TRACEWARDEN turns an agent's execution into a trace and puts it in front of a decentralized network of miners.",
         "Validators verify every cited event, score six weighted components, and set chain weights.",
         "Security teams get an auditable verdict in the dashboard."],
    ),
    Shot(
        "m04", "clip-04-scoring", "diagram-scoring.png",
        ["An open market of analyzers beats any single vendor model - if scoring can't be gamed.",
         "Fabrications lose on evidence.",
         "Overconfidence loses on calibration.",
         "Noise loses on false-positive rate.",
         "And weights are data, never hardcoded."],
    ),
    Shot(
        "m05", "clip-05-proof", "",
        ["Live today at tracewarden dot aiazimara dot com.",
         "Real chain client on Bittensor devnet: registered, staked, and weights submitted on chain - transaction 2045927-0006.",
         "Five competing miner personas, scored by the real validator, with fabrication flagged and noise penalized."],
        demo=True,
    ),
    Shot(
        "m06", "clip-06-close", "end-card.png",
        ["TRACEWARDEN. Evidence-first agent security, scored on an open subnet.",
         "Track 1 - Bittensor subnet.",
         "What is live, simulated or pending is in the disclosure."],
        extra_hold=1.2,
    ),
]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def ffprobe_duration(path: Path) -> float:
    out = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(path),
    ]).stdout
    return float(json.loads(out)["format"]["duration"])


def have_tools() -> None:
    missing = [t for t in ("ffmpeg", "ffprobe", "edge-tts") if not shutil.which(t)]
    if missing:
        sys.exit(f"missing required tools on PATH: {', '.join(missing)}")


def tts(text: str, dst_mp3: Path) -> None:
    run([
        "edge-tts", "--voice", VOICE, f"--rate={RATE}",
        "--text", text, "--write-media", str(dst_mp3),
    ])


def to_wav(src: Path, dst: Path, rate: int = 22050) -> None:
    run([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-ar", str(rate), "-ac", "1", "-c:a", "pcm_s16le", str(dst),
    ])


def silence_wav(dst: Path, seconds: float, rate: int = 22050) -> None:
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))


def concat_wavs(parts: list[Path], dst: Path) -> None:
    with wave.open(str(parts[0]), "rb") as first:
        params = first.getparams()
    with wave.open(str(dst), "wb") as out:
        out.setparams(params)
        for p in parts:
            with wave.open(str(p), "rb") as w:
                if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (
                        params.nchannels, params.sampwidth, params.framerate):
                    raise SystemExit(f"wav format mismatch: {p}")
                out.writeframes(w.readframes(w.getnframes()))


def split_caption(text: str, width: int = 58) -> str:
    words, lines, cur = text.split(), [], ""
    for word in words:
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return "\\N".join(lines[:2])


def ass_time(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def write_ass(captions: list[tuple[float, float, str]], dst: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Segoe UI,38,&H00F7F0E9,&H00F7F0E9,&H00100B08,&H88100B08,0,0,0,0,100,100,0.5,0,1,2.2,1.2,2,120,120,64,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows = []
    for start, end, text in captions:
        rows.append(
            f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{split_caption(text)}"
        )
    dst.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")


def zoom_filter(index: int, dur: float) -> str:
    frames = max(int(dur * FPS), 1)
    if index % 2 == 0:
        z = f"1+0.11*on/{frames}"
    else:
        z = f"1.11-0.11*on/{frames}"
    return (
        f"scale=2880:1620:flags=lanczos,"
        f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
        f"format=yuv420p"
    )


def trace_rows_filter() -> str:
    font = MONO_FONT.replace(":", "\\:")
    rows = [
        ("e004 shell.exec   denied", "#FF526B", 0.3),
        ("e005 shell.exec   success", "#FF8B62", 2.6),
        ("e006 db.query     ok", "#A7B4C8", 4.8),
        ("e007 http.post ext", "#FF8B62", 6.6),
        ("e008 email.send", "#FF8B62", 8.2),
        ("e009 tool.exec", "#F1BD59", 9.6),
    ]
    parts = []
    for i, (text, color, t0) in enumerate(rows):
        y = 420 + i * 52
        parts.append(
            f"drawtext=fontfile='{font}':text='{text}':fontcolor={color}:fontsize=34:"
            f"x=420:y={y}:enable='gte(t,{t0})':alpha='min(1,(t-{t0})/0.6)'"
        )
    return ",".join(parts)


def build_shot_video(shot: Shot, index: int, dst: Path, work: Path) -> None:
    dur = shot.duration
    if shot.demo:
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-stream_loop", "-1",
            "-ss", "14", "-t", f"{dur:.3f}", "-i", str(DEMO),
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                   f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
            "-an", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", str(dst),
        ]
        run(cmd)
        return
    img = PNG / shot.asset
    if not img.exists():
        sys.exit(f"missing rendered asset {img} - run apps/web/scripts/render-pitch-assets.mjs first")
    vf = zoom_filter(index, dur)
    if shot.trace_rows:
        vf = vf + "," + trace_rows_filter()
    run([
        "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS),
        "-t", f"{dur:.3f}", "-i", str(img),
        "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "18", str(dst),
    ])


def main() -> None:
    have_tools()
    OUT.mkdir(parents=True, exist_ok=True)
    CLIPS.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="pitch-"))
    try:
        rate = 22050
        sil_line = work / "sil-035.wav"
        sil_shot = work / "sil-070.wav"
        silence_wav(sil_line, 0.35, rate)
        silence_wav(sil_shot, 0.70, rate)

        audio_parts: list[Path] = []
        cursor = 0.0
        captions: list[tuple[float, float, str]] = []
        for shot in SHOTS:
            shot.start = cursor
            shot_parts: list[Path] = []
            for i, line in enumerate(shot.lines):
                mp3 = work / f"{shot.sid}-{i}.mp3"
                wav = work / f"{shot.sid}-{i}.wav"
                tts(line, mp3)
                to_wav(mp3, wav, rate)
                d = ffprobe_duration(wav)
                shot_parts.append(wav)
                captions.append((cursor, cursor + d, line))
                cursor += d
                if i < len(shot.lines) - 1:
                    shot_parts.append(sil_line)
                    cursor += 0.35
            if shot_parts:
                shot_parts.append(sil_shot)
                cursor += 0.70
            if shot.extra_hold:
                silence = work / f"{shot.sid}-hold.wav"
                silence_wav(silence, shot.extra_hold, rate)
                shot_parts.append(silence)
                cursor += shot.extra_hold
            if not shot_parts:
                hold = work / f"{shot.sid}-title.wav"
                silence_wav(hold, 1.5, rate)
                shot_parts.append(hold)
                cursor += 1.5
            shot.duration = cursor - shot.start
            shot_audio = work / f"{shot.sid}.wav"
            concat_wavs(shot_parts, shot_audio)
            audio_parts.append(shot_audio)

        narration = work / "narration.wav"
        concat_wavs(audio_parts, narration)
        total = cursor

        video_parts: list[Path] = []
        for i, shot in enumerate(SHOTS):
            seg = work / f"{shot.sid}.mp4"
            print(f"[pitch] shot {shot.sid} {shot.duration:5.1f}s")
            build_shot_video(shot, i, seg, work)
            video_parts.append(seg)
            shutil.copyfile(seg, CLIPS / f"{shot.clip}.mp4")

        concat_list = work / "concat.txt"
        concat_list.write_text(
            "".join(f"file '{p.as_posix()}'\n" for p in video_parts), encoding="utf-8"
        )
        joined = work / "joined.mp4"
        run([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat_list), "-c", "copy", str(joined),
        ])

        ass = work / "captions.ass"
        write_ass(captions, ass)
        ass_arg = ass.as_posix().replace(":", "\\:")
        final = OUT / "tracewarden-pitch.mp4"
        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(joined), "-i", str(narration),
            "-vf", f"ass='{ass_arg}'",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(final),
        ])
        print(f"[pitch] wrote {final} ({total:.1f}s)")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
