"""Boneco neutro que anda e corre, com e sem defeito, para calibrar o medidor de locomoção.

Ele é feio de propósito: serve para julgar só o movimento. Não é Nara.
Na primeira calibração, até o movimento sem defeito foi reprovado. O sucessor é o gait.py; este fica
como exemplo do que o medidor precisa recusar.
"""

import numpy as np
from PIL import Image, ImageDraw

from ..delivery import Sheet

W, H = 72, 64
ANCHOR = (36, 58)
THIGH, SHIN = 13.0, 13.0
NEAR, FAR, BODY, DARK = (232, 214, 176, 255), (126, 108, 104, 255), (92, 124, 140, 255), (40, 44, 58, 255)

GAITS = {
    # quadros, ms por quadro, pixels por quadro, parte do ciclo no chão, altura do quadril, altura do pé no ar
    "walk": dict(n=16, ms=60, step=3.0, duty=0.56, hip=22.6, lift=5.0, lean=1, bob=1.0),
    "run": dict(n=12, ms=55, step=7.0, duty=0.25, hip=22.0, lift=10.0, lean=5, bob=2.0),
}
DEFECTS = ("slide", "float", "swap", "length")


def _foot(phase: float, g: dict) -> tuple[float, float, bool]:
    """Posição do pé em relação ao quadril no chão (x, altura) e se ele apoia."""
    reach = g["step"] * g["n"] * g["duty"] / 2
    if phase < g["duty"]:
        return reach - 2 * reach * phase / g["duty"], 0.0, True
    u = (phase - g["duty"]) / (1 - g["duty"])
    ease = u * u * (3 - 2 * u)
    return -reach + 2 * reach * ease, g["lift"] * np.sin(np.pi * u) ** 0.8 * (1.25 - 0.5 * u), False


def _knee(hip, foot, thigh=THIGH, shin=SHIN):
    """Joelho dobrado para a frente, por cinemática inversa."""
    d = foot - hip
    dist = min(np.hypot(*d), thigh + shin - 1e-3)
    a = (thigh**2 - shin**2 + dist**2) / (2 * dist)
    h = np.sqrt(max(thigh**2 - a**2, 0))
    u = d / np.hypot(*d)
    return hip + u * a + np.array([u[1], -u[0]]) * h


def _leg(draw, hip, knee, foot, color, toe):
    for a, b in ((hip, knee), (knee, foot)):
        draw.line([*np.round(a), *np.round(b)], fill=color, width=4)
    for p in (knee, hip):
        x, y = np.round(p)
        draw.ellipse([x - 1, y - 1, x + 2, y + 2], fill=color)
    x, y = np.round(foot)
    draw.rectangle([x - 2, y - 2, x + 5, y + 2 - toe], fill=color)


def sheet(gait: str, defect: str | None = None) -> Sheet:
    g = GAITS[gait]
    n = g["n"]
    frames, legs = [], []
    for i in range(n):
        phases = [(i / n) % 1, (i / n + 0.5) % 1]
        feet = [_foot(p, g) for p in phases]
        bob = g["bob"] * np.cos(4 * np.pi * (i / n - g["duty"] / 2))
        hip = np.array([ANCHOR[0], ANCHOR[1] - 3 - g["hip"] + bob])
        # O tornozelo fica 3 px acima da sola.
        ankles = [np.array([hip[0] + x, ANCHOR[1] - 3 - y]) for x, y, _ in feet]
        if defect == "float":
            rise = 3.0 + 1.5 * np.sin(2 * np.pi * i / n)
            hip[1] -= rise
            ankles = [a - [0, rise] for a in ankles]
        knees = [_knee(hip, a) for a in ankles]
        if defect == "length":
            s = 1 + 0.34 * np.sin(4 * np.pi * i / n + 0.6)
            knees = [hip + (k - hip) * (2 - s) for k in knees]
        colors = [NEAR, FAR]
        order = [0, 1]
        # A troca dura dois quadros, com as pernas abertas, como em quadros redesenhados do zero.
        start = 1 if gait == "walk" else n // 4
        if defect == "swap" and (i - start) % (n // 2) in (0, 1):
            order = [1, 0]

        im = Image.new("RGBA", (W, H))
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        chest = hip + [g["lean"], -14]
        head = chest + [1 + g["lean"] * 0.4, -9]
        swing = 7 if gait == "walk" else 9
        angle = np.sin(2 * np.pi * i / n + np.pi / 2)
        back_hand, front_hand = chest + [swing * angle, 11 - abs(angle) * 2], chest + [-swing * angle, 11 - abs(angle) * 2]
        d.line([*np.round(chest), *np.round(back_hand)], fill=FAR, width=3)
        k = order[1]
        _leg(d, hip, knees[k], ankles[k], colors[1], 0)
        k = order[0]
        _leg(d, hip, knees[k], ankles[k], colors[0], 0)
        d.line([*np.round(hip), *np.round(chest)], fill=BODY, width=10)
        x, y = np.round(chest)
        d.ellipse([x - 5, y - 4, x + 5, y + 4], fill=BODY)
        x, y = np.round(head)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=NEAR)
        d.rectangle([x + 2, y - 2, x + 3, y], fill=DARK)
        d.line([*np.round(chest), *np.round(front_hand)], fill=DARK, width=3)
        frames.append(np.asarray(im))

        entry = {}
        for name, k in zip(("near", "far"), order):
            entry[name] = {"hip": hip.tolist(), "knee": knees[k].tolist(), "foot": ankles[k].tolist()}
            entry[name] |= {"heel": (ankles[k] + [-2, 2]).tolist(), "toe": (ankles[k] + [5, 2]).tolist()}
        entry["near"] |= {"shoulder": chest.tolist(), "hand": front_hand.tolist()}
        entry["far"] |= {"shoulder": chest.tolist(), "hand": back_hand.tolist()}
        down = [name for name, k in zip(("near", "far"), order) if feet[k][2]]
        # No duplo apoio, vale a perna que acabou de pisar.
        if len(down) == 2:
            down = [max(("near", "far"), key=lambda s: entry[s]["foot"][0])]
        entry["support"] = down[0] if down else None
        legs.append(entry)

    speed = g["step"] / g["ms"] * 1000
    return Sheet(frames, [g["ms"]] * n, ANCHOR, True, speed * (1.6 if defect == "slide" else 1), legs)


def pairs() -> list[dict]:
    names = {
        "slide": "pé deslizando",
        "float": "pé flutuando",
        "swap": "pernas trocadas",
        "length": "perna que muda de tamanho",
    }
    out = [
        {"id": f"{gait}-{d}", "defect": names[d], "label": label, "clean": sheet(gait), "defective": sheet(gait, d)}
        for gait, label in (("walk", "Caminhada"), ("run", "Corrida"))
        for d in DEFECTS
    ]
    out.append({"id": "walk-same", "defect": None, "label": "Caminhada", "clean": sheet("walk"), "defective": sheet("walk")})
    return out
