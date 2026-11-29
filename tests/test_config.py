from pathlib import Path

import pytest

from downloader.config import ConfigError, Settings


def test_defaults_are_dev_and_local() -> None:
    s = Settings.from_env({})
    assert s.is_dev
    assert s.host == "127.0.0.1"
    assert s.port == 8080
    assert s.config_dir == Path("./config").resolve()


def test_prod_defaults_match_docker_layout() -> None:
    s = Settings.from_env({"APP_ENV": "prod"})
    assert not s.is_dev
    assert s.host == "0.0.0.0"  # noqa: S104
    assert s.config_dir == Path("/config").resolve()
    assert s.data_dir == Path("/data").resolve()


def test_explicit_values_win() -> None:
    s = Settings.from_env({"APP_ENV": "PROD", "PORT": "9000", "DATA_DIR": "/srv/x"})
    assert s.env == "prod"
    assert s.port == 9000
    assert s.data_dir == Path("/srv/x").resolve()


@pytest.mark.parametrize(
    "environ",
    [{"APP_ENV": "test"}, {"PORT": "abc"}, {"PORT": "0"}, {"PORT": "70000"}],
)
def test_invalid_values_raise(environ: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env(environ)
