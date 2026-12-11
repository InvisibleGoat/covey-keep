"""CK-113's fix-up — the old Netlify address goes to the app.

Netlify does not redirect a site's `netlify.app` address to its primary domain
on its own (it redirects only between a domain and its `www`). After the
cutover `covey-keep.netlify.app` would serve production's bundle with an API
that refuses its origin, so `netlify.toml` sends that host, and that host
alone, to `https://app.coveykeep.com`, keeping the path (Steven, 2026-12-10:
*"Fix them first"*).

A `from` with a host matches requests to that host alone (Netlify's
*Domain-level redirects*): `develop--covey-keep.netlify.app`, a deploy preview
and a deploy's own permalink are other hosts. Netlify takes the first rule
that matches, reading from the top, so the host rule stands before the SPA
fallback, which would otherwise answer every path on every host first. A 301,
because nobody will ever want that address back; `force`, so a file at the
path (`/index.html`, an asset) never shadows it.

The file is read as data with `tomllib`; nothing is deployed.
"""

import tomllib

import pytest

from app.config import BACKEND_DIR

NETLIFY_FILE = BACKEND_DIR.parent / "netlify.toml"

OLD_HOST_RULE = {
    "from": "https://covey-keep.netlify.app/*",
    "to": "https://app.coveykeep.com/:splat",
    "status": 301,
    "force": True,
}
SPA_FALLBACK = {"from": "/*", "to": "/index.html", "status": 200}


@pytest.fixture(scope="module")
def redirects():
    with NETLIFY_FILE.open("rb") as handle:
        config = tomllib.load(handle)
    return config["redirects"]


def test_the_old_netlify_address_redirects_to_the_app_exactly(redirects):
    assert OLD_HOST_RULE in redirects


def test_the_old_address_rule_comes_before_the_spa_fallback(redirects):
    # Netlify takes the first rule that matches, from the top.
    assert redirects.index(OLD_HOST_RULE) < redirects.index(SPA_FALLBACK)


def test_the_spa_fallback_is_unchanged(redirects):
    assert redirects.count(SPA_FALLBACK) == 1
    # Exactly its three keys: no force, no condition, no host.
    (fallback,) = [rule for rule in redirects if rule.get("from") == "/*"]
    assert fallback == SPA_FALLBACK


def test_no_other_rule_names_a_host(redirects):
    # A `from` that names a host is the one way a rule reaches a single
    # domain; only the old address's rule does, so the dev branch deploy,
    # deploy previews and the app's own domain are reached by none.
    hosted = [rule for rule in redirects if "://" in rule.get("from", "")]
    assert hosted == [OLD_HOST_RULE]


def test_the_build_settings_are_unchanged():
    with NETLIFY_FILE.open("rb") as handle:
        config = tomllib.load(handle)
    assert config["build"] == {"base": "frontend", "command": "npm run build", "publish": "dist"}
    assert set(config) == {"build", "redirects"}
