"""Checks World Market extraction in fetch_prices.py and per-Server splitting in split_market.py. No network.
Run: python -I tools/check_world.py   (tools/check_world.js runs it for tools/check.js)"""
import importlib.util
import json
import pathlib
import tempfile

here = pathlib.Path(__file__).resolve().parent


def load_mod(name):
    spec = importlib.util.spec_from_file_location(name, here / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fp = load_mod("fetch_prices")
sm = load_mod("split_market")

# 1. build_target_by_id maps both canonical and alias target IDs by race.
recipes = {
    "items": {"310330122": {"name": "Splendent Ebony Dragon Lord Ring"}},
    "targets": [{"key": "310330122", "race": "dark"}],
    "alias": {"310330017": "310330122"},
}
target_by_id = fp.build_target_by_id(recipes)
assert target_by_id == {"light": {}, "dark": {"310330122": "Splendent Ebony Dragon Lord Ring", "310330017": "Splendent Ebony Dragon Lord Ring"}}, target_by_id

# 2. build_world_data converts change24h fraction to %, drops 0-listing/0-price rows, drops empty regions,
#    builds items/targets/market/uniqueFloor.
raw_world = {
    "servers": [
        {"serverId": 63, "region": "eu", "race": 1, "world": True},
        {"serverId": 73, "region": "eu", "race": 2, "world": True},
        {"serverId": 75, "region": "as", "race": 2, "world": True},
    ],
    "listings": {
        "63": [
            {"itemId": 610610016, "minPrice": 799990.4, "listings": 138, "change24h": 0.0526, "updatedAt": "2026-11-29T10:04:00Z"},
        ],
        "73": [
            {"itemId": 610610016, "minPrice": 858995, "listings": 115, "change24h": -0.1391, "updatedAt": "2026-11-29T10:04:23Z"},
            {"itemId": 610610015, "minPrice": 88999, "listings": 0, "change24h": 0.1, "updatedAt": "2026-11-29T10:04:23Z"},
            {"itemId": 310330017, "minPrice": 28998222, "listings": 14, "change24h": None, "updatedAt": "2026-11-29T10:00:00Z"},
            {"itemId": 1001, "minPrice": 5000, "listings": 2, "change24h": 0.0, "updatedAt": "2026-11-29T10:00:00Z"},
            {"itemId": 1002, "minPrice": 100000, "listings": 3, "change24h": 0.0, "updatedAt": "2026-11-29T10:00:00Z"},
            {"itemId": 1003, "minPrice": 120000, "listings": 4, "change24h": 0.0, "updatedAt": "2026-11-29T10:00:00Z"},
            {"itemId": 999999, "minPrice": 42, "listings": 5, "change24h": 0.0, "updatedAt": "2026-11-29T10:00:00Z"},
        ],
        "75": [],
    },
}
prices_world, market_world = fp.build_world_data(
    raw_world,
    wanted_items={"610610016", "610610015"},
    target_by_id=target_by_id,
    market_keys={"610610016", "610610015"},
    unique_gear={"1001", "1002", "1003"},
)
assert set(prices_world) == {"Europe:light", "Europe:dark"}, prices_world
assert "Asia:dark" not in prices_world, "empty Asia World Market is omitted"
eu_dark = prices_world["Europe:dark"]
assert eu_dark["id"] == "73"
assert eu_dark["updatedAt"] == "2026-11-29T10:04:23Z"
assert eu_dark["items"] == {"610610016": [858995, 115, -14]}, eu_dark["items"]
assert "610610015" not in eu_dark["items"], "zero-listing row is excluded"
assert eu_dark["targets"] == {"Splendent Ebony Dragon Lord Ring": [28998222, 14, None]}
assert eu_dark["uniqueFloor"] == 100000, "stray 5,000 dump below median/4 is ignored"
assert market_world["Europe:dark"] == {
    "updatedAt": "2026-11-29T10:04:23Z",
    "items": {"610610016": [858995, 115, -13.9]},
}, market_world["Europe:dark"]

# 3. server_world_key and split_market attach world per Server when present, omit when absent.
assert fp.server_world_key({"region_name": "Europe", "faction": "Asmodian"}) == "Europe:dark"
assert fp.server_world_key({"region_name": "North America East", "faction": "Elyos"}) == "North America East:light"

sample_market = {
    "fetchedAt": "2026-11-29T10:15+00:00",
    "days": ["2026-11-29"],
    "names": {"610610016": ["Radiant Odyle", "Gathered resources"]},
    "world": market_world,
    "worldOf": {"12319": "Europe:dark", "12501": "Asia:dark"},
    "servers": {
        "12319": {"items": {"610610016": [900000, 10, 0.0, 0.0]}, "closes": {"610610016": [900000]}},
        "12501": {"items": {"610610016": [800000, 5, 0.0, 0.0]}, "closes": {"610610016": [800000]}},
    },
}
fafnir_split = sm.split_market_body(sample_market, "12319")
asia_split = sm.split_market_body(sample_market, "12501")
assert fafnir_split["world"] == market_world["Europe:dark"]
assert "world" not in asia_split

# 4. Outage check: questlog_world returns None cleanly when urlopen fails.
def fail_open(req, timeout=60):
    raise OSError("network blocked")
fp.urllib.request.urlopen = fail_open
assert fp.questlog_world() is None
print("ok: World Market fetch, conversion, and split")
