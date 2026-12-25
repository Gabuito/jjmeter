"""Monta a avaliação às cegas de uma rodada e conta os votos.

Montar: python -m bench.session build --round 1 --a PASTA_A --b PASTA_B --about mundo.txt OUT
Mundos: python -m bench.session worlds --config mundos.json OUT
Contar: python -m bench.session tally --keys OUT1/key.json OUT2/key.json --answers respostas/*.json
"""

import argparse
import json
import random
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .assemble import stage_media
from .delivery import Delivery, DeliveryError, write_wav
from .measure.image import flatten
from .review import _uri, blind, build_page, motion_media, picture_media, question
from .spec import BY_ID, PIECES, SCENERY_LAYERS

CRITERIA = {
    "sprites": ("Sprites", ("Silhueta", "Volume", "Acabamento", "Personalidade")),
    "animation": ("Animação", ("Fluidez", "Peso", "Apoio no chão", "Pernas coerentes", "Clareza da ação")),
    "scenery": ("Cenário", ("Profundidade", "Clima", "Leitura do caminho")),
    "effects": ("Efeitos", ("Impacto", "Clareza")),
    "ui": ("Interface", ("Leitura rápida", "Unidade com o mundo")),
    "sfx": ("SFX", ("Material reconhecível", "Limpeza", "Impacto", "Encaixe com a ação")),
    "bgm": ("Música", ("Melodia marcante", "Evolução", "Timbre", "Limpeza", "Clima do mundo")),
}
GOALS = {"quality": 13, "commercial": 9, "generic": 6, "worlds": 14, "votes": 18}


# --- Peças lado a lado ------------------------------------------------------


