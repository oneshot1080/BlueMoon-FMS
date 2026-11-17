import casbin
import casbin_sqlalchemy_adapter
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.modules.identity.adapters.outbound.models import CasbinRuleORM
from app.modules.identity.application.ports import PolicyEnginePort


class CasbinPolicyEngine(PolicyEnginePort):
    """Thread-safe / multi-worker synchronized PyCasbin engine backed by CASBIN_RULE."""

    def __init__(self, *, engine: Engine, model_path: str) -> None:
        self._engine = engine
        self._adapter = casbin_sqlalchemy_adapter.Adapter(
            engine, db_class=CasbinRuleORM, create_all_models=False
        )
        self._enforcer = casbin.Enforcer(model_path, self._adapter)
        self._last_marker: tuple[int, int] = (-1, -1)
        self._refresh_if_changed()

    def _current_marker(self) -> tuple[int, int]:
        with Session(self._engine) as s:
            row = s.execute(
                select(func.coalesce(func.max(CasbinRuleORM.id), 0), func.count(CasbinRuleORM.id))
            ).one()
            return int(row[0]), int(row[1])

    def _refresh_if_changed(self) -> None:
        marker = self._current_marker()
        if marker != self._last_marker:
            self._enforcer.load_policy()
            self._last_marker = marker

    def enforce(self, *, user_id: str, obj: str, act: str) -> bool:
        self._refresh_if_changed()
        return bool(self._enforcer.enforce(user_id, obj, act))

    def sync_user_role(self, *, user_id: str, role: str) -> None:
        self._enforcer.delete_roles_for_user(user_id)
        self._enforcer.add_grouping_policy(user_id, role)
        self._last_marker = self._current_marker()

    def list_policies(self) -> list[tuple[str, str, str]]:
        self._refresh_if_changed()
        return [(p[0], p[1], p[2]) for p in self._enforcer.get_policy() if len(p) >= 3]

    def add_policy(self, *, sub: str, obj: str, act: str) -> bool:
        added = bool(self._enforcer.add_policy(sub, obj, act))
        self._last_marker = self._current_marker()
        return added

    def remove_policy(self, *, sub: str, obj: str, act: str) -> bool:
        removed = bool(self._enforcer.remove_policy(sub, obj, act))
        self._last_marker = self._current_marker()
        return removed
