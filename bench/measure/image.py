"""Medidas de pixel: cor, altura, pixels soltos, contraste, luz viva e repetição."""

import numpy as np
from scipy import ndimage


def opaque(img: np.ndarray) -> np.ndarray:
    return img[..., 3] > 0


def palette(*images: np.ndarray) -> set[int]:
    """Cores visíveis, cada uma como um inteiro RGB."""
    out: set[int] = set()
    for img in images:
        rgb = img[opaque(img)][:, :3].astype(np.uint32)
        out.update(np.unique(rgb[:, 0] << 16 | rgb[:, 1] << 8 | rgb[:, 2]).tolist())
    return out


def has_partial_alpha(img: np.ndarray) -> bool:
    a = img[..., 3]
    return bool(((a > 0) & (a < 255)).any())


def height(img: np.ndarray) -> int:
    rows = np.flatnonzero(opaque(img).any(axis=1))
    return 0 if rows.size == 0 else int(rows[-1] - rows[0] + 1)


def _histogram(frames: list[np.ndarray]) -> dict[int, float]:
    rgb = np.concatenate([f[opaque(f)][:, :3] for f in frames]).astype(np.uint32)
    if rgb.size == 0:
        return {}
    values, counts = np.unique(rgb[:, 0] << 16 | rgb[:, 1] << 8 | rgb[:, 2], return_counts=True)
    return dict(zip(values.tolist(), (counts / counts.sum()).tolist()))


def color_drift(frames: list[np.ndarray], reference: list[np.ndarray]) -> float:
    """Metade da soma das diferenças de proporção de cada cor: 0 = igual, 1 = nada em comum."""
    a, b = _histogram(frames), _histogram(reference)
    return 0.5 * sum(abs(a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys())


def frame_difference(a: np.ndarray, b: np.ndarray) -> float:
    """Parte dos pixels visíveis que muda entre dois quadros."""
    seen = opaque(a) | opaque(b)
    changed = (a != b).any(axis=2) & seen
    return float(changed.sum() / max(seen.sum(), 1))


def loop_seam(frames: list[np.ndarray]) -> float:
    """Salto entre o último e o primeiro quadro, dividido pelo maior salto interno."""
    inner = [frame_difference(a, b) for a, b in zip(frames, frames[1:])]
    biggest = max(inner, default=0)
    seam = frame_difference(frames[-1], frames[0])
    return seam / biggest if biggest else (0.0 if seam == 0 else float("inf"))


def stray_pixels(img: np.ndarray) -> float:
    """Parte do sprite formada por grupos isolados de 1 ou 2 pixels."""
    mask = opaque(img)
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return 0.0
    sizes = np.bincount(labels.ravel())[1:]
    return float(sizes[sizes <= 2].sum() / mask.sum())


def luminance(rgb: np.ndarray) -> np.ndarray:
    """Luminância relativa da WCAG, de 0 a 1."""
    c = rgb[..., :3].astype(float) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722])


def flatten(layers: list[np.ndarray]) -> np.ndarray:
    """Empilha camadas do mesmo tamanho, do fundo para a frente."""
    out = np.zeros((*layers[0].shape[:2], 3), np.uint8)
    for layer in layers:
        m = opaque(layer)
        out[m] = layer[m][:, :3]
    return out


def contrast_positions(sprite, anchor, background, ground_y, step=16) -> np.ndarray:
    """Razão de contraste entre o sprite e uma borda de 6 px em volta dele, ao longo do trecho."""
    mask = opaque(sprite)
    pad = 6
    padded = np.pad(mask, pad)
    ring = ndimage.binary_dilation(padded, iterations=pad) & ~padded
    inside = float(luminance(sprite)[mask].mean())
    bg = luminance(background)
    h, w = padded.shape
    top = int(round(ground_y - anchor[1])) - pad
    ys, xs = np.nonzero(ring)
    out = []
    for left in range(0, bg.shape[1] - w + 1, step):
        y, x = ys + top, xs + left
        ok = (y >= 0) & (y < bg.shape[0])
        around = float(bg[y[ok], x[ok]].mean())
        hi, lo = max(inside, around), min(inside, around)
        out.append((hi + 0.05) / (lo + 0.05))
    return np.array(out)


def liveliness(rgb: np.ndarray) -> np.ndarray:
    """Brilho somado à saturação, por pixel."""
    c = rgb[..., :3].astype(float) / 255
    hi, lo = c.max(axis=-1), c.min(axis=-1)
    return hi + np.where(hi > 0, (hi - lo) / np.maximum(hi, 1e-9), 0) * hi


def light_rank(light: np.ndarray, background: np.ndarray) -> float:
    """Parte da cena mais viva que a luz. 0 = nada na cena supera a luz de Nara."""
    lit = np.percentile(liveliness(light[opaque(light)][:, :3]), 90)
    return float((liveliness(background) > lit).mean())


def tile_repetition(layer: np.ndarray, size: int = 16) -> float:
    """Parte dos blocos com conteúdo que é cópia exata de outro bloco."""
    h, w = layer.shape[0] // size, layer.shape[1] // size
    seen: dict[bytes, int] = {}
    total = 0
    for y in range(h):
        for x in range(w):
            tile = layer[y * size : (y + 1) * size, x * size : (x + 1) * size]
            if not opaque(tile).any():
                continue
            total += 1
            key = tile.tobytes()
            seen[key] = seen.get(key, 0) + 1
    return sum(c - 1 for c in seen.values()) / total if total else 0.0
