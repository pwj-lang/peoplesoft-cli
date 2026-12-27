"""PeopleSoft Portal native security modes: 0 public, 1 author, 2 permissions."""

def apply_security(api, args, patch, original):
    public = getattr(args, "public", None)
    mode = getattr(args, "security", None)
    if public is None and mode is None:
        return
    props = patch.setdefault("properties", {})
    if "IsPublic" in props:
        raise api.PSAPIError("IsPublic cannot be combined with --public or --security.")
    if mode is not None:
        props["IsPublic"] = {"public": 0, "author": 1, "permissions": 2}[mode]
    elif public == "on":
        props["IsPublic"] = 0
    else:
        # Disabling public access must not grant author access to an existing object.
        previous = original.get("IsPublic", 1) if original.get("exists") else 1
        if isinstance(previous, bool) or previous not in (0, 1, 2):
            raise api.PSAPIError("Invalid native IsPublic in the original portal snapshot.")
        props["IsPublic"] = 1 if previous == 1 else 2
