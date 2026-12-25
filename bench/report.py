"""Aplica todas as medidas a uma entrega e gera o relatório.

Uso: python -m bench.report PASTA [--json saida.json]
"""

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path

import numpy as np

from .delivery import Delivery, DeliveryError
from .measure import audio, image, motion
from .spec import BY_ID, GROUND_Y, ICON_SIZE, NARA, PIECES, SAMPLE_RATE, SCENERY_LAYERS, SCENERY_SIZE

LIMITS = json.loads((Path(__file__).parent / "limits.json").read_text("utf-8"))


@dataclass
class Check:
    piece: str
    measure: str
    value: object
    limit: str
    eliminatory: bool
    passed: bool | None  # None = só informa


class Report:
    def __init__(self, limits: dict = LIMITS):
        self.limits = limits
        self.checks: list[Check] = []

    def add(self, piece, measure, value, limit, passed, eliminatory=False):
        if isinstance(value, (float, np.floating)):
            value = round(float(value), 3) if math.isfinite(value) else None
        self.checks.append(Check(piece, measure, value, limit, eliminatory, None if passed is None else bool(passed)))

    def at_most(self, piece, measure, value, key, unit="", eliminatory=False):
        limit = self.limits[key]
        if limit is None or value is None:  # valor None = a medida não se aplica a esta peça
            self.add(piece, measure, value, "a definir na calibração" if limit is None else f"até {limit}{unit}", None)
        else:
            self.add(piece, measure, value, f"até {limit}{unit}", value <= limit, eliminatory)

    def at_least(self, piece, measure, value, key, unit=""):
        limit = self.limits[key]
        self.add(
            piece,
            measure,
            value,
            "a definir na calibração" if limit is None else f"pelo menos {limit}{unit}",
            None if limit is None else value >= limit,
        )

    def between(self, piece, measure, value, key, unit="", eliminatory=True):
        lo, hi = self.limits[key]
        self.add(piece, measure, value, f"{lo} a {hi}{unit}", lo <= value <= hi, eliminatory)

    @property
    def eliminated(self) -> list[str]:
        return sorted({c.piece for c in self.checks if c.eliminatory and c.passed is False})

    def as_dict(self) -> dict:
        return {
            "frozen_limits": self.limits["frozen"],
            "pieces": len(PIECES),
            "eliminated": self.eliminated,
            "checks": [asdict(c) for c in self.checks],
        }


def _guard(report: Report, piece: str, fn):
    """Um arquivo ausente ou malformado elimina a peça, sem interromper as outras."""
    try:
        return fn()
    except (DeliveryError, KeyError, TypeError, ValueError, OSError) as e:
        detail = str(e) if isinstance(e, DeliveryError) else f"{type(e).__name__}: {e}"
        report.add(piece, "Formato", detail, "igual aos limites", False, True)
        return None


def _sheet(r: Report, d: Delivery, pid: str):
    s = d.sheet(pid)
    r.add(pid, "Formato", "ok", "igual aos limites", True, True)
    partial = any(map(image.has_partial_alpha, s.frames))
    r.add(pid, "Transparência", "parcial" if partial else "sem meio-termo", "visível ou invisível", not partial, True)
    r.between(pid, "Quadros", len(s.frames), "frames")
    r.at_most(pid, "Cores", len(image.palette(*s.frames)), "colors_per_piece", eliminatory=True)
    r.at_most(pid, "Pixels soltos", max(image.stray_pixels(f) for f in s.frames), "stray_pixels")
    if s.loop:
        r.at_most(pid, "Emenda do ciclo", image.loop_seam(s.frames), "loop_seam_ratio", " vez")
    return s


