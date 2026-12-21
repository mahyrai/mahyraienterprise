"""Media processing helpers for VAL_ screenshots and ffmpeg video compression."""

import asyncio
from pathlib import Path
import shutil
from typing import Any


def annotate_val_screenshot(
    image_path: Path,
    bbox: dict[str, Any] | None,
    label: str,
) -> Path:
    """Draw a teal bounding box and banner label on a VAL_ screenshot if Pillow is available."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return image_path

    if not image_path.exists():
        return image_path

    with Image.open(image_path).convert("RGB") as img:
        draw = ImageDraw.Draw(img)
        if bbox and all(k in bbox for k in ("x", "y", "width", "height")):
            x0 = int(bbox["x"])
            y0 = int(bbox["y"])
            x1 = x0 + int(bbox["width"])
            y1 = y0 + int(bbox["height"])
            draw.rectangle([x0, y0, x1, y1], outline=(52, 208, 195), width=4)
        banner_h = 28
        draw.rectangle([0, 0, img.width, banner_h], fill=(11, 15, 20))
        draw.text((10, 7), f"VAL: {label}", fill=(52, 208, 195))
        img.save(image_path, format="PNG")
    return image_path


async def compress_video_ffmpeg(raw_video: Path, output_mp4: Path) -> Path | None:
    """Compress video to CFR 30fps yuv420p +faststart MP4 for Chrome/Safari playback."""
    if not raw_video.exists() or shutil.which("ffmpeg") is None:
        return None

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-y",
        "-i",
        str(raw_video),
        "-map",
        "0:v:0",
        "-fps_mode",
        "cfr",
        "-r",
        "30",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_mp4),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    await proc.communicate()
    if proc.returncode == 0 and output_mp4.exists():
        return output_mp4
    return None
