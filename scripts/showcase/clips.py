"""Encode the two homepage WebPs as seekable silent MP4 data for an offline page.

Pass the project root to make_clips. Requires Pillow with animated WebP support
and PyAV with libx264. No simulator, original recording or ffmpeg CLI is needed.
"""
from __future__ import annotations

from fractions import Fraction
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import av
from PIL import Image, ImageSequence

MILLISECOND = Fraction(1, 1000)
SIZE = (448, 336)
COUNT = 251
END_MS = 9333


def _encode(source: Path, destination: Path) -> bytes:
    # The MP4 faststart pass reopens the file to move the index before the video.
    durations = {}
    options = {"movflags": "+faststart", "video_track_timescale": "1000"}
    with Image.open(source) as image, av.open(str(destination), "w", format="mp4", options=options) as mux:
        if image.format != "WEBP" or image.size != SIZE or image.n_frames != COUNT:
            raise ValueError(f"Unexpected showcase source: {source.name}")
        video = mux.add_stream("libx264", rate=30)
        video.width, video.height = SIZE
        video.pix_fmt = "yuv420p"
        video.time_base = video.codec_context.time_base = MILLISECOND
        video.options = {
            "crf": "20", "preset": "slow", "threads": "1", "g": "15", "bf": "0",
            "profile": "high", "level": "3.0",
            "x264-params": "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        }

        def emit(frame):
            for packet in video.encode(frame):
                # Preserve the last frame's one-second hold without inserting copies.
                packet.duration = durations[packet.pts]
                mux.mux(packet)

        end = 0
        for i, frame in enumerate(ImageSequence.Iterator(image)):
            frame.load()
            start, duration = frame.info["timestamp"], frame.info["duration"]
            if start != end or start != round(i * 1000 / 30) or duration <= 0:
                raise ValueError(f"Unexpected timing in {source.name} at frame {i}")
            durations[start] = duration
            end = start + duration
            rgb = av.VideoFrame.from_image(frame.convert("RGB"))
            yuv = rgb.reformat(format="yuv420p", dst_colorspace="ITU709")
            yuv.time_base = MILLISECOND
            yuv.pts = start
            emit(yuv)
        emit(None)

    data = destination.read_bytes()
    if end != END_MS or len(durations) != COUNT or data.index(b"moov") >= data.index(b"mdat"):
        raise ValueError(f"Invalid duration or MP4 index for {source.name}")
    with av.open(BytesIO(data)) as check:
        track = check.streams.video[0]
        if (len(check.streams) != 1 or track.codec_context.name != "h264"
                or track.pix_fmt != "yuv420p" or track.time_base != MILLISECOND or track.duration != end):
            raise ValueError(f"Unexpected MP4 track for {source.name}")
        actual = [(p.pts, p.duration) for p in check.demux(track) if p.size]
        if actual != list(durations.items()):
            raise ValueError(f"MP4 timestamps differ from {source.name}")
    return data


def make_clips(root: Path) -> dict[str, bytes]:
    """Return the Entry and Advanced clips in memory, leaving no MP4s behind."""
    media = Path(root) / "docs" / "showcase" / "media"
    with TemporaryDirectory(prefix="showcase-") as tmp:
        return {name: _encode(media / f"{name}.webp", Path(tmp) / f"{name}.mp4")
                for name in ("entry", "advanced")}
