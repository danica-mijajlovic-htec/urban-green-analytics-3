from sqlalchemy import event, inspect
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from api.exceptions import ForbiddenError
from api.models import Base, Farm, Harvest, Sensor, UserPermission

SCOPED_RESOURCES = {"farms": Farm, "sensors": Sensor, "harvests": Harvest}

READ_ONLY = "Your role on this farm does not allow changes."

# Limits are built from the permission rows and can't be limited to them
EXEMPT = {UserPermission}


def limit_to_farms(session: Session, readable=None, writable=None) -> None:
    """Hide other farms' rows from queries and block writes to them.
    Both args map models to farm IDs; None allows all farms.
    Omitted models allow no farms.
    """
    session.info["readable"] = readable or {}
    session.info["writable"] = writable or {}
    if not event.contains(session, "do_orm_execute", _hide_other_farms):
        event.listen(session, "do_orm_execute", _hide_other_farms)
        event.listen(session, "before_flush", _refuse_other_farms)


def _farm_models() -> list:
    # Every model with a farm_id is limited
    # A model added later and not in SCOPED_RESOURECS gets no farms
    return [
        mapper.class_
        for mapper in Base.registry.mappers
        if (mapper.class_ is Farm or hasattr(mapper.class_, "farm_id"))
        and mapper.class_ not in EXEMPT
    ]


def _farm_column(model):
    return model.id if model is Farm else model.farm_id


def _hide_other_farms(state: ORMExecuteState) -> None:
    # Refresh after commit loads columns and must not be filtered.
    if not state.is_select or state.is_column_load or state.is_relationship_load:
        return
    readable = state.session.info["readable"]
    criteria = []
    for model in _farm_models():
        farm_ids = readable.get(model, frozenset())
        if farm_ids is not None:
            criteria.append(
                with_loader_criteria(
                    model, _farm_column(model).in_(farm_ids), include_aliases=True
                )
            )
    state.statement = state.statement.options(*criteria)


def _farms_of(row) -> set:
    if isinstance(row, Farm):
        return {row.id}
    history = inspect(row).attrs.farm_id.history
    # A moved row touches both its old and its new farm.
    return {*history.added, *history.unchanged, *history.deleted}


def _refuse_other_farms(session: Session, flush_context, instances) -> None:
    writable = session.info["writable"]
    for row in (*session.new, *session.dirty):
        model = type(row)
        if model not in _farm_models():
            continue
        farm_ids = writable.get(model, frozenset())
        if farm_ids is not None and not _farms_of(row) <= farm_ids:
            raise ForbiddenError(READ_ONLY)
