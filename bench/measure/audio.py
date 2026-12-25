"""Medidas de som. Nenhuma decide se um som é bom: elas apontam o que uma pessoa deve ouvir.

Todas recebem amostras float em [-1, 1]. Os valores em dB são relativos ao próprio som,
então não dependem do volume.
"""

from dataclasses import dataclass

import numpy as np
from scipy import signal
from scipy.ndimage import minimum_filter1d

EPS = 1e-12


def mono(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 1 else x.mean(axis=1)


def _db(power: float) -> float:
    return float(10 * np.log10(max(power, EPS)))


def peak_dbfs(x: np.ndarray) -> float:
    return _db(float(np.abs(x).max(initial=0)) ** 2)


def onset_ms(x: np.ndarray, rate: int) -> float:
    """Tempo até o som passar de 10% do pico."""
    a = np.abs(mono(x))
    if a.max(initial=0) == 0:
        return float("inf")
    return float(np.argmax(a >= 0.1 * a.max()) / rate * 1000)


def _trim(x: np.ndarray) -> np.ndarray:
    a = np.abs(x)
    idx = np.flatnonzero(a > 0.001 * a.max(initial=0))
    return x if idx.size == 0 else x[idx[0] : idx[-1] + 1]


def _blocks(x: np.ndarray, size: int, hop: int) -> np.ndarray:
    if len(x) < size:
        x = np.pad(x, (0, size - len(x)))
    return np.lib.stride_tricks.sliding_window_view(x, size)[::hop]


# --- Chiado -----------------------------------------------------------------


def _steady_floor(x: np.ndarray, rate: int, size: int) -> float:
    hop = size // 4
    frames = _blocks(x, size, hop) * signal.windows.blackmanharris(size)
    power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    freqs = np.fft.rfftfreq(size, 1 / rate)
    band = (freqs >= 3000) & (freqs <= 16000)
    floor = np.median(power[:, band], axis=1) / np.log(2)
    steady = minimum_filter1d(floor, size=max(int(0.025 * rate / hop), 1), mode="nearest")
    return _db(steady.sum() * band.sum() / max(power.sum(), EPS))


def hiss_db(x: np.ndarray, rate: int) -> float:
    """Energia do ruído contínuo entre 3 e 16 kHz, em relação à energia total.

    Em cada instante, o piso é a mediana do espectro, que ignora notas, e só conta o que
    persiste por 25 ms, o que ignora grãos e estalos. A janela curta separa os grãos; a longa
    separa os harmônicos. Chiado de verdade aparece nas duas, então vale a menor.
    """
    x = _trim(mono(x))
    return min(_steady_floor(x, rate, 256), _steady_floor(x, rate, 1024))


def tail_db(x: np.ndarray, rate: int) -> float:
    """Nível dos últimos 10 ms do arquivo em relação ao trecho mais forte. Perto de -60 = termina em silêncio."""
    x = mono(x)
    n = int(0.01 * rate)
    if len(x) < 2 * n:
        return 0.0
    rms2 = (_blocks(x, n, n) ** 2).mean(axis=1)
    return _db((x[-n:] ** 2).mean() / max(rms2.max(), EPS))


# --- Som arenoso ------------------------------------------------------------


def _pitch(frame: np.ndarray, rate: int) -> tuple[float, float]:
    """Frequência fundamental e periodicidade (0 a 1) por autocorrelação normalizada."""
    n = len(frame)
    f = frame - frame.mean()
    spec = np.fft.rfft(f, 2 * n)
    ac = np.fft.irfft(np.abs(spec) ** 2)[:n]
    e = np.cumsum(f**2)
    total = e[-1]
    left = e[::-1]  # energia de f[: n - lag]
    right = total - np.concatenate([[0], e[:-1]])  # energia de f[lag:]
    nac = 2 * ac / np.maximum(left + right, EPS)
    lo, hi = int(rate / 4000), min(int(rate / 60), n // 2)
    seg = nac[lo:hi]
    if seg.size < 3 or total < EPS:
        return 0.0, 0.0
    peaks, _ = signal.find_peaks(seg)
    if peaks.size == 0:
        return 0.0, 0.0
    best = seg[peaks].max()
    k = peaks[np.argmax(seg[peaks] >= 0.97 * best)] + lo
    a, b, c = nac[k - 1], nac[k], nac[k + 1]
    shift = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) else 0
    return rate / (k + shift), float(b)


def _beyond_partials(rest: np.ndarray, spare: int = 4) -> float:
    """Energia que sobra depois de tirar as poucas parciais que vidro e sino têm fora da série.

    O aliasing espalha dezenas de frequências, então quase nada dele cabe nesse desconto.
    """
    rest = rest.copy()
    for _ in range(spare):
        k = int(rest.argmax())
        rest[max(k - 5, 0) : k + 6] = 0
    return float(rest.sum())


def grit_db(x: np.ndarray, rate: int) -> float | None:
    """Energia fora dos harmônicos, em trechos com uma nota parada. None se o som não tem nota clara.

    Aliasing e arredondamento aparecem aqui como frequências que a nota não deveria ter.
    Metal, madeira e acordes não são periódicos, então ficam de fora em vez de serem punidos.
    """
    x = _trim(mono(x))
    size = 2048
    if len(x) < size:
        return None
    win = signal.windows.blackmanharris(size)
    freqs = np.fft.rfftfreq(size, 1 / rate)
    width = 5 * rate / size
    frames = _blocks(x, size, size // 2)
    pitches = [_pitch(f, rate) for f in frames]
    energy = (frames**2).sum(axis=1)
    values, weights = [], []
    for i, frame in enumerate(frames):
        if energy[i] < 0.001 * energy.max():
            continue
        f0, periodic = pitches[i]
        near = [pitches[j][0] for j in (i - 1, i + 1) if 0 <= j < len(frames)]
        held = any(abs(f / f0 - 1) < 0.003 for f in near) if f0 else False
        if periodic < 0.9 or f0 < 3 * width or not held:
            continue
        power = np.abs(np.fft.rfft(frame * win)) ** 2
        # Refina a fundamental para que os harmônicos altos continuem alinhados.
        best = min(
            (f0 * (1 + d) for d in np.linspace(-0.004, 0.004, 33)),
            key=lambda f: power[np.abs(freqs - f * np.maximum(np.round(freqs / f), 1)) > width].sum(),
        )
        outside = np.abs(freqs - best * np.maximum(np.round(freqs / best), 1)) > width
        values.append(_beyond_partials(np.where(outside & (freqs > 40), power, 0)) / max(power.sum(), EPS))
        weights.append(power.sum())
    if len(values) < 3:
        return None
    return _db(float(np.average(values, weights=weights)))


def levels(x: np.ndarray) -> int:
    """Níveis de volume distintos no trecho mais forte. Um arquivo de 16 bits tem milhares."""
    x = mono(x)
    n = min(4096, len(x))
    starts = range(0, len(x) - n + 1, max(n // 4, 1))
    s = max(starts, key=lambda i: float((x[i : i + n] ** 2).sum()))
    return int(np.unique(np.round(x[s : s + n] * 32768)).size)


def clipped(x: np.ndarray) -> float:
    """Parte das amostras achatadas no pico, em sequências de 3 ou mais."""
    a = np.abs(mono(x))
    if a.max(initial=0) == 0:
        return 0.0
    top = a >= 0.999 * a.max()
    runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], top.view(np.int8), [0]]))))[::2]
    return float(runs[runs >= 3].sum() / len(a))


