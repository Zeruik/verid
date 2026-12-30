"""Rev3 candidate controller adapter: observational only, no authority inference."""
from dataclasses import fields, is_dataclass, replace

def cache_snapshot(cache):
    """Full raw declared dataclass fields; tolerate the prescribed bad binding."""
    if not is_dataclass(cache) or isinstance(cache, type):
        raise TypeError("cache DTO must be a dataclass instance")
    names=tuple(f.name for f in fields(cache))
    if names!=("state","rank","registry"):
        raise ValueError("unexpected candidate cache schema")
    return {name:getattr(cache,name) for name in names}

def bad_cache_binding(cache):
    """Return only the prescribed wrong outer state binding, not a repair."""
    before=cache_snapshot(cache)
    if type(before["state"]) is not str or before["state"]=="0"*64:
        raise ValueError("cache binding fault not distinct")
    changed=replace(cache,state="0"*64)
    after=cache_snapshot(changed)
    if (after["state"]!="0"*64 or before["state"]!=cache.state
            or after["rank"] is not before["rank"]
            or after["registry"] is not before["registry"]):
        raise RuntimeError("cache fault changed another field")
    return changed
