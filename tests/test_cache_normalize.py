import asyncio
import json
import pathlib

from mcoc.common.api.api import MCOCHubAPI
from mcoc.common.api.cache import CacheManager


def test_cache_log_diagnostics_setting_defaults_false_and_persists(monkeypatch, tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.metadata = {"settings": {}, "versions": {}, "last_sync": None}
    manager.cache_dir = tmp_path
    manager.metadata_file = tmp_path / "metadata.json"
    monkeypatch.setattr(manager, "_save_metadata", lambda: None)

    assert manager.get_log_diagnostics() is False
    assert manager.set_log_diagnostics(True) is True
    assert manager.get_log_diagnostics() is True
    assert manager.set_log_diagnostics(False) is False
from mcoc.common.models.mcoc_app.tierlist import MCOCAppTierlistDocument


def test_cache_manager_preserves_tierlist_metadata_and_validates_canonical_dicts():
    manager = CacheManager.__new__(CacheManager)
    payload = {
        "champions": [{"name": "Arcade", "class": "Tech", "tier": "S+", "immunities": [{"type": "poison", "conditional": True}], "inflicts": ["shock"]}],
        "tag_labels": {"tech": "Tech"},
        "immunity_map": {"poison": {"name": "Poison"}},
        "immunity_types": ["poison"],
        "debuff_map": {"shock": {"name": "Shock"}},
        "debuff_types": ["shock"],
    }

    normalized = manager.normalize_tierlist_payload(payload)

    assert normalized is not None
    assert normalized["immunity_map"]["poison"]["name"] == "Poison"
    assert normalized["debuff_map"]["shock"]["name"] == "Shock"
    assert normalized["champions"][0]["name"] == "Arcade"


def test_cache_manager_wipe_cache_removes_all_json_files(tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.cache_dir = tmp_path
    manager.metadata = {"last_sync": "now", "versions": {"champions": "1"}}
    manager.metadata_file = tmp_path / "metadata.json"

    (tmp_path / "champions.json").write_text('{"champions": []}', encoding="utf-8")
    (tmp_path / "tags.json").write_text('{"tags": []}', encoding="utf-8")
    (tmp_path / "metadata.json").write_text('{"last_sync": "now"}', encoding="utf-8")

    removed = manager.wipe_cache()

    assert removed["removed"] == 3
    assert not (tmp_path / "champions.json").exists()
    assert not (tmp_path / "tags.json").exists()
    assert not (tmp_path / "metadata.json").exists()
    assert manager.metadata == {"versions": {}, "last_sync": None}


def test_cache_manager_normalizes_cocpit_champion_stats_and_harvests_by_tier_limits(tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.cache_dir = tmp_path
    manager.metadata = {"versions": {}, "last_sync": None}
    manager.metadata_file = tmp_path / "metadata.json"

    payload = {
        "rarity": 7,
        "rank": 4,
        "sig_level": 200,
        "ascension_level": 0,
        "page": 1,
        "page_size": 50,
        "entries": [{
            "champion_id": "venompool",
            "champion_name": "VENOMPOOL",
            "rarity": 7,
            "rank": 4,
            "sig_level": 200,
            "ascension_level": 0,
            "attack": 7515,
            "health": 104889,
            "prestige": 33060,
        }],
        "has_more": False,
        "total_count": 1,
    }

    normalized = manager.normalize_cocpit_champion_stats_payload(payload)
    assert normalized is not None
    assert normalized["entries"][0]["champion_id"] == "venompool"
    assert normalized["totals"]["total_count"] == 1

    class FakeAPI:
        def __init__(self):
            self.calls = []

        async def get_cocpit_champion_stats(self, rarity, rank, sig_level, ascension_level, page=1, page_size=50):
            self.calls.append({
                "rarity": rarity,
                "rank": rank,
                "sig_level": sig_level,
                "ascension_level": ascension_level,
                "page": page,
                "page_size": page_size,
            })
            return {
                "rarity": rarity,
                "rank": rank,
                "sig_level": sig_level,
                "ascension_level": ascension_level,
                "page": page,
                "page_size": page_size,
                "entries": [{
                    "champion_id": f"test-{rarity}-{rank}-{sig_level}-{ascension_level}-{page}",
                    "champion_name": "TEST",
                    "rarity": rarity,
                    "rank": rank,
                    "sig_level": sig_level,
                    "ascension_level": ascension_level,
                    "attack": 1,
                    "health": 2,
                    "prestige": 3,
                }],
                "has_more": False,
                "total_count": 1,
            }

    fake_api = FakeAPI()
    result = asyncio.run(manager.harvest_cocpit_champion_stats(fake_api))

    assert result["count"] >= 1
    assert any(call["rarity"] == 7 and call["rank"] == 1 and call["sig_level"] == 0 and call["ascension_level"] == 0 for call in fake_api.calls)
    assert (tmp_path / "champstats.json").exists()


def test_mcochub_api_extracts_cocpit_release_date_from_head_assets():
    html = '''
    <!DOCTYPE html>
    <html lang="en">
        <head>
            <meta charset="utf-8" />
            <link rel="icon" type="image/png" href="https://cocpit-cdn.nyc3.cdn.digitaloceanspaces.com/2026.09.09/images/favicon-16x16.png" />
            <style>@font-face { font-family: 'Eurostile'; src: url('https://cocpit-cdn.nyc3.cdn.digitaloceanspaces.com/2026.09.09/fonts/eurostile.woff') format('woff'); }</style>
        </head>
    </html>
    '''

    assert MCOCHubAPI.extract_cocpit_release_date(html) == "2026.09.09"


def test_cache_manager_resolves_cocpit_stats_by_progression_and_name_lookup(tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.cache_dir = tmp_path
    manager.metadata = {"versions": {}, "last_sync": None}
    manager.metadata_file = tmp_path / "metadata.json"

    cocpit_champs = {
        "version": "2026.09.09",
        "champions": [
            {
                "id": "venompool",
                "slug": "venompool",
                "name": "Venompool",
                "aliases": ["venom pool"],
                "available_rarities": [6, 7],
                "ascension_max_by_rarity": {"6": 1, "7": 0},
            }
        ],
    }
    champstats = {
        "version": "2026.09.09",
        "entries": [
            {
                "champion_id": "venompool",
                "champion_name": "VENOMPOOL",
                "rarity": 7,
                "rank": 4,
                "sig_level": 100,
                "ascension_level": 0,
                "attack": 7000,
                "health": 100000,
                "prestige": 32000,
            },
            {
                "champion_id": "venompool",
                "champion_name": "VENOMPOOL",
                "rarity": 7,
                "rank": 4,
                "sig_level": 110,
                "ascension_level": 0,
                "attack": 7100,
                "health": 101000,
                "prestige": 32100,
            },
        ],
    }
    cocpit_abilities = {
        "version": "2026.09.09",
        "entries": [
            {
                "champion_id": "venompool",
                "champion_slug": "venompool",
                "champion_name": "Venompool",
                "core_abilities": [{"id": "venompool_core_0", "title": "Core", "text": "Does things."}],
                "signature_abilities": [],
            }
        ],
    }
    (tmp_path / "cocpit_champions.json").write_text(json.dumps(cocpit_champs), encoding="utf-8")
    (tmp_path / "champstats.json").write_text(json.dumps(champstats), encoding="utf-8")
    (tmp_path / "cocpit_abilities.json").write_text(json.dumps(cocpit_abilities), encoding="utf-8")

    champ = manager.get_cocpit_champion("venom pool")
    assert champ is not None
    assert champ["id"] == "venompool"

    exact = manager.get_cocpit_champion_stats("Venompool", 7, 4, 100, 0)
    assert exact is not None
    assert exact["prestige"] == 32000

    nearest = manager.get_cocpit_champion_stats("venompool", 7, 4, 105, 0)
    assert nearest is not None
    assert nearest["sig_level"] in {100, 110}

    abilities = manager.get_cocpit_abilities("venompool")
    assert abilities is not None
    assert abilities["core_abilities"][0]["id"] == "venompool_core_0"


def test_normalize_cocpit_champions_payload_preserves_release_fields():
    manager = CacheManager.__new__(CacheManager)
    payload = [
        {
            "id": "magneto-house-of-x",
            "name": "Magneto (House of X)",
            "availableRarities": [7, 6, 5],
            "releaseDate": "2024-10-23",
        }
    ]

    normalized = manager.normalize_cocpit_champions_payload(payload)

    assert normalized is not None
    row = normalized["champions"][0]
    assert sorted(row["available_rarities"]) == [5, 6, 7]
    assert row["release_date"] == "2024-10-23"
    assert row["release_year"] == 2024


def test_get_all_champions_enriches_with_cocpit_metadata(tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.cache_dir = tmp_path
    manager.metadata = {"versions": {}, "last_sync": None}
    manager.metadata_file = tmp_path / "metadata.json"

    base = {
        "champions": {
            "magneto-house-of-x": {
                "id": "magneto-house-of-x",
                "slug": "magneto-house-of-x",
                "name": "Magneto (House of X)",
                "class": "mutant",
            }
        }
    }
    cocpit = {
        "version": "2026.09.09",
        "champions": [
            {
                "id": "magneto-house-of-x",
                "slug": "magneto-house-of-x",
                "name": "Magneto (House of X)",
                "available_rarities": [7, 6, 5],
                "release_date": "2024-10-23",
            }
        ],
    }

    (tmp_path / "champions.json").write_text(json.dumps(base), encoding="utf-8")
    (tmp_path / "cocpit_champions.json").write_text(json.dumps(cocpit), encoding="utf-8")

    champs = manager.get_all_champions()

    assert champs
    assert champs[0]["available_rarities"] == [5, 6, 7]
    assert champs[0]["release_date"] == "2024-10-23"
    assert champs[0]["release_year"] == 2024


def test_tierlist_document_validates_sample_payload():
    payload = json.loads(pathlib.Path("data/sample_mcocapp_tierlist.json").read_text(encoding="utf-8"))
    model = MCOCAppTierlistDocument.model_validate(payload)

    assert len(model.champions) >= 2
    assert model.champions[0].name == "Archangel"
    assert model.champions[0].tier == "S+"
    assert isinstance(model.champions[0].inflicts, list)
    assert model.immunity_types
    assert model.debuff_types


def test_normalize_scout_catalog_payload_preserves_relics():
    manager = CacheManager.__new__(CacheManager)
    payload = {
        "data": [
            {
                "id": 1,
                "name": "Abomination",
                "class": "Science",
                "release_date": "2014-12-10",
                "tags": ["#Defensive: Tank"],
                "rarities": [2, 3, 4, 5, 6],
                "seven_star_available": False,
                "relics": {
                    "battlecast": {"name": "Hulk", "image": "champion_images/relics/battlecast/relic-hulk.png"},
                    "statcast": {"name": "Thing", "image": "champion_images/relics/statcast/thing_statcast.png"},
                },
            }
        ]
    }

    normalized = manager.normalize_scout_catalog_payload(payload)

    assert normalized is not None
    row = normalized["champions"][0]
    assert row["relics"]["battlecast"]["name"] == "Hulk"
    assert row["relics"]["statcast"]["name"] == "Thing"


def test_get_all_champions_merges_scout_relics_from_catalog(tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.cache_dir = tmp_path
    manager.metadata = {"versions": {}, "last_sync": None}
    manager.metadata_file = tmp_path / "metadata.json"

    base = {
        "champions": {
            "abomination": {
                "id": "abomination",
                "slug": "abomination",
                "name": "Abomination",
                "class": "science",
            }
        }
    }
    scout_catalog = {
        "version": "2026.12.01",
        "champions": [
            {
                "scout_id": "1",
                "name": "Abomination",
                "slug": "abomination",
                "tags": [],
                "release_date": "2014-12-10",
                "release_year": 2014,
                "class_name": "Science",
                "rarities": [2, 3, 4, 5, 6],
                "seven_star_available": False,
                "relics": {
                    "battlecast": {"name": "Hulk", "image": "champion_images/relics/battlecast/relic-hulk.png"},
                    "statcast": {"name": "Thing", "image": "champion_images/relics/statcast/thing_statcast.png"},
                },
            }
        ],
    }

    (tmp_path / "champions.json").write_text(json.dumps(base), encoding="utf-8")
    (tmp_path / "scout_catalog.json").write_text(json.dumps(scout_catalog), encoding="utf-8")

    champs = manager.get_all_champions()
    assert champs
    assert champs[0]["relics"]["battlecast"]["name"] == "Hulk"
    assert champs[0]["relics"]["statcast"]["name"] == "Thing"


def test_get_all_champions_merges_relics_from_raw_scout_catalog_data(tmp_path):
    manager = CacheManager.__new__(CacheManager)
    manager.cache_dir = tmp_path
    manager.metadata = {"versions": {}, "last_sync": None}
    manager.metadata_file = tmp_path / "metadata.json"

    (tmp_path / "champions.json").write_text(json.dumps({
        "champions": {
            "medusa": {
                "id": "medusa",
                "slug": "medusa",
                "name": "Medusa",
            }
        }
    }), encoding="utf-8")
    (tmp_path / "scout_catalog.json").write_text(json.dumps({
        "data": [
            {
                "id": 42,
                "name": "Medusa",
                "relics": {
                    "battlecast": {"name": "Ikaris", "image": "battlecast-ikaris.png"},
                    "statcast": {"name": "Mongoose", "image": "statcast-mongoose.png"},
                },
            }
        ]
    }), encoding="utf-8")

    champ = manager.get_champion("Medusa")

    assert champ is not None
    assert champ["relics"]["battlecast"]["name"] == "Ikaris"
    assert champ["relics"]["statcast"]["name"] == "Mongoose"
