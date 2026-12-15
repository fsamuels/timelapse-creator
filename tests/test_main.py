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


def test_main_applies_interval_filter_from_cli(tmp_path, monkeypatch):
    """main() must pass --max-interval through to select_cams, not just parse it."""
    import yaml

    from capture import main as capture_main

    config = {
        "archive_dir": str(tmp_path / "archive"),
        "cams": {
            "base": {"site": "bluewood", "type": "image", "url": "u1", "interval_minutes": 1},
            "columbia": {"site": "seattle", "type": "image", "url": "u2", "interval_minutes": 15},
        },
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config))

    fetched = []

    def fake_fetch(cam):
        fetched.append(cam["url"])
        return cam["url"].encode()

    monkeypatch.setattr(capture_main, "fetch_frame", fake_fetch)
    monkeypatch.setattr(
        "sys.argv", ["capture.main", "--config", str(config_path), "--max-interval", "14"]
    )
    capture_main.main()

    assert fetched == ["u1"]
    assert list((tmp_path / "archive" / "bluewood" / "base").rglob("*.jpg"))
    assert not (tmp_path / "archive" / "seattle").exists()
