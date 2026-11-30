"""Circuits and the seasons the app can analyse.

`CIRCUITS` describes each venue once. `SEASONS` lists, per year, which venues are
available and their round number that year.

The bundled data is 2023 qualifying: F1's live-timing archive now needs a signed-in
F1TV subscription for downloads, and the 2023 sessions were already cached.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_SEASON = 2023


@dataclass(frozen=True)
class Circuit:
    slug: str
    event_name: str  # name FastF1 uses to find the event
    circuit: str
    country: str
    locality: str


@dataclass(frozen=True)
class Track:
    """A circuit in a specific season."""

    circuit: Circuit
    year: int
    round: int

    @property
    def slug(self) -> str:
        return self.circuit.slug

    @property
    def event_name(self) -> str:
        return self.circuit.event_name

    def to_dict(self) -> dict:
        c = self.circuit
        return {
            "slug": c.slug,
            "year": self.year,
            "round": self.round,
            "event_name": c.event_name,
            "circuit": c.circuit,
            "country": c.country,
            "locality": c.locality,
        }


_CIRCUIT_LIST = [
    Circuit("australia", "Australian Grand Prix", "Albert Park", "Australia", "Melbourne"),
    Circuit("china", "Chinese Grand Prix", "Shanghai International Circuit", "China", "Shanghai"),
    Circuit("japan", "Japanese Grand Prix", "Suzuka", "Japan", "Suzuka"),
    Circuit("bahrain", "Bahrain Grand Prix", "Bahrain International Circuit", "Bahrain", "Sakhir"),
    Circuit(
        "saudi-arabia",
        "Saudi Arabian Grand Prix",
        "Jeddah Corniche Circuit",
        "Saudi Arabia",
        "Jeddah",
    ),
    Circuit("miami", "Miami Grand Prix", "Miami International Autodrome", "USA", "Miami"),
    Circuit("emilia-romagna", "Emilia Romagna Grand Prix", "Imola", "Italy", "Imola"),
    Circuit("monaco", "Monaco Grand Prix", "Circuit de Monaco", "Monaco", "Monte Carlo"),
    Circuit("spain", "Spanish Grand Prix", "Circuit de Barcelona-Catalunya", "Spain", "Barcelona"),
    Circuit("canada", "Canadian Grand Prix", "Circuit Gilles Villeneuve", "Canada", "Montreal"),
    Circuit("austria", "Austrian Grand Prix", "Red Bull Ring", "Austria", "Spielberg"),
    Circuit("britain", "British Grand Prix", "Silverstone", "United Kingdom", "Silverstone"),
    Circuit("belgium", "Belgian Grand Prix", "Spa-Francorchamps", "Belgium", "Spa"),
    Circuit("hungary", "Hungarian Grand Prix", "Hungaroring", "Hungary", "Budapest"),
    Circuit("netherlands", "Dutch Grand Prix", "Zandvoort", "Netherlands", "Zandvoort"),
    Circuit("italy", "Italian Grand Prix", "Monza", "Italy", "Monza"),
    Circuit("azerbaijan", "Azerbaijan Grand Prix", "Baku City Circuit", "Azerbaijan", "Baku"),
    Circuit("singapore", "Singapore Grand Prix", "Marina Bay", "Singapore", "Singapore"),
    Circuit("qatar", "Qatar Grand Prix", "Lusail International Circuit", "Qatar", "Lusail"),
    Circuit(
        "united-states", "United States Grand Prix", "Circuit of the Americas", "USA", "Austin"
    ),
    Circuit(
        "mexico",
        "Mexico City Grand Prix",
        "Autódromo Hermanos Rodríguez",
        "Mexico",
        "Mexico City",
    ),
    Circuit("brazil", "São Paulo Grand Prix", "Interlagos", "Brazil", "São Paulo"),
    Circuit("las-vegas", "Las Vegas Grand Prix", "Las Vegas Strip Circuit", "USA", "Las Vegas"),
    Circuit("abu-dhabi", "Abu Dhabi Grand Prix", "Yas Marina", "UAE", "Abu Dhabi"),
]
CIRCUITS = {c.slug: c for c in _CIRCUIT_LIST}

# Round numbers per season, for the venues the app supports that year.
SEASONS: dict[int, dict[str, int]] = {
    2023: {
        "bahrain": 1, "monaco": 6, "canada": 8, "britain": 10, "hungary": 11, "belgium": 12,
        "netherlands": 13, "italy": 14, "japan": 16, "united-states": 18, "mexico": 19,
        "brazil": 20, "las-vegas": 21,
    },
    2025: {
        "australia": 1, "china": 2, "japan": 3, "bahrain": 4, "saudi-arabia": 5, "miami": 6,
        "emilia-romagna": 7, "monaco": 8, "spain": 9, "canada": 10, "austria": 11,
        "britain": 12, "belgium": 13, "hungary": 14, "netherlands": 15, "italy": 16,
        "azerbaijan": 17, "singapore": 18, "united-states": 19, "mexico": 20, "brazil": 21,
        "las-vegas": 22, "qatar": 23, "abu-dhabi": 24,
    },
}  # fmt: skip


def tracks_for(year: int = DEFAULT_SEASON) -> list[Track]:
    rounds = SEASONS.get(year, {})
    tracks = [Track(CIRCUITS[slug], year, rnd) for slug, rnd in rounds.items()]
    return sorted(tracks, key=lambda t: t.round)


def get_track(slug: str, year: int = DEFAULT_SEASON) -> Track | None:
    rnd = SEASONS.get(year, {}).get(slug)
    return Track(CIRCUITS[slug], year, rnd) if rnd is not None else None
