"""Gera a página de calibração e confere o medidor contra os mesmos pares.

Uso: python -m bench.calibration.build out/calibration
     python -m bench.calibration.build out/calibration --answers respostas.json
"""

import argparse
import json
from pathlib import Path

from ..delivery import Sheet, read_wav, write_wav
from ..measure import audio
from ..measure.motion import locomotion
from ..review import blind, build_page, motion_media, question, sound_media
from . import sounds, walker

SESSION = "calibracao-1"
SEED = 2512

HEAR = question(
    "bothers", "Qual deles soa ruim para você?", ("a", "Só o A"), ("b", "Só o B"), ("both", "Os dois"), ("none", "Nenhum")
)
SEE = question(
    "bothers", "Em qual deles o movimento parece errado?", ("a", "Só no A"), ("b", "Só no B"), ("both", "Nos dois"), ("none", "Em nenhum")
)


def measure_sound(x, rate) -> dict:
    return {
        "hiss_db": audio.hiss_db(x, rate),
        "grit_db": audio.grit_db(x, rate),
        "levels": audio.levels(x),
        "held_samples": audio.held_samples(x),
        "two_level_residual": audio.two_level_residual(x, rate),
        "tail_db": audio.tail_db(x, rate),
    }


def measure_motion(s: Sheet) -> dict:
    m = locomotion(s)
    return {"slide_px": m.slide_px, "contact_px": m.contact_px, "swaps": m.swaps, "leg_length_px": m.leg_length_px}


def build(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    heard, seen = [], []
    for p in sounds.pairs():
        media, values = [], []
        for side in ("clean", "defective"):
            path = out / f"{p['id']}-{side}.wav"
            write_wav(path, p[side])
            media.append(sound_media(path.read_bytes()))
            values.append(measure_sound(*read_wav(path)))
        heard.append(_item("sound", p, HEAR, media, values))
    for p in walker.pairs():
        sheets = [p["clean"], p["defective"]]
        seen.append(_item("motion", p, SEE, [motion_media(s) for s in sheets], [measure_motion(s) for s in sheets]))
    page_s, key_s = blind(heard, SEED, "s")
    page_m, key_m = blind(seen, SEED + 1, "m")
    key = {**key_s, **key_m}
    session = {
        "id": SESSION,
        "title": "O que soa e parece errado?",
        "intro": (
            f"São {len(heard)} pares de sons e {len(seen)} de movimento. Use fones, se puder. "
            "Alguns pares podem ser iguais, então “nenhum” é uma resposta válida. "
            "O boneco é só um manequim: julgue o movimento, não o desenho."
        ),
        "items": page_s + page_m,
    }
    (out / "index.html").write_text(build_page(session), "utf-8")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2), "utf-8")
    return key


def _item(kind, p, q, media, values) -> dict:
    names = ["clean", "defective"] if p["defect"] else ["same", "same"]
    return {
        "kind": kind,
        "label": p["label"],
        "questions": [q],
        "first": media[0],
        "second": media[1],
        "names": names,
        "key": {"pair": p["id"], "defect": p["defect"], "measures": dict(zip(("clean", "defective"), values))},
    }


def compare(key: dict, answers: dict) -> list[str]:
    """Uma linha por par: o que a pessoa apontou e o que o par tinha."""
    lines = []
    for code, k in key.items():
        said = answers.get(code, {}).get("values", {}).get("bothers")
        if said is None:
            verdict = "sem resposta"
        elif k["defect"] is None:
            verdict = "coerente: viu dois iguais" if said in ("none", "both") else "apontou diferença em dois iguais"
        elif said in ("a", "b"):
            verdict = "percebeu o defeito" if k[said] == "defective" else "preferiu o lado com defeito"
        else:
            verdict = "não se incomodou" if said == "none" else "os dois incomodam"
        lines.append(f"{k['pair']:<11} {k['defect'] or 'par igual':<28} {verdict}")
    return lines


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Gera a calibração do medidor.")
    ap.add_argument("out", type=Path)
    ap.add_argument("--answers", type=Path, help="respostas copiadas da página")
    a = ap.parse_args(argv)
    if a.answers:
        key = json.loads((a.out / "key.json").read_text("utf-8"))
        print("\n".join(compare(key, json.loads(a.answers.read_text("utf-8"))["answers"])))
        return
    key = build(a.out)
    print(f"{len(key)} pares em {a.out / 'index.html'}. O gabarito está em {a.out / 'key.json'}.")


if __name__ == "__main__":
    main()
