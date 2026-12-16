"""RealCloset 워드마크는 최종 AI 착장 파일에만 한 번 합성한다."""
import io
from pathlib import Path

from PIL import Image


_WORDMARK = Path(__file__).resolve().parents[1] / "assets" / "realcloset-wordmark.png"


def stamp_look(png: bytes) -> bytes:
    # 승인한 928×1152 시안의 Outfit 600, 64% 불투명도는 PNG에 포함돼 있다.
    with Image.open(io.BytesIO(png)) as source:
        photo = source.convert("RGB")
    scale = photo.width / 928
    with Image.open(_WORDMARK) as asset:
        size = tuple(max(1, round(dim * scale)) for dim in asset.size)
        mark = asset.resize(size, Image.Resampling.LANCZOS)
    x = photo.width - round(32 * scale) - mark.width
    y = photo.height - round(31 * photo.height / 1152) - mark.height
    photo.paste(mark, (x, y), mark)
    result = io.BytesIO()
    photo.save(result, format="PNG")
    return result.getvalue()
