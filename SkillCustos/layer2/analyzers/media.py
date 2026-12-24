"""Bounded structural review in the existing network-isolated worker."""

import base64
import json
import os
import subprocess
from pathlib import Path

from .formats import image

DEMUX = {
    ".mp4": "mov",
    ".m4a": "mov",
    ".mp3": "mp3",
    ".wav": "wav",
    ".hdr": "image2pipe",
}


def inspect_media(path, data, preview):
    ext = Path(path).suffix.lower()
    # Inside bwrap, reopen only the inventoried regular file on the read-only mount.
    root = Path("/input")
    target = root / path
    if not target.resolve(strict=True).is_relative_to(root):
        raise ValueError("media outside package")
    with os.fdopen(
        os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as src:
        if src.read(len(data) + 1) != data:
            raise ValueError("changed media")
        fd = src.fileno()

        def run(tool, args):
            src.seek(0)
            cmd = [
                "/usr/local/bin/" + tool,
                "-v",
                "error",
                "-max_alloc",
                "67108864",
                "-protocol_whitelist",
                "file",
                "-f",
                DEMUX[ext],
            ]
            if tool == "ffmpeg":
                cmd += ["-threads", "1", "-filter_threads", "1"]
            cmd += ["-i", f"/proc/self/fd/{fd}", *args]
            return subprocess.run(
                cmd,
                pass_fds=(fd,),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=8,
            ).stdout

        if ext == ".hdr":
            ppm = subprocess.run(
                [
                    "/usr/bin/convert-im6.q16",
                    "-limit",
                    "thread",
                    "1",
                    "-limit",
                    "memory",
                    "192MiB",
                    "-limit",
                    "disk",
                    "0",
                    f"hdr:/proc/self/fd/{fd}",
                    "-thumbnail",
                    "768x768>",
                    "ppm:-",
                ],
                pass_fds=(fd,),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=8,
                check=True,
            ).stdout
            return dict(image(ppm, preview), format="HDR")
        info = json.loads(
            run(
                "ffprobe",
                [
                    "-show_entries",
                    "format=format_name,duration:stream=codec_type,codec_name,width,height,duration,sample_rate:format_tags=title,comment,description",
                    "-of",
                    "json",
                ],
            )
        )
        streams = info.get("streams", [])
        if not 1 <= len(streams) <= 16 or any(
            s.get("codec_type") not in ("video", "audio") or not s.get("codec_name")
            for s in streams
        ):
            raise ValueError("unsupported streams")
        video = next((s for s in streams if s["codec_type"] == "video"), None)
        if (
            not video
            and ext == ".mp4"
            and not any(s["codec_type"] == "audio" for s in streams)
        ):
            raise ValueError("empty media")
        info["scope"] = "container and stream metadata only; audio not transcribed"
        if video:
            if not 0 < video.get("width", 0) * video.get("height", 0) <= 12000000:
                raise ValueError("video dimensions")
            info.update(
                frames="first frame only",
                scope="stream metadata and first visual frame; no audio transcription or temporal review",
            )
            if preview:
                jpg = run(
                    "ffmpeg",
                    [
                        "-map",
                        "0:v:0",
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=768:768:force_original_aspect_ratio=decrease",
                        "-threads",
                        "1",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "mjpeg",
                        "pipe:1",
                    ],
                )
                if not jpg.startswith(b"\xff\xd8"):
                    raise ValueError("missing video preview")
                info["_preview"] = base64.b64encode(jpg).decode()
        return info
