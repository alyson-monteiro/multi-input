import json

from server.config import load_config


def test_load_config_uses_defaults_when_file_is_missing(tmp_path):
    config = load_config(tmp_path / "missing.json")

    assert config["server"]["host"] == "0.0.0.0"
    assert config["client"]["reconnect_interval_seconds"] == 3


def test_load_config_merges_user_values(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"server": {"port": 6060}}), encoding="utf-8")

    config = load_config(config_path)

    assert config["server"]["port"] == 6060
    assert config["server"]["host"] == "0.0.0.0"

