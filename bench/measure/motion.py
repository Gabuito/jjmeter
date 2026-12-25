"""Medidas de locomoção: pé no chão, deslize, troca de pernas e tamanho das pernas.

Cada quadro informa quadril, joelho e pé das duas pernas, em pixels do quadro, e qual
delas apoia ("near" = perna mais próxima de quem vê, "far" = a outra, null = as duas no ar).
O personagem anda para a direita.
"""

from dataclasses import dataclass

import numpy as np

from ..delivery import DeliveryError, Sheet
from .image import opaque

LEGS = ("near", "far")
JOINTS = ("hip", "knee", "foot")


@dataclass
class Locomotion:
    slide_px: float
    contact_px: float
    swaps: int
    alternates: bool
    leg_length_px: float
    joints_off_sprite: int


def _joints(sheet: Sheet) -> np.ndarray:
    """(quadros, 2 pernas, 3 juntas, 2)."""
    if len(sheet.legs) != len(sheet.frames):
        raise DeliveryError(f"“legs” precisa ter {len(sheet.frames)} quadros e tem {len(sheet.legs)}")
    try:
        return np.array([[[f[leg][j] for j in JOINTS] for leg in LEGS] for f in sheet.legs], float)
    except (KeyError, TypeError, ValueError) as e:
        raise DeliveryError("“legs” precisa de near e far, cada uma com hip, knee e foot [x, y]") from e


def _sole(frame: np.ndarray, foot: np.ndarray, reach: int = 5) -> float | None:
    """Linha logo abaixo do pixel visível mais baixo perto do pé."""
    x0 = max(int(round(foot[0])) - reach, 0)
    y0 = max(int(round(foot[1])) - reach, 0)
    window = opaque(frame)[y0:, x0 : int(round(foot[0])) + reach + 1]
    rows = np.flatnonzero(window.any(axis=1))
    return None if rows.size == 0 else float(y0 + rows[-1] + 1)


def _touches(frame: np.ndarray, p: np.ndarray, reach: int = 3) -> bool:
    x, y = int(round(p[0])), int(round(p[1]))
    return bool(opaque(frame)[max(y - reach, 0) : y + reach + 1, max(x - reach, 0) : x + reach + 1].any())


def _count_swaps(joints: np.ndarray) -> int:
    """Quadros em que as pernas trocam de lugar.

    Prevê a posição de joelho e pé a partir dos dois quadros anteriores. Há troca quando a
    previsão de cada perna cai bem mais perto da outra perna do que dela mesma.
    """
    n = len(joints)
    if n < 4:
        return 0
    p = joints[:, :, 1:]
    swaps = 0
    for i in range(n):
        predicted = 2 * p[i - 1] - p[i - 2]
        straight = np.linalg.norm(p[i] - predicted, axis=-1).sum()
        crossed = np.linalg.norm(p[i][::-1] - predicted, axis=-1).sum()
        spread = np.linalg.norm(p[i][0] - p[i][1], axis=-1).sum()
        if spread > 6 and crossed < 0.5 * straight:
            swaps += 1
    return swaps


def locomotion(sheet: Sheet) -> Locomotion:
    joints = _joints(sheet)
    support = [f.get("support") for f in sheet.legs]
    if any(s not in (*LEGS, None) for s in support):
        raise DeliveryError("“support” precisa ser near, far ou null")
    n = len(sheet.frames)
    ground = sheet.anchor[1]

    contact, slide = [], []
    for i, s in enumerate(support):
        if s is None:
            continue
        k = LEGS.index(s)
        sole = _sole(sheet.frames[i], joints[i, k, 2])
        contact.append(float("inf") if sole is None else abs(sole - ground))
        nxt = (i + 1) % n
        if support[nxt] == s and (sheet.loop or nxt):
            travel = sheet.speed_px_s * sheet.durations_ms[i] / 1000
            slide.append(abs(joints[nxt, k, 2, 0] - joints[i, k, 2, 0] + travel))

    thigh = np.linalg.norm(joints[:, :, 1] - joints[:, :, 0], axis=-1)
    shin = np.linalg.norm(joints[:, :, 2] - joints[:, :, 1], axis=-1)
    both = np.stack([thigh, shin])
    off = sum(not _touches(sheet.frames[i], joints[i, k, j]) for i in range(n) for k in range(2) for j in (1, 2))
    order = [s for s in support if s]
    changes = sum(a != b for a, b in zip(order, order[1:] + order[:1]))
    return Locomotion(
        slide_px=max(slide, default=float("nan")),
        contact_px=max(contact, default=float("inf")),
        swaps=_count_swaps(joints),
        alternates=changes == 2,
        leg_length_px=float((both.max(axis=1) - both.min(axis=1)).max()),
        joints_off_sprite=off,
    )
