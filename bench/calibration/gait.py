"""Segundo manequim: caminhada e corrida com articulação de verdade.

Nasceu da primeira calibração, em que os movimentos "limpos" do walker.py também foram
reprovados: pé fixo em um ângulo, pernas que não ficam para trás e braços tímidos.

Tudo é medido em comprimentos de perna e em fração do ciclo, onde 0 é o instante em que o pé toca o chão.
As poses partem dos ângulos descritos em https://www.physio-pedia.com/Running_Biomechanics e do
tempo de apoio de https://pubmed.ncbi.nlm.nih.gov/7416353/, com exagero de animação.
"""

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import CubicSpline, PchipInterpolator

from ..delivery import Sheet

LEG = 26.0  # quadril ao tornozelo, em pixels
THIGH = SHIN = LEG / 2
HEEL, BALL, ANKLE = 2.6, 4.6, 3.2  # do tornozelo ao calcanhar, à bola do pé e à sola
W, H, ANCHOR = 104, 76, (50, 68)
SCALE = 6

NEAR, NEAR_SHADE = (236, 214, 170), (202, 170, 128)
FAR = (124, 102, 104)
SHIRT, SHIRT_SHADE, SHIRT_FAR = (84, 132, 150), (62, 100, 120), (58, 78, 96)
BOOT, BOOT_FAR = (74, 58, 62), (58, 48, 56)
DARK = (34, 34, 46)


@dataclass(frozen=True)
class Gait:
    frames: int
    ms: float
    duty: float  # parte do ciclo com o pé no chão
    front: float  # onde o pé pousa, à frente do quadril
    back: float  # onde ele deixa o chão, atrás
    hip: tuple  # (fase dentro de meio ciclo, altura do quadril)
    pitch: tuple  # (fase, ângulo do pé em graus; positivo = ponta para cima)
    swing: tuple  # (fase, flexão do quadril, flexão do joelho)
    lean: float
    arm: float  # amplitude do ombro, em graus
    arm_center: float
    elbow: tuple  # flexão com o braço atrás e à frente


WALK = Gait(
    frames=10,
    ms=85,
    duty=0.6,
    front=0.46,
    back=-0.56,
    hip=((0, 0.92), (0.06, 0.91), (0.28, 0.99), (0.42, 0.96)),
    pitch=((0, 20), (0.08, 0), (0.36, 0), (0.6, -52), (0.68, -48), (0.8, -12), (0.92, 16)),
    swing=((0.7, 12, 62), (0.8, 27, 56), (0.9, 30, 24)),
    lean=3,
    arm=30,
    arm_center=0,
    elbow=(12, 34),
)
RUN = Gait(
    frames=10,
    ms=62,
    duty=0.32,
    front=0.42,
    back=-0.66,
    hip=((0, 0.94), (0.11, 0.85), (0.3, 0.97), (0.41, 1.03)),
    pitch=((0, 12), (0.05, 0), (0.15, 0), (0.32, -58), (0.45, -84), (0.6, -88), (0.72, -48), (0.85, -6), (0.95, 14)),
    swing=((0.42, -14, 48), (0.52, 2, 92), (0.62, 26, 116), (0.72, 48, 104), (0.82, 57, 72), (0.92, 48, 30)),
    lean=18,  # com 13 graus, a pessoa pediu mais inclinação
    arm=60,
    arm_center=-8,
    elbow=(78, 104),
)
GAITS = {"walk": WALK, "run": RUN}
FLAWS = ("fixed_foot", "short_recovery", "stiff_arms")


def _loop(points, kind):
    """Curva contínua que volta ao começo."""
    t, v = np.array([p[0] for p in points], float), np.array([p[1:] for p in points], float)
    if kind is CubicSpline:
        return CubicSpline(np.r_[t, t[0] + 1], np.r_[v, v[:1]], bc_type="periodic")
    around = np.concatenate([t - 1, t, t + 1]), np.concatenate([v, v, v])
    return PchipInterpolator(*around)


def _turn(v, degrees):
    a = np.radians(degrees)
    return np.array([v[0] * np.cos(a) + v[1] * np.sin(a), -v[0] * np.sin(a) + v[1] * np.cos(a)])


