import json
import shutil

import pytest
from PIL import Image

from bench.delivery import Delivery, DeliveryError
from bench.report import LIMITS, measure, to_text
from bench.spec import PIECES


@pytest.fixture
def copy(delivery, tmp_path):
    root = tmp_path / "d"
    shutil.copytree(delivery, root)
    return root


def edit(root, fn):
    path = root / "delivery.json"
    data = json.loads(path.read_text("utf-8"))
    fn(data["pieces"])
    path.write_text(json.dumps(data), "utf-8")


def test_limits_are_frozen_and_complete():
    assert LIMITS["frozen"] and None not in LIMITS.values()


def test_has_26_pieces(delivery):
    assert len(PIECES) == 26
    r = measure(delivery)
    assert {c.piece for c in r.checks} == {p.id for p in PIECES}
    assert r.eliminated == []
    assert "Peças eliminadas: 0 de 26" in to_text(r)
    json.dumps(r.as_dict(), allow_nan=False)


def test_missing_piece_eliminates_only_itself(copy):
    edit(copy, lambda p: p.pop("nara_jump"))
    (copy / "fx_shot.png").unlink()
    assert measure(copy).eliminated == ["fx_shot", "nara_jump"]


def test_feet_that_slide_eliminate_the_run(copy):
    edit(copy, lambda p: p["nara_run"].update(speed_px_s=p["nara_run"]["speed_px_s"] * 1.6))
    r = measure(copy)
    assert r.eliminated == ["nara_run"]
    assert [c.measure for c in r.checks if c.passed is False and c.eliminatory] == ["Deslize dos pés"]


def test_run_without_legs_is_eliminated(copy):
    edit(copy, lambda p: p["nara_run"].pop("legs"))
    assert measure(copy).eliminated == ["nara_run"]


def test_partial_transparency_is_eliminated(copy):
    im = Image.open(copy / "icon_key.png").convert("RGBA")
    im.putpixel((0, 0), (10, 10, 10, 90))
    im.save(copy / "icon_key.png")
    assert measure(copy).eliminated == ["ui_icon_key"]


def test_files_outside_the_delivery_are_refused(copy):
    (copy.parent / "x.png").write_bytes((copy / "fx_shot.png").read_bytes())
    edit(copy, lambda p: p["fx_shot"].update(file="../x.png"))
    with pytest.raises(DeliveryError, match="dentro da pasta"):
        Delivery(copy).sheet("fx_shot")
