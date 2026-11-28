"""Measure a rendered launch film for the problems people see (a test-harness report, never a pipeline gate).

    python -m scripts.film_metrics FILM.mp4 [--json OUT.json] [--text-boxes work/check/text-boxes.json]

Reports, from every frame decoded at 320x180 greyscale:
- blinks: one-frame flickers per screen region (a 4x4 grid; row 0 holds the caption band): a frame that jumps away from
  both neighbours while the neighbours agree with each other;
- caption dropouts: the caption card (top band, centre) vanishing for under half a second between two stretches where
  it shows (a blink, not a pause);
- longest still: the longest stretch without a new picture (no frame where at least 35% of the picture changes at once);
- cuts: the number of new pictures (runs of frames where at least 35% of the picture changes);
- still share: the share of frames where under 1% of the picture changes from the frame before (launch films aim for
  30-35% or less).

With `--text-boxes` (a /brag run's `work/check/text-boxes.json`, see scripts/brag_pack.py), it also reports small text:
words meant to be read that are under their role's floor on screen (camera zoom included): UI text 28 px, headlines
96 px, captions 40 px (a box's `role`, UI when it has none), each with its time.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 320, 180   # landscape; portrait films are decoded at H x W
BLINK = 6.0        # grey levels a region must jump (and come back) to count as a blink
MOVE = 8           # grey levels a pixel must change to count as moved
CUT_SHARE = 0.35   # share of the picture that changes at once for a new picture
TEXT_FLOORS = {"ui": 28, "headline": 96, "caption": 40}   # on screen at 1080p (fx/launch.json storyboard.text_px)
MIN_TEXT_PX = TEXT_FLOORS["ui"]
STILL_MOVE = 0.01  # a frame is nearly still when under 1% of the picture changes from the frame before


def frames(video: Path) -> tuple[np.ndarray, float]:
    from app.services.film_sound import _env
    from app.services.marketing_video import binary, probe

    stream = next((s for s in probe(video).get("streams") or [] if s.get("codec_type") == "video"), {})
    w, h = (H, W) if int(stream.get("height") or 0) > int(stream.get("width") or 1) else (W, H)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([binary("ffmpeg"), "-nostdin", "-v", "error", "-i", str(video), "-vf", f"scale={w}:{h}", f"{tmp}/f%05d.png"],
                       check=True, capture_output=True, timeout=1800, env=_env())
        files = sorted(Path(tmp).glob("f*.png"))
        stack = np.stack([np.asarray(Image.open(f).convert("L"), dtype=np.float32) for f in files])
    seconds = float((probe(video).get("format") or {}).get("duration") or 0) or len(stack) / 30
    return stack, len(stack) / max(seconds, 0.1)


def measure(video: Path) -> dict:
    stack, fps = frames(video)
    n, h, w = stack.shape
    portrait = h > w
    # blinks per region
    gy, gx = h // 4, w // 4
    regions = stack[:, :gy * 4, :gx * 4].reshape(n, 4, gy, 4, gx).mean(axis=(2, 4))  # n x 4 x 4
    a, b, c = regions[:-2], regions[1:-1], regions[2:]
    blink = (np.abs(b - a) > BLINK) & (np.abs(b - c) > BLINK) & (np.abs(a - c) < BLINK / 2)
    per_region = blink.sum(axis=0).astype(int)
    blink_frames = sorted({int(i) + 1 for i in np.argwhere(blink.any(axis=(1, 2))).ravel()})
    # caption card: edge density in the caption band (landscape top 6%-16%, portrait 11%-17%; centre 20%-80%)
    top, bottom = (0.11, 0.17) if portrait else (0.06, 0.16)
    band = stack[:, int(h * top):int(h * bottom), int(w * 0.2):int(w * 0.8)]
    edges = np.abs(np.diff(band, axis=2)).mean(axis=(1, 2))
    present = edges > 0.3  # calibrated on rendered films: a card with text reads 0.6-1.2 here, no card 0.0-0.2
    dropouts, run, seen = [], 0, False
    for i, on in enumerate(present):
        if on:
            if seen and 1 <= run < 15:  # under half a second: a blink, not a pause
                dropouts.append({"at": round((i - run) / fps, 2), "frames": run})
            run, seen = 0, True
        else:
            run += 1
    # new pictures (cuts) and the longest stretch without one
    moved = (np.abs(np.diff(stack, axis=0)) > MOVE).mean(axis=(1, 2))
    big = moved >= CUT_SHARE
    cuts, last, longest, gap_at = [], 0, 0, 0
    for i, flag in enumerate(big):
        if flag and (not cuts or i - cuts[-1] > 2):
            cuts.append(i + 1)
    marks = [0] + cuts + [n]
    for x, y in zip(marks, marks[1:]):
        if y - x > longest:
            longest, gap_at = y - x, x
    still_share = float((moved < STILL_MOVE).mean()) if len(moved) else 0.0
    return {"film": str(video), "aspect": "portrait" if portrait else "landscape", "frames": n, "fps": round(fps, 2), "seconds": round(n / fps, 2),
            "still_share": round(still_share, 3),
            "blinks": int(blink.sum()), "blink_frames": len(blink_frames), "blinks_per_region": per_region.tolist(),
            "first_blinks_s": [round(f / fps, 2) for f in blink_frames[:12]],
            "caption_dropouts": len(dropouts), "caption_dropouts_at": dropouts[:20],
            "cuts": len(cuts), "longest_still_s": round(longest / fps, 2), "longest_still_from_s": round(gap_at / fps, 2)}


def small_text(report: dict, min_px: float | None = None) -> dict:
    """Readable words under their role's floor on screen, from a text-box report ({"frames": [{"t", "boxes": [{"text",
    "px", "role", "texture"}]}]}); texture (words not meant to be read) is exempt; `min_px` overrides every floor. Each
    distinct text is listed once, at its first time."""
    found: dict[str, dict] = {}
    for frame in report.get("frames") or []:
        for box in frame.get("boxes") or []:
            text = " ".join(str(box.get("text") or "").split())
            px = float(box.get("px") or 0)
            floor = min_px if min_px is not None else TEXT_FLOORS.get(str(box.get("role") or "ui"), MIN_TEXT_PX)
            if text and not box.get("texture") and 0 < px < floor and text not in found:
                found[text] = {"at": round(float(frame.get("t") or 0), 2), "px": round(px, 1), "text": text[:80], "role": str(box.get("role") or "ui")}
    items = sorted(found.values(), key=lambda x: (x["at"], x["px"]))
    return {"small_text": len(items), "small_text_at": items[:30]}


def main() -> None:
    from app.logging_setup import configure_logging

    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("film")
    parser.add_argument("--json")
    parser.add_argument("--text-boxes", help="a /brag run's work/check/text-boxes.json")
    args = parser.parse_args()
    out = measure(Path(args.film))
    if args.text_boxes:
        out |= small_text(json.loads(Path(args.text_boxes).read_text(encoding="utf-8")))
    text = json.dumps(out, indent=1)
    if args.json:
        Path(args.json).write_text(text)
    print(text)
    sys.exit(0)


if __name__ == "__main__":
    main()
