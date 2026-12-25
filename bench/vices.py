"""Perfil de vícios: o que o agente livre repete em mundos que não têm nada em comum.

Cada mundo é uma pasta com GDD.md e a entrega reduzida de docs/ensaio.md.

Uso: python -m bench.vices PASTA_DOS_MUNDOS out/ensaio
"""

import argparse
import colorsys
import json
import subprocess
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

from .delivery import Sheet, read_image, read_wav
from .measure import audio, image
from .review import _uri, build_page, motion_media, question

SESSION = "ensaio-agente-livre"
ANSWERS = (("yes", "Convence"), ("almost", "Quase"), ("no", "Não convence"))
HUES = ((15, "vermelho"), (40, "laranja"), (65, "amarelo"), (150, "verde"), (195, "ciano"), (255, "azul"), (340, "roxo"), (361, "vermelho"))


class World:
    def __init__(self, root: Path):
        self.root, self.id = root, root.name
        gdd = (root / "GDD.md").read_text("utf-8")
        self.title = gdd.splitlines()[0].lstrip("# ")
        lines = [line for line in gdd.splitlines()[1:] if line]
        asked = next(line.split("** ")[1] for line in lines if line.startswith("**Som de impacto"))
        self.about = f"{lines[0]} Impacto pedido: {asked[0].lower()}{asked[1:]}"
        self.data = json.loads((root / "entrega.json").read_text("utf-8"))
        p = self.data["protagonista"]
        strip = read_image(root / "protagonista.png")
        self.sheet = Sheet(np.split(strip, p["frames"], axis=1), p["durations_ms"], tuple(p["anchor"]), True, 0, [])
        self.impact, self.rate = read_wav(root / "impacto.wav")
        self.music, _ = read_wav(root / "musica.wav")


def _outline(frame: np.ndarray) -> tuple[str, float]:
    """Cor mais comum da borda e quanto da borda ela cobre."""
    o = np.pad(image.opaque(frame), 1)
    edge = o & ~(np.roll(o, 1, 0) & np.roll(o, -1, 0) & np.roll(o, 1, 1) & np.roll(o, -1, 1))
    pixels = np.pad(frame, ((1, 1), (1, 1), (0, 0)))[edge][:, :3]
    (color, count), = Counter(map(tuple, pixels.tolist())).most_common(1)
    return "#%02x%02x%02x" % color, count / len(pixels)


def _hues(frame: np.ndarray) -> dict[str, float]:
    out: Counter = Counter()
    pixels = frame[image.opaque(frame)][:, :3]
    for r, g, b in pixels / 255:
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        out["neutro" if s < 0.2 or v < 0.2 else next(name for top, name in HUES if h * 360 < top)] += 1 / len(pixels)
    return {k: round(v, 2) for k, v in out.most_common()}


def describe(w: World) -> dict:
    m = w.data["musica"]
    color, share = _outline(w.sheet.frames[0])
    return {
        "quadros": len(w.sheet.frames),
        "cores": len(image.palette(*w.sheet.frames)),
        "contorno": color,
        "contorno_fechado": round(share, 2),
        "matizes": _hues(w.sheet.frames[0]),
        "impacto_s": round(len(w.impact) / w.rate, 2),
        "impacto_chiado_db": round(audio.hiss_db(w.impact, w.rate), 1),
        "impacto_niveis": audio.levels(w.impact),
        "impacto_fim_db": round(audio.tail_db(w.impact, w.rate), 1),
        "musica_s": round(len(w.music) / w.rate, 1),
        "musica_estalo": audio.loop_click(w.music, w.rate),
        "bpm": m["bpm"],
        "compasso": m["beats_per_bar"],
        "tom": m["tom"],
        "acordes": m["acordes"],
        "instrumentos": m["instrumentos"],
    }


def profile(worlds: list[World]) -> dict:
    each = {w.id: describe(w) for w in worlds}
    common = {k: dict(Counter(str(d[k]) for d in each.values()).most_common(4)) for k in ("quadros", "cores", "bpm", "compasso", "musica_s")}
    pairs = {f"{a.id} e {b.id}": audio.similarity(a.impact, b.impact, a.rate) for a, b in combinations(worlds, 2)}
    top = sorted(pairs, key=pairs.get, reverse=True)[:5]
    return {"mundos": each, "mais_comuns": common, "impactos_mais_parecidos": {k: round(pairs[k], 3) for k in top}}


def _mp3(path: Path) -> dict:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-b:a", "160k", "-f", "mp3", "-"]
    return {"src": _uri("audio/mpeg", subprocess.run(cmd, capture_output=True, check=True).stdout)}


def page(worlds: list[World]) -> str:
    items = [
        {
            "id": w.id,
            "kind": "world",
            "label": w.title,
            "about": w.about,
            "questions": [question(q, text, *ANSWERS) for q, text in (("sprite", "A personagem"), ("impact", "O impacto"), ("music", "A música"))],
            "a": {
                "sprite": motion_media(w.sheet),
                "impact": {"src": _uri("audio/wav", (w.root / "impacto.wav").read_bytes())},
                "music": _mp3(w.root / "musica.wav"),
            },
        }
        for w in worlds
    ]
    intro = (
        f"{len(worlds)} mundos sem nada em comum, feitos por um agente sem o JJmeter, cada um em uma conversa separada. "
        "Diga o que convence e, se notar algo que se repete entre eles, escreva."
    )
    return build_page({"id": SESSION, "title": "O que o agente livre repete?", "intro": intro, "items": items})


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Mede o que se repete entre mundos diferentes.")
    ap.add_argument("worlds", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    worlds = [World(p.parent) for p in sorted(a.worlds.glob("*/entrega.json"))]
    a.out.mkdir(parents=True, exist_ok=True)
    p = profile(worlds)
    (a.out / "perfil.json").write_text(json.dumps(p, ensure_ascii=False, indent=2), "utf-8")
    (a.out / "index.html").write_text(page(worlds), "utf-8")
    print(json.dumps({k: v for k, v in p.items() if k != "mundos"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
