"""Round economy analysis (spec §5.4 economy and round-by-round): what each side invested per round, how that type of buy fared,
and the rounds where the money did not decide the result. The buy type is a heuristic from the average equipment value per player
at the end of freeze time, so treat it as a guide."""
from __future__ import annotations

from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics import _visible

PISTOL_ROUNDS = (1, 13)  # first round of each half (MR12)
ECO_BELOW = 1500  # average equipment value per player
FULL_FROM = 2800
TYPES = ("pistol", "eco", "force", "full")


def buy_type(round_number: int, players: int, equip: int) -> str:
    if round_number in PISTOL_ROUNDS:
        return "pistol"
    avg = equip / max(players, 1)
    return "eco" if avg < ECO_BELOW else "full" if avg >= FULL_FROM else "force"


def analyse(rounds: list[dict], winners: dict[int, str], my_side: dict[int, str] | None = None) -> dict:
    """rounds: parser economy rows; winners: round number -> "T"/"CT". Returns per-round rows and a per-type record for each side."""
    rows, record = [], {s: {t: {"rounds": 0, "won": 0} for t in TYPES} for s in ("T", "CT")}
    upsets = []
    for e in rounds:
        n = e["round"]
        win = winners.get(n, "")
        row = {"round": n, "winner": win}
        for s in ("T", "CT"):
            d = e.get(s) or {"players": 0, "equip": 0, "bank": 0, "spent": 0}
            kind = buy_type(n, d["players"], d["equip"])
            row[s] = {**d, "type": kind, "start_money": d["bank"] + d["spent"]}
            record[s][kind]["rounds"] += 1
            record[s][kind]["won"] += int(win == s)
        # An upset: the winner invested under half of what the loser did and the loser had a full buy.
        if win in ("T", "CT"):
            lose = "CT" if win == "T" else "T"
            if row[lose]["type"] == "full" and row[win]["equip"] * 2 < row[lose]["equip"] and row[win]["type"] in ("eco", "force"):
                upsets.append(n)
        rows.append(row)
    return {"rounds": rows, "record": record, "upsets": upsets}


class EconomyView(APIView):
    """GET matches/<id>/economy → per-round money per side, buy types, win rate per buy type, and upset rounds."""

    def get(self, request, match_id):
        match = _visible(request, match_id)
        pos = getattr(match, "positions", None)
        eco = (pos.data.get("economy") if pos is not None else None) or []
        if not eco:
            raise NotFound("No economy data for this match (analyzed before it was recorded, or the demo does not carry it).")
        winners = {r.number: r.winner for r in match.rounds.all()}
        out = analyse(eco, winners)
        out["map"] = match.map_name
        out["thresholds"] = {"eco_below": ECO_BELOW, "full_from": FULL_FROM}
        return Response(out)
