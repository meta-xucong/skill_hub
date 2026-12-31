"""Create a checked local transport copy. Never send media or change an order here."""
import hashlib
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import wave

from local_media import main_stream, run, streams
from project import insist, media, rev, save, sha

RATE = 24000


def track_for(path):
    track = main_stream(streams(path), "audio")
    insist(track, "缺主音轨，停止试听")
    return track


def audio_args(path, index):
    return ["-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
            "-i", path, "-map", f"0:{index}", "-vn", "-sn", "-dn",
            "-map_metadata", "-1", "-map_chapters", "-1"]


def source_info(root, path, digest=None):
    return dict(source=path.resolve().relative_to(root.resolve()).as_posix(),
                sha256=digest or sha(path))


def _render(src, index, wav, raw):
    args = [*audio_args(src, index), "-ac", 1, "-ar", RATE, "-c:a", "pcm_s16le", "-n"]
    if not raw:
        # A seekable file lets the muxer patch the RIFF length. Omit encoder tags.
        run("ffmpeg", *args, "-fflags", "+bitexact", wav)
        return
    # Always start from the original. Only headerless PCM crosses this boundary.
    pcm = wav.with_suffix(".s16le")
    run("ffmpeg", *args, "-f", "s16le", pcm)
    with pcm.open("rb") as samples, wave.open(str(wav), "wb") as dest:
        dest.setparams((1, 2, RATE, 0, "NONE", ""))
        while block := samples.read(65536):
            dest.writeframesraw(block)


def validate(wav, duration=None):
    """Check the entire attachment, including chunk lengths and decoded content."""
    size = wav.stat().st_size
    n = size - 44
    insist(0 < n <= 0xffffffff - 36 and n % 2 == 0, "试听 WAV 为空或长度异常")
    digest = hashlib.sha256()
    with wav.open("rb") as f:
        header = struct.pack("<4sI8sIHHIIHH4sI", b"RIFF", size-8, b"WAVEfmt ", 16,
                             1, 1, RATE, RATE*2, 2, 16, b"data", n)
        insist(f.read(44) == header, "试听 WAV 头、格式或数据长度不符")
        attachment = hashlib.sha256(header)
        for block in iter(lambda: f.read(65536), b""):
            digest.update(block)
            attachment.update(block)
    seconds = n / (2*RATE)
    # Use the selected track, never a longer video or a cover's duration.
    if duration not in (None, "N/A"):
        expected = float(duration)
        insist(math.isfinite(expected) and expected > 0 and abs(seconds-expected) <= .1,
               "试听长度与原音轨不符，核查截断或时间戳")
    decoded, _ = run("ffmpeg", *audio_args(wav, 0), "-c:a", "pcm_s16le",
                     "-f", "hash", "-hash", "sha256", "pipe:1")
    insist(decoded.strip() == b"SHA256="+digest.hexdigest().encode(), "试听未能完整解码")
    insist(attachment.hexdigest() == sha(wav), "校验期间试听文件有变")
    return dict(bytes=size, frames=n//2, rate=RATE, channels=1, seconds=seconds,
                mime="audio/wav", sha256=attachment.hexdigest())


def prepare(root, version, source, expected=None):
    src = media(root, source)
    original = sha(src)
    insist(expected is None or original == expected, "试听来源已变，回到原听审记录核对")
    track = track_for(src)
    folder = rev(root, "reviews", version)
    target = folder/"preview.wav"
    with TemporaryDirectory(dir=folder) as tmp:
        for fallback in (False, True):
            wav = Path(tmp)/("rebuilt.wav" if fallback else "direct.wav")
            try:
                _render(src, track["index"], wav, fallback)
                checked = validate(wav, track.get("duration"))
                break
            except (ValueError, OSError, wave.Error, struct.error) as exc:
                if fallback:
                    raise ValueError(f"两次本地试听均失败，不发送附件。{exc}") from exc
        insist(sha(src) == original, "提取期间来源改变，停止试听")
        wav.rename(target)
    result = dict(ready=True, review_only=True, path=str(target), fallback=fallback,
                  input=source_info(root, src, original), stream=track["index"], **checked)
    save(folder/"preview.json", result)
    return result
