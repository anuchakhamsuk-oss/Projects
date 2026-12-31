"""FFmpeg rendering. Text is drawn by libass, which shapes Thai vowels and tone marks correctly."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import uuid
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import Config
from ..core.safety import safe_filename
from ..models import Asset

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
# (background, text, accent)
THEMES = {"ink": ("0D1316", "F2F5F3", "8FD3B6"), "paper": ("F3EFE6", "1C2320", "B4552D"),
          "indigo": ("1B1F3B", "F4F3FA", "F2B84B"), "clay": ("7A2E1D", "FFF6EC", "F6C667")}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _run(argv: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    return subprocess.run(argv, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, check=False, **flags)


@lru_cache(maxsize=4)
def capabilities(ffmpeg: str) -> dict:
    """Which encoder really works here, found by encoding, not by reading a list of names."""
    if not shutil.which(ffmpeg):
        return {"ffmpeg": False, "encoder": None, "gpu": False, "ass": False}
    filters = _run([ffmpeg, "-hide_banner", "-filters"]).stdout.decode("utf-8", "replace")
    for enc, gpu in (("h264_amf", True), ("libx264", False)):
        r = _run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=black:s=640x360:d=0.4:r=30", "-c:v", enc,
                  "-pix_fmt", "yuv420p", "-f", "null", "-"])
        if r.returncode == 0:
            return {"ffmpeg": True, "encoder": enc, "gpu": gpu, "ass": bool(re.search(r"\bass\b", filters))}
    return {"ffmpeg": True, "encoder": None, "gpu": False, "ass": bool(re.search(r"\bass\b", filters))}


def probe(config: Config, path: Path) -> dict:
    r = _run([config.ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
              "-of", "json", str(path)])
    if r.returncode != 0:
        raise ValueError(f"not a readable media file: {r.stderr.decode('utf-8', 'replace')[:200]}")
    d = json.loads(r.stdout)
    v = next((s for s in d.get("streams", []) if s["codec_type"] == "video"), {})
    dur = d.get("format", {}).get("duration")
    return {"seconds": float(dur) if dur else None, "width": v.get("width"), "height": v.get("height"),
            "has_audio": any(s["codec_type"] == "audio" for s in d.get("streams", []))}


# ---- text layout

@lru_cache(maxsize=1)
def _advances() -> dict[int, float]:
    """Real letter widths in em, read from the bundled font (tables head, hhea, hmtx and cmap format 4)."""
    d = (FONTS / "IBMPlexSansThai-SemiBold.ttf").read_bytes()
    table = {d[o:o + 4]: struct.unpack_from(">I", d, o + 8)[0] for o in range(12, 12 + 16 * struct.unpack_from(">H", d, 4)[0], 16)}
    em = struct.unpack_from(">H", d, table[b"head"] + 18)[0]
    count = struct.unpack_from(">H", d, table[b"hhea"] + 34)[0]
    cmap = table[b"cmap"]
    subs = [cmap + struct.unpack_from(">I", d, cmap + 8 + 8 * i)[0] for i in range(struct.unpack_from(">H", d, cmap + 2)[0])]
    t = next(o for o in subs if struct.unpack_from(">H", d, o)[0] == 4)
    n = struct.unpack_from(">H", d, t + 6)[0] // 2
    ends, starts, deltas = (struct.unpack_from(f">{n}H", d, t + o) for o in (14, 16 + 2 * n, 16 + 4 * n))
    offsets_at = t + 16 + 6 * n
    out = {}
    for i in range(n):
        offset = struct.unpack_from(">H", d, offsets_at + 2 * i)[0]
        for c in range(starts[i], min(ends[i], 0xFFFE) + 1):
            g = struct.unpack_from(">H", d, offsets_at + 2 * i + offset + 2 * (c - starts[i]))[0] if offset else c
            g = (g + deltas[i]) & 0xFFFF if g or not offset else 0
            out[c] = struct.unpack_from(">H", d, table[b"hmtx"] + 4 * min(g, count - 1))[0] / em
    return out


def _width(s: str) -> float:
    w = _advances()
    return sum(w.get(ord(c), 1.0) for c in s)


# Loan words the dictionary would cut into pieces.
LOANWORDS = {"แอฟฟิลิเอต", "แชทบอท", "แชตบอต", "คอมเมนต์", "ออโตเมชัน", "คอนเทนต์", "แพ็กเกจ", "บรอดแคสต์", "คอมมิชชัน", "ออเดอร์",
             "เดือนละ", "วันละ", "คนละ", "ปีละ", "ชิ้นละ", "คลิปละ"}


@lru_cache(maxsize=1)
def _thai_words():
    from pythainlp.corpus.common import thai_words
    from pythainlp.tokenize import word_tokenize
    from pythainlp.util import dict_trie

    trie = dict_trie(set(thai_words()) | LOANWORDS)
    return lambda t: word_tokenize(t, engine="newmm", custom_dict=trie)


def _tokens(text: str) -> list[tuple[str, float]]:
    """Words, each with the cost of starting a new line before it. A space is where the writer paused, so it is free."""
    out: list[tuple[str, float]] = []
    for phrase in text.split():
        words = _thai_words()(phrase) if re.search(r"[\u0e00-\u0e7f]", phrase) else [phrase]
        for i, x in enumerate(words):
            if i == 0:
                last = out[-1][0] if out else ""
                # keep "3 นาที", "LINE OA" and "เดิม ๆ" together
                tight = last[-1:].isdigit() or (last[-1:].isascii() and last[-1:].isalpha() and x[0].isascii())
                out.append((" " + x if out else x, 9.0 if x[0] in "ๆฯ" else 0.6 if tight else 0.0))
            elif x[0] in "ๆฯ!?.,)%" or "\u0e30" <= x[0] <= "\u0e3a" or "\u0e47" <= x[0] <= "\u0e4e":
                out[-1] = (out[-1][0] + x, out[-1][1])
            else:
                out.append((x, 0.35))
    return out


def _cut(word: str, max_em: float) -> list[str]:
    """One run longer than a line, such as a web address: cut it, never before a Thai mark."""
    parts = []
    while _width(word) > max_em:
        cut = len(word)
        while cut > 1 and (_width(word[:cut]) > max_em or not re.match(r"[ก-ฮเแโใไ0-9A-Za-z]", word[cut:cut + 1] or "ก")):
            cut -= 1
        parts.append(word[:cut])
        word = word[cut:]
    return [*parts, word]


def wrap(text: str, max_em: float) -> list[str]:
    """Balanced lines that break at the writer's spaces, else between words, and never wider than max_em."""
    toks = [(x, c if i == 0 else 1.0) for t, c in _tokens(text) for i, x in enumerate(_cut(t, max_em))]
    best: list[tuple[float, int]] = [(0.0, 0)]  # cost of the text up to here, and where its last line starts
    for end in range(1, len(toks) + 1):
        options, line = [], ""
        for start in range(end - 1, -1, -1):
            line = toks[start][0] + line
            wide = _width(line.strip())
            if wide > max_em and start < end - 1:
                break
            slack = (1 - min(1, wide / max_em)) ** 2 * (0.5 if end == len(toks) else 1)
            # Joining the tail of one phrase to the head of the next reads worse than one more line.
            split = (start and toks[start][1] > 0) or (end < len(toks) and toks[end][1] > 0)
            mixed = 0.9 if split and any(c == 0 for _, c in toks[start + 1:end]) else 0
            options.append((best[start][0] + 0.35 + slack + mixed + (toks[start][1] if start else 0), start))
        best.append(min(options))
    lines, end = [], len(toks)
    while end:
        start = best[end][1]
        lines.append("".join(x for x, _ in toks[start:end]).strip())
        end = start
    return lines[::-1]


