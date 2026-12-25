import numpy as np
import pytest

from bench.calibration import gait, second, sounds, walker
from bench.measure import audio, image
from bench.measure.motion import locomotion

RATE = sounds.RATE
PAIRS = {p["id"]: p for p in sounds.pairs()}


def measure(fn, pair):
    return fn(PAIRS[pair]["clean"], RATE), fn(PAIRS[pair]["defective"], RATE)


@pytest.mark.parametrize("pair", ["hiss-hull", "hiss-note", "fill-salt", "fill-shell"])
def test_hiss_separates_noise_from_material(pair):
    clean, bad = measure(audio.hiss_db, pair)
    assert clean < -50 and bad > -35


def test_salt_is_not_hiss():
    assert all(audio.hiss_db(sounds.salt_step(s), RATE) < -50 for s in range(11, 17))


def test_grit_sees_aliasing_and_ignores_inharmonic_metal():
    clean, bad = measure(audio.grit_db, "grit-note")
    assert clean < -70 and bad > -30
    assert audio.grit_db(sounds.hull_step(), RATE) is None


def test_levels_and_held_samples_see_low_resolution():
    p = PAIRS["bit-hull"]
    assert audio.levels(p["clean"]) > 1000 > 64 >= audio.levels(p["defective"])
    assert audio.held_samples(p["clean"]) < 0.05 < 0.8 < audio.held_samples(p["defective"])


def test_two_level_residual_sees_square_wave():
    clean, bad = measure(audio.two_level_residual, "bit-shot")
    assert bad < 0.08 < 0.18 < clean


