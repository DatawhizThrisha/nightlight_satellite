"""Halve the resolution of the big overlay PNGs so browsers decode them quickly.

6200x5254 RGBA (~130 MB decoded) -> 3100x2627 (~33 MB). Each 2x2 block keeps its most opaque
pixel (max-pool on alpha) so small bright lights are not averaged away. Same geographic bounds.
Originals are kept in <dir>_full/ (a re-rendered night replaces its original); a missing web copy is rebuilt from it.
Usage: python tools/make_web_pngs.py
"""
import os, shutil, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parents[1] / "outputs"


FULL_MIN_WIDTH = 6000          # a PNG at least this wide is a full-size original, narrower = already halved


def safe_replace(tmp: Path, dst: Path, tries: int = 6) -> None:
    """Move tmp over dst. On the NAS (CIFS) a rename can fail transiently (FileNotFoundError / PermissionError): retry, then fall back to copy + delete."""
    last: Exception | None = None
    for i in range(tries):
        try:
            os.replace(tmp, dst)
            return
        except OSError as exc:
            last = exc
            time.sleep(1 + i)
    try:
        shutil.copyfile(tmp, dst)
        tmp.unlink(missing_ok=True)
    except OSError:
        raise last or OSError(f"could not move {tmp} to {dst}")


def tmp_name(dst: Path) -> Path:
    """Unique temp file per writer, so two runs can never share (and steal) one temp file."""
    return dst.with_suffix(f".{os.getpid()}.tmp.png")


def halve(src: Path, dst: Path) -> None:
    a = np.asarray(Image.open(src).convert("RGBA"))
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    out = np.zeros((h // 2, w // 2, 4), np.uint8)
    for y0 in range(0, h, 512):                       # strips keep memory small
        s = a[y0:min(y0 + 512, h), :w]
        blocks = [s[i::2, j::2] for i in (0, 1) for j in (0, 1)]
        best = blocks[0]
        for b in blocks[1:]:
            best = np.where((b[..., 3:4] > best[..., 3:4]), b, best)
        out[y0 // 2: y0 // 2 + best.shape[0]] = best
    tmp = tmp_name(dst)
    try:
        Image.fromarray(out, "RGBA").quantize(colors=128, method=Image.FASTOCTREE, dither=Image.NONE).save(tmp, "PNG", optimize=True)
        safe_replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def _width(p: Path) -> int:
    with Image.open(p) as im:
        return im.size[0]


def run(folder: Path):
    full = folder.parent / (folder.name + "_full") if folder.name in ("pngs_bright",) else folder.parent / folder.name / "_full"
    full.mkdir(parents=True, exist_ok=True)
    for d in (folder, full):                           # half-written leftovers of an interrupted run (older than 1 h, so a live writer's file is safe)
        for t in d.glob("*.tmp.png"):
            try:
                if time.time() - t.stat().st_mtime > 3600:
                    t.unlink()
            except OSError:
                pass
    names = sorted({p.name for d in (folder, full) for p in d.glob("*.png") if not p.name.endswith(".tmp.png")})
    for name in names:
        f, keep = folder / name, full / name
        if f.exists() and _width(f) >= FULL_MIN_WIDTH:   # a freshly rendered full-size night (also a re-processed one): it becomes the new original
            shutil.copy2(f, keep)
        elif f.exists():                                 # already halved
            continue
        elif not keep.exists():
            continue
        elif _width(keep) < FULL_MIN_WIDTH:              # web copy missing and the original is small anyway
            shutil.copy2(keep, f)
            continue
        halve(keep, f)                                   # also rebuilds a web copy that went missing
        print(f"{f.relative_to(ROOT)}  {keep.stat().st_size // 1024} KB -> {f.stat().st_size // 1024} KB", flush=True)


if __name__ == "__main__":
    run(ROOT / "pngs_bright")
    for kind in ("cloud", "quality"):
        run(ROOT / "pngs_masks" / kind)
