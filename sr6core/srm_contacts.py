"""
SRM Official Named Contacts Indexer & Verifier for SR6 Core.
Loads official named Shadowrun Missions Guide (SRMG) contacts from the single
canonical Git-tracked registry (`reference/contacts.yaml`) and syncs them
non-destructively into SQLite `ref_contacts`.
"""

import os
import sqlite3
from typing import Dict, Any, List, Optional

from sr6core.character.contacts import (
    REGION_MAP,
    get_canonical_contact,
    get_contacts_registry,
)
from sr6core.rules.db import DEFAULT_DB_PATH


def _build_official_srm_contacts() -> List[Dict[str, Any]]:
    reg = get_contacts_registry()
    out: List[Dict[str, Any]] = []
    for slug, entry in reg.items():
        if not entry.get("srm_official"):
            continue
        types_val = entry.get("types_str") or (
            ", ".join(entry["types"]) if isinstance(entry.get("types"), list) else str(entry.get("types", ""))
        )
        reg_code = str(entry.get("region", "SEA")).upper()
        out.append({
            "id": str(entry.get("srm_id") or entry.get("id") or slug),
            "name": str(entry["name"]),
            "connection": int(entry.get("connection", 1)),
            "archetype": str(entry.get("archetype") or entry.get("job") or ""),
            "region": str(entry.get("srm_region") or REGION_MAP.get(reg_code, entry.get("region", "Seattle"))),
            "types": types_val,
            "uses": str(entry.get("uses") or ""),
            "source": str(entry.get("source") or "SRMG v2.4"),
        })
    return out


OFFICIAL_SRM_CONTACTS: List[Dict[str, Any]] = _build_official_srm_contacts()


def populate_srm_contacts_table(db_path: str = DEFAULT_DB_PATH) -> int:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ref_contacts (
            id TEXT PRIMARY KEY,
            name TEXT,
            connection INTEGER,
            archetype TEXT,
            region TEXT,
            types TEXT,
            uses TEXT,
            source TEXT,
            city TEXT,
            season TEXT
        )
    """)

    cols = [r[1] for r in cursor.execute("PRAGMA table_info(ref_contacts)").fetchall()]
    if "city" not in cols:
        try:
            cursor.execute("ALTER TABLE ref_contacts ADD COLUMN city TEXT")
        except Exception:
            pass
    if "season" not in cols:
        try:
            cursor.execute("ALTER TABLE ref_contacts ADD COLUMN season TEXT")
        except Exception:
            pass

    count = 0
    for c in OFFICIAL_SRM_CONTACTS:
        city = c.get("city") or c.get("region", "Seattle").split("/")[0].strip()
        region_low = c.get("region", "").lower()
        source_low = c.get("source", "").lower()

        if "neo-tokyo" in region_low or "neo tokyo" in region_low or "tokyo" in region_low:
            season = c.get("season") or "Season 9 (Neo-Tokyo)"
            city = "Neo-Tokyo"
        elif "chicago" in region_low:
            season = c.get("season") or "Season 8 (Chicago)"
            city = "Chicago"
        elif "seattle" in region_low or "2081" in source_low:
            season = c.get("season") or "Season 10 (Seattle 2081)"
            city = "Seattle"
        elif "new orleans" in region_low or "nola" in region_low or "2083" in source_low:
            season = c.get("season") or "Season 11 (New Orleans 2083)"
            city = "New Orleans"
        else:
            season = c.get("season") or "SRM Global / Special"

        cursor.execute(
            """INSERT INTO ref_contacts
               (id, name, connection, archetype, region, types, uses, source, city, season)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   name = excluded.name,
                   connection = excluded.connection,
                   archetype = excluded.archetype,
                   region = excluded.region,
                   types = excluded.types,
                   uses = excluded.uses,
                   source = excluded.source,
                   city = excluded.city,
                   season = excluded.season""",
            (c["id"], c["name"], c["connection"], c["archetype"], c["region"], c["types"], c["uses"], c["source"], city, season)
        )
        count += 1

    conn.commit()
    conn.close()
    return count


def get_official_srm_contact(name_or_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    key = name_or_id.strip()
    norm_target = key.lower().replace(" ", "_")

    if db_path and os.path.exists(db_path):
        conn = None
        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT * FROM ref_contacts WHERE id = ? OR lower(id) = ? OR lower(name) = ?",
                (key, norm_target, key.lower())
            ).fetchone()
            if row:
                return dict(row)
        except sqlite3.Error:
            pass
        finally:
            if conn is not None:
                conn.close()

    key_low = key.lower()
    for c in OFFICIAL_SRM_CONTACTS:
        if c["id"].lower() == key_low or c["id"].lower() == norm_target or c["name"].lower() == key_low:
            return dict(c)

    canon = get_canonical_contact(key)
    if canon:
        types_val = canon.get("types_str") or (
            ", ".join(canon["types"]) if isinstance(canon.get("types"), list) else str(canon.get("types", ""))
        )
        reg_code = str(canon.get("region", "GEN")).upper()
        return {
            "id": str(canon.get("srm_id") or canon.get("id") or norm_target),
            "name": str(canon.get("name") or key),
            "connection": int(canon.get("connection", 1)),
            "archetype": str(canon.get("archetype") or canon.get("job") or ""),
            "region": str(canon.get("srm_region") or REGION_MAP.get(reg_code, canon.get("region", "GEN"))),
            "types": types_val,
            "uses": str(canon.get("uses") or ""),
            "source": str(canon.get("source") or "SRMG v2.4"),
        }

    return None
