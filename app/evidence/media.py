"""Media processing helpers for VAL_ screenshots and ffmpeg video compression."""

import asyncio
from pathlib import Path
import shutil
from typing import Any


def annotate_val_screenshot(
    image_path: Path,
    bbox: dict[str, Any] | None,
    label: str,
    tc_code: str = "",
) -> Path:
    """Draw green VALIDASI banner, border, and element highlight box on a VAL_ screenshot."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return image_path

    if not image_path.exists():
        return image_path

    with Image.open(image_path).convert("RGBA") as img:
        w, h = img.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        bw = max(6, w // 140)
        draw.rectangle([0, 0, w - 1, h - 1], outline=(5, 150, 105, 235), width=bw)

        if bbox and all(k in bbox for k in ("x", "y", "width", "height")):
            x1 = max(0, int(bbox["x"]) - 4)
            y1 = max(0, int(bbox["y"]) - 4)
            x2 = min(w - 1, int(bbox["x"] + bbox["width"]) + 4)
            y2 = min(h - 1, int(bbox["y"] + bbox["height"]) + 4)
            draw.rectangle(
                [x1, y1, x2, y2],
                fill=(16, 185, 129, 38),
                outline=(16, 185, 129, 255),
                width=max(5, w // 160),
            )

        bar_h = max(44, h // 32)
        draw.rectangle([bw, bw, w - bw - 1, bw + bar_h], fill=(5, 150, 105, 225))
        font = ImageFont.load_default()
        txt = f"VALIDASI  |  {tc_code or 'VAL'}  ·  {label}"
        draw.text((bw + 16, bw + max(8, (bar_h - 14) // 2)), txt, fill=(255, 255, 255, 255), font=font)

        out = Image.alpha_composite(img, overlay).convert("RGB")
        out.save(image_path, format="PNG")
    return image_path


def _find_ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


async def compress_video_ffmpeg(raw_video: Path, output_mp4: Path) -> Path | None:
    """Compress video to CFR 30fps yuv420p +faststart MP4 for Chrome/Safari playback."""
    ffmpeg_exe = _find_ffmpeg()
    if not raw_video.exists() or ffmpeg_exe is None:
        return None

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    proc = await asyncio.create_subprocess_exec(
        ffmpeg_exe,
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
