from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
from typing import TYPE_CHECKING

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gdk, GLib

try:
    from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

    PIL_AVAILABLE = True
except ImportError:
    Image = None  # type: ignore[assignment]
    ImageEnhance = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]
    UnidentifiedImageError = Exception  # type: ignore[assignment,misc]
    PIL_AVAILABLE = False

if TYPE_CHECKING:
    from PIL import Image as PILImage


SUPPORTED_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
    ".gif",
    ".ico",
    ".avif",
)

SUPPORTED_MIME_TYPES = (
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/bmp",
    "image/tiff",
    "image/gif",
    "image/x-icon",
    "image/vnd.microsoft.icon",
    "image/avif",
)


@dataclass(frozen=True)
class OutputFormatSpec:
    label: str
    pil_format: str
    extension: str
    mime_type: str
    supports_quality: bool = False
    supports_lossless: bool = False
    supports_alpha: bool = True


OUTPUT_FORMATS: tuple[OutputFormatSpec, ...] = (
    OutputFormatSpec("PNG", "PNG", ".png", "image/png", supports_alpha=True),
    OutputFormatSpec(
        "JPEG", "JPEG", ".jpg", "image/jpeg", supports_quality=True, supports_alpha=False
    ),
    OutputFormatSpec(
        "WEBP",
        "WEBP",
        ".webp",
        "image/webp",
        supports_quality=True,
        supports_lossless=True,
        supports_alpha=True,
    ),
    OutputFormatSpec("BMP", "BMP", ".bmp", "image/bmp", supports_alpha=False),
    OutputFormatSpec("TIFF", "TIFF", ".tiff", "image/tiff", supports_alpha=True),
    OutputFormatSpec("GIF", "GIF", ".gif", "image/gif", supports_alpha=True),
    OutputFormatSpec("ICO", "ICO", ".ico", "image/x-icon", supports_alpha=True),
)

RESAMPLE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Lanczos (Best)", "LANCZOS"),
    ("Bicubic", "BICUBIC"),
    ("Bilinear", "BILINEAR"),
    ("Nearest (Pixel Art)", "NEAREST"),
)


@dataclass
class ImageDocument:
    path: Path
    image: PILImage.Image
    original_format: str
    file_size_bytes: int

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def is_supported_image_path(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS


def load_image_document(path: Path) -> ImageDocument:
    if not PIL_AVAILABLE:
        raise RuntimeError(
            "Pillow is required to open and edit images. Install it with: pip install Pillow"
        )
    if not path.is_file():
        raise ValueError("Selected path is not a file.")

    try:
        with Image.open(path) as opened:
            orig_format = (opened.format or path.suffix.lstrip(".") or "IMAGE").upper()
            transposed = ImageOps.exif_transpose(opened)
            img = transposed.copy()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(f"Only valid image files are supported ({path.name}).") from exc

    return ImageDocument(
        path=path,
        image=img,
        original_format=orig_format,
        file_size_bytes=path.stat().st_size,
    )


def pil_to_texture(image: PILImage.Image, max_dimension: int | None = None) -> Gdk.Texture:
    display_img = image
    if max_dimension is not None and max(image.width, image.height) > max_dimension:
        display_img = image.copy()
        display_img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

    rgba = display_img.convert("RGBA")
    width, height = rgba.size
    gbytes = GLib.Bytes.new(rgba.tobytes())
    return Gdk.MemoryTexture.new(
        width,
        height,
        Gdk.MemoryFormat.R8G8B8A8,
        gbytes,
        width * 4,
    )


def has_transparency(image: PILImage.Image) -> bool:
    if image.mode in ("RGBA", "LA", "PA"):
        return True
    if image.mode == "P" and "transparency" in image.info:
        return True
    return False


def prepare_for_format(
    image: PILImage.Image,
    fmt: OutputFormatSpec,
    matte_rgb: tuple[int, int, int] = (255, 255, 255),
) -> PILImage.Image:
    if fmt.pil_format == "ICO":
        ico_img = image.convert("RGBA")
        if max(ico_img.width, ico_img.height) > 256:
            ico_img = ico_img.copy()
            ico_img.thumbnail((256, 256), Image.Resampling.LANCZOS)
        return ico_img

    if not fmt.supports_alpha:
        if has_transparency(image):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, matte_rgb)
            background.paste(rgba, mask=rgba.getchannel("A"))
            return background
        return image.convert("RGB")

    if fmt.pil_format == "GIF":
        return image.convert("RGBA")

    if image.mode not in ("RGB", "RGBA", "L", "LA"):
        return image.convert("RGBA" if has_transparency(image) else "RGB")
    return image