# --- Som bitizado -----------------------------------------------------------


def held_samples(x: np.ndarray) -> float:
    """Parte das amostras audíveis iguais à anterior: degraus de taxa de amostragem baixa."""
    x = mono(x)
    loud = np.abs(x) > 0.01 * np.abs(x).max(initial=0)
    if loud.sum() < 2:
        return 0.0
    return float(((np.diff(x) == 0) & loud[1:]).sum() / loud.sum())


def two_level_residual(x: np.ndarray, rate: int) -> float:
    """0 = onda que só alterna entre dois níveis, como quadrada ou pulso. Senoide dá 0,19 e ruído 0,36."""
    x = _trim(mono(x))
    size = int(0.012 * rate)
    f = _blocks(x, size, size // 2)
    var = f.var(axis=1)
    cut = f.mean(axis=1, keepdims=True)
    for _ in range(4):
        high = f > cut
        nh = np.maximum(high.sum(axis=1), 1)
        nl = np.maximum((~high).sum(axis=1), 1)
        mh = np.where(high, f, 0).sum(axis=1) / nh
        ml = np.where(~high, f, 0).sum(axis=1) / nl
        cut = ((mh + ml) / 2)[:, None]
    within = np.where(high, (f - mh[:, None]) ** 2, (f - ml[:, None]) ** 2).mean(axis=1)
    keep = var > 0.01 * var.max(initial=0)
    if not keep.any():
        return 1.0
    return float(np.average(within[keep] / var[keep], weights=var[keep]))


# --- Família e variações ----------------------------------------------------


def _log_bands(x: np.ndarray, rate: int, size: int, hop: int, bands: int = 24) -> np.ndarray:
    """(tempo, bandas) em dB, relativo ao pico, com piso de -60."""
    power = np.abs(np.fft.rfft(_blocks(x, size, hop) * np.hanning(size), axis=1)) ** 2
    freqs = np.fft.rfftfreq(size, 1 / rate)
    edges = np.geomspace(80, 16000, bands + 1)
    idx = np.digitize(freqs, edges) - 1
    out = np.stack([power[:, idx == b].sum(axis=1) for b in range(bands)], axis=1)
    db = 10 * np.log10(out + EPS)
    return np.maximum(db - db.max(), -60)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    if a.std() < 1e-9 or b.std() < 1e-9:
        return 1.0 if np.allclose(a, b) else 0.0
    return float(np.corrcoef(a, b)[0, 1])


def similarity(a: np.ndarray, b: np.ndarray, rate: int) -> float:
    """Semelhança de curva de volume e de timbre, sem olhar altura nem duração. 1 = mesmo gesto."""

    def features(x):
        x = _trim(mono(x))
        bands = _log_bands(x, rate, 512, 128)
        curve = np.interp(np.linspace(0, 1, 32), np.linspace(0, 1, len(bands)), bands.max(axis=1))
        return curve, bands.max(axis=0)

    (ca, ta), (cb, tb) = features(a), features(b)
    return 0.5 * (_corr(ca, cb) + _corr(ta, tb))


def variation_db(a: np.ndarray, b: np.ndarray, rate: int) -> float:
    """Diferença média entre dois espectrogramas alinhados pelo início. 0 = idênticos."""
    sa, sb = (_log_bands(_trim(mono(x)), rate, 512, 128) for x in (a, b))
    n = max(len(sa), len(sb))
    sa, sb = (np.pad(s, ((0, n - len(s)), (0, 0)), constant_values=-60) for s in (sa, sb))
    heard = np.maximum(sa, sb) > -50
    return float(np.abs(sa - sb)[heard].mean()) if heard.any() else 0.0


# --- Música -----------------------------------------------------------------


def loop_click(x: np.ndarray, rate: int) -> bool:
    """Há estalo quando o salto no recomeço é bem maior do que os saltos normais em volta dele."""
    x = x if x.ndim == 2 else x[:, None]
    n = int(0.05 * rate)
    joint = np.concatenate([x[-n:], x[:n]])
    steps = np.abs(np.diff(joint, axis=0)).max(axis=1)
    normal = np.percentile(np.delete(steps, n - 1), 99)
    return bool(steps[n - 1] > max(2.5 * normal, 0.003))


def loop_level_jump_db(x: np.ndarray, rate: int) -> float:
    m = mono(x)
    n = int(0.1 * rate)
    return abs(_db((m[:n] ** 2).mean() + 1e-8) - _db((m[-n:] ** 2).mean() + 1e-8))


def repeated_bars(x: np.ndarray, rate: int, bpm: float, beats: int) -> float:
    """Parte dos compassos que é cópia, em onda, de um compasso anterior."""
    m = mono(x)
    size = beats * 60 / bpm * rate
    count = int(round(len(m) / size))
    bars = [m[int(round(i * size)) :][: int(size)] for i in range(count)]
    bars = [b for b in bars if len(b) == int(size)]
    if not bars:
        return 0.0
    copies = 0
    for i, b in enumerate(bars):
        energy = float((b**2).sum())
        # Tolera a cauda do compasso anterior nos primeiros instantes.
        copies += any(float(((b - a) ** 2).sum()) < 0.05 * max(energy, EPS) for a in bars[:i])
    return copies / len(bars)


@dataclass
class Performance:
    notes: int
    volume_variation: float
    timing_ms: float


def performance(x: np.ndarray, rate: int, bpm: float) -> Performance:
    """Quanto as notas variam de volume e se afastam da grade de semicolcheias."""
    m = mono(x)
    hop = 128
    size = 1024
    mag = np.sqrt(np.abs(np.fft.rfft(_blocks(m, size, hop) * np.hanning(size), axis=1)) ** 2)
    logm = np.log1p(100 * mag / max(mag.max(), EPS))
    flux = np.maximum(np.diff(logm, axis=0), 0).sum(axis=1)
    smooth = np.convolve(flux, np.hanning(7) / np.hanning(7).sum(), "same")
    peaks, _ = signal.find_peaks(smooth, prominence=0.15 * smooth.max(initial=0), distance=int(0.06 * rate / hop))
    if len(peaks) < 4:
        return Performance(len(peaks), 0.0, 0.0)
    # O espectro acha as notas; a curva de volume, mais fina, diz quando e quão forte cada uma soa.
    fine = 32
    curve = np.sqrt((_blocks(m, 256, fine) ** 2).mean(axis=1))
    rise = np.convolve(curve, np.r_[np.ones(6), -np.ones(6)] / 6, "same")
    times, strength = [], []
    for c in ((peaks + 1) * hop + size // 2) // fine:
        lo, hi = max(c - int(0.03 * rate / fine), 0), min(c + int(0.03 * rate / fine), len(rise))
        if hi - lo < 2:
            continue
        k = lo + int(np.argmax(rise[lo:hi]))
        times.append(k * fine / rate)
        strength.append(curve[k : k + int(0.08 * rate / fine)].max())
    times, strength = np.array(times), np.array(strength)
    grid = 60 / bpm / 4
    phase = np.angle(np.exp(2j * np.pi * times / grid).mean()) / (2 * np.pi) * grid
    off = (times - phase + grid / 2) % grid - grid / 2
    return Performance(len(times), float(strength.std() / strength.mean()), float(off.std() * 1000))
