#!/usr/bin/env python3
"""
Reusable surgical crop / alignment / eye-and-head composite helper for the photo-gaze-fix skill.
Requires only Pillow and numpy (no OpenCV dependency).
"""

import argparse
import json
import os
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def load_json_arg(raw: str) -> dict:
    if os.path.isfile(raw):
        with open(raw, encoding="utf-8-sig") as f:
            return json.load(f)
    return json.loads(raw)


def cmd_crop(args: argparse.Namespace) -> None:
    os.makedirs(args.out, exist_ok=True)
    im = Image.open(args.base).convert("RGB")
    boxes: Dict[str, List[int]] = load_json_arg(args.boxes)

    for key, box in boxes.items():
        if len(box) != 4:
            raise ValueError(f"Box for {key} must be [x0, y0, x1, y1]")
        crop = im.crop(tuple(box))
        crop.save(os.path.join(args.out, f"orig_{key}.png"))
        crop.resize((args.size, args.size), Image.LANCZOS).save(
            os.path.join(args.out, f"in_{key}.png")
        )

    boxes_path = os.path.join(args.out, "boxes.json")
    with open(boxes_path, "w", encoding="utf-8") as f:
        json.dump(boxes, f, indent=2)
    print(f"Cropped {len(boxes)} target(s) -> {args.out} (boxes saved to {boxes_path})")


def find_best_shift(a: np.ndarray, b: np.ndarray, max_shift: int = 6) -> Tuple[float, int, int]:
    h, w = a.shape[:2]
    best = (1e9, 0, 0)
    for dy in range(-max_shift, max_shift + 1):
        y0a, y1a = max(0, dy), min(h, h + dy)
        y0b, y1b = max(0, -dy), min(h, h - dy)
        for dx in range(-max_shift, max_shift + 1):
            x0a, x1a = max(0, dx), min(w, w + dx)
            x0b, x1b = max(0, -dx), min(w, w - dx)
            diff = float(np.abs(a[y0a:y1a, x0a:x1a] - b[y0b:y1b, x0b:x1b]).mean())
            if diff < best[0]:
                best = (diff, dx, dy)
    return best


def shift_image(im: Image.Image, dx: int, dy: int) -> Image.Image:
    if dx == 0 and dy == 0:
        return im
    canvas = Image.new("RGB", im.size)
    canvas.paste(im, (dx, dy))
    return canvas


def cmd_detect(args: argparse.Namespace) -> None:
    edits: Dict[str, str] = load_json_arg(args.edits)
    for key, edit_path in edits.items():
        orig_path = os.path.join(args.scratch, f"orig_{key}.png")
        orig = Image.open(orig_path).convert("RGB")
        ed = Image.open(edit_path).convert("RGB").resize(orig.size, Image.LANCZOS)
        a = np.asarray(orig, dtype=np.float32)
        b = np.asarray(ed, dtype=np.float32)

        best_l1, dx, dy = find_best_shift(a, b, max_shift=args.max_shift)
        if dx != 0 or dy != 0:
            ed = shift_image(ed, dx, dy)
            b = np.asarray(ed, dtype=np.float32)

        diff = np.abs(a - b).mean(axis=2)
        h, w = diff.shape
        y0, y1 = int(h * 0.25), int(h * 0.58)
        x0, x1 = int(w * 0.25), int(w * 0.78)
        sub = diff[y0:y1, x0:x1]
        thr = max(12.0, float(np.percentile(sub, 98.5)))
        ys, xs = np.where(sub > thr)
        ys = ys + y0
        xs = xs + x0
        print(f"{key}: size={orig.size}, best_L1={best_l1:.2f}, shift=(dx={dx}, dy={dy}), diff_px={len(xs)}")
        if len(xs) >= 4:
            mx = float(np.median(xs))
            lx, ly = xs[xs < mx], ys[xs < mx]
            rx, ry = xs[xs >= mx], ys[xs >= mx]
            if len(lx):
                print(
                    f"   left eye cluster:  cx={lx.mean():.1f}, cy={ly.mean():.1f}, "
                    f"x=[{lx.min()}..{lx.max()}], y=[{ly.min()}..{ly.max()}]"
                )
            if len(rx):
                print(
                    f"   right eye cluster: cx={rx.mean():.1f}, cy={ry.mean():.1f}, "
                    f"x=[{rx.min()}..{rx.max()}], y=[{ry.min()}..{ry.max()}]"
                )