class Walker:
    """Poses em pixels, com y para baixo, chão em 0 e quadril em x = 0."""

    def __init__(self, gait: Gait, flaws: tuple[str, ...] = ()):
        self.g, self.flaws = gait, flaws
        self.step = (gait.front - gait.back) * LEG / gait.duty / gait.frames  # px por quadro
        half = [(p / 0.5, h) for p, h in gait.hip]
        self._hip = _loop(half, CubicSpline)
        self._pitch = _loop(gait.pitch, PchipInterpolator)
        self._ankle = self._ankle_path()

    def hip(self, phase: float) -> float:
        return -ANKLE - float(self._hip((phase / 0.5) % 1)[0]) * LEG

    def pitch(self, phase: float) -> float:
        return 0.0 if "fixed_foot" in self.flaws else float(self._pitch(phase % 1)[0])

    def _planted(self, phase: float) -> np.ndarray:
        """Tornozelo durante o apoio: o pé gira no calcanhar, assenta e depois gira na bola do pé."""
        flat = (self.g.front + (self.g.back - self.g.front) * phase / self.g.duty) * LEG
        angle = self.pitch(phase)
        pivot = np.array([-HEEL if angle > 0 else BALL, ANKLE])
        return np.array([flat, -ANKLE]) + pivot - _turn(pivot, angle)

    def _ankle_path(self):
        points = []
        for p in np.linspace(0, self.g.duty, 9):
            points.append((p, *(self._planted(p) - [0, self.hip(p)])))
        for p, h, k in self.g.swing:
            if "short_recovery" in self.flaws:
                k = 20 + 0.35 * k
            a, b = np.radians(h), np.radians(h - k)
            points.append((p, THIGH * np.sin(a) + SHIN * np.sin(b), THIGH * np.cos(a) + SHIN * np.cos(b)))
        return _loop(points, CubicSpline)

    def leg(self, phase: float) -> dict:
        phase %= 1
        hip = np.array([0.0, self.hip(phase)])
        down = phase < self.g.duty
        ankle = self._planted(phase) if down else hip + self._ankle(phase)
        return self._pose(hip, ankle, self.pitch(phase), down)

    def _pose(self, hip, ankle, angle, down) -> dict:
        d = ankle - hip
        reach = np.hypot(*d)
        if reach > LEG * 0.998:  # perna esticada: o quadril não alcança, então o tornozelo cede
            ankle = hip + d * LEG * 0.998 / reach
            d = ankle - hip
            reach = LEG * 0.998
        u = d / reach
        knee = hip + d / 2 + np.array([u[1], -u[0]]) * np.sqrt(max(THIGH**2 - (reach / 2) ** 2, 0))
        heel, ball = (ankle + _turn(np.array([x, ANKLE]), angle) for x in (-HEEL, BALL))
        if not down:  # no ar, a ponta do pé nunca raspa no chão
            tip = ball + _turn(np.array([3.0, 0]), angle * 0.8)
            low = max(heel[1], ball[1], tip[1]) + 0.8
            if low > 0:
                return self._pose(hip, ankle - [0, low + 0.01], angle, down)
        # Os dedos dobram: ficam no chão enquanto o calcanhar sobe.
        toe = ball + _turn(np.array([3.0, 0]), angle * (0.25 if down and angle < 0 else 0.8))
        return {"hip": hip, "knee": knee, "foot": ankle, "heel": heel, "ball": ball, "toe": toe, "down": down}

    def arm(self, phase: float) -> dict:
        """Braço do mesmo lado de uma perna que está em `phase`: vai para o lado contrário dela."""
        g = self.g
        size = 0.28 if "stiff_arms" in self.flaws else 1
        beat = np.cos(2 * np.pi * (phase - (0.88 if g is RUN else 0.98)))
        follow = np.cos(2 * np.pi * (phase - (0.88 if g is RUN else 0.98) - 0.06))
        lean = np.radians(g.lean)
        shoulder = np.array([0, self.hip(phase)]) + 15.5 * np.array([np.sin(lean), -np.cos(lean)]) + [-1.6 * beat * size, 0]
        upper = np.radians(g.arm_center - g.arm * size * beat)
        bend = np.radians(np.interp(-follow * size, (-1, 1), g.elbow))
        elbow = shoulder + 9.0 * np.array([np.sin(upper), np.cos(upper)])
        hand = elbow + 8.5 * np.array([np.sin(upper + bend), np.cos(upper + bend)])
        return {"shoulder": shoulder, "elbow": elbow, "hand": hand}


def _pixels(big: Image.Image) -> np.ndarray:
    """Reduz escolhendo a cor mais comum de cada bloco, sem criar cores novas."""
    a = np.asarray(big).astype(np.uint32)
    code = (a[..., 3] > 0) * (1 + (a[..., 0] << 16 | a[..., 1] << 8 | a[..., 2]))
    blocks = code.reshape(H, SCALE, W, SCALE).swapaxes(1, 2).reshape(H, W, -1)
    colors = np.unique(code)
    votes = np.stack([(blocks == c).sum(axis=2) for c in colors])
    votes[colors == 0] = np.where(votes[colors == 0] * 2 > SCALE * SCALE, 10**6, 0)
    best = colors[votes.argmax(axis=0)]
    rgb = np.maximum(best.astype(np.int64) - 1, 0)
    return np.dstack([rgb >> 16 & 255, rgb >> 8 & 255, rgb & 255, (best > 0) * 255]).astype(np.uint8)