def _sheet_grid(d: Delivery, ids, columns: int = 6) -> np.ndarray:
    """Quadros parados: o primeiro e o do meio de cada animação."""
    frames = []
    for pid in ids:
        s = d.sheet(pid)
        frames += [s.frames[0]] + ([s.frames[len(s.frames) // 2]] if len(s.frames) > 2 else [])
    h, w = max(f.shape[0] for f in frames), max(f.shape[1] for f in frames)
    rows = -(-len(frames) // columns)
    out = np.zeros((rows * (h + 4), columns * (w + 4), 4), np.uint8)
    out[:] = (74, 81, 96, 255)
    for i, f in enumerate(frames):
        y, x = i // columns * (h + 4) + h + 2 - f.shape[0], i % columns * (w + 4) + 2 + (w - f.shape[1]) // 2
        m = f[..., 3] > 0
        out[y : y + f.shape[0], x : x + f.shape[1]][m] = f[m]
    return out


def _ui_board(d: Delivery) -> np.ndarray:
    """Medidor cheio, medidor vazio e ícones, um embaixo do outro e sem cortar nada."""
    e = d.entry("ui_oil_meter")
    icons = [d.image(d.entry(f"ui_icon_{k}")["file"]) for k in ("light", "dash", "lens", "key")]
    rows = [[d.image(e["full"])], [d.image(e["empty"])], icons]
    gap = 8
    width = max([160, *(sum(i.shape[1] + gap for i in row) + gap for row in rows)])
    out = np.zeros((sum(max(i.shape[0] for i in row) + gap for row in rows) + gap, width, 4), np.uint8)
    out[:] = (74, 81, 96, 255)
    y = gap
    for row in rows:
        x = gap
        for img in row:
            h, w = img.shape[:2]
            m = img[..., 3] > 0
            out[y : y + h, x : x + w][m] = img[m]
            x += w + gap
        y += max(i.shape[0] for i in row) + gap
    return out


def _clips(d: Delivery, area: str) -> dict:
    clips = []
    for p in PIECES:
        if p.area == area:
            s = d.sheet(p.id)
            clips.append({**motion_media(s), "label": p.label, "loop": s.loop, "floating": area == "effect"})
    return {"clips": clips}


def music_twice(d: Delivery) -> bytes:
    """Dois ciclos seguidos em MP3: o cansaço da repetição só aparece na segunda volta."""
    x, rate = d.sounds("bgm")[0]
    with tempfile.TemporaryDirectory() as tmp:
        wav, mp3 = Path(tmp) / "a.wav", Path(tmp) / "a.mp3"
        write_wav(wav, np.concatenate([x, x]), rate)
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True)
        return mp3.read_bytes()


def media(d: Delivery, assets: dict, tag: str) -> dict:
    """Uma mídia por área, mais o trecho jogável. Os sons ficam em `assets`, para não se repetirem."""
    staged = stage_media(d)
    for pid, uris in staged["sounds"].items():
        if pid == "bgm":
            uris = [_uri("audio/mpeg", music_twice(d))]
        for i, uri in enumerate(uris):
            assets[f"{tag}-{pid}-{i}"] = uri
        staged["sounds"][pid] = [f"@{tag}-{pid}-{i}" for i in range(len(uris))]
    sfx = [
        {"label": BY_ID[pid].label + (f" {i + 1}" if len(refs) > 1 else ""), "src": ref}
        for pid, refs in staged["sounds"].items()
        if pid != "bgm"
        for i, ref in enumerate(refs)
    ]
    layers = d.layers()
    return {
        "stage": staged,
        "sprites": picture_media(_sheet_grid(d, [p.id for p in PIECES if p.area == "animation"])),
        "animation": _clips(d, "animation"),
        "scenery": picture_media(flatten([layers[k] for k in SCENERY_LAYERS])),
        "effects": _clips(d, "effect"),
        "ui": picture_media(_ui_board(d)),
        "sfx": {"clips": sfx},
        "bgm": {"clips": [{"label": "Música, dois ciclos", "src": staged["sounds"]["bgm"][0]}]},
    }


KIND = {"stage": "stage", "animation": "motion", "effects": "motion", "sfx": "sound", "bgm": "sound"}


def _questions(area: str) -> list[dict]:
    pick = (("a", "A"), ("b", "B"), ("tie", "Empate"))
    yes = (("yes", "Sim"), ("no", "Não"))
    world = (("world", "Feita para este mundo"), ("any", "Serviria para qualquer jogo"))
    out = [question(f"c{i}", f"{c}: qual é melhor?", *pick) for i, c in enumerate(CRITERIA[area][1])]
    out += [question(f"commercial_{s}", f"{s.upper()} caberia em um jogo comercial do gênero?", *yes) for s in "ab"]
    out += [question(f"generic_{s}", f"{s.upper()} parece feita para este mundo ou serviria para qualquer jogo?", *world) for s in "ab"]
    return out


def build(round_no: int, a: Path, b: Path, about: str, out: Path, seed: int) -> dict:
    assets: dict = {}
    # As etiquetas não dizem qual versão é qual, nem para quem abrir o código da página.
    tags = ["u", "v"]
    random.Random(seed).shuffle(tags)
    pair = [media(Delivery(p), assets, t) for p, t in zip((a, b), tags)]
    assets = dict(sorted(assets.items()))

    def item(area: str, repeat: bool = False) -> dict:
        label = "O trecho em movimento" if area == "stage" else CRITERIA[area][0]
        return {
            "kind": KIND.get(area, "picture"),
            "label": label,
            "questions": [] if area == "stage" else _questions(area),
            "stack": area in ("scenery",),
            "first": pair[0][area],
            "second": pair[1][area],
            "names": ["A", "B"],
            "key": {"round": round_no, "area": area, "repeat": repeat},
        }

    rng = random.Random(seed + 7)
    page, key = blind([item(k) for k in CRITERIA], seed, f"r{round_no}-")
    watch, watch_key = blind([item("stage")], seed + 1, f"r{round_no}-w")
    # Uma área volta no fim com os lados trocados, para medir a coerência de quem avalia.
    twin = dict(rng.choice(page[:-1]))
    code = twin["id"]
    twin |= {"id": f"r{round_no}-z", "a": twin["b"], "b": twin["a"], "label": twin["label"] + ", de novo"}
    key[twin["id"]] = {**key[code], "a": key[code]["b"], "b": key[code]["a"], "repeat": True, "of": code}
    session = {
        "id": f"rodada-{round_no}",
        "title": f"Qual versão é melhor? Rodada {round_no}",
        "intro": f"{about} Você vai comparar duas versões deste mundo, em lados sorteados a cada tela. Use fones.",
        "assets": assets,
        "items": watch + page + [twin],
    }
    return _write(out, session, {**watch_key, **key})


def build_worlds(config: dict, out: Path, seed: int) -> dict:
    """Três mundos: cada peça aparece sozinha, e a pessoa diz a qual mundo ela pertence.

    config = {"worlds": {id: descrição}, "entries": [{"version", "world", "sprite", "sfx", "bgm"}]}
    """
    from .delivery import read_image

    options = [(k, v) for k, v in config["worlds"].items()]
    items, key = [], {}
    pieces = [(e, kind) for e in config["entries"] for kind in ("sprite", "sfx", "bgm")]
    random.Random(seed).shuffle(pieces)
    for i, (e, kind) in enumerate(pieces, 1):
        code = f"w{i:02d}"
        path = Path(e[kind])
        side = picture_media(read_image(path)) if kind == "sprite" else {"src": _uri("audio/wav", path.read_bytes())}
        items.append(
            {
                "id": code,
                "kind": "picture" if kind == "sprite" else "sound",
                "label": {"sprite": "Personagem", "sfx": "Som", "bgm": "Música"}[kind],
                "questions": [question("world", "De qual mundo é esta peça?", *options)],
                "a": side,
            }
        )
        key[code] = {"version": e["version"], "world": e["world"], "kind": kind}
    session = {"id": "tres-mundos", "title": "De qual mundo é?", "intro": "Ligue cada peça ao mundo dela.", "items": items}
    return _write(out, session, key)


def _write(out: Path, session: dict, key: dict) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    page = build_page(session)
    (out / "index.html").write_text(page, "utf-8")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2), "utf-8")
    return key


# --- Contagem ---------------------------------------------------------------


def vote(values: dict, key: dict, criteria: int) -> str:
    """A versão que ganhou a maioria dos critérios, ou "tie"."""
    count = Counter(key[values[f"c{i}"]] if values[f"c{i}"] in ("a", "b") else "tie" for i in range(criteria))
    a, b = count["A"], count["B"]
    return "tie" if a == b else "A" if a > b else "B"


def tally(key: dict, people: list[dict]) -> dict:
    """`people` = uma lista de {código: {"values": {...}}}, uma por pessoa."""
    areas = {k: Counter() for k in CRITERIA}
    coherent = []
    worlds = defaultdict(Counter)
    for answers in people:
        won = {}
        for code, k in key.items():
            values = answers.get(code, {}).get("values") or {}
            if "world" in k:
                if "world" in values:
                    worlds[k["version"], k["kind"]].update(total=1, right=int(values["world"] == k["world"]))
                continue
            if k["area"] == "stage" or not values:
                continue
            n = len(CRITERIA[k["area"]][1])
            if any(f"c{i}" not in values for i in range(n)):
                continue
            won[code] = vote(values, k, n)
            if k["repeat"]:
                continue
            c = areas[k["area"]]
            c.update({won[code]: 1, "votes": 1})
            side = "a" if k["a"] == "B" else "b"
            c["commercial"] += values.get(f"commercial_{side}") == "yes"
            c["generic"] += values.get(f"generic_{side}") == "any"
        coherent += [won[c] == won[k["of"]] for c, k in key.items() if k.get("repeat") and c in won and k["of"] in won]

    def good(rule) -> list[str]:
        return [a for a, c in areas.items() if c["votes"] and rule(c)]

    full = all(c["votes"] >= GOALS["votes"] for c in areas.values())
    quality = good(lambda c: c["B"] >= GOALS["quality"])
    commercial = good(lambda c: c["commercial"] >= GOALS["commercial"])
    own = good(lambda c: c["generic"] <= GOALS["generic"])
    goals = {
        "quality": len(quality) >= 5 and {"sprites", "animation"} <= set(quality) and bool({"sfx", "bgm"} & set(quality)),
        "commercial": len(commercial) >= 4,
        "anti_slop": len(own) >= 5 and bool({"sfx", "bgm"} & set(own)),
    }
    if worlds:
        goals["worlds"] = all(worlds["B", kind]["right"] >= GOALS["worlds"] for kind in ("sprite", "sfx", "bgm"))
    return {
        "complete": full,
        "areas": {a: dict(c) for a, c in areas.items()},
        "coherent": f"{sum(coherent)} de {len(coherent)}",
        "worlds": {f"{v} {k}": dict(c) for (v, k), c in worlds.items()},
        "goals": goals if full else "incompleto: ainda faltam votos",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Avaliação às cegas da PoC.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--a", type=Path, required=True)
    p.add_argument("--b", type=Path, required=True)
    p.add_argument("--about", type=Path, required=True, help="resumo do mundo, para quem avalia")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("out", type=Path)
    p = sub.add_parser("worlds")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("out", type=Path)
    p = sub.add_parser("tally")
    p.add_argument("--keys", type=Path, nargs="+", required=True)
    p.add_argument("--answers", type=Path, nargs="+", required=True, help="um arquivo por pessoa e por página")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            build(a.round, a.a, a.b, a.about.read_text("utf-8").strip(), a.out, a.seed)
        elif a.cmd == "worlds":
            build_worlds(json.loads(a.config.read_text("utf-8")), a.out, a.seed)
        else:
            key = {}
            for k in a.keys:
                key |= json.loads(k.read_text("utf-8"))
            people = [json.loads(f.read_text("utf-8"))["answers"] for f in a.answers]
            print(json.dumps(tally(key, people), ensure_ascii=False, indent=2))
            return 0
    except (DeliveryError, KeyError) as e:
        print(f"Não dá para montar a avaliação: {e}", file=sys.stderr)
        return 2
    print(f"Página em {a.out / 'index.html'}. Não envie o arquivo key.json a quem avalia.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
