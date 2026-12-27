"""Definition search uses PSPROJECTITEM.OBJECTTYPE, never metadata key IDs."""

OBJECT_TYPES = {"record": 0, "field": 2, "sql": 30, "apppkg": 57}
SEARCH_TYPE_SCHEME = "PSPROJECTITEM.OBJECTTYPE"


def search_request(kind, name=None, **filters):
    if kind == "project":
        # A Project is a container, with no OBJECTTYPE of its own.
        payload = {"definitionKind": "project"}
    else:
        payload = {"definitionType": OBJECT_TYPES[kind]}
    if name:
        payload["definitionName"] = name
    payload.update(filters)
    return payload
