import copy

import pytest

from appcfg import DEFAULTS, load_config


def test_precedence_all_layers():
    cfg = load_config(
        cli={"host": "cli", "port": 9001},
        env={"APP_HOST": "env-host", "APP_PORT": "9000"},
        file_data={"host": "file-host", "port": 8001},
    )
    assert cfg["host"] == "cli" and cfg["port"] == 9001


def test_deep_merge_keeps_siblings():
    cfg = load_config(file_data={"limits": {"timeout": 5}})
    assert cfg["limits"] == {"max_batch": 8, "timeout": 5}
    cfg = load_config(cli={"limits": {"max_batch": 2}})
    assert cfg["limits"] == {"max_batch": 2, "timeout": 30}


def test_nested_env_and_features_parsing():
    cfg = load_config(
        env={
            "APP_DEBUG": "yes",
            "APP_LIMITS__MAX_BATCH": "4",
            "APP_LIMITS__TIMEOUT": "12",
            "APP_FEATURES": "a,b , c",
        }
    )
    assert cfg["debug"] is True
    assert cfg["limits"] == {"max_batch": 4, "timeout": 12}
    assert cfg["features"] == ["a", "b", "c"]
    assert load_config(env={"APP_FEATURES": ""})["features"] == []


def test_lists_replace_not_concat_and_no_mutation():
    file_data = {"features": ["a"], "limits": {"timeout": 7}}
    cli = {"features": ["b"]}
    snap_file = copy.deepcopy(file_data)
    snap_cli = copy.deepcopy(cli)
    cfg = load_config(cli=cli, file_data=file_data)
    assert cfg["features"] == ["b"]
    assert file_data == snap_file and cli == snap_cli
    assert DEFAULTS["limits"] == {"max_batch": 8, "timeout": 30}


def test_validation_errors():
    with pytest.raises(ValueError):
        load_config(cli={"port": 0})
    with pytest.raises(ValueError):
        load_config(cli={"port": "bad"})
    with pytest.raises(ValueError):
        load_config(cli={"limits": {"max_batch": 0}})
    with pytest.raises(ValueError):
        load_config(env={"APP_DEBUG": "maybe"})
    with pytest.raises(ValueError):
        load_config(env={"APP_PORT": "not-int"})


def test_unknown_app_env_ignored():
    cfg = load_config(env={"APP_UNKNOWN": "x", "OTHER": "y"})
    assert "unknown" not in cfg and "other" not in cfg
