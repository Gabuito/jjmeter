"""Leitura de uma entrega: uma pasta com delivery.json e os arquivos PNG e WAV que ele cita."""

import json
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image


class DeliveryError(ValueError):
    """A entrega não segue o formato, e a mensagem diz o que corrigir."""


@dataclass
class Sheet:
    """Uma animação: tira horizontal de quadros do mesmo tamanho."""

    frames: list[np.ndarray]  # cada um H x W x 4, uint8
    durations_ms: list[float]
    anchor: tuple[float, float]
    loop: bool
    speed_px_s: float = 0.0
    legs: list[dict] = field(default_factory=list)


def _inside(root: Path, name: str) -> Path:
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise DeliveryError(f"{name}: o arquivo precisa estar dentro da pasta da entrega")
    if not path.is_file():
        raise DeliveryError(f"{name}: arquivo não encontrado")
    return path


def read_image(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        if im.format != "PNG":
            raise DeliveryError(f"{path.name}: a imagem precisa ser PNG")
        return np.asarray(im.convert("RGBA"))


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    """Devolve amostras float64 em [-1, 1], no formato (n, canais), e a taxa."""
    try:
        with wave.open(str(path), "rb") as w:
            channels, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError) as e:
        raise DeliveryError(f"{path.name}: WAV PCM ilegível ({e})") from e
    if width == 2:
        x = np.frombuffer(raw, "<i2") / 32768.0
    elif width == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16
        x = (v - ((v & 0x800000) << 1)) / 8388608.0
    elif width == 1:
        x = (np.frombuffer(raw, np.uint8).astype(float) - 128) / 128.0
    else:
        raise DeliveryError(f"{path.name}: use WAV PCM de 16 ou 24 bits")
    return x.reshape(-1, channels), rate


def write_wav(path: Path, x: np.ndarray, rate: int = 44_100) -> None:
    x = np.asarray(x)
    channels = 1 if x.ndim == 1 else x.shape[1]
    data = np.round(np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


class Delivery:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        manifest = _inside(self.root, "delivery.json")
        try:
            self.data = json.loads(manifest.read_text("utf-8"))
        except json.JSONDecodeError as e:
            raise DeliveryError(f"delivery.json: JSON inválido na linha {e.lineno}") from e
        self.pieces: dict = self.data.get("pieces", {})

    def entry(self, piece_id: str) -> dict:
        if piece_id not in self.pieces:
            raise DeliveryError("peça ausente em delivery.json")
        return self.pieces[piece_id]

    def _field(self, entry: dict, name: str):
        if name not in entry:
            raise DeliveryError(f"falta o campo “{name}” em delivery.json")
        return entry[name]

    def image(self, name: str) -> np.ndarray:
        return read_image(_inside(self.root, name))

    def sheet(self, piece_id: str) -> Sheet:
        e = self.entry(piece_id)
        img = self.image(self._field(e, "file"))
        durations = [float(d) for d in self._field(e, "durations_ms")]
        n = len(durations)
        if n == 0 or img.shape[1] % n:
            raise DeliveryError(f"a largura da tira ({img.shape[1]} px) não se divide em {n} quadros iguais")
        if min(durations) <= 0:
            raise DeliveryError("toda duração de quadro precisa ser maior que zero")
        w = img.shape[1] // n
        anchor = self._field(e, "anchor")
        return Sheet(
            frames=[img[:, i * w : (i + 1) * w] for i in range(n)],
            durations_ms=durations,
            anchor=(float(anchor[0]), float(anchor[1])),
            loop=bool(e.get("loop", False)),
            speed_px_s=float(e.get("speed_px_s", 0)),
            legs=e.get("legs", []),
        )

    def layers(self) -> dict[str, np.ndarray]:
        return {k: self.image(v) for k, v in self._field(self.entry("scenery"), "layers").items()}

    def sounds(self, piece_id: str) -> list[tuple[np.ndarray, int]]:
        return [read_wav(_inside(self.root, f)) for f in self._field(self.entry(piece_id), "files")]
