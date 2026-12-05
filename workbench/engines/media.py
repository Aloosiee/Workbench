from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from .common import Cancelled, Ctx, find_executable, stem, unique_dir, unique_path

VIDEO_EXTS = [".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv", ".flv", ".gif", ".mpg", ".mpeg", ".3gp", ".ts"]
AUDIO_EXTS = [".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".aiff"]
MEDIA_EXTS = VIDEO_EXTS + AUDIO_EXTS
EVEN = "scale=trunc(iw/2)*2:trunc(ih/2)*2"

_FFMPEG = None


def ffmpeg_path():
    global _FFMPEG
    if _FFMPEG:
        return _FFMPEG
    try:
        import imageio_ffmpeg

        _FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        _FFMPEG = find_executable(["ffmpeg"], [r"C:\ffmpeg\bin", r"C:\Program Files\ffmpeg\bin"])
    if not _FFMPEG:
        raise ValueError("ffmpeg wasn't found. Run: pip install imageio-ffmpeg")
    return _FFMPEG


def _flags():
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def parse_time(s, default=None):
    s = str(s or "").strip()
    if not s:
        return default
    parts = s.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        raise ValueError(f"Can't read time '{s}'. Use seconds or mm:ss or hh:mm:ss")
    secs = 0.0
    for n in nums:
        secs = secs * 60 + n
    return secs


def fmt_time(t):
    t = max(0.0, float(t))
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def probe(path):
    r = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace", creationflags=_flags())
    err = r.stderr
    info = {"duration": 0.0, "video": None, "audio": None, "width": 0, "height": 0, "fps": 0.0}
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    v = re.search(r"Stream #.*?Video:\s*([^\n]+)", err)
    if v and "attached pic" not in v.group(1):
        info["video"] = v.group(1).strip()
        wh = re.search(r"\b(\d{2,5})x(\d{2,5})\b", v.group(1))
        if wh:
            info["width"], info["height"] = int(wh.group(1)), int(wh.group(2))
        fps = re.search(r"([\d.]+)\s*fps", v.group(1))
        if fps:
            info["fps"] = float(fps.group(1))
    a = re.search(r"Stream #.*?Audio:\s*([^\n]+)", err)
    if a:
        info["audio"] = a.group(1).strip()
    if "Invalid data found" in err or (not info["video"] and not info["audio"]):
        raise ValueError(f"{Path(path).name} isn't a media file ffmpeg can read")
    return info


def run(args, out, ctx: Ctx, duration=0.0):
    cmd = [ffmpeg_path(), "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *args, out]
    with tempfile.TemporaryFile() as errf:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf, text=True, creationflags=_flags())
        try:
            for line in proc.stdout:
                if ctx.cancelled:
                    proc.kill()
                    proc.wait()
                    if os.path.exists(out):
                        os.remove(out)
                    raise Cancelled()
                if line.startswith("out_time_us=") and duration > 0:
                    try:
                        t = int(line.split("=", 1)[1]) / 1e6
                        ctx.progress(min(1000, int(t / duration * 1000)), 1000)
                    except ValueError:
                        pass
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
        if proc.returncode != 0:
            errf.seek(0)
            tail = errf.read().decode("utf-8", "replace").strip().splitlines()[-4:]
            if os.path.exists(out):
                os.remove(out)
            raise ValueError("ffmpeg failed: " + " | ".join(tail))
    ctx.progress(1000, 1000)
    return out


def _each(files, ctx, fn):
    results = []
    for i, f in enumerate(files):
        ctx.check()
        ctx.log(f"[{i + 1}/{len(files)}] {Path(f).name}")
        out = fn(f)
        results.extend(out if isinstance(out, list) else [out])
    return results


def _is_audio_only(info):
    return not info["video"]


def trim(files, out_dir, ctx: Ctx, start="0", end="", precise=False):
    def one(f):
        info = probe(f)
        a = parse_time(start, 0.0)
        b = parse_time(end, info["duration"]) or info["duration"]
        if b <= a:
            raise ValueError("End time must be after start time")
        ext = Path(f).suffix
        out = unique_path(out_dir, f"{stem(f)}_trim", ext)
        if precise:
            codec = _codec_for(ext, info)
            args = ["-ss", fmt_time(a), "-i", f, "-t", fmt_time(b - a), *codec]
        else:
            args = ["-ss", fmt_time(a), "-i", f, "-t", fmt_time(b - a), "-c", "copy", "-avoid_negative_ts", "make_zero"]
        return run(args, out, ctx, b - a)

    return _each(files, ctx, one)


def _codec_for(ext, info):
    ext = ext.lower()
    if _is_audio_only(info) or ext in [e for e in [".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"]]:
        return AUDIO_CODECS.get(ext, ["-c:a", "aac", "-b:a", "192k"])
    if ext == ".webm":
        return ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1", "-crf", "32", "-b:v", "0", "-c:a", "libopus", "-b:a", "128k"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k"]


AUDIO_CODECS = {
    ".mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", "2"],
    ".wav": ["-vn", "-c:a", "pcm_s16le"],
    ".m4a": ["-vn", "-c:a", "aac", "-b:a", "192k"],
    ".aac": ["-vn", "-c:a", "aac", "-b:a", "192k"],
    ".flac": ["-vn", "-c:a", "flac"],
    ".ogg": ["-vn", "-c:a", "libopus", "-b:a", "128k"],
    ".opus": ["-vn", "-c:a", "libopus", "-b:a", "128k"],
}