def test_silence_does_not_break_any_measure():
    x = np.zeros(RATE // 2)
    for fn in (audio.hiss_db, audio.grit_db, audio.tail_db, audio.two_level_residual, audio.onset_ms):
        fn(x, RATE)
    for fn in (audio.levels, audio.held_samples, audio.clipped, audio.peak_dbfs):
        fn(x)


def test_clipping():
    t = np.arange(RATE) / RATE
    sine = 0.8 * np.sin(2 * np.pi * 220 * t)
    assert audio.clipped(sine) < 0.05 < 0.2 < audio.clipped(np.clip(sine, -0.5, 0.5))


def test_similarity_and_variation():
    hull, note = sounds.hull_step(), sounds.lantern_note()
    assert audio.similarity(hull, hull, RATE) == pytest.approx(1)
    assert audio.similarity(hull, note, RATE) < 0.9
    assert audio.variation_db(hull, hull, RATE) == 0
    assert audio.variation_db(sounds.salt_step(1), sounds.salt_step(2), RATE) > 1


def tune(jitter=0.0, dynamics=0.0, bars=16, same=False):
    beat = RATE // 2
    x = np.zeros(beat * 4 * bars)
    r = np.random.default_rng(0)
    t = np.arange(int(0.9 * beat)) / RATE
    env = np.exp(-t / 0.18) * (1 - np.exp(-t / 0.005)) * np.clip((t[-1] - t) / 0.03, 0, 1)
    for i in range(bars * 4):
        f = 220 * 2 ** (((i % 4 if same else i * 5) % 12) / 12)
        start = i * beat + int(r.uniform(0, jitter) * RATE)
        x[start : start + len(t)] += r.uniform(1 - dynamics, 1) * np.sin(2 * np.pi * f * t) * env
    return x


def test_performance_separates_machine_from_player():
    machine, player = audio.performance(tune(), RATE, 120), audio.performance(tune(0.04, 0.6), RATE, 120)
    assert machine.timing_ms < 1 and machine.volume_variation < 0.05
    assert player.timing_ms > 5 and player.volume_variation > 0.1


def test_repeated_bars():
    assert audio.repeated_bars(tune(same=True), RATE, 120, 4) > 0.9
    assert audio.repeated_bars(tune(0.02, 0.5), RATE, 120, 4) == 0


def test_loop_click():
    t = np.arange(RATE) / RATE
    whole = np.sin(2 * np.pi * 220 * t)
    assert not audio.loop_click(whole, RATE)
    assert audio.loop_click(whole[: -RATE // 880], RATE)


def test_grit_forgives_the_few_partials_of_glass():
    assert audio.grit_db(sounds.lantern_note_2(), RATE) < -60


@pytest.mark.parametrize("pair", [p for p in PAIRS if PAIRS[p]["defect"]])
def test_sound_limits_agree_with_the_first_calibration(pair):
    """Limpos passam. Com defeito ficam fora, menos o chiado baixo no casco, que a pessoa preferiu."""
    judge = lambda x: second.judge_sound(x, RATE) + (["final"] if audio.tail_db(x, RATE) > -40 else [])  # noqa: E731
    assert not judge(PAIRS[pair]["clean"])
    assert bool(judge(PAIRS[pair]["defective"])) == (pair != "hiss-hull")


def test_new_sounds_pass_the_limits():
    for x in (sounds.hull_step_2(), sounds.lantern_note_2(), sounds.light_shot_2()):
        assert not second.judge_sound(x, RATE) and audio.tail_db(x, RATE) < -40


@pytest.mark.parametrize("name", walker.GAITS)
def test_motion_rejected_by_a_person_is_rejected_by_the_meter(name):
    assert second.judge_motion(walker.sheet(name), name)


@pytest.mark.parametrize(
    "flaw, measure",
    [("fixed_foot", "Giro do pé"), ("stiff_arms", "Balanço dos braços")],
)
def test_each_flaw_of_the_run_is_named(flaw, measure):
    assert any(line.startswith(measure) for line in second.judge_motion(gait.sheet("run", flaw), "run"))


def test_second_calibration_verdicts_hold():
    """A perna mais baixa atrás convenceu; o chiado mais forte no casco, não."""
    assert not second.judge_motion(gait.sheet("run", "short_recovery"), "run")
    hull, hissing = (x for name, _, x in second.clips() if name.startswith("hull"))
    assert not second.judge_sound(hull, RATE) and second.judge_sound(hissing, RATE)


def test_lean_is_measured():
    assert locomotion(gait.sheet("run")).lean_deg == pytest.approx(gait.RUN.lean, abs=2)


@pytest.mark.parametrize("name", gait.GAITS)
def test_new_gaits_pass(name):
    assert not second.judge_motion(gait.sheet(name), name)
    assert locomotion(gait.sheet(name)).joints_off_sprite == 0


@pytest.mark.parametrize("gait", walker.GAITS)
def test_locomotion_finds_only_the_planted_defect(gait):
    found = {}
    for d in (None, *walker.DEFECTS):
        m = locomotion(walker.sheet(gait, d))
        found[d] = {"slide": m.slide_px > 1, "float": m.contact_px > 1, "swap": m.swaps > 0, "length": m.leg_length_px > 2}
        assert m.joints_off_sprite == 0
    assert not any(found[None].values())
    for d in walker.DEFECTS:
        assert [k for k, v in found[d].items() if v] == [d]


def test_image_measures():
    img = np.zeros((20, 20, 4), np.uint8)
    img[5:15, 5:15] = (200, 50, 50, 255)
    assert image.height(img) == 10 and len(image.palette(img)) == 1
    assert image.stray_pixels(img) == 0
    img[0, 0] = (1, 2, 3, 255)
    assert image.stray_pixels(img) == pytest.approx(1 / 101)
    assert not image.has_partial_alpha(img)
    img[1, 1] = (1, 2, 3, 128)
    assert image.has_partial_alpha(img)
    assert image.color_drift([img], [img]) == 0
    assert image.loop_seam([img, img]) == 0


def test_tile_repetition():
    r = np.random.default_rng(0)
    layer = r.integers(0, 255, (32, 64, 4), np.uint8)
    layer[..., 3] = 255
    assert image.tile_repetition(layer) == 0
    layer[:, 32:] = layer[:, :32]
    assert image.tile_repetition(layer) == 0.5
