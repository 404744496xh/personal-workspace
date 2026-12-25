import base64
import sys

import pytest

from app.core.errors import ApiError
from app.modules.toolbox import service
from tests.helpers import PREFIX

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32
PNG_DATA_URL = "data:image/png;base64," + base64.b64encode(PNG_BYTES).decode()


async def test_ocr_returns_recognized_text(client, monkeypatch):
    async def fake_recognize(image_base64: str) -> str:
        assert image_base64 == PNG_DATA_URL
        return "Hello OCR 2026\n截图识别测试：订单号 A-1024"

    monkeypatch.setattr(service, "recognize_screenshot", fake_recognize)
    response = await client.post(
        f"{PREFIX}/toolbox/ocr", json={"imageBase64": PNG_DATA_URL}
    )
    assert response.status_code == 200
    assert response.json() == {"text": "Hello OCR 2026\n截图识别测试：订单号 A-1024"}


async def test_ocr_rejects_empty_or_invalid_image(client):
    empty = await client.post(f"{PREFIX}/toolbox/ocr", json={"imageBase64": ""})
    assert empty.status_code == 400

    not_base64 = await client.post(
        f"{PREFIX}/toolbox/ocr", json={"imageBase64": "not-base64!!"}
    )
    assert not_base64.status_code == 400

    not_image = await client.post(
        f"{PREFIX}/toolbox/ocr",
        json={"imageBase64": base64.b64encode(b"plain text").decode()},
    )
    assert not_image.status_code == 400
    assert "PNG" in not_image.json()["error"]["message"]


async def test_ocr_rejects_oversized_image(client, monkeypatch):
    monkeypatch.setattr(service, "MAX_IMAGE_BYTES", 8)
    response = await client.post(
        f"{PREFIX}/toolbox/ocr", json={"imageBase64": PNG_DATA_URL}
    )
    assert response.status_code == 413


def test_ocr_requires_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(ApiError) as exc:
        service.powershell_executable()
    assert exc.value.status_code == 503


def test_join_ocr_lines_merges_words_by_spacing():
    lines = [
        {
            "words": [
                {"t": "Hello", "x": 26, "y": 26, "w": 64, "h": 22},
                {"t": "OCR", "x": 100, "y": 28, "w": 57, "h": 20},
                {"t": "2026", "x": 166, "y": 28, "w": 62, "h": 20},
            ]
        },
        {
            "words": [
                {"t": "截", "x": 24, "y": 76, "w": 27, "h": 25},
                {"t": "图", "x": 54, "y": 77, "w": 23, "h": 24},
                {"t": "识", "x": 80, "y": 76, "w": 27, "h": 25},
                {"t": "别", "x": 108, "y": 76, "w": 25, "h": 25},
                {"t": "测", "x": 137, "y": 76, "w": 25, "h": 25},
                {"t": "试", "x": 163, "y": 76, "w": 27, "h": 25},
                {"t": "：", "x": 195, "y": 83, "w": 4, "h": 15},
                {"t": "订", "x": 217, "y": 75, "w": 27, "h": 26},
                {"t": "单", "x": 244, "y": 75, "w": 27, "h": 25},
                {"t": "号", "x": 271, "y": 77, "w": 27, "h": 23},
                {"t": "A-1024", "x": 307, "y": 78, "w": 95, "h": 20},
            ]
        },
    ]
    assert service.join_ocr_lines(lines) == "Hello OCR 2026\n截图识别测试：订单号 A-1024"


def test_decode_image_accepts_bare_base64():
    payload, suffix = service.decode_image_data(base64.b64encode(PNG_BYTES).decode())
    assert payload == PNG_BYTES
    assert suffix == ".png"
