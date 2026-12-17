"""Layout metadata is separate from the scheduler's time and action data."""
from .workflow_rules import MANAGED_TAG

GROUP = "workflow-group:"


def current_layout(store):
    """Keep empty named groups and reconcile positions with authoritative tags."""
    managed = store.tags.get(MANAGED_TAG)
    ids = set(managed.schedules if managed else ())
    membership = {}
    for name in sorted(store.tags):
        if name.startswith(GROUP):
            for sid in store.tags[name].schedules:
                membership.setdefault(sid, name[len(GROUP):])
    pending = {sid: membership.get(sid, "") for sid in store.schedules if sid in ids}
    groups = {}
    for group in store.workflow_layout:
        name = group["name"]
        ordered = groups.setdefault(name, [])
        for sid in group["ids"]:
            if pending.get(sid) == name:
                ordered.append(sid)
                del pending[sid]
    for sid, name in pending.items():
        groups.setdefault(name, []).append(sid)
    return [{"name": name, "ids": rows} for name, rows in groups.items() if name or rows]


def valid_layout(before, after):
    """Reject duplicate categories and any attempt to add, hide or duplicate a plan."""
    names = [g["name"] for g in after]
    return (len(names) == len(set(names))
            and all(name == name.strip() and len(name) <= 60 and name.isprintable()
                    for name in names)
            and sorted(sid for g in before for sid in g["ids"])
            == sorted(sid for g in after for sid in g["ids"]))


async def save_layout(coordinator, before, layout):
    old_names = {sid: g["name"] for g in before for sid in g["ids"]}
    store = coordinator.store
    previous = store.workflow_layout
    changed = {}
    try:
        for group in layout:
            name = group["name"]
            for sid in group["ids"]:
                if old_names[sid] == name:
                    continue
                changed[sid] = coordinator.async_get_tags_for_schedule(sid)
                tags = [t for t in changed[sid] if not t.startswith(GROUP)]
                if name:
                    tags.append(GROUP + name)
                coordinator.async_assign_tags_to_schedule(sid, tags)
        store.workflow_layout = layout
        await store.async_save()
    except Exception:
        store.workflow_layout = previous
        for sid, tags in changed.items():
            coordinator.async_assign_tags_to_schedule(sid, list(tags))
        raise
    return changed
