"""Normalized match data model. Independent of demoparser2 so metrics can be tested without demos."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

T, CT = "T", "CT"


@dataclass
class Player:
    steamid: str
    name: str


@dataclass
class Round:
    number: int  # 1-based
    start_tick: int  # freeze-time end
    end_tick: int  # round_end event tick (or last tick if missing)
    winner: Optional[str]  # "T" / "CT" / None if unknown
    reason: Optional[str] = None
    t_players: list[str] = field(default_factory=list)  # steamids alive at start
    ct_players: list[str] = field(default_factory=list)
    t_name: Optional[str] = None  # in-game clan name of the side, e.g. FACEIT "team_<captain>"
    ct_name: Optional[str] = None


@dataclass
class Kill:
    tick: int
    round: int
    victim: str
    victim_team: str
    attacker: Optional[str]  # None = world / bomb / fall
    attacker_team: Optional[str]
    assister: Optional[str] = None
    weapon: str = ""
    headshot: bool = False
    penetrated: int = 0
    noscope: bool = False
    thrusmoke: bool = False
    attackerblind: bool = False

    @property
    def is_enemy_kill(self) -> bool:
        return (
            self.attacker is not None
            and self.attacker != self.victim
            and self.attacker_team is not None
            and self.attacker_team != self.victim_team
        )


@dataclass
class Damage:
    tick: int
    round: int
    victim: str
    victim_team: str
    attacker: Optional[str]
    attacker_team: Optional[str]
    health_damage: int
    weapon: str = ""


@dataclass
class MatchData:
    map_name: str
    tickrate: float
    players: list[Player]
    rounds: list[Round]
    kills: list[Kill]
    damages: list[Damage]
    server_name: Optional[str] = None
    warnings: list[str] = field(default_factory=list)
    positions: dict = field(default_factory=dict)  # see extract.sample_positions; empty when unavailable

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "MatchData":
        return cls(
            map_name=d["map_name"],
            tickrate=d["tickrate"],
            players=[Player(**p) for p in d["players"]],
            rounds=[Round(**r) for r in d["rounds"]],
            kills=[Kill(**k) for k in d["kills"]],
            damages=[Damage(**x) for x in d["damages"]],
            server_name=d.get("server_name"),
            warnings=list(d.get("warnings", [])),
            positions=d.get("positions") or {},
        )
