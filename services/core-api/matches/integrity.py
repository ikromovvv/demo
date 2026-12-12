"""Match integrity checks and risk score (spec §8.1).

Every check is a documented rule with a weight. The score is the capped sum of the weights of the checks that
fired. It is a signal for a human reviewer, never proof of cheating and never an automatic penalty: an odd
match can be a smurf, a stack, a forfeit or a parser edge case. Hash/duplicate checks live in the upload path.
"""
from __future__ import annotations

MAX_SCORE = 100
REVIEW_THRESHOLD = 40  # at or above: worth a human look (admin list filter)
LEADERBOARD_MAX_RISK = 30  # matches above this are held out of rankings until reviewed

# code -> (weight, description). Documented in docs/INTEGRITY.md.
RULES = {
    "roster": (20, "Not exactly two teams of the same size"),
    "score_mismatch": (25, "Team scores do not add up to the rounds played"),
    "unfinished": (8, "Neither team reached a winning score (forfeit or cut-off demo)"),
    "kill_death_mismatch": (15, "Enemy kills and deaths differ by more than 5%"),
    "impossible_stats": (40, "A player has more deaths than rounds, or more than 5 kills in a round on average"),
    "extreme_hs": (15, "A player has >= 85% headshots over >= 15 kills"),
    "extreme_performance": (10, "A player has rating >= 2.2 or ADR >= 150 over >= 16 rounds"),
    "stats_disagree_with_source": (25, "Parsed K/D/A differ from the source platform's own stats by more than 3"),
    "parser_warnings": (5, "The parser reported warnings for this demo"),
}


# Normal on every FACEIT demo (pre-live round) or an already-handled quirk (bot takeover): not a reason to look.
BENIGN_WARNINGS = ("dropped ", "ignored ")


def assess(match, players) -> tuple[int, list[dict]]:
    """Return (risk_score, flags) for a Match and its PlayerMatchStat rows."""
    flags: list[dict] = []

    def flag(code: str, detail: str = "") -> None:
        flags.append({"code": code, "weight": RULES[code][0], "detail": detail})

    players = list(players)
    teams = match.teams or []
    sizes = [len(t.get("players", [])) for t in teams]
    if len(teams) != 2 or len(set(sizes)) != 1:
        flag("roster", f"teams={sizes}")
    scores = [t.get("score") for t in teams]
    if len(scores) == 2 and all(isinstance(s, int) for s in scores):
        if sum(scores) != match.rounds_played:
            flag("score_mismatch", f"{scores[0]}+{scores[1]} != {match.rounds_played}")
        if max(scores) < 13:
            flag("unfinished", f"{scores[0]}-{scores[1]}")

    kills, deaths = sum(p.kills for p in players), sum(p.deaths for p in players)
    if kills and abs(kills - deaths) / max(kills, deaths) > 0.05:
        flag("kill_death_mismatch", f"kills={kills} deaths={deaths}")

    for p in players:
        who = f"{p.name} ({p.steamid})"
        if p.rounds and (p.deaths > p.rounds or p.kills > 5 * p.rounds):
            flag("impossible_stats", f"{who}: {p.kills}/{p.deaths} in {p.rounds} rounds")
        if p.kills >= 15 and p.headshot_kills / p.kills >= 0.85:
            flag("extreme_hs", f"{who}: {p.headshot_kills}/{p.kills} headshots")
        if p.rounds >= 16 and ((p.rating or 0) >= 2.2 or (p.adr or 0) >= 150):
            flag("extreme_performance", f"{who}: rating {p.rating}, ADR {p.adr}")

    check = (match.provenance or {}).get("faceit_check")
    if check and check.get("diff", 0) > 3:
        flag("stats_disagree_with_source", f"diff={check['diff']}")
    real = [w for w in (match.warnings or []) if not str(w).startswith(BENIGN_WARNINGS)]
    if real:
        flag("parser_warnings", "; ".join(map(str, real))[:200])

    return min(MAX_SCORE, sum(f["weight"] for f in flags)), flags


def leaderboard_eligible(match) -> bool:
    """Policy (spec §8.2): enough verification, low risk, and not flagged by a reviewer.
    A reviewer clearing a match overrides a high score; unverified matches are not treated as fraud, just not ranked."""
    if match.review_status == "flagged":
        return False
    if match.verification == "unverified":
        return False
    return match.review_status == "cleared" or match.risk_score <= LEADERBOARD_MAX_RISK


def refresh(match) -> None:
    """Recompute and store the risk score and flags. A reviewer's decision (review_status) is never touched."""
    score, flags = assess(match, match.players.all())
    if (match.risk_score, match.risk_flags) != (score, flags):
        match.risk_score, match.risk_flags = score, flags
        match.save(update_fields=["risk_score", "risk_flags"])
