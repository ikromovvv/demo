"""Hand-written OpenAPI 3.1 description of the public developer API (served at GET /api/v1/dev/openapi.json).
A test keeps it in step with the real routes and scopes, so the document cannot silently drift."""
from django.http import JsonResponse

_ERR = {"description": "Error", "content": {"application/json": {"schema": {"type": "object", "properties": {"detail": {"type": "string"}}}}}}


def _op(summary: str, scope: str, ok_schema: dict, params: list | None = None) -> dict:
    return {"get": {"summary": summary, "description": f"Requires the `{scope}` scope.", "security": [{"bearer": []}, {"apiKey": []}, {"oauth2": [scope]}],
                    "x-scope": scope, "parameters": params or [],
                    "responses": {"200": {"description": "OK", "content": {"application/json": {"schema": ok_schema}}},
                                  "401": {**_ERR, "description": "Missing, invalid or revoked key"},
                                  "403": {**_ERR, "description": "Key lacks the required scope"},
                                  "429": {**_ERR, "description": "Rate limit exceeded (1000 requests/hour per key)"}}}}


NUM = {"type": ["number", "null"]}
SPEC = {
    "openapi": "3.1.0",
    "info": {"title": "DemoLens developer API", "version": "1.0.0",
             "description": "Read-only access to your own data. Create a key in Settings → Developer API keys. Versioned under /api/v1; "
                            "fields may be added in v1 but never removed or changed in meaning."},
    "paths": {
        "/dev/me": _op("Your profile", "profile:read", {"type": "object", "properties": {
            "username": {"type": "string"}, "faceit_nickname": {"type": ["string", "null"]}, "joined": {"type": "string", "format": "date-time"},
            "scopes": {"type": "array", "items": {"type": "string"}}}}),
        "/dev/stats": _op("Career aggregates over your analysed matches", "stats:read", {"type": "object", "properties": {
            "matches": {"type": "integer"}, "kd": NUM, "adr": NUM, "rating": NUM, "kast_pct": NUM, "hs_pct": NUM, "entry_success_pct": NUM,
            "clutch_attempts": {"type": "integer"}, "clutch_wins": {"type": "integer"}, "utility_damage_per_round": NUM,
            "rating_formula": {"type": "string", "example": "hltv_1_0"}}}),
        "/dev/matches": _op("Your recent matches, newest first", "matches:read", {"type": "object", "properties": {"results": {
            "type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "integer"}, "map": {"type": "string"}, "at": {"type": "string", "format": "date-time"},
                "result": {"type": ["string", "null"], "enum": ["win", "loss", "draw", None]},
                "score": {"type": ["array", "null"], "items": {"type": "integer"}, "description": "[your team, other team]"},
                "kills": {"type": "integer"}, "deaths": {"type": "integer"}, "assists": {"type": "integer"}, "adr": NUM, "rating": NUM,
                "verification": {"type": "string"}}}}}},
            params=[{"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}}]),
    },
    "components": {"securitySchemes": {
        "bearer": {"type": "http", "scheme": "bearer", "description": "Authorization: Bearer dl_…"},
        "apiKey": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
        "oauth2": {"type": "oauth2", "description": "Authorisation code with PKCE (S256). Redirect URIs match exactly.",
                   "flows": {"authorizationCode": {"authorizationUrl": "/oauth/authorize", "tokenUrl": "/api/v1/oauth/token",
                                                   "refreshUrl": "/api/v1/oauth/token",
                                                   "scopes": {"profile:read": "Your profile", "matches:read": "Your matches",
                                                              "stats:read": "Your statistics"}}}}}},
    "x-webhooks": {
        "events": ["match.analyzed", "highlight.found", "clip.ready", "ping"],
        "delivery": "POST application/json {id, event, created, data}; header X-DemoLens-Signature: t=<unix>,v1=<hex HMAC-SHA256(secret, '<t>.<body>')>; "
                    "reject timestamps older than 5 minutes; respond 2xx within 5 seconds; retried at 30 s, 2 min, 8 min.",
    },
}


def openapi(request):
    return JsonResponse(SPEC, json_dumps_params={"indent": 2})