def feet(r: Report, pid: str, m: motion.Locomotion):
    """Vale para qualquer deslocamento a pé."""
    r.at_most(pid, "Deslize dos pés", m.slide_px, "foot_slide_px", " px por quadro", True)
    r.at_most(pid, "Contato com o chão", m.contact_px, "ground_contact_px", " px", True)
    r.at_most(pid, "Troca de pernas", m.swaps, "leg_swaps", eliminatory=True)
    r.add(pid, "Alternância do apoio", "sim" if m.alternates else "não", "uma vez cada perna", m.alternates, True)
    r.at_most(pid, "Tamanho das pernas", m.leg_length_px, "leg_length_px", " px")
    r.at_least(pid, "Giro do pé no ciclo", m.foot_turn_deg, "run_foot_turn_deg", " graus")
    r.add(pid, "Juntas fora do sprite", m.joints_off_sprite, "conferir por uma pessoa se maior que 0", None)


def stride(r: Report, pid: str, m: motion.Locomotion):
    """Amplitude de uma corrida. Não elimina, porque um estilo pode pedir outra coisa."""
    r.at_least(pid, "Abertura da passada", m.spread, "run_spread", " perna")
    r.at_least(pid, "Altura do pé que ficou para trás", m.recovery, "run_recovery", " perna")
    r.add(pid, "Inclinação do tronco (graus)", m.lean_deg, "informa; 13 pareceu pouco para uma corrida clássica", None)
    if m.arm_swing is None:
        r.add(pid, "Balanço dos braços", "não informado", "ombro e mão em “legs”", None)
        return
    r.at_least(pid, "Balanço dos braços", m.arm_swing, "run_arm_swing", " perna")
    r.add(pid, "Braço contrário à perna", "sim" if m.arms_oppose else "não", "sim", m.arms_oppose)


def _run(r: Report, sheet):
    m = motion.locomotion(sheet)
    feet(r, "nara_run", m)
    stride(r, "nara_run", m)


def texture(r: Report, pid: str, x: np.ndarray, rate: int, tag: str = ""):
    """Chiado, som arenoso e som bitizado."""
    if pid == "bgm":
        # No ensaio, duas músicas com mais ruído que o limite convenceram, porque era percussão,
        # e uma com menos soou arenosa por causa de vassourinhas longas. Aqui só o ouvido decide.
        r.add(pid, "Chiado", audio.hiss_db(x, rate), "informa: percussão também aparece aqui", None)
    else:
        r.at_most(pid, f"Chiado{tag}", audio.hiss_db(x, rate), "hiss_db", " dB")
    r.at_most(pid, f"Som arenoso{tag}", audio.grit_db(x, rate), "grit_db", " dB")
    r.at_least(pid, f"Níveis de volume{tag}", audio.levels(x), "min_levels")
    r.at_most(pid, f"Amostras repetidas{tag}", audio.held_samples(x), "held_samples")
    r.at_least(pid, f"Onda de dois níveis{tag}", audio.two_level_residual(x, rate), "two_level_residual")


def _sound(r: Report, pid: str, clips):
    piece = BY_ID[pid]
    music = pid == "bgm"
    channels = 2 if music else 1
    expected = f"{piece.variations} arquivo(s), {channels} canal(is), {SAMPLE_RATE} Hz"
    ok = len(clips) == piece.variations and all(x.shape[1] == channels and rate == SAMPLE_RATE for x, rate in clips)
    found = "; ".join(f"{x.shape[1]} canal(is), {rate} Hz" for x, rate in clips)
    r.add(pid, "Formato", f"{len(clips)} arquivo(s): {found}", expected, ok, True)
    for i, (x, rate) in enumerate(clips):
        tag = "" if len(clips) == 1 else f" ({i + 1})"
        seconds = len(x) / rate
        if music:
            r.between(pid, "Duração", seconds, "bgm_s", " s")
        else:
            r.at_most(pid, f"Duração{tag}", seconds, "sfx_max_s", " s", True)
            r.at_most(pid, f"Atraso{tag}", audio.onset_ms(x, rate), "onset_ms", " ms", True)
            r.at_most(pid, f"Final do som{tag}", audio.tail_db(x, rate), "tail_db", " dB")
        r.at_most(pid, f"Pico{tag}", audio.peak_dbfs(x), "peak_dbfs", " dBFS", True)
        texture(r, pid, x, rate, tag)
        r.add(pid, f"Pico achatado{tag}", audio.clipped(x), "conferir se maior que 0", None)
    if len(clips) > 1:
        dist = [audio.variation_db(a[0], b[0], a[1]) for a, b in combinations(clips, 2)]
        limit = r.limits["sfx_variation_db"]
        r.add(
            pid,
            "Variações",
            min(dist),
            "a definir na calibração" if limit is None else f"{limit[0]} a {limit[1]} dB",
            None if limit is None else limit[0] <= min(dist) and max(dist) <= limit[1],
        )


