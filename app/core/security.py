"""Análises e diffs de segurança (contas/grupos, shadow copies, renames de ransomware)."""
from __future__ import annotations

from typing import Any


def diff_accounts(baseline: dict | None, current: dict) -> dict[str, Any]:
    """Compara o estado atual de usuários e grupos privilegiados com o baseline salvo.

    Retorna {has_baseline, has_changes, added_users, removed_users, enabled_users,
             disabled_users, added_group_members, removed_group_members}.
    """
    if not baseline:
        return {
            "has_baseline": False,
            "has_changes": False,
            "added_users": [],
            "removed_users": [],
            "enabled_users": [],
            "disabled_users": [],
            "added_group_members": [],
            "removed_group_members": [],
        }

    base_users = {str(u.get("name", "")).lower(): u for u in (baseline.get("users") or []) if u.get("name")}
    cur_users = {str(u.get("name", "")).lower(): u for u in (current.get("users") or []) if u.get("name")}

    added_users = [cur_users[k]["name"] for k in sorted(cur_users.keys() - base_users.keys())]
    removed_users = [base_users[k]["name"] for k in sorted(base_users.keys() - cur_users.keys())]
    enabled_users: list[str] = []
    disabled_users: list[str] = []
    for k in sorted(cur_users.keys() & base_users.keys()):
        b_en = bool(base_users[k].get("enabled"))
        c_en = bool(cur_users[k].get("enabled"))
        if not b_en and c_en:
            enabled_users.append(cur_users[k]["name"])
        elif b_en and not c_en:
            disabled_users.append(cur_users[k]["name"])

    base_groups: dict[str, dict[str, str]] = {}
    for g in (baseline.get("groups") or []):
        gname = str(g.get("name", ""))
        if gname:
            base_groups[gname.lower()] = {str(m).lower(): str(m) for m in (g.get("members") or [])}

    cur_groups: dict[str, tuple[str, dict[str, str]]] = {}
    for g in (current.get("groups") or []):
        gname = str(g.get("name", ""))
        if gname:
            cur_groups[gname.lower()] = (gname, {str(m).lower(): str(m) for m in (g.get("members") or [])})

    added_members: list[dict[str, str]] = []
    removed_members: list[dict[str, str]] = []
    for gk, (glabel, cmems) in sorted(cur_groups.items()):
        bmems = base_groups.get(gk, {})
        for mk in sorted(cmems.keys() - bmems.keys()):
            added_members.append({"group": glabel, "member": cmems[mk]})
        for mk in sorted(bmems.keys() - cmems.keys()):
            removed_members.append({"group": glabel, "member": bmems[mk]})

    has_changes = bool(
        added_users or removed_users or enabled_users or disabled_users or added_members or removed_members
    )
    return {
        "has_baseline": True,
        "has_changes": has_changes,
        "added_users": added_users,
        "removed_users": removed_users,
        "enabled_users": enabled_users,
        "disabled_users": disabled_users,
        "added_group_members": added_members,
        "removed_group_members": removed_members,
    }


def diff_shadows(baseline: dict | None, current: dict) -> dict[str, Any]:
    """Avalia queda de Shadow Copies em relação ao baseline e sinais de tamper (vssadmin/wbadmin)."""
    cur_count = int(current.get("count") or 0)
    base_count = int(baseline.get("count") or 0) if baseline else None
    dropped = False
    delta = 0
    if base_count is not None and base_count > 0 and cur_count < base_count:
        dropped = True
        delta = base_count - cur_count

    tamper_procs = list(current.get("tamper_processes") or [])
    tamper_events = list(current.get("tamper_events") or [])
    crit_events = [e for e in tamper_events if str(e.get("severity", "")).lower() == "crit"]
    vss_status = str(current.get("vss_status") or "")
    vss_down = vss_status in ("Disabled", "NotFound")

    return {
        "has_baseline": baseline is not None,
        "baseline_count": base_count,
        "current_count": cur_count,
        "dropped": dropped,
        "dropped_to_zero": dropped and cur_count == 0,
        "delta": delta,
        "vss_down": vss_down,
        "tamper_active": bool(tamper_procs or crit_events),
        "tamper_processes": tamper_procs,
        "crit_events": crit_events,
    }


def diff_file_renames(baseline: dict | None, current: dict, rename_limit: int = 20) -> dict[str, Any]:
    """Detecta renames em massa entre ciclos comparando o snapshot `<dir>|<stem> -> ext`,
    além de combinar com eventos 4663, extensões de ransomware e notas de resgate."""
    prev_snap: dict[str, str] = dict((baseline or {}).get("file_snapshot") or {})
    cur_snap: dict[str, str] = dict(current.get("file_snapshot") or {})

    snapshot_renames: list[dict[str, str]] = []
    if prev_snap and cur_snap:
        for key, new_ext in cur_snap.items():
            old_ext = prev_snap.get(key)
            if old_ext is not None and old_ext != new_ext:
                snapshot_renames.append({"file": key.replace("|", "\\"), "from_ext": old_ext, "to_ext": new_ext})

    audit_renames = int(current.get("audit_rename_events") or 0)
    total_renames = len(snapshot_renames) + audit_renames
    susp_exts = list(current.get("suspicious_extensions") or [])
    notes = list(current.get("ransom_notes") or [])

    return {
        "snapshot_renames": snapshot_renames,
        "snapshot_rename_count": len(snapshot_renames),
        "audit_rename_events": audit_renames,
        "total_renames": total_renames,
        "exceeds_limit": total_renames >= int(rename_limit),
        "suspicious_extensions": susp_exts,
        "ransom_notes": notes,
        "alert": bool(notes or susp_exts or total_renames >= int(rename_limit)),
    }
