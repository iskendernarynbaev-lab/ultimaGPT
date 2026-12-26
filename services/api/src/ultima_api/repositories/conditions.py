from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ARRAY, ColumnElement, Uuid, any_, bindparam
from sqlalchemy.orm import InstrumentedAttribute


def is_one_of(
    column: InstrumentedAttribute[UUID], ids: Sequence[UUID]
) -> ColumnElement[bool]:
    """Как in_(), но одним параметром: Postgres принимает их не больше 32767."""
    return column == any_(bindparam(None, list(ids), type_=ARRAY(Uuid)))
