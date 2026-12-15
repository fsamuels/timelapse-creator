from capture.main import select_cams

CAMS = {
    "base": {"interval_minutes": 1},
    "summit": {"interval_minutes": 1},
    "columbia": {"interval_minutes": 15},
    "unca-tower": {"interval_minutes": 60},
}


def test_select_cams_unbounded_returns_all():
    assert select_cams(CAMS) == CAMS


def test_select_cams_max_interval_picks_fast_cams():
    assert list(select_cams(CAMS, max_interval=14)) == ["base", "summit"]


def test_select_cams_min_interval_excludes_fast_cams():
    assert list(select_cams(CAMS, min_interval=15)) == ["columbia", "unca-tower"]


def test_select_cams_split_covers_every_cam_exactly_once():
    fast = select_cams(CAMS, max_interval=14)
    slow = select_cams(CAMS, min_interval=15)
    assert sorted([*fast, *slow]) == sorted(CAMS)
