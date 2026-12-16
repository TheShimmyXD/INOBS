from __future__ import annotations

import json

from config import (
    AppConfig,
    as_float,
    as_int,
    as_str,
    load_app_config,
    load_output_folder,
    load_screencast_grant,
    save_app_config,
    save_output_folder,
    save_screencast_grant,
)


def test_coercion_falls_back_to_default():
    assert as_int("abc", 5) == 5
    assert as_int(-3, 5) == 5
    assert as_int("7", 5) == 7
    assert as_float(None, 1.5) == 1.5
    assert as_str("   ", "x") == "x"


def test_missing_file_gives_defaults(tmp_path):
    config = load_app_config(tmp_path / "missing.json")
    assert config == AppConfig()


def test_corrupt_file_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_app_config(path) == AppConfig()


def test_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    original = AppConfig(headless=True, debug=True)
    assert save_app_config(original, path)
    assert load_app_config(path) == original
    assert json.loads(path.read_text(encoding="utf-8"))["headless"] is True


def test_output_folder_round_trip_keeps_other_keys(tmp_path):
    target = tmp_path / "local_settings.json"
    target.write_text('{"api": "x"}', encoding="utf-8")
    assert load_output_folder(target) == ""
    assert save_output_folder("/home/u/Grabaciones", target)
    assert load_output_folder(target) == "/home/u/Grabaciones"
    assert '"api": "x"' in target.read_text(encoding="utf-8")


def test_screencast_grant_round_trip_keeps_folder(tmp_path):
    target = tmp_path / "local_settings.json"
    assert save_output_folder("/home/u/Grabaciones", target)
    assert load_screencast_grant(target) == ""
    assert save_screencast_grant("abc", target)
    assert load_screencast_grant(target) == "abc"
    assert load_output_folder(target) == "/home/u/Grabaciones"
