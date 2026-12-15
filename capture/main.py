import argparse
import logging
from datetime import datetime
from pathlib import Path

import yaml

from capture.archive import PACIFIC, is_stale, save_frame
from capture.capture_log import append_capture_log, is_due, latest_outcomes, read_capture_log
from capture.fetch import fetch_frame

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("capture")

CONFIG_PATH = Path(__file__).parent / "config.yaml"


def parse_args():
    parser = argparse.ArgumentParser(description="Capture webcam frames into the archive.")
    parser.add_argument(
        "--config",
        type=Path,
        default=CONFIG_PATH,
        help="Path to a capture config YAML file (default: %(default)s)",
    )
    parser.add_argument(
        "--min-interval",
        type=int,
        default=None,
        help="Only consider cams whose interval_minutes is >= this",
    )
    parser.add_argument(
        "--max-interval",
        type=int,
        default=None,
        help="Only consider cams whose interval_minutes is <= this",
    )
    return parser.parse_args()


def select_cams(cams, min_interval=None, max_interval=None):
    """Filter the config's cams by interval_minutes (inclusive bounds; None = unbounded).

    Lets fast-cadence cams run under their own systemd timer, so a slow run of the
    regular cams (yt-dlp, page regeneration) can't make them miss ticks.
    """
    return {
        name: cam
        for name, cam in cams.items()
        if (min_interval is None or cam["interval_minutes"] >= min_interval)
        and (max_interval is None or cam["interval_minutes"] <= max_interval)
    }


def main():
    args = parse_args()
    config = yaml.safe_load(args.config.read_text())
    archive_root = Path(config["archive_dir"])
    capture_log_path = config.get("capture_log")

    now = datetime.now(PACIFIC)
    outcomes = latest_outcomes(read_capture_log(capture_log_path))

    cams = select_cams(config["cams"], args.min_interval, args.max_interval)
    for name, cam in cams.items():
        if not is_due(cam["interval_minutes"], outcomes.get(name), now):
            log.info("%s: not due yet (interval=%smin)", name, cam["interval_minutes"])
            continue

        cam_dir = archive_root / cam["site"] / name
        try:
            data = fetch_frame(cam)
        except Exception as exc:
            log.info("%s: fetch failed (%s)", name, exc)
            if capture_log_path:
                append_capture_log(capture_log_path, name, "fetch_failed", detail=str(exc))
            continue

        if is_stale(data, cam_dir):
            log.info("%s: stale frame, skipped", name)
            if capture_log_path:
                append_capture_log(capture_log_path, name, "stale")
            continue

        path = save_frame(data, cam_dir)
        log.info("%s: saved %s", name, path)
        if capture_log_path:
            append_capture_log(capture_log_path, name, "saved", detail=str(path))


if __name__ == "__main__":
    main()
