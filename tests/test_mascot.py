import io

from gribouilleged.icons import mascot_png_bytes


def test_mascot_icon_is_valid_png():
    Image = __import__("pytest").importorskip("PIL.Image")
    for size in (48, 256):
        data = mascot_png_bytes(size)
        im = Image.open(io.BytesIO(data))
        assert im.format == "PNG" and im.size == (size, size)
        assert im.mode == "RGBA"
