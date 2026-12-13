from hn import gcj

TIANANMEN = (39.908823, 116.39747)


def test_round_trip_and_known_offset():
    g = gcj.to_gcj(*TIANANMEN)
    assert 500 < gcj.metres(TIANANMEN, g) < 600
    assert gcj.metres(gcj.to_wgs(*g), TIANANMEN) < 0.5


def test_verdict_needs_a_reference_that_fits_the_converted_point():
    g, ref = gcj.to_gcj(*TIANANMEN), [(TIANANMEN, None)]
    assert gcj.verdict(g, ref) == "gcj"
    assert gcj.verdict(TIANANMEN, ref) == "ok"
    assert gcj.verdict((TIANANMEN[0] - 0.005, TIANANMEN[1] - 0.006), ref) is None  # off, but not that way
    assert gcj.cross(g, [TIANANMEN]) == "gcj"
    assert gcj.cross(g, [g]) == "ok"


def test_fix_only_once_and_only_the_checked_position():
    g = gcj.to_gcj(*TIANANMEN)
    known = {("beijing", "Q1"): g, ("beijing", "Q2"): g}
    rows = [{"key": "Q1", "lat": g[0], "lon": g[1]}, {"key": "Q2", "lat": 39.9, "lon": 116.3}]
    assert gcj.fix(rows, "beijing", known) == 1
    assert gcj.metres((rows[0]["lat"], rows[0]["lon"]), TIANANMEN) < 1
    assert (rows[1]["lat"], rows[1]["lon"]) == (39.9, 116.3)
    assert gcj.fix(rows, "beijing", known) == 0
    assert gcj.fix([{"key": "Q1", "lat": g[0], "lon": g[1]}], "shanghai", known) == 0


def test_hand_checked_moves_apply_once():
    (city, key), (old, new) = next(iter(gcj.load_moves().items()))
    rows = [{"key": key, "lat": old[0], "lon": old[1]}]
    assert gcj.fix(rows, city, {}) == 1
    assert (rows[0]["lat"], rows[0]["lon"]) == new
    assert gcj.fix(rows, city, {}) == 0
