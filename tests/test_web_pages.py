"""Statické stránky webu: levé menu, vzhledy a podstránky nastavení."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src" / "downloader" / "web"
PAGES = {"index.html": "fronta", "historie.html": "historie", "nastaveni.html": "nastaveni"}


@pytest.mark.parametrize(("name", "page"), PAGES.items())
def test_page_has_sidebar_and_theme(name: str, page: str) -> None:
    html = (WEB / name).read_text(encoding="utf-8")
    # vzhled se nastaví před načtením stylů (bez probliknutí)
    assert html.index('src="theme.js"') < html.index('href="app.css"')
    assert f'data-page="{page}"' in html
    for needed in ('id="sidebar"', 'id="menu-toggle"', 'id="user-menu"', 'id="version"'):
        assert needed in html
    active = re.findall(r'class="side-nav__link side-nav__link--active" href="([^"]+)"', html)
    # Nastavení je ozubené kolo v patičce menu vedle čísla verze
    gear = re.findall(r'class="sidebar__gear( sidebar__gear--active)?" href="nastaveni.html"', html)
    assert len(gear) == 1
    assert 'class="side-nav__link" href="nastaveni.html"' not in html
    if page == "nastaveni":
        assert active == [] and gear == [" sidebar__gear--active"]
    else:
        assert len(active) == 1 and gear == [""]
    assert "topbar" not in html


def test_login_uses_theme() -> None:
    html = (WEB / "login.html").read_text(encoding="utf-8")
    assert html.index('src="theme.js"') < html.index('href="app.css"')


def test_settings_subpages_match_menu() -> None:
    html = (WEB / "nastaveni.html").read_text(encoding="utf-8")
    menu = re.findall(r'data-sub="([a-z]+)"', html)
    panels = re.findall(r'data-subpage="([a-z]+)"', html)
    assert menu == panels == ["stahovani", "fastshare", "ai", "vzhled", "pristup", "aktualizace"]
    script = (WEB / "nastaveni.js").read_text(encoding="utf-8")
    for key in menu:
        assert f"{key}:" in script  # názvy podstránek v nastaveni.js


def test_every_theme_has_css_and_card() -> None:
    css = (WEB / "app.css").read_text(encoding="utf-8")
    html = (WEB / "nastaveni.html").read_text(encoding="utf-8")
    js = (WEB / "theme.js").read_text(encoding="utf-8")
    themes = re.search(r"THEMES = \[([^\]]+)\]", js)
    assert themes is not None
    names = re.findall(r'"(\w+)"', themes.group(1))
    assert names == ["svetly", "tmavy", "sklo", "sklotm"]
    for name in names:
        assert f'[data-theme="{name}"]' in css
        assert f'value="{name}"' in html
        assert f'class="theme-prev" data-theme="{name}"' in html
