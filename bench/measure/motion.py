"""Medidas de locomoção: pé no chão, deslize, pernas coerentes e amplitude do movimento.

Cada quadro informa quadril, joelho, tornozelo, calcanhar e ponta do pé das duas pernas, em
pixels do quadro, e qual delas apoia ("near" = perna mais próxima de quem vê, "far" = a outra,
null = as duas no ar). Ombro e mão são opcionais. O personagem anda para a direita.
"""

from dataclasses import dataclass

import numpy as np

from ..delivery import DeliveryError, Sheet
from .image import opaque

LEGS = ("near", "far")
JOINTS = ("hip", "knee", "foot", "heel", "toe")
FOOT, HEEL, TOE = 2, 3, 4


@dataclass
class Locomotion:
    slide_px: float
    contact_px: float
    swaps: int
    alternates: bool
    leg_length_px: float
    joints_off_sprite: int
    spread: float  # maior distância entre os pés, em comprimentos de perna
    recovery: float  # maior altura do pé enquanto está atrás do quadril, em comprimentos de perna
    foot_turn_deg: float  # quanto o ângulo do pé muda no ciclo
    arm_swing: float | None  # alcance da mão, em comprimentos de perna; None se não informado
    arms_oppose: bool | None  # cada braço vai para o lado contrário da perna do mesmo lado
    lean_deg: float | None  # inclinação média do tronco para a frente; None sem os ombros


def _joints(sheet: Sheet) -> np.ndarray:
    """(quadros, 2 pernas, 5 pontos, 2)."""
    if len(sheet.legs) != len(sheet.frames):
        raise DeliveryError(f"“legs” precisa ter {len(sheet.frames)} quadros e tem {len(sheet.legs)}")
    try:
        return np.array([[[f[leg][j] for j in JOINTS] for leg in LEGS] for f in sheet.legs], float)
    except (KeyError, TypeError, ValueError) as e:
        raise DeliveryError("“legs” precisa de near e far, cada uma com hip, knee, foot, heel e toe [x, y]") from e


def _sole(frame: np.ndarray, foot: np.ndarray, reach: int = 2) -> float | None:
    """Linha logo abaixo do pixel visível mais baixo entre o calcanhar e a ponta do pé."""
    x0 = max(int(round(foot[:, 0].min())) - reach, 0)
    y0 = max(int(round(foot[:, 1].min())) - reach, 0)
    window = opaque(frame)[y0:, x0 : int(round(foot[:, 0].max())) + reach + 1]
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
    p = joints[:, :, 1 : FOOT + 1]
    swaps = 0
    for i in range(n):
        predicted = 2 * p[i - 1] - p[i - 2]
        straight = np.linalg.norm(p[i] - predicted, axis=-1).sum()
        crossed = np.linalg.norm(p[i][::-1] - predicted, axis=-1).sum()
        spread = np.linalg.norm(p[i][0] - p[i][1], axis=-1).sum()
        if spread > 6 and crossed < 0.5 * straight:
            swaps += 1
    return swaps


def _arms(sheet: Sheet, joints: np.ndarray, leg: float) -> tuple[float | None, bool | None]:
    swings, opposed = [], []
    for k, side in enumerate(LEGS):
        if not all("shoulder" in f[side] and "hand" in f[side] for f in sheet.legs):
            continue
        hand = np.array([np.subtract(f[side]["hand"], f[side]["shoulder"]) for f in sheet.legs], float)
        foot = joints[:, k, FOOT, 0] - joints[:, k, 0, 0]
        swings.append(np.hypot(*np.ptp(hand, axis=0)) / leg)
        opposed.append(np.ptp(hand[:, 0]) > 0 and np.corrcoef(hand[:, 0], foot)[0, 1] < 0)
    # Um braço pode estar ocupado, então basta o que mais balança.
    return (float(max(swings)), bool(opposed[int(np.argmax(swings))])) if swings else (None, None)


def _lean(sheet: Sheet) -> float | None:
    trunks = [
        np.subtract(f[side]["shoulder"], f[side]["hip"]) for f in sheet.legs for side in LEGS if "shoulder" in f[side]
    ]
    if not trunks:
        return None
    x, y = np.mean(trunks, axis=0)
    return float(np.degrees(np.arctan2(x, -y)))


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
        sole = _sole(sheet.frames[i], joints[i, k, FOOT:])
        contact.append(float("inf") if sole is None else abs(sole - ground))
        nxt = (i + 1) % n
        if support[nxt] == s and (sheet.loop or nxt):
            travel = sheet.speed_px_s * sheet.durations_ms[i] / 1000
            # O pé rola do calcanhar à ponta, então basta uma parte dele ficar parada no chão.
            moved = np.abs(joints[nxt, k, FOOT:, 0] - joints[i, k, FOOT:, 0] + travel)
            slide.append(float(moved.min()))

    thigh = np.linalg.norm(joints[:, :, 1] - joints[:, :, 0], axis=-1)
    shin = np.linalg.norm(joints[:, :, 2] - joints[:, :, 1], axis=-1)
    both = np.stack([thigh, shin])
    leg = float((thigh + shin).mean())
    behind = joints[:, :, FOOT, 0] < joints[:, :, 0, 0]
    height = np.where(behind, ground - joints[:, :, FOOT, 1], 0)
    sole = joints[:, :, TOE] - joints[:, :, HEEL]
    turn = np.degrees(np.unwrap(np.arctan2(-sole[..., 1], sole[..., 0]), axis=0))
    arm_swing, arms_oppose = _arms(sheet, joints, leg)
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
        spread=float(np.abs(joints[:, 0, FOOT, 0] - joints[:, 1, FOOT, 0]).max() / leg),
        recovery=float(height.max() / leg),
        foot_turn_deg=float(np.ptp(turn, axis=0).max()),
        arm_swing=arm_swing,
        arms_oppose=arms_oppose,
        lean_deg=_lean(sheet),
    )
