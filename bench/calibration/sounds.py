"""Pares de som para calibrar o medidor: um limpo e outro com um único defeito proposital.

Estes sons servem só ao teste. Eles não são assets da PoC nem fazem parte do JJmeter.
"""

import numpy as np
from scipy import signal

RATE = 44_100


def _t(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _fade(x: np.ndarray, ms: float = 40) -> np.ndarray:
    n = int(ms / 1000 * RATE)
    x = x.copy()
    x[-n:] *= np.cos(np.linspace(0, np.pi / 2, n)) ** 2
    return x


def _room(x: np.ndarray, seed: int, amount: float = 0.12) -> np.ndarray:
    """Reflexões esparsas e escuras, para o som não ficar colado no ouvido."""
    r = np.random.default_rng(seed)
    n = int(0.25 * RATE)
    ir = np.zeros(n)
    times = np.sort(r.uniform(0.004, 0.25, 220))
    ir[(times * RATE).astype(int) % n] = r.normal(0, 1, 220) * np.exp(-times / 0.06)
    ir = signal.sosfilt(signal.butter(1, 3500, fs=RATE, output="sos"), ir)
    wet = signal.fftconvolve(x, ir)[: len(x)]
    return x + amount * wet * np.abs(x).max() / max(np.abs(wet).max(), 1e-9)


def _modes(t, freqs, decays, gains, seed=0):
    phase = np.random.default_rng(seed).uniform(0, 0.4, len(freqs))
    return sum(g * np.sin(2 * np.pi * f * t + p) * np.exp(-t / d) for f, d, g, p in zip(freqs, decays, gains, phase))


def hull_step() -> np.ndarray:
    """Bota pesada em casco de metal."""
    t = _t(0.9)
    x = _modes(
        t,
        [92, 187, 341, 528, 803, 1167, 1630, 2240, 3110],
        [0.09, 0.22, 0.26, 0.2, 0.16, 0.12, 0.08, 0.05, 0.03],
        [1.3, 0.8, 0.6, 0.5, 0.35, 0.25, 0.16, 0.1, 0.05],
    )
    x *= 1 - np.exp(-t / 0.0012)
    return _fade(_room(x, 3))


def grains(seconds, count, spread, freqs, ring, seed, density_decay):
    """Estalos curtos e separados, cada um com altura e força próprias."""
    r = np.random.default_rng(seed)
    n = int(seconds * RATE)
    x = np.zeros(n)
    for _ in range(count):
        start = r.exponential(spread)
        length = int(RATE * 0.02)
        i = int(start * RATE)
        if i + length >= n:
            continue
        k = np.arange(length) / RATE
        f = np.exp(r.uniform(np.log(freqs[0]), np.log(freqs[1])))
        env = (1 - np.exp(-k / 0.0002)) * np.exp(-k / r.uniform(*ring))
        x[i : i + length] += r.lognormal(0, 0.8) * np.exp(-start / density_decay) * np.sin(2 * np.pi * f * k) * env
    return x


def salt_step(seed: int = 11) -> np.ndarray:
    """Bota afundando em crosta de sal: baque grave e grãos que cedem."""
    t = _t(0.55)
    thud = np.sin(2 * np.pi * (70 * t + 45 * 0.03 * (1 - np.exp(-t / 0.03)))) * np.exp(-t / 0.05)
    crust = grains(0.55, 150, 0.07, (700, 5200), (0.0006, 0.0025), seed, 0.14)
    return _fade(_room(0.8 * thud / np.abs(thud).max() + 0.75 * crust / np.abs(crust).max(), 5, 0.08))


def shell_break(seed: int = 21) -> np.ndarray:
    """Concha que racha e solta cacos."""
    t = _t(0.95)
    crack = _modes(t, [410, 930, 1480, 2330, 3620], [0.05, 0.04, 0.03, 0.02, 0.012], [1, 0.8, 0.6, 0.45, 0.3])
    shards = grains(0.95, 75, 0.16, (1500, 6800), (0.002, 0.007), seed, 0.3)
    return _fade(_room(crack / np.abs(crack).max() + 0.6 * shards / np.abs(shards).max(), 7, 0.1))


def _partials(phase, inst_freq, gains):
    """Soma harmônicos e apaga cada um antes de ele passar de 18 kHz."""
    out = np.zeros_like(phase)
    for k, g in gains:
        out += g * np.clip((18000 - k * inst_freq) / 2000, 0, 1) * np.sin(k * phase)
    return out


def lantern_note(aliased: bool = False) -> np.ndarray:
    """Nota brilhante da lanterna, que some devagar."""
    t = _t(1.2)
    f = 1244.5 * np.ones_like(t)
    phase = 2 * np.pi * np.cumsum(f) / RATE
    env = (1 - np.exp(-t / 0.004)) * np.exp(-t / 0.28)
    if aliased:  # a mesma nota, calculada sem limitar a frequência
        x = 2 * ((phase / (2 * np.pi)) % 1) - 1
        return _fade(-x * env * 0.64)
    return _fade(_partials(phase, f, [(k, 0.64 * 2 / np.pi / k) for k in range(1, 15)]) * env)


def light_shot(square: bool = False) -> np.ndarray:
    """Tiro de luz: queda rápida de altura."""
    t = _t(0.45)
    f = 380 + 900 * np.exp(-t / 0.06)
    phase = 2 * np.pi * np.cumsum(f) / RATE
    env = (1 - np.exp(-t / 0.003)) * np.exp(-t / 0.11)
    if square:
        x = _partials(phase, f, [(k, 1 / k) for k in range(1, 61, 2)])
        return _fade(x * env)
    detuned = _partials(phase * 1.004, f, [(1, 0.6), (2, 0.25)])
    x = _partials(phase, f, [(1, 1), (2, 0.35), (3, 0.12), (4, 0.05)]) + detuned
    ping = _modes(t, [2310, 3470], [0.05, 0.03], [0.22, 0.1])
    return _fade(_room((x + ping) * env, 9, 0.15))


# --- Segunda leva: menos pureza -------------------------------------------------
# Na primeira calibração, o passo no casco com um pouco de ruído foi preferido ao limpo, e a nota
# e o tiro sem defeito também incomodaram. Estas versões somam contato, corpo denso e espaço.


def _plate(t, lowest, count, spread, decay, damping, seed):
    """Corpo denso: muitos modos, irregulares, e os agudos somem antes dos graves."""
    r = np.random.default_rng(seed)
    f = lowest * (1 + spread * np.arange(count) ** 1.25) * r.uniform(0.96, 1.04, count)
    f = f[f < 15000]
    d = decay / (1 + (f / damping) ** 1.3)
    g = r.uniform(0.35, 1, len(f)) / (1 + f / 900) ** 0.8
    x = np.zeros_like(t)
    for fi, di, gi, p in zip(f, d, g, r.uniform(0, 6.28, len(f))):
        x += gi * np.sin(2 * np.pi * fi * t + p) * np.exp(-t / di)
    return x / np.abs(x).max()


def _burst(t, low, high, decay, seed, attack=0.0008):
    """Contato: um sopro curtíssimo de ruído filtrado."""
    x = np.random.default_rng(seed).normal(0, 1, len(t)) * np.exp(-t / decay) * (1 - np.exp(-t / attack))
    x = signal.sosfilt(signal.butter(2, (low, high), "band", fs=RATE, output="sos"), x)
    return x / np.abs(x).max()


def hull_step_2() -> np.ndarray:
    t = _t(1.1)
    heel = _plate(t, 88, 46, 0.42, 0.30, 700, 5) * (1 - np.exp(-t / 0.0009))
    thud = np.sin(2 * np.pi * (58 * t + 1.1 * (1 - np.exp(-t / 0.02)))) * np.exp(-t / 0.06)
    x = 0.62 * heel + 0.55 * thud + 0.3 * _burst(t, 500, 5200, 0.007, 1)
    # A sola assenta 70 ms depois do calcanhar, com um raspão de areia.
    k = int(0.07 * RATE)
    sole = 0.3 * _plate(t, 131, 40, 0.42, 0.16, 800, 6) + 0.16 * _burst(t, 700, 6000, 0.02, 2)
    scuff = grains(1.1, 60, 0.05, (900, 5200), (0.0005, 0.002), 3, 0.07)
    sole += 0.13 * scuff / np.abs(scuff).max()
    x[k:] += sole[:-k]
    return _fade(_room(x, 13, 0.22), 120)


def light_shot_2() -> np.ndarray:
    """Vidro que estala, ar que é empurrado e um corpo grave curto."""
    t = _t(0.8)
    crack = _burst(t, 2200, 11000, 0.006, 4, 0.0002)
    glass = _plate(t, 1130, 14, 0.33, 0.16, 5200, 8) * (1 - np.exp(-t / 0.0005))
    r = np.random.default_rng(9)
    air = np.zeros_like(t)
    for lo, hi, rise, fall in ((300, 900, 0.02, 0.11), (900, 2400, 0.012, 0.07), (2400, 6000, 0.006, 0.035)):
        band = signal.sosfilt(signal.butter(2, (lo, hi), "band", fs=RATE, output="sos"), r.normal(0, 1, len(t)))
        air += band / band.std() * (1 - np.exp(-t / rise)) * np.exp(-t / fall)
    push = np.sin(2 * np.pi * (95 * t + 4.2 * (1 - np.exp(-t / 0.03)))) * np.exp(-t / 0.07)
    x = 0.4 * crack + 0.42 * glass + 0.35 * air / np.abs(air).max() + 0.6 * push
    return _fade(_room(x, 15, 0.3), 150)


def lantern_note_2() -> np.ndarray:
    """Vidro tocado: modos em pares quase iguais, que batem devagar entre si."""
    t = _t(1.45)
    x = np.zeros_like(t)
    for ratio, gain, decay in ((1, 1, 0.55), (2.32, 0.42, 0.34), (4.25, 0.2, 0.18), (6.63, 0.1, 0.09), (9.38, 0.05, 0.05)):
        f = 698.5 * ratio
        for detune, share in ((-0.0011, 0.55), (0.0014, 0.45)):
            x += gain * share * np.sin(2 * np.pi * f * (1 + detune) * t) * np.exp(-t / decay)
    x *= 1 - np.exp(-t / 0.0015)
    touch = _burst(t, 1500, 7000, 0.004, 6, 0.0003)
    return _fade(_room(x + 0.16 * touch, 17, 0.35), 250)


def with_hiss(x: np.ndarray, db: float, seed: int, follow: bool) -> np.ndarray:
    """Soma chiado. `follow` faz o chiado acompanhar o volume do som; sem ele, sobra na cauda."""
    r = np.random.default_rng(seed)
    noise = r.normal(0, 1, len(x)) * np.abs(x).max() * 10 ** (db / 20)
    if follow:
        env = np.sqrt(signal.sosfiltfilt(signal.butter(2, 12, fs=RATE, output="sos"), x**2).clip(0))
        noise *= (env / env.max()) ** 0.5
    return x + noise


def quantized(x: np.ndarray, bits: int) -> np.ndarray:
    peak = np.abs(x).max()
    steps = 2 ** (bits - 1)
    return np.round(x / peak * steps) / steps * peak


def crushed(x: np.ndarray, hold: int, bits: int) -> np.ndarray:
    return quantized(np.repeat(x[::hold], hold)[: len(x)], bits)


def noise_burst(like: np.ndarray, seed: int) -> np.ndarray:
    """Ruído branco com a curva de volume do som original: o preenchimento típico."""
    env = np.sqrt(signal.sosfiltfilt(signal.butter(2, 18, fs=RATE, output="sos"), like**2).clip(0))
    return np.random.default_rng(seed).normal(0, 1, len(like)) * env


def match(*clips: np.ndarray, rms: float = 0.13) -> list[np.ndarray]:
    """Mesmo volume percebido nos dois lados, para que ninguém escolha pelo mais alto."""
    sos = signal.butter(2, 300, "high", fs=RATE, output="sos")
    out = []
    for x in clips:
        loud = np.sqrt(np.mean(np.sort(signal.sosfilt(sos, x) ** 2)[-int(0.12 * RATE) :]))
        out.append(x * rms / loud)
    peak = max(np.abs(x).max() for x in out)
    return [x * min(1, 0.85 / peak) for x in out]


def pairs() -> list[dict]:
    hull, note, shot, salt, shell = hull_step(), lantern_note(), light_shot(), salt_step(), shell_break()
    table = [
        ("hiss-hull", "chiado", "Passo no casco", hull, with_hiss(hull, -34, 1, True)),
        ("hiss-note", "chiado", "Nota da lanterna", note, with_hiss(note, -40, 2, False)),
        ("grit-note", "som arenoso", "Nota da lanterna", note, lantern_note(aliased=True)),
        ("grit-hull", "som arenoso", "Passo no casco", hull, quantized(hull, 5)),
        ("bit-shot", "som bitizado", "Tiro de luz", shot, light_shot(square=True)),
        ("bit-hull", "som bitizado", "Passo no casco", hull, crushed(hull, 8, 5)),
        ("fill-salt", "ruído no lugar do material", "Passo no sal", salt, noise_burst(salt, 3)),
        ("fill-shell", "ruído no lugar do material", "Concha quebrando", shell, noise_burst(shell, 4)),
        ("same-shot", None, "Tiro de luz", shot, shot),
    ]
    out = []
    for pid, defect, label, clean, bad in table:
        clean, bad = match(clean, bad)
        out.append({"id": pid, "defect": defect, "label": label, "clean": clean, "defective": bad})
    return out