def _ts(t: float) -> str:
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _color(rgb: str) -> str:
    return f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}"


def _esc(s: str) -> str:
    return s.replace("\\", "＼").replace("{", "(").replace("}", ")").replace("\n", " ")


# The family name stored in the bundled file. A name that does not match makes libass fall back to a system font.
SEMIBOLD = "IBM Plex Sans Thai SmBld"
# ASS font sizes measure ascent + descent, which is 1.65 em in this family. Layout below works in em.
ASS_EM = 1.65
THAI_COUNT = ("", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า", "สิบ")


def build_ass(sections: list[dict], aspect: str, theme: str, brand: str = "") -> str:
    w, h = SIZES[aspect]
    _, fg, accent = THEMES[theme]
    tall = h > w
    big, body, small = (int(min(w, h) * x) for x in ((0.125, 0.098, 0.04) if tall else (0.088, 0.066, 0.034)))
    margin = int(w * 0.09)
    total = sum(s["seconds"] for s in sections)
    out = [f"[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n",
           "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
           "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding"]
    for name, font, size, col, bold, align, mv in (
            ("Hook", SEMIBOLD, big, fg, 0, 4, 0), ("Body", SEMIBOLD, body, fg, 0, 4, 0),
            ("Num", SEMIBOLD, int(big * 1.7), accent, 0, 4, 0),
            # At the top: the apps cover the bottom of the screen with their own buttons and caption.
            ("Brand", "IBM Plex Sans Thai", small, accent, 0, 7, int(h * 0.08))):
        out.append(f"Style: {name},{font},{round(size * ASS_EM)},{_color(col)},{_color(accent)},&H00000000,&H00000000,{bold},0,0,0,100,100,0,0,1,0,0,"
                   f"{align},{margin},{margin},{mv},1")
    out.append("\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text")

    def ev(a, b, style, text):
        out.append(f"Dialogue: 0,{_ts(a)},{_ts(b)},{style},,0,0,0,,{text}")

    t, n = 0.0, 0
    for s in sections:
        end, kind = t + s["seconds"], s["kind"]
        size, style = (big, "Hook") if kind in ("hook", "cta") else (body, "Body")
        text = _esc(s["text"])
        if kind in ("point", "step"):  # the large numeral already says which one this is
            text = re.sub(rf"^((ข้อ|ขั้นที่|Number|Step) {n + 1}|{THAI_COUNT[n + 1] if n + 1 < len(THAI_COUNT) else 'ข้อ'}):? ", "", text)
        while len(lines := wrap(text, (w - 2 * margin) / size)) * size * 1.42 > h * 0.42 and size > body // 2:
            size = int(size * 0.92)  # long text gets smaller instead of running off the screen
        lh, y = int(size * 1.42), int(h * 0.46)
        top = y - lh * len(lines) // 2
        if kind == "hook":
            ev(t, end, "Num", f"{{\\an7\\pos({margin},{top - int(big * 0.55)})\\fad(160,120)\\p1}}m 0 0 l {big * 2} 0 l {big * 2} {big // 9} l 0 {big // 9}")
        if kind in ("point", "step"):
            n += 1
            ev(t, end, "Num", f"{{\\an7\\pos({margin},{max(int(h * 0.08), top - int(big * 2.5))})\\fad(160,120)}}{n}")
        for i, line in enumerate(lines):
            ly, d = top + i * lh, 60 * i
            ev(t, end, style, f"{{\\fs{round(size * ASS_EM)}\\an7\\move({margin},{ly + 26},{margin},{ly},{d},{d + 260})\\fad({180 + d},120)}}{line}")
        t = end
    if brand:
        ev(0, total, "Brand", _esc(brand))
    return "\n".join(out) + "\n"


def _filter_path(p: Path) -> str:
    """Escape for the filtergraph parser (twice): drive colons on Windows matter here."""
    return str(p).replace("\\", "/").replace(":", "\\\\:").replace("'", "\\\\\\'").replace("[", "\\[").replace("]", "\\]")


def video_args(config: Config, sections, aspect, theme, workdir: Path, out: Path, *, brand="", voice: Path | None = None,
               background: Path | None = None) -> list[str]:
    cap = capabilities(config.ffmpeg)
    if not cap["ffmpeg"] or not cap["encoder"] or not cap["ass"]:
        raise RuntimeError("FFmpeg with libass and an H.264 encoder is required (see the installation guide)")
    w, h = SIZES[aspect]
    total = sum(s["seconds"] for s in sections)
    bg, _, accent = THEMES[theme]
    ass = workdir / "text.ass"
    ass.write_text(build_ass(sections, aspect, theme, brand), encoding="utf-8")
    argv = [config.ffmpeg, "-hide_banner", "-y", "-loglevel", "error"]
    if background and background.suffix.lower() in IMAGE_EXT:
        argv += ["-loop", "1", "-framerate", "30", "-t", f"{total}", "-i", str(background)]
    elif background:
        argv += ["-stream_loop", "-1", "-t", f"{total}", "-i", str(background)]
    else:
        argv += ["-f", "lavfi", "-i", f"color=0x{bg}:s={w}x{h}:r=30:d={total}"]
    argv += ["-i", str(voice)] if voice else ["-f", "lavfi", "-t", f"{total}", "-i", "anullsrc=r=48000:cl=stereo"]
    base = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,setsar=1"
    if background:
        base += f",drawbox=c=0x{bg}@0.62:t=fill"
    bar = max(6, h // 220)
    graph = (f"{base}[b];color=0x{accent}:s={w}x{bar}:r=30:d={total}[bar];"
             f"[b][bar]overlay=x='-w+w*t/{total}':y=H-h:shortest=1,ass=filename={_filter_path(ass)}:fontsdir={_filter_path(FONTS)},"
             f"format=yuv420p[v];[1:a]apad,loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[a]")
    if not voice:
        graph = graph.replace("apad,loudnorm=I=-15:TP=-1.5:LRA=11,", "")
    enc = ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "21", "-qp_p", "23"] if cap["gpu"] else \
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-threads", "0"]
    return argv + ["-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{total}", *enc,
                   "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]


def thumbnail_args(config: Config, title: str, aspect: str, theme: str, workdir: Path, out: Path, brand="") -> list[str]:
    w, h = SIZES[aspect]
    ass = workdir / "thumb.ass"
    ass.write_text(build_ass([{"kind": "hook", "text": title, "seconds": 10}], aspect, theme, brand), encoding="utf-8")
    bg, _, accent = THEMES[theme]
    vf = (f"drawbox=x=0:y=0:w={max(12, w // 60)}:h=ih:c=0x{accent}:t=fill,"
          f"ass=filename={_filter_path(ass)}:fontsdir={_filter_path(FONTS)}")
    return [config.ffmpeg, "-hide_banner", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=0x{bg}:s={w}x{h}:r=1:d=4",
            "-vf", vf, "-ss", "2", "-frames:v", "1", "-update", "1", str(out)]


SAPI = r"""
$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$v=$s.GetInstalledVoices()|?{$_.Enabled -and $_.VoiceInfo.Culture.Name -like ($args[2]+'*')}|select -First 1
if(-not $v){exit 3}
$s.SelectVoice($v.VoiceInfo.Name); $s.SetOutputToWaveFile($args[1])
$s.Speak([IO.File]::ReadAllText($args[0],[Text.Encoding]::UTF8)); $s.Dispose()
"""


def speak(text: str, language: str, workdir: Path) -> Path | None:
    """Offline Windows voice, if one for this language is installed. Elsewhere: None (captions only)."""
    if sys.platform != "win32":
        return None
    src, out, ps = workdir / "voice.txt", workdir / "voice.wav", workdir / "speak.ps1"
    src.write_text(text, encoding="utf-8")
    ps.write_text(SAPI, encoding="ascii")
    r = _run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps), str(src), str(out), language], 300)
    if r.returncode == 3:
        return None
    if r.returncode != 0:
        raise RuntimeError(f"voice synthesis failed: {r.stderr.decode('utf-8', 'replace')[:300]}")
    return out


# ---- asset library

def kind_of(name: str) -> str:
    ext = Path(name).suffix.lower()
    return "video" if ext in VIDEO_EXT else "audio" if ext in AUDIO_EXT else "image" if ext in IMAGE_EXT else "file"


def ingest(s: Session, config: Config, src: Path, *, filename: str, origin: str, rights: bool, note: str = "",
           move: bool = True) -> Asset:
    name, kind = safe_filename(filename), kind_of(filename)
    info = probe(config, src) if kind in ("video", "audio", "image") else {}
    h = hashlib.sha256()
    with open(src, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    rel = f"{kind}/{uuid.uuid4().hex[:12]}{Path(name).suffix.lower()}"
    dst = config.media_dir / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    (shutil.move if move else shutil.copy2)(str(src), str(dst))
    a = Asset(kind=kind, path=rel, filename=name, sha256=h.hexdigest(), bytes=dst.stat().st_size, origin=origin,
              seconds=info.get("seconds"), width=info.get("width"), height=info.get("height"),
              rights_confirmed=rights, rights_note=note[:300])
    s.add(a)
    s.flush()
    return a
