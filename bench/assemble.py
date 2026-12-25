"""Montador: coloca qualquer entrega no mesmo trecho jogável, em um único arquivo HTML.

Uso: python -m bench.assemble PASTA saida.html
"""

import argparse
import html
import json
import sys
from pathlib import Path

from .delivery import Delivery, DeliveryError
from .review import _uri, motion_media, picture_media
from .spec import PIECES, SCENERY_LAYERS

WEB = Path(__file__).parent / "web"
ICONS = ("ui_icon_light", "ui_icon_dash", "ui_icon_lens", "ui_icon_key")


def stage_media(d: Delivery) -> dict:
    """Tudo o que o player precisa, sem nomes de pasta nem de versão, para não quebrar a avaliação às cegas."""
    sheets, sounds = {}, {}
    for p in PIECES:
        if p.area in ("animation", "effect"):
            s = d.sheet(p.id)
            sheets[p.id] = {**motion_media(s), "loop": s.loop}
            if s.legs:
                sheets[p.id]["support"] = [f.get("support") for f in s.legs]
            if "muzzle" in d.entry(p.id):
                sheets[p.id]["muzzle"] = d.entry(p.id)["muzzle"]
        elif p.area in ("sfx", "bgm"):
            d.sounds(p.id)  # valida antes de embutir
            sounds[p.id] = [_uri("audio/wav", (d.root / f).read_bytes()) for f in d.entry(p.id)["files"]]
    layers = d.layers()
    meter = d.entry("ui_oil_meter")
    ui = {"oil_full": d.image(meter["full"]), "oil_empty": d.image(meter["empty"])}
    ui |= {k: d.image(d.entry(k)["file"]) for k in ICONS}
    return {
        "stage": json.loads((WEB / "stage.json").read_text("utf-8")),
        "sheets": sheets,
        "layers": {k: picture_media(layers[k])["src"] for k in SCENERY_LAYERS},
        "ui": {k: picture_media(v)["src"] for k, v in ui.items()},
        "fill": meter["fill"],
        "sounds": sounds,
    }


def assemble(root: str | Path, title: str = "Trecho jogável") -> str:
    data = json.dumps(stage_media(Delivery(root)), ensure_ascii=False).replace("<", "\\u003c")
    page = (WEB / "stage.html").read_text("utf-8")
    page = page.replace("__TITLE__", html.escape(title))
    page = page.replace("__PLAYER__", (WEB / "player.js").read_text("utf-8"))
    return page.replace("__DATA__", data)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Monta o trecho jogável de uma entrega.")
    ap.add_argument("delivery")
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    try:
        page = assemble(a.delivery)
    except (DeliveryError, KeyError) as e:
        print(f"Não dá para montar: {e}", file=sys.stderr)
        return 2
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(page, "utf-8")
    print(f"Trecho montado em {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
