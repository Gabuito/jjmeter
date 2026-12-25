"""Entrega de ensaio, feita de blocos, para testar o medidor e o montador antes de existir arte.

Uso: python -m bench.placeholder deliveries/ensaio
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .calibration import sounds, walker
from .delivery import write_wav
from .spec import GROUND_Y, SAMPLE_RATE

SKIN, COAT, BOOT, LIGHT = (232, 214, 176), (92, 124, 140), (60, 52, 58), (255, 214, 96)
SHELL, SALT, EYE = (128, 120, 128), (226, 222, 214), (170, 40, 60)


def _strip(path: Path, frames) -> None:
    Image.fromarray(np.concatenate([np.asarray(f) for f in frames], axis=1)).save(path)


def _figure(lean=0, crouch=0, arm=0, w=72, h=64):
    """Boneco de blocos com lança, apoiado em (36, 58)."""
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)
    top = 10 + crouch
    d.rectangle([31, 48, 35, 57], fill=BOOT)
    d.rectangle([38, 48, 42, 57], fill=BOOT)
    d.rectangle([30 + lean, top + 12, 43 + lean, 49], fill=COAT)
    d.rectangle([32 + lean, top, 42 + lean, top + 11], fill=SKIN)
    d.line([40 + lean, 34 + crouch // 2 + arm, 55 + lean, 31 + crouch // 2 + arm], fill=BOOT, width=2)
    d.rectangle([54 + lean, 28 + crouch // 2 + arm, 58 + lean, 33 + crouch // 2 + arm], fill=LIGHT)
    return im


def _dash():
    im = Image.new("RGBA", (72, 64))
    d = ImageDraw.Draw(im)
    d.rectangle([14, 48, 24, 57], fill=BOOT)
    d.rectangle([22, 40, 44, 55], fill=COAT)
    d.rectangle([44, 36, 54, 47], fill=SKIN)
    d.rectangle([56, 44, 60, 49], fill=LIGHT)
    return im


def _craca(opening=0, w=48, h=48):
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)
    d.polygon([(8, 47), (14, 18), (22, 18), (22, 47)], fill=SHELL)
    d.polygon([(26 + opening, 47), (26 + opening, 18), (33 + opening, 18), (39, 47)], fill=SHELL)
    d.rectangle([20, 24, 28, 47], fill=SHELL if not opening else SALT)
    if opening:
        d.ellipse([20, 28, 28, 36], fill=EYE)
    return im


def _pieces(k, w=48, h=48):
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)
    for i in range(8):
        a = np.pi * (i + 0.5) / 8
        x, y = 24 + np.cos(a) * (5 + 4 * k), 40 - np.sin(a) * (8 + 7 * k) + 2 * k * k
        d.rectangle([x - 2, y - 2, x + 2, y + 1], fill=SHELL if i % 2 else SALT)
    return im


def _glow(r, size=32):
    im = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(im)
    d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], fill=LIGHT)
    d.ellipse([size / 2 - r / 2, size / 2 - r / 2, size / 2 + r / 2, size / 2 + r / 2], fill=(255, 250, 220))
    return im


def _scenery(out: Path, stage: dict) -> None:
    far = Image.new("RGBA", (960, 240), (214, 130, 104))
    d = ImageDraw.Draw(far)
    d.rectangle([0, 150, 959, 239], fill=(176, 104, 104))
    d.rectangle([420, 70, 432, 150], fill=(120, 76, 96))
    mid = Image.new("RGBA", (960, 240))
    d = ImageDraw.Draw(mid)
    for i in range(8):
        d.polygon([(i * 130, 190), (i * 130 + 25, 140), (i * 130 + 105, 150), (i * 130 + 95, 190)], fill=(128, 78, 96))
    game = Image.new("RGBA", (960, 240))
    d = ImageDraw.Draw(game)
    d.rectangle([0, GROUND_Y, 959, 239], fill=SALT)
    for p in stage["platforms"]:
        d.rectangle([p["x"], p["y"], p["x"] + p["width"] - 1, GROUND_Y - 1], fill=(92, 60, 72))
    m = stage["mast"]
    d.rectangle([m["x"], m["bottom_y"] - 10, m["x"] + m["width"] - 1, m["bottom_y"] - 1], fill=(92, 60, 72))
    d.rectangle([m["x"], 0, m["x"] + 8, m["bottom_y"] - 1], fill=(92, 60, 72))
    d.rectangle([stage["door_x"] - 12, GROUND_Y - 56, 959, GROUND_Y - 1], fill=(72, 48, 64))
    for name, im in (("far", far), ("mid", mid), ("game", game)):
        im.save(out / f"scenery_{name}.png")


def _music(bars=32, bpm=120.0) -> np.ndarray:
    """Melodia simples com baixo, só para testar emenda, compassos e interpretação."""
    beat = int(60 / bpm * SAMPLE_RATE)
    n = beat * 4 * bars
    x = np.zeros((n, 2))
    r = np.random.default_rng(4)
    scale = [220, 246.9, 261.6, 329.6, 349.2, 440, 493.9]
    for bar in range(bars):
        for b in range(4):
            i = (bar * 4 + b) * beat + int(r.normal(0, 0.006) * SAMPLE_RATE)
            f = scale[(bar * 3 + b * (2 + bar % 3)) % 7]
            t = np.arange(int(0.9 * beat)) / SAMPLE_RATE
            note = r.uniform(0.5, 1) * np.sin(2 * np.pi * f * t) * np.exp(-t / 0.18) * (1 - np.exp(-t / 0.005))
            note *= np.clip((t[-1] - t) / 0.03, 0, 1)
            idx = (i + np.arange(len(t))) % n
            pan = r.uniform(0.35, 0.65)
            x[idx, 0] += note * pan
            x[idx, 1] += note * (1 - pan)
    return x * 0.7 / np.abs(x).max()


def build(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    stage = json.loads((Path(__file__).parent / "web" / "stage.json").read_text("utf-8"))
    pieces: dict = {}

    def sheet(pid, frames, ms, anchor, loop=False, **extra):
        _strip(out / f"{pid}.png", frames)
        pieces[pid] = {"file": f"{pid}.png", "durations_ms": [ms] * len(frames), "anchor": list(anchor), "loop": loop, **extra}

    foot, base, mid = (36, 58), (24, 48), (16, 16)
    sheet("nara_idle", [_figure(arm=a) for a in (0, 1, 2, 1)], 200, foot, True)
    run = walker.sheet("run")
    sheet("nara_run", [run.frames[i] for i in range(0, 12, 2)], 110, foot, True, speed_px_s=run.speed_px_s, legs=[run.legs[i] for i in range(0, 12, 2)])
    sheet("nara_jump", [_figure(crouch=4), _figure(lean=1), _figure(crouch=2)], 160, foot)
    sheet("nara_dash", [_dash(), _dash()], 80, foot)
    sheet("nara_shoot", [_figure(lean=2), _figure(lean=0)], 90, foot, muzzle=[60, 30])
    sheet("nara_hurt", [_figure(lean=-3, crouch=3), _figure(lean=-2)], 160, foot)
    sheet("craca_open", [_craca(0), _craca(3), _craca(6)], 120, base)
    sheet("craca_shoot", [_craca(6), _craca(4), _craca(6)], 120, base)
    sheet("craca_break", [_pieces(k) for k in range(4)], 90, base)
    sheet("fx_shot", [_glow(3), _glow(4)], 60, mid, True)
    sheet("fx_charge", [_glow(r) for r in (3, 5, 7, 9)], 150, mid)
    sheet("fx_charged_shot", [_glow(9), _glow(11)], 60, mid, True)
    sheet("fx_explosion", [_glow(r) for r in (6, 11, 15, 8)], 70, mid)

    _scenery(out, stage)
    pieces["scenery"] = {"layers": {k: f"scenery_{k}.png" for k in ("far", "mid", "game")}}
    for name, color in (("full", LIGHT), ("empty", BOOT)):
        im = Image.new("RGBA", (64, 12), SHELL)
        ImageDraw.Draw(im).rectangle([2, 2, 61, 9], fill=color)
        im.save(out / f"oil_{name}.png")
    pieces["ui_oil_meter"] = {"full": "oil_full.png", "empty": "oil_empty.png", "fill": "right"}
    for i, icon in enumerate(("light", "dash", "lens", "key")):
        im = Image.new("RGBA", (16, 16), BOOT)
        ImageDraw.Draw(im).rectangle([3, 3, 6 + i * 2, 12], fill=LIGHT)
        im.save(out / f"icon_{icon}.png")
        pieces[f"ui_icon_{icon}"] = {"file": f"icon_{icon}.png"}

    def sfx(pid, clips):
        files = []
        for i, x in enumerate(sounds.match(*clips), 1):
            files.append(f"{pid}_{i}.wav")
            write_wav(out / files[-1], x)
        pieces[pid] = {"files": files}

    sfx("sfx_step", [sounds.salt_step(s) for s in (11, 12, 13, 14)])
    sfx("sfx_jump", [sounds.hull_step(), sounds.hull_step()])
    sfx("sfx_dash", [sounds.noise_burst(sounds.salt_step(), s) for s in (1, 2)])
    sfx("sfx_shot", [sounds.light_shot(), sounds.light_shot(square=True)])
    sfx("sfx_charged_shot", [sounds.lantern_note(), sounds.lantern_note()])
    sfx("sfx_craca_break", [sounds.shell_break(s) for s in (21, 22)])
    write_wav(out / "bgm.wav", _music())
    pieces["bgm"] = {"files": ["bgm.wav"], "bpm": 120, "beats_per_bar": 4}
    (out / "delivery.json").write_text(json.dumps({"pieces": pieces}, ensure_ascii=False, indent=1), "utf-8")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Gera a entrega de ensaio.")
    ap.add_argument("out", type=Path)
    print(f"Entrega de ensaio em {build(ap.parse_args(argv).out)}")


if __name__ == "__main__":
    main()