def blend_eye_only(orig: Image.Image, ed: Image.Image, cfg: dict) -> Tuple[Image.Image, Image.Image]:
    eyes = cfg["eyes"]
    feather = float(cfg.get("feather", 3.5))
    soften = float(cfg.get("soften", 0.0))

    if soften > 0:
        ed = ed.filter(ImageFilter.GaussianBlur(radius=soften))

    mask = Image.new("L", orig.size, 0)
    md = ImageDraw.Draw(mask)
    ring = Image.new("L", orig.size, 0)
    rd = ImageDraw.Draw(ring)

    for cx, cy, rx, ry in eyes:
        md.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
        rd.ellipse((cx - rx - 10, cy - ry - 10, cx + rx + 10, cy + ry + 10), fill=255)
    for cx, cy, rx, ry in eyes:
        rd.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=0)

    mask_blur = mask.filter(ImageFilter.GaussianBlur(radius=feather))
    a = np.asarray(orig, dtype=np.float32)
    b = np.asarray(ed, dtype=np.float32)
    rm = np.asarray(ring) > 128

    b_adj = b.copy()
    if rm.any():
        for c in range(3):
            dm = float(a[:, :, c][rm].mean() - b[:, :, c][rm].mean())
            b_adj[:, :, c] = np.clip(b[:, :, c] + np.clip(dm, -10.0, 10.0), 0, 255)

    alpha = np.asarray(mask_blur, dtype=np.float32)[:, :, None] / 255.0
    blended = np.clip(a * (1.0 - alpha) + b_adj * alpha, 0, 255).astype(np.uint8)

    vis = orig.copy()
    vd = ImageDraw.Draw(vis)
    for cx, cy, rx, ry in eyes:
        vd.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(0, 255, 0), width=1)
    return Image.fromarray(blended), vis


def blend_head_turn(orig: Image.Image, ed: Image.Image, cfg: dict) -> Tuple[Image.Image, Image.Image]:
    head_ellipse = tuple(cfg["head_ellipse"])
    neck_polygon = [tuple(pt) for pt in cfg.get("neck_polygon", [])]
    feather = float(cfg.get("feather", 4.0))
    soften = float(cfg.get("soften", 0.3))
    skin_box = cfg.get("skin_box")

    if soften > 0:
        ed = ed.filter(ImageFilter.GaussianBlur(radius=soften))

    mask = Image.new("L", orig.size, 0)
    md = ImageDraw.Draw(mask)
    md.ellipse(head_ellipse, fill=255)
    if len(neck_polygon) >= 3:
        md.polygon(neck_polygon, fill=255)
    mask_blur = mask.filter(ImageFilter.GaussianBlur(radius=feather))

    a = np.asarray(orig, dtype=np.float32)
    b = np.asarray(ed, dtype=np.float32)
    b_adj = b.copy()

    # Skin-only RGB tone matching (never sample green/colored walls)
    if skin_box and len(skin_box) == 4:
        sx0, sy0, sx1, sy1 = skin_box
        sub_a = a[sy0:sy1, sx0:sx1]
        sub_b = b[sy0:sy1, sx0:sx1]
        skin_a = (sub_a[:, :, 0] > 150) & (sub_a[:, :, 1] > 125) & (sub_a[:, :, 2] > 105)
        skin_b = (sub_b[:, :, 0] > 150) & (sub_b[:, :, 1] > 125) & (sub_b[:, :, 2] > 105)
        if skin_a.sum() > 20 and skin_b.sum() > 20:
            for c in range(3):
                dm = float(sub_a[:, :, c][skin_a].mean() - sub_b[:, :, c][skin_b].mean())
                b_adj[:, :, c] = np.clip(b[:, :, c] + np.clip(dm, -5.0, 5.0), 0, 255)

    alpha = np.asarray(mask_blur, dtype=np.float32)[:, :, None] / 255.0
    blended = np.clip(a * (1.0 - alpha) + b_adj * alpha, 0, 255).astype(np.uint8)

    vis = orig.copy()
    vd = ImageDraw.Draw(vis)
    vd.ellipse(head_ellipse, outline=(0, 255, 0), width=1)
    if len(neck_polygon) >= 3:
        vd.polygon(neck_polygon, outline=(0, 255, 0))
    return Image.fromarray(blended), vis