def _music(r: Report, d: Delivery, clips):
    x, rate = clips[0]
    e = d.entry("bgm")
    r.add("bgm", "Emenda da música", "estalo" if audio.loop_click(x, rate) else "sem estalo", "sem estalo", not audio.loop_click(x, rate), True)
    r.add("bgm", "Salto de volume na emenda", audio.loop_level_jump_db(x, rate), "informa, em dB", None)
    bpm, beats = float(e.get("bpm", 0)), int(e.get("beats_per_bar", 0))
    if bpm <= 0 or beats <= 0:
        raise DeliveryError("a BGM precisa informar “bpm” e “beats_per_bar”")
    r.at_most("bgm", "Compassos repetidos", audio.repeated_bars(x, rate, bpm, beats), "bgm_repeated_bars")
    p = audio.performance(x, rate, bpm)
    r.add("bgm", "Interpretação: volume", p.volume_variation, "maior que zero, conforme o estilo", None)
    r.add("bgm", "Interpretação: tempo (ms)", p.timing_ms, "maior que zero, conforme o estilo", None)


def _scenery(r: Report, d: Delivery):
    layers = d.layers()
    if set(layers) != set(SCENERY_LAYERS):
        raise DeliveryError(f"“layers” precisa ter exatamente {', '.join(SCENERY_LAYERS)}")
    sizes_ok = all(v.shape[1::-1] == SCENERY_SIZE for v in layers.values())
    r.add("scenery", "Formato", str({k: v.shape[1::-1] for k, v in layers.items()}), f"{SCENERY_SIZE}", sizes_ok, True)
    partial = [k for k, v in layers.items() if image.has_partial_alpha(v)]
    r.add("scenery", "Transparência", ", ".join(partial) or "sem meio-termo", "visível ou invisível", not partial, True)
    for name in SCENERY_LAYERS:
        r.at_most("scenery", f"Cores ({name})", len(image.palette(layers[name])), "colors_per_scenery_layer", eliminatory=True)
    r.at_most("scenery", "Repetição do cenário", image.tile_repetition(layers["game"]), "tile_repetition")
    return image.flatten([layers[k] for k in SCENERY_LAYERS]) if sizes_ok else None


def _ui(r: Report, d: Delivery, pid: str):
    e = d.entry(pid)
    imgs = [d.image(e[k]) for k in (("full", "empty") if pid == "ui_oil_meter" else ("file",))]
    if pid == "ui_oil_meter":
        same = imgs[0].shape == imgs[1].shape and e.get("fill") in ("up", "right")
        r.add(pid, "Formato", e.get("fill"), "cheio e vazio do mesmo tamanho; “fill” up ou right", same, True)
    else:
        r.add(pid, "Formato", str(imgs[0].shape[1::-1]), str(ICON_SIZE), imgs[0].shape[1::-1] == ICON_SIZE, True)
    partial = any(map(image.has_partial_alpha, imgs))
    r.add(pid, "Transparência", "parcial" if partial else "sem meio-termo", "visível ou invisível", not partial, True)
    r.at_most(pid, "Cores", len(image.palette(*imgs)), "colors_per_piece", eliminatory=True)


