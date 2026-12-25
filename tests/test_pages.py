import json
import shutil
import subprocess
from pathlib import Path

import pytest

from bench import acceptance, session
from bench.assemble import WEB, assemble, stage_media
from bench.calibration.build import build as build_calibration
from bench.calibration.build import compare
from bench.calibration import second
from bench.delivery import Delivery


def test_calibration_page_does_not_leak_the_answers(tmp_path):
    key = build_calibration(tmp_path)
    page = (tmp_path / "index.html").read_text("utf-8")
    assert len(key) == 18
    data = page.split('<script id="session" type="application/json">')[1].split("</script>")[0]
    texts = json.dumps([{**it, "a": 0, "b": 0} for it in json.loads(data)["items"]])
    for word in ("defect", "clean", "hiss", "swap", "chiado", "bitizado"):
        assert word not in texts
    lines = compare(key, {c: {"values": {"bothers": "a" if k["a"] == "defective" else "b"}} for c, k in key.items() if k["defect"]})
    assert sum("percebeu o defeito" in line for line in lines) == 16


def test_second_calibration_shows_one_item_at_a_time_and_hides_the_answers(tmp_path):
    key = second.build(tmp_path)
    page = (tmp_path / "index.html").read_text("utf-8")
    data = json.loads(page.split('<script id="session" type="application/json">')[1].split("</script>")[0])
    assert len(key) == len(data["items"]) == 10 and not any("b" in it for it in data["items"])
    texts = json.dumps([{**it, "a": 0} for it in data["items"]])
    assert not any(word in texts for word in ("fixed", "stiff", "hiss", "outside", "Giro"))
    said = {c: {"values": {"convinces": "no" if k["outside"] else "yes"}} for c, k in key.items()}
    assert all("de acordo" in line for line in second.compare(key, said))


@pytest.mark.skipif(not shutil.which("node"), reason="precisa do Node")
@pytest.mark.parametrize("speed", [70, 127, 190])
def test_autoplay_shows_every_action(delivery, tmp_path, speed):
    data = stage_media(Delivery(delivery))
    data["sheets"]["nara_run"]["speed"] = speed
    path = tmp_path / "data.json"
    path.write_text(json.dumps(data), "utf-8")
    script = Path(__file__).parent / "player_check.cjs"
    out = json.loads(subprocess.run(["node", script, WEB / "player.js", path], capture_output=True, check=True, text=True).stdout)
    assert out["finished"] and out["hits"] == 1
    assert set(out["states"]) == {"idle", "run", "jump", "dash", "shoot", "hurt"}
    assert "broken" in out["craca"]
    assert out["sounds"].keys() == {"sfx_step", "sfx_jump", "sfx_dash", "sfx_shot", "sfx_charged_shot", "sfx_craca_break"}
    assert out["sounds"]["sfx_shot"] == out["sounds"]["sfx_charged_shot"] == 1


def test_assembled_page_is_self_contained(delivery):
    page = assemble(delivery)
    assert "__DATA__" not in page and "__PLAYER__" not in page
    assert str(delivery) not in page


@pytest.fixture(scope="module")
def round_key(delivery, tmp_path_factory):
    if not shutil.which("ffmpeg"):
        pytest.skip("precisa do FFmpeg")
    out = tmp_path_factory.mktemp("rodada")
    key = session.build(1, delivery, delivery, "Um mundo.", out, seed=3)
    assert str(delivery) not in (out / "index.html").read_text("utf-8")
    return key


def fill(key, favorite="B", commercial="yes", generic="world"):
    """Uma pessoa que sempre prefere a mesma versão."""
    answers = {}
    for code, k in key.items():
        if k["area"] == "stage":
            continue
        side = "a" if k["a"] == favorite else "b"
        values = {f"c{i}": side for i in range(len(session.CRITERIA[k["area"]][1]))}
        values |= {f"commercial_{s}": commercial for s in "ab"} | {f"generic_{s}": generic for s in "ab"}
        answers[code] = {"values": values}
    return answers


def test_tally_when_b_wins(round_key):
    t = session.tally(round_key, [fill(round_key)] * 18)
    assert t["complete"] and t["goals"] == {"quality": True, "commercial": True, "anti_slop": True}
    assert t["coherent"] == "18 de 18"
    assert all(a["votes"] == 18 for a in t["areas"].values())


def test_tally_when_a_wins_or_everything_is_generic(round_key):
    people = [fill(round_key, "B")] * 12 + [fill(round_key, "A")] * 6
    assert session.tally(round_key, people)["goals"]["quality"] is False
    slop = session.tally(round_key, [fill(round_key, generic="any")] * 18)["goals"]
    assert slop["quality"] and not slop["anti_slop"]


def test_tally_waits_for_all_votes(round_key):
    assert session.tally(round_key, [fill(round_key)])["goals"].startswith("incompleto")


def test_acceptance_counts_refused_and_eliminated_pieces(round_key, delivery):
    page = acceptance.build([delivery], "teste")
    assert page.count('"none"') == len(acceptance.AREAS)
    every = {f"r{n}-{a}": {"values": {"refused": []}} for n in (1, 2, 3) for a, _, _ in acceptance.AREAS}
    assert acceptance.tally(every, [[], [], []])["goal"] is True
    every["r1-sfx"] = {"values": {"refused": ["sfx_step", "sfx_dash"]}}
    first = acceptance.tally(every, [["sfx_step", "nara_run"], [], []])["rounds"][0]
    assert first["accepted"] == 23
    del every["r2-bgm"]
    assert acceptance.tally(every, [[], [], []])["goal"] == "incompleto"


def test_reasons_page_shows_each_refused_piece(delivery):
    page = acceptance.why([delivery, delivery], "teste")
    assert all(label in page for _, label, _ in acceptance.REASONS)


def test_interface_board_shows_the_whole_meter(delivery):
    d = Delivery(delivery)
    full = d.image(d.entry("ui_oil_meter")["full"])
    h, w = full.shape[:2]
    assert (session._ui_board(d)[8 : 8 + h, 8 : 8 + w][full[..., 3] > 0] == full[full[..., 3] > 0]).all()


def test_stage_one_page_asks_about_the_nine_pieces(delivery):
    page = acceptance.stage_one(delivery, delivery, "teste")
    assert all(f'"value": "{p}"' in page for p in acceptance.STAGE_ONE)


def test_second_look_shows_both_rounds(delivery):
    page = acceptance.looks_again(delivery, delivery, "teste")
    assert "r1-scenery" in page and "r2-icons" in page and "sfx_jump" not in page