def cmd_composite(args: argparse.Namespace) -> None:
    boxes_path = os.path.join(args.scratch, "boxes.json")
    with open(boxes_path, encoding="utf-8-sig") as f:
        boxes: Dict[str, List[int]] = json.load(f)
    with open(args.config, encoding="utf-8-sig") as f:
        config: Dict[str, dict] = json.load(f)

    base_im = Image.open(args.base).convert("RGB")
    result_im = base_im.copy()

    mask_panels: List[Image.Image] = []
    orig_panels: List[Image.Image] = []
    comp_panels: List[Image.Image] = []

    for key, cfg in config.items():
        if key not in boxes:
            raise KeyError(f"Key '{key}' not found in {boxes_path}")
        x0, y0, x1, y1 = boxes[key]
        # Read current state of result_im so adjacent non-overlapping edits are preserved cleanly
        cur_crop = result_im.crop((x0, y0, x1, y1))
        orig_crop = base_im.crop((x0, y0, x1, y1))
        ed = Image.open(cfg["edit"]).convert("RGB").resize(orig_crop.size, Image.LANCZOS)

        if cfg.get("auto_align", True):
            _, dx, dy = find_best_shift(
                np.asarray(orig_crop, dtype=np.float32),
                np.asarray(ed, dtype=np.float32),
                max_shift=int(cfg.get("max_shift", 4)),
            )
            ed = shift_image(ed, dx, dy)
        elif "shift" in cfg:
            ed = shift_image(ed, int(cfg["shift"][0]), int(cfg["shift"][1]))

        mode = cfg.get("mode", "eye-only")
        if mode == "eye-only":
            blended_im, mask_vis = blend_eye_only(cur_crop, ed, cfg)
        elif mode == "head-turn":
            blended_im, mask_vis = blend_head_turn(cur_crop, ed, cfg)
        else:
            raise ValueError(f"Unknown mode '{mode}' for {key}")

        result_im.paste(blended_im, (x0, y0))

        # Center zoom panel for QA
        cw, ch = orig_crop.size
        zbox = (int(cw * 0.23), int(ch * 0.18), int(cw * 0.73), int(ch * 0.68))
        mask_panels.append(mask_vis.crop(zbox).resize((320, 320), Image.LANCZOS))
        orig_panels.append(orig_crop.crop(zbox).resize((320, 320), Image.LANCZOS))
        comp_panels.append(blended_im.crop(zbox).resize((320, 320), Image.LANCZOS))

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    result_im.save(args.output, quality=98, subsampling=0)
    print(f"Saved final composite: {args.output}")

    n = len(mask_panels)
    if n > 0:
        mc = Image.new("RGB", (320 * n, 320))
        ba = Image.new("RGB", (320 * n, 640))
        for i in range(n):
            mc.paste(mask_panels[i], (i * 320, 0))
            ba.paste(orig_panels[i], (i * 320, 0))
            ba.paste(comp_panels[i], (i * 320, 320))
        mc_path = os.path.join(args.scratch, "mask_check.jpg")
        mc.save(mc_path, quality=95)
        print(f"Saved mask check: {mc_path}")

        compare_path = args.compare or os.path.join(args.scratch, "before_after_faces.jpg")
        os.makedirs(os.path.dirname(os.path.abspath(compare_path)), exist_ok=True)
        ba.save(compare_path, quality=95)
        print(f"Saved before/after strip: {compare_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Surgical gaze/head-turn crop & composite tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_crop = sub.add_parser("crop", help="Extract high-res 1:1 face crops from base image")
    p_crop.add_argument("--base", required=True, help="Path to base image")
    p_crop.add_argument("--out", required=True, help="Scratch directory for crops and boxes.json")
    p_crop.add_argument("--boxes", required=True, help='JSON dict {"p1":[x0,y0,x1,y1], ...}')
    p_crop.add_argument("--size", type=int, default=840, help="Upscaled square size for AI edit")
    p_crop.set_defaults(func=cmd_crop)

    p_det = sub.add_parser("detect", help="Check pixel alignment and eye diff clusters")
    p_det.add_argument("--scratch", required=True, help="Scratch dir containing orig_*.png")
    p_det.add_argument("--edits", required=True, help='JSON dict {"p1":"path/to/edit.jpg", ...}')
    p_det.add_argument("--max-shift", type=int, default=6)
    p_det.set_defaults(func=cmd_detect)

    p_comp = sub.add_parser("composite", help="Surgically composite edited crops onto base photo")
    p_comp.add_argument("--base", required=True, help="Path to untouched base image")
    p_comp.add_argument("--scratch", required=True, help="Scratch dir containing boxes.json")
    p_comp.add_argument("--config", required=True, help="Path to composite_config.json")
    p_comp.add_argument("--output", required=True, help="Output path for final photo")
    p_comp.add_argument("--compare", default="", help="Optional output path for before/after strip")
    p_comp.set_defaults(func=cmd_composite)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