def _limb(draw, a, b, ra, rb, color):
    a, b = np.asarray(a) * SCALE, np.asarray(b) * SCALE
    ra, rb = ra * SCALE, rb * SCALE
    d = b - a
    n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-6)
    draw.polygon([tuple(p) for p in (a + n * ra, b + n * rb, b - n * rb, a - n * ra)], fill=color)
    for (x, y), r in ((a, ra), (b, rb)):
        draw.ellipse([x - r, y - r, x + r, y + r], fill=color)


def _frame(near, far, near_arm, far_arm, lean) -> np.ndarray:
    big = Image.new("RGBA", (W * SCALE, H * SCALE))
    d = ImageDraw.Draw(big)
    at = lambda p: np.asarray(p) + ANCHOR  # noqa: E731

    def leg(j, skin, boot):
        _limb(d, at(j["hip"]), at(j["knee"]), 3.0, 2.2, skin)
        _limb(d, at(j["knee"]), at(j["foot"]), 2.2, 1.7, skin)
        mid = (j["heel"] + j["ball"]) / 2 * 0.5 + j["foot"] * 0.5
        # A bota sobe 1,3 px acima da linha da sola para que a sola encoste no chão, sem afundar.
        up = np.array([0, -1.3])
        _limb(d, at(j["foot"]), at(mid), 2.1, 2.0, boot)
        _limb(d, at(j["heel"] + up), at(j["ball"] + up), 1.3, 1.3, boot)
        _limb(d, at(j["ball"] + up), at(j["toe"] + up), 1.3, 1.0, boot)

    def arm(j, sleeve, skin):
        _limb(d, at(j["shoulder"]), at(j["elbow"]), 2.1, 1.7, sleeve)
        _limb(d, at(j["elbow"]), at(j["hand"]), 1.6, 1.3, skin)
        _limb(d, at(j["hand"]), at(j["hand"]), 1.7, 1.7, skin)

    a = np.radians(lean)
    up = np.array([np.sin(a), -np.cos(a)])
    side = np.array([np.cos(a), np.sin(a)])
    hip = near["hip"]
    chest, neck = hip + 13.5 * up, hip + 18 * up
    head = hip + 23.2 * up + 1.2 * side
    arm(far_arm, SHIRT_FAR, FAR)
    leg(far, FAR, BOOT_FAR)
    _limb(d, at(chest), at(neck), 1.8, 1.6, NEAR_SHADE)
    _limb(d, at(hip), at(chest), 3.6, 4.6, SHIRT)
    _limb(d, at(hip - 2.2 * side), at(chest - 3 * side), 1.4, 1.6, SHIRT_SHADE)
    leg(near, NEAR, BOOT)
    _limb(d, at(head), at(head + 0.6 * up), 4.9, 4.6, NEAR)
    _limb(d, at(head - 3.4 * side - 1.0 * up), at(head - 3.0 * side + 2.2 * up), 1.6, 1.8, DARK)
    _limb(d, at(head + 3.6 * up - 2 * side), at(head + 3.8 * up + 1.6 * side), 1.6, 1.2, DARK)
    _limb(d, at(head + 2.6 * side + 0.8 * up), at(head + 2.6 * side - 0.6 * up), 0.6, 0.6, DARK)
    arm(near_arm, SHIRT_SHADE, NEAR)
    return _pixels(big)


def sheet(name: str, *flaws: str) -> Sheet:
    walker = Walker(GAITS[name], flaws)
    g = walker.g
    frames, legs = [], []
    for i in range(g.frames):
        p = i / g.frames
        near, far = walker.leg(p), walker.leg(p + 0.5)
        near_arm, far_arm = walker.arm(p), walker.arm(p + 0.5)
        frames.append(_frame(near, far, near_arm, far_arm, g.lean))
        entry = {}
        for side, leg, arm in (("near", near, near_arm), ("far", far, far_arm)):
            entry[side] = {k: (np.asarray(leg[k]) + ANCHOR).round(2).tolist() for k in ("hip", "knee", "foot", "heel", "toe")}
            entry[side] |= {k: (np.asarray(arm[k]) + ANCHOR).round(2).tolist() for k in ("shoulder", "hand")}
        down = [s for s, leg in (("near", near), ("far", far)) if leg["down"]]
        if len(down) == 2:  # no duplo apoio, vale a perna que acabou de pisar
            down = [max(down, key=lambda s: entry[s]["foot"][0])]
        entry["support"] = down[0] if down else None
        legs.append(entry)
    return Sheet(frames, [g.ms] * g.frames, ANCHOR, True, walker.step / g.ms * 1000, legs)