CRF = {"High quality": 23, "Balanced": 28, "Small file": 32}


def compress(files, out_dir, ctx: Ctx, quality="Balanced", max_height="Original", audio_kbps=128):
    def one(f):
        info = probe(f)
        if _is_audio_only(info):
            raise ValueError(f"{Path(f).name} has no video. Use Convert media to re-encode audio.")
        vf = EVEN
        if max_height != "Original":
            h = int(str(max_height).rstrip("p"))
            vf = f"scale=-2:'min({h},ih)'"
        out = unique_path(out_dir, f"{stem(f)}_compressed", ".mp4")
        args = ["-i", f, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", str(CRF.get(quality, 28)), "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", "-b:a", f"{int(audio_kbps)}k"]
        before = os.path.getsize(f)
        run(args, out, ctx, info["duration"])
        after = os.path.getsize(out)
        from .common import human_size

        ctx.log(f"{Path(f).name}: {human_size(before)} → {human_size(after)}")
        return out

    return _each(files, ctx, one)


def convert(files, out_dir, ctx: Ctx, fmt="mp4"):
    ext = "." + fmt.lower().lstrip(".")

    def one(f):
        info = probe(f)
        out = unique_path(out_dir, stem(f), ext)
        if ext in AUDIO_CODECS:
            if not info["audio"]:
                raise ValueError(f"{Path(f).name} has no audio track")
            args = ["-i", f, *AUDIO_CODECS[ext]]
        else:
            if _is_audio_only(info):
                raise ValueError(f"{Path(f).name} is audio only; pick an audio format")
            args = ["-i", f, "-vf", EVEN, *_codec_for(ext, info)]
            if ext in (".mp4", ".mov", ".m4v"):
                args += ["-movflags", "+faststart"]
        return run(args, out, ctx, info["duration"])

    return _each(files, ctx, one)


def extract_audio(files, out_dir, ctx: Ctx, fmt="mp3"):
    return convert(files, out_dir, ctx, fmt)


def to_gif(files, out_dir, ctx: Ctx, start="0", duration="5", fps=12, width=480):
    def one(f):
        info = probe(f)
        a = parse_time(start, 0.0)
        d = parse_time(duration, info["duration"] - a) or (info["duration"] - a)
        out = unique_path(out_dir, stem(f), ".gif")
        flt = f"fps={int(fps)},scale={int(width)}:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
        return run(["-ss", fmt_time(a), "-t", fmt_time(d), "-i", f, "-filter_complex", flt, "-loop", "0"], out, ctx, d)

    return _each(files, ctx, one)


def frames(files, out_dir, ctx: Ctx, mode="Every N seconds", value=1.0, fmt="jpg"):
    def one(f):
        info = probe(f)
        if _is_audio_only(info):
            raise ValueError(f"{Path(f).name} has no video")
        dur = max(info["duration"], 0.001)
        rate = 1.0 / max(float(value), 0.01) if mode == "Every N seconds" else max(int(value), 1) / dur
        folder = unique_dir(out_dir, f"{stem(f)}_frames")
        pattern = str(folder / f"frame_%04d.{fmt}")
        args = ["-i", f, "-vf", f"fps={rate:.6f}"]
        if fmt == "jpg":
            args += ["-q:v", "2"]
        run(args, pattern, ctx, dur)
        return sorted(str(p) for p in folder.iterdir())

    return _each(files, ctx, one)


def _audio_filter(files, out_dir, ctx, suffix, build_filter):
    def one(f):
        info = probe(f)
        if not info["audio"]:
            raise ValueError(f"{Path(f).name} has no audio track")
        ext = Path(f).suffix.lower()
        out = unique_path(out_dir, f"{stem(f)}_{suffix}", ext)
        af = build_filter(info)
        if info["video"]:
            args = ["-i", f, "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k"]
        else:
            args = ["-i", f, "-af", af, *[a for a in AUDIO_CODECS.get(ext, ["-c:a", "aac", "-b:a", "192k"]) if a != "-vn"]]
        return run(args, out, ctx, info["duration"])

    return _each(files, ctx, one)


def volume(files, out_dir, ctx: Ctx, gain_db=3.0, normalize=False):
    if normalize:
        return _audio_filter(files, out_dir, ctx, "normalized", lambda i: "loudnorm=I=-16:TP=-1.5:LRA=11")
    return _audio_filter(files, out_dir, ctx, "volume", lambda i: f"volume={float(gain_db)}dB")


def fade(files, out_dir, ctx: Ctx, fade_in=2.0, fade_out=2.0):
    def build(info):
        parts = []
        if float(fade_in) > 0:
            parts.append(f"afade=t=in:st=0:d={float(fade_in)}")
        if float(fade_out) > 0:
            parts.append(f"afade=t=out:st={max(0.0, info['duration'] - float(fade_out)):.3f}:d={float(fade_out)}")
        return ",".join(parts) or "anull"

    return _audio_filter(files, out_dir, ctx, "fade", build)


def mute(files, out_dir, ctx: Ctx):
    def one(f):
        info = probe(f)
        if not info["video"]:
            raise ValueError(f"{Path(f).name} has no video")
        out = unique_path(out_dir, f"{stem(f)}_muted", Path(f).suffix)
        return run(["-i", f, "-c:v", "copy", "-an"], out, ctx, info["duration"])

    return _each(files, ctx, one)
