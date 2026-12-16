"""ffmpeg invocation for the video builder.

build_concat_script is pure (list of (path, duration) in, script text out)
and unit-tested; run_ffmpeg shells out to the real ffmpeg binary and isn't
-- matching how capture/fetch.py's network calls aren't unit-tested either.
"""

import subprocess
import tempfile
from pathlib import Path


def _quote(path):
    # ffmpeg's concat demuxer uses its own quoting, not shell quoting: a
    # value wrapped in single quotes, with any embedded single quote
    # escaped as '\''.
    return "'" + str(Path(path).resolve()).replace("'", "'\\''") + "'"


def build_concat_script(frames_with_durations):
    """Build an ffmpeg concat-demuxer script from [(path, duration), ...].

    ffmpeg's concat demuxer ignores the last "duration" directive in the
    file (a documented quirk of the format) -- so the last frame's path is
    repeated once more with no trailing duration, which is the standard
    workaround to make its hold time actually take effect.
    """
    if not frames_with_durations:
        raise ValueError("no frames to encode")

    lines = []
    for path, duration in frames_with_durations:
        lines.append(f"file {_quote(path)}")
        lines.append(f"duration {duration:.6f}")
    lines.append(f"file {_quote(frames_with_durations[-1][0])}")
    return "\n".join(lines) + "\n"


def run_ffmpeg(concat_script, output_path, tmp_dir):
    """Write concat_script to tmp_dir and encode it to output_path as an
    H.264/yuv420p mp4 -- universal playback compatibility, matching
    docs/design.md's decided output format.
    """
    concat_path = Path(tmp_dir) / "concat.txt"
    concat_path.write_text(concat_script)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            # Exit non-zero on any decode error. Without it, a frame the concat
            # demuxer can't open ends the input early and ffmpeg still exits 0,
            # so the video is silently truncated (frames.drop_unreadable_frames
            # filters these out first; this is the backstop).
            "-xerror",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_path),
            "-vsync",
            "vfr",
            # yuv420p requires even width/height; frame sources (e.g. normalize/align.py's
            # crop box) don't guarantee that, so round down to the nearest even pixel.
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            str(output_path),
        ],
        capture_output=True,
        check=True,
    )


def encode_frames(frame_durations, output_path):
    """Build a concat script for [(path, duration), ...] and encode it to
    output_path -- the build-script/tempdir/run_ffmpeg wiring shared by
    video/main.py and the daily-clip/season-video presets.
    """
    script = build_concat_script(frame_durations)
    with tempfile.TemporaryDirectory() as tmp_dir:
        run_ffmpeg(script, output_path, tmp_dir)
