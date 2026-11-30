from fastapi.testclient import TestClient

from perfectlap.api import app
from perfectlap.calendar import CIRCUITS, SEASONS

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json()["status"] == "ok"


def test_seasons_and_tracks():
    seasons = client.get("/api/seasons").json()
    assert seasons["default"] in seasons["seasons"]
    tracks = client.get("/api/tracks", params={"year": 2023}).json()
    assert len(tracks) == len(SEASONS[2023])
    rounds = [t["round"] for t in tracks]
    assert rounds == sorted(rounds)


def test_every_season_venue_is_a_known_circuit():
    for rounds in SEASONS.values():
        assert set(rounds) <= set(CIRCUITS)


def test_unknown_track_is_404():
    assert client.get("/api/tracks/atlantis/analysis").status_code == 404
