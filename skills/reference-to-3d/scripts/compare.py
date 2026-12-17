#!/usr/bin/env python3
"""Blend one registered pair at 50% and optionally measure white-on-black masks."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageColor


def load_rgb(path, background):
    with Image.open(path) as image:
        if "A" in image.getbands() or "transparency" in image.info:
            if background is None and image.convert("RGBA").getchannel("A").getextrema()[0] < 255:
                raise ValueError(f"{path} has transparency. Specify --background '#RRGGBB'.")
            canvas = Image.new("RGBA", image.size, background or "white")
            canvas.alpha_composite(image.convert("RGBA"))
            return canvas.convert("RGB")
        return image.convert("RGB")


def measure(paths, size):
    import numpy as np
    from scipy import ndimage

    def read_mask(path):
        with Image.open(path) as mask:
            if mask.size != size:
                raise ValueError(f"{path} must match the aligned image dimensions {size}.")
            if "A" in mask.getbands() or "transparency" in mask.info:
                if mask.convert("RGBA").getchannel("A").getextrema()[0] < 255:
                    raise ValueError(f"{path} must be opaque. Export its alpha channel as grayscale.")
            pixels = np.asarray(mask.convert("L")) >= 128
        if not pixels.any() or pixels.all():
            raise ValueError(f"{path} must have both foreground and background.")
        return pixels

    def iou(a, b):
        return float((a & b).sum() / (a | b).sum())

    a, b = map(read_mask, paths)
    outer_a, outer_b = map(ndimage.binary_fill_holes, (a, b))
    edge_a = outer_a ^ ndimage.binary_erosion(outer_a)
    edge_b = outer_b ^ ndimage.binary_erosion(outer_b)
    distances = np.concatenate([
        ndimage.distance_transform_edt(~edge_a)[edge_b],
        ndimage.distance_transform_edt(~edge_b)[edge_a],
    ])
    return {"mask_iou": iou(a, b), "outer_iou": iou(outer_a, outer_b),
            "outer_mean_gap_px": float(distances.mean()),
            "outer_p95_gap_px": float(np.percentile(distances, 95))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("render", type=Path)
    parser.add_argument("overlay", type=Path, help="New output PNG")
    parser.add_argument("--background", type=ImageColor.getrgb, help="Opaque color behind transparent pixels")
    parser.add_argument("--masks", nargs=2, type=Path, metavar=("REF_MASK", "RENDER_MASK"))
    args = parser.parse_args()
    if args.overlay.suffix.lower() != ".png":
        parser.error("Choose a .png output file.")
    if args.background and len(args.background) != 3:
        parser.error("Choose an opaque RGB background.")
    try:
        ref = load_rgb(args.reference, args.background)
        render = load_rgb(args.render, args.background)
        if ref.size != render.size:
            raise ValueError(f"Align both inputs to the same grid first. Got {ref.size} and {render.size}.")
        metrics = measure(args.masks, ref.size) if args.masks else {}
        overlay = Image.blend(ref, render, 0.5)
        with args.overlay.open("xb") as stream:
            overlay.save(stream, format="PNG")
    except (OSError, ValueError, ImportError) as error:
        parser.error(str(error))
    print(json.dumps({"overlay": str(args.overlay), "size_px": ref.size, **metrics}))


if __name__ == "__main__":
    main()