def encode_image_bytes(
    image: PILImage.Image,
    fmt: OutputFormatSpec,
    quality: int = 90,
    lossless: bool = False,
    matte_rgb: tuple[int, int, int] = (255, 255, 255),
) -> bytes:
    prepared = prepare_for_format(image, fmt, matte_rgb=matte_rgb)
    buf = io.BytesIO()
    save_kwargs: dict[str, object] = {}

    if fmt.pil_format == "JPEG":
        save_kwargs["quality"] = int(quality)
        save_kwargs["optimize"] = True
    elif fmt.pil_format == "WEBP":
        if lossless:
            save_kwargs["lossless"] = True
        else:
            save_kwargs["quality"] = int(quality)
    elif fmt.pil_format == "PNG":
        save_kwargs["optimize"] = True

    prepared.save(buf, format=fmt.pil_format, **save_kwargs)
    return buf.getvalue()


def save_image(
    image: PILImage.Image,
    dest_path: Path,
    fmt: OutputFormatSpec | None = None,
    quality: int = 90,
    lossless: bool = False,
    matte_rgb: tuple[int, int, int] = (255, 255, 255),
) -> int:
    if fmt is None:
        ext = dest_path.suffix.lower()
        fmt = next((f for f in OUTPUT_FORMATS if f.extension == ext), OUTPUT_FORMATS[0])
        if ext == ".jpeg":
            fmt = OUTPUT_FORMATS[1]
        elif ext == ".tif":
            fmt = OUTPUT_FORMATS[4]

    raw = encode_image_bytes(
        image,
        fmt=fmt,
        quality=quality,
        lossless=lossless,
        matte_rgb=matte_rgb,
    )
    dest_path.write_bytes(raw)
    return len(raw)


def enhance_image(
    image: PILImage.Image,
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    sharpness: float = 1.0,
    auto_contrast: bool = False,
    grayscale: bool = False,
) -> PILImage.Image:
    alpha = image.convert("RGBA").getchannel("A") if has_transparency(image) else None
    working = image.convert("RGB")

    if auto_contrast:
        working = ImageOps.autocontrast(working)
    if brightness != 1.0:
        working = ImageEnhance.Brightness(working).enhance(brightness)
    if contrast != 1.0:
        working = ImageEnhance.Contrast(working).enhance(contrast)
    if saturation != 1.0:
        working = ImageEnhance.Color(working).enhance(saturation)
    if sharpness != 1.0:
        working = ImageEnhance.Sharpness(working).enhance(sharpness)
    if grayscale:
        working = ImageOps.grayscale(working).convert("RGB")

    if alpha is not None:
        working = working.convert("RGBA")
        working.putalpha(alpha)

    return working


def resize_image(
    image: PILImage.Image,
    width: int,
    height: int,
    resample_name: str = "LANCZOS",
) -> PILImage.Image:
    resample = getattr(Image.Resampling, resample_name, Image.Resampling.LANCZOS)
    target_w = max(1, int(width))
    target_h = max(1, int(height))
    return image.resize((target_w, target_h), resample=resample)


def crop_image(
    image: PILImage.Image,
    x: int,
    y: int,
    width: int,
    height: int,
) -> PILImage.Image:
    left = max(0, min(int(x), image.width - 1))
    top = max(0, min(int(y), image.height - 1))
    right = max(left + 1, min(left + int(width), image.width))
    bottom = max(top + 1, min(top + int(height), image.height))
    return image.crop((left, top, right, bottom))
