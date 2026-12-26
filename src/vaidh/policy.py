"""Access control. Matter AND org AND visibility must all pass, on every read, including derived data."""
from .db.database import Database, now
from .schemas.core import Actor

PUBLIC = "public_research"


class AccessDenied(PermissionError):
    pass


def check(actor: Actor, org: str | None, matter: str | None, visibility: str) -> tuple[bool, str]:
    if visibility == PUBLIC:
        return True, "public research"
    if org is not None and org != actor.org:
        return False, "other organisation"
    if matter not in actor.allowed_matters:
        return False, "matter not permitted"
    if visibility not in actor.allowed_visibility:
        return False, f"visibility {visibility} not permitted"
    return True, "permitted"


def restrictiveness(vis: str) -> int:
    return {PUBLIC: 0, "matter_shared": 1, "team_internal": 2, "lawyer_private": 3}.get(vis, 3)


def combine(*visibilities: str) -> str:
    """Derived output inherits the most restrictive source visibility."""
    return max(visibilities or (PUBLIC,), key=restrictiveness)


class Gate:
    """Checks and logs. Blocked attempts are logged as blocked, not as violations."""

    def __init__(self, db: Database, actor: Actor, request_id: str = ""):
        self.db, self.actor, self.request_id = db, actor, request_id

    def allows(self, resource: str, org: str | None, matter: str | None, visibility: str) -> bool:
        ok, why = check(self.actor, org, matter, visibility)
        if not ok:
            self.db.insert("access_log", {"request_id": self.request_id, "actor_id": self.actor.actor_id, "resource": resource,
                                          "matter_id": matter, "visibility": visibility, "decision": "blocked", "reason": why, "created_at": now()})
        return ok

    def sql(self) -> tuple[str, list]:
        """WHERE fragment so rows the actor cannot see are never loaded."""
        m, v = self.actor.allowed_matters, self.actor.allowed_visibility
        return (f"org=? AND matter_id IN ({','.join('?' * len(m))}) AND %s IN ({','.join('?' * len(v))})", [self.actor.org, *m, *v])
