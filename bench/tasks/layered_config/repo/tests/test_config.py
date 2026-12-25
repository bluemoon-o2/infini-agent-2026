from appcfg import DEFAULTS, load_config


def test_defaults():
    cfg = load_config()
    assert cfg["host"] == "localhost"
    assert cfg["port"] == 8000
    assert cfg["debug"] is False
    assert cfg["limits"] == {"max_batch": 8, "timeout": 30}
    assert cfg["features"] == []


def test_flat_overrides():
    cfg = load_config(
        file_data={"host": "file-host"},
        env={"APP_PORT": "9000"},
        cli={"host": "cli-host"},
    )
    assert cfg["host"] == "cli-host"
    assert cfg["port"] == 9000
    assert DEFAULTS["host"] == "localhost"
    assert DEFAULTS["port"] == 8000
