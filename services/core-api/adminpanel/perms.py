"""Granular admin permissions (spec §4.3: no assumption that every admin can do everything).

A superuser has every scope. A staff user has only the scopes listed in `User.admin_scopes`. `review` (match review and appeals)
stays governed by `is_staff`, as before. Only a superuser can change anyone's scopes or suspend another staff member."""
from rest_framework.permissions import BasePermission

SCOPES = {
    "overview": "Platform health, queues and storage figures",
    "users": "Look up accounts; suspend, restore, grant Pro, adjust credits",
    "processing": "Demo processing and render queue; reprocess failed demos",
    "audit": "Read the audit log",
    "flags": "Switch feature flags",
    "support": "Answer and manage support tickets",
}


def scopes_of(user) -> list[str]:
    if not user or not user.is_authenticated or not user.is_active:
        return []
    if user.is_superuser:
        return list(SCOPES)
    if not user.is_staff:
        return []
    return [s for s in SCOPES if s in (user.admin_scopes or [])]


def has_scope(user, scope: str) -> bool:
    return scope in scopes_of(user)


class Scope(BasePermission):
    scope = ""

    def has_permission(self, request, view):
        return has_scope(request.user, getattr(view, "scope", self.scope))