def measure(root: str | Path, limits: dict = LIMITS) -> Report:
    d, r = Delivery(root), Report(limits)
    sheets, clips, background = {}, {}, None
    for p in PIECES:
        if p.area in ("animation", "effect"):
            sheets[p.id] = _guard(r, p.id, lambda: _sheet(r, d, p.id))
        elif p.area == "scenery":
            background = _guard(r, p.id, lambda: _scenery(r, d))
        elif p.area == "ui":
            _guard(r, p.id, lambda: _ui(r, d, p.id))
        else:
            clips[p.id] = _guard(r, p.id, lambda: d.sounds(p.id))
            if clips[p.id]:
                _guard(r, p.id, lambda: _sound(r, p.id, clips[p.id]))
    if clips.get("bgm"):
        _guard(r, "bgm", lambda: _music(r, d, clips["bgm"]))

    idle = sheets.get("nara_idle")
    nara = {k: sheets[k] for k in NARA if sheets.get(k)}
    if nara:
        union = len(image.palette(*(f for s in nara.values() for f in s.frames)))
        for k in nara:
            r.at_most(k, "Paleta de Nara, união das animações", union, "colors_per_piece", eliminatory=True)
    if idle:
        r.between("nara_idle", "Altura", image.height(idle.frames[0]), "nara_height_px", " px")
        for k in nara:
            if k != "nara_idle":
                r.at_most(k, "Estabilidade de cor", image.color_drift(nara[k].frames, idle.frames), "color_drift")
        if background is not None:
            ratios = image.contrast_positions(idle.frames[0], idle.anchor, background, GROUND_Y)
            share = float((ratios >= r.limits["contrast_ratio"]).mean())
            r.at_least("nara_idle", f"Contraste: posições com {r.limits['contrast_ratio']} para 1", share, "contrast_positions")
    if sheets.get("craca_open"):
        r.between("craca_open", "Altura", image.height(sheets["craca_open"].frames[0]), "craca_height_px", " px")
    if sheets.get("fx_charge") and background is not None:
        rank = image.light_rank(sheets["fx_charge"].frames[-1], background)
        r.at_most("fx_charge", "Luz viva: parte da cena mais viva que a lanterna", rank, "living_light_top")
    if sheets.get("nara_run"):
        _guard(r, "nara_run", lambda: _run(r, sheets["nara_run"]))

    first = {k: v[0] for k, v in clips.items() if k != "bgm" and v}
    if len(first) > 1:
        scores = {
            (a, b): audio.similarity(first[a][0], first[b][0], first[a][1]) for a, b in combinations(first, 2)
        }
        pair = max(scores, key=scores.get)
        r.at_most(pair[0], f"Família de sons: mais parecido com {BY_ID[pair[1]].label}", scores[pair], "sfx_family_similarity")
    return r


def to_text(r: Report) -> str:
    lines = [f"Peças eliminadas: {len(r.eliminated)} de {len(PIECES)}"]
    lines += [f"  - {BY_ID[p].label}" for p in r.eliminated]
    if not r.limits["frozen"]:
        lines.append("Limites ainda não congelados: este resultado é um ensaio.")
    for p in PIECES:
        lines.append(f"\n{p.label}")
        for c in (c for c in r.checks if c.piece == p.id):
            mark = {True: "ok  ", False: "FORA", None: "info"}[c.passed]
            strong = " [elimina]" if c.eliminatory and c.passed is False else ""
            lines.append(f"  {mark} {c.measure}: {c.value} ({c.limit}){strong}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Mede uma entrega da PoC.")
    ap.add_argument("delivery")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    try:
        r = measure(a.delivery)
    except DeliveryError as e:
        print(f"Entrega ilegível: {e}", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(json.dumps(r.as_dict(), ensure_ascii=False, indent=2), "utf-8")
    print(to_text(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
