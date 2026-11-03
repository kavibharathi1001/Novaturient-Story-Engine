from pathlib import Path
import struct
import zlib


class PNGTestProvider:
    """Creates real PNG files for local video integration tests."""

    def __init__(self, output_dir):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _chunk(kind: bytes, data: bytes) -> bytes:
        content = kind + data
        checksum = zlib.crc32(content) & 0xFFFFFFFF

        return (
            struct.pack(">I", len(data))
            + content
            + struct.pack(">I", checksum)
        )

    def generate(self, asset) -> str:
        width = max(1, min(asset.width, 320))
        height = max(1, min(asset.height, 180))

        pixels = b"".join(
            b"\x00" + b"\x50\x80\xA0" * width
            for _ in range(height)
        )

        png = (
            b"\x89PNG\r\n\x1a\n"
            + self._chunk(
                b"IHDR",
                struct.pack(
                    ">IIBBBBB",
                    width,
                    height,
                    8,
                    2,
                    0,
                    0,
                    0,
                ),
            )
            + self._chunk(b"IDAT", zlib.compress(pixels))
            + self._chunk(b"IEND", b"")
        )

        path = self.output_dir / f"{asset.asset_id}.png"
        path.write_bytes(png)

        return str(path)