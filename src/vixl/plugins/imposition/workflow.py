"""The merge-impose and booklet-impose workflow actions."""

from .booklet import ACTIONS as _BOOKLET, FIELD_TYPES as _BOOKLET_TYPES, SUMMARIES  # noqa: F401  (registry entry)
from .imposition import ACTIONS as _MERGE, FIELD_TYPES as _TYPES

ACTIONS = {**_MERGE, **_BOOKLET}
FIELD_TYPES = {"merge-impose": _TYPES, "booklet-impose": _BOOKLET_TYPES}


def dispatch(session, action, request, document=None):
    if action == "booklet-impose":
        from .booklet import dispatch as booklet_dispatch

        return booklet_dispatch(session, request, document)
    from .imposition import dispatch as merge_dispatch

    return merge_dispatch(session, request, document)
