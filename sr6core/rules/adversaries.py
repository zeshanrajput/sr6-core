"""
Unified Adversary, Bestiary, Contact & Cast of Shadows Repository for SR6 Core.

Provides CRUD, tag/season/source_type subset queries, and batch Roll20 Genesis JSON
export over `ref_adversaries` and `ref_contacts` in SQLite.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Dict, Iterable, List, Optional, Sequence

from sr6core.character.model import NPCStatBlock
from sr6core.publishing.roll20_json import (
    build_npc_grunt_overrides,
    build_npc_roll20_abilities,
    build_npc_roll20_payload,
    build_npc_token_spec,
)


def slugify_entity_id(
    name: str,
    season: Optional[str] = None,
    source_type: Optional[str] = None,
) -> str:
    """Create a deterministic, collision-resistant ID for an adversary or contact."""
    parts = [p for p in (source_type, season, name) if p]
    raw = "_".join(parts).lower()
    slug = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    return slug or "unnamed_entity"


def _normalize_tags(tags: Optional[Iterable[str]]) -> List[str]:
    if not tags:
        return []
    seen = set()
    out: List[str] = []
    for t in tags:
        clean = str(t).strip().lower()
        if clean and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def _serialize_list(items: Optional[Sequence[str]]) -> str:
    return json.dumps(list(items or []), ensure_ascii=False)


def _deserialize_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    text = raw.strip()
    if text.startswith("["):
        try:
            val = json.loads(text)
            if isinstance(val, list):
                return [str(x) for x in val]
        except Exception:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


def upsert_adversary(conn: sqlite3.Connection, npc: NPCStatBlock) -> str:
    """Insert or update an `NPCStatBlock` in `ref_adversaries` and return its ID."""
    entity_id = npc.id or slugify_entity_id(npc.name, season=npc.season, source_type=npc.source_type)
    tags = _normalize_tags(npc.tags)
    # Automatically include source_type, entity_kind, season, location, category in tags for fast subset lookup
    auto_tags = _normalize_tags(
        [
            *tags,
            npc.source_type,
            npc.entity_kind,
            *([] if not npc.season else [f"season:{npc.season}", npc.season]),
            *([] if not npc.location else [npc.location]),
            *([] if not npc.category else [npc.category]),
            *([] if not npc.mission_code else [npc.mission_code]),
        ]
    )
    stored_npc = npc.model_copy(update={"id": entity_id, "tags": auto_tags})

    conn.execute(
        """
        INSERT OR REPLACE INTO ref_adversaries (
            id, name, entity_kind, source_type, season, category, location,
            mission_code, folder_path, metatype, professional_rating,
            defense_rating, initiative, tags, source, statblock_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entity_id,
            stored_npc.name,
            stored_npc.entity_kind,
            stored_npc.source_type,
            stored_npc.season,
            stored_npc.category,
            stored_npc.location,
            stored_npc.mission_code,
            _serialize_list(stored_npc.folder_path),
            stored_npc.metatype,
            stored_npc.professional_rating,
            stored_npc.defense_rating,
            stored_npc.initiative,
            _serialize_list(stored_npc.tags),
            stored_npc.source_ref,
            stored_npc.model_dump_json(),
        ),
    )
    return entity_id


def upsert_contact(
    conn: sqlite3.Connection,
    contact: Dict[str, Any],
    statblock: Optional[NPCStatBlock] = None,
) -> str:
    """Insert or update an enriched contact in `ref_contacts` (optionally linked to a statblock)."""
    cid = contact.get("id") or slugify_entity_id(contact["name"], season=contact.get("season"), source_type="contact")
    adversary_id = contact.get("adversary_id")
    statblock_json = contact.get("statblock_json")
    if statblock is not None:
        statblock_json = statblock.model_dump_json()
        if not adversary_id and statblock.id:
            adversary_id = statblock.id

    folder_path = contact.get("folder_path")
    if not folder_path:
        loc = contact.get("city") or contact.get("region") or "General"
        folder_path = ["Contacts", str(loc)]

    tags = _normalize_tags(
        [
            *(contact.get("tags") or []),
            "contact",
            *([] if not contact.get("season") else [str(contact["season"])]),
            *([] if not contact.get("city") else [str(contact["city"])]),
            *([] if not contact.get("region") else [str(contact["region"])]),
        ]
    )

    conn.execute(
        """
        INSERT OR REPLACE INTO ref_contacts (
            id, name, connection, archetype, region, types, uses, source, city, season,
            metatype, aliases, bio, gm_notes, tags, source_type, folder_path, adversary_id, statblock_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cid,
            contact["name"],
            int(contact.get("connection", 1)),
            contact.get("archetype", ""),
            contact.get("region", ""),
            contact.get("types", ""),
            contact.get("uses", ""),
            contact.get("source", ""),
            contact.get("city", contact.get("region", "")),
            contact.get("season", ""),
            contact.get("metatype"),
            contact.get("aliases"),
            contact.get("bio"),
            contact.get("gm_notes"),
            _serialize_list(tags),
            contact.get("source_type", "contact"),
            _serialize_list(folder_path),
            adversary_id,
            statblock_json,
        ),
    )
    return cid


def query_adversaries(
    conn: sqlite3.Connection,
    *,
    source_types: Optional[Sequence[str]] = None,
    seasons: Optional[Sequence[str]] = None,
    entity_kinds: Optional[Sequence[str]] = None,
    categories: Optional[Sequence[str]] = None,
    locations: Optional[Sequence[str]] = None,
    mission_codes: Optional[Sequence[str]] = None,
    tags: Optional[Sequence[str]] = None,
    name_like: Optional[str] = None,
) -> List[NPCStatBlock]:
    """Query `ref_adversaries` by any combination of source_type, season, kind, category, location, mission, or tags."""
    clauses: List[str] = []
    params: List[Any] = []

    def _add_in(col: str, values: Optional[Sequence[str]]) -> None:
        if values:
            placeholders = ", ".join("?" for _ in values)
            clauses.append(f"LOWER({col}) IN ({placeholders})")
            params.extend(str(v).lower() for v in values)

    _add_in("source_type", source_types)
    _add_in("season", seasons)
    _add_in("entity_kind", entity_kinds)
    _add_in("category", categories)
    _add_in("location", locations)
    _add_in("mission_code", mission_codes)

    if name_like:
        clauses.append("LOWER(name) LIKE ?")
        params.append(f"%{name_like.lower()}%")

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT statblock_json, tags FROM ref_adversaries{where_sql} ORDER BY name ASC"

    required_tags = set(_normalize_tags(tags))
    results: List[NPCStatBlock] = []
    conn.row_factory = sqlite3.Row
    for row in conn.execute(sql, params).fetchall():
        if required_tags:
            row_tags = set(_normalize_tags(_deserialize_list(row["tags"])))
            if not required_tags.issubset(row_tags):
                continue
        results.append(NPCStatBlock.model_validate_json(row["statblock_json"]))
    return results


def query_contacts(
    conn: sqlite3.Connection,
    *,
    seasons: Optional[Sequence[str]] = None,
    cities: Optional[Sequence[str]] = None,
    regions: Optional[Sequence[str]] = None,
    tags: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    """Query `ref_contacts` with optional season/city/region/tag subset filtering."""
    clauses: List[str] = []
    params: List[Any] = []

    if seasons:
        # Match either exact season or substring (e.g. "2081" matches "Season 10 (Seattle 2081)")
        sub = " OR ".join("LOWER(season) LIKE ?" for _ in seasons)
        clauses.append(f"({sub})")
        params.extend(f"%{str(s).lower()}%" for s in seasons)

    if cities:
        placeholders = ", ".join("?" for _ in cities)
        clauses.append(f"LOWER(city) IN ({placeholders})")
        params.extend(str(c).lower() for c in cities)

    if regions:
        placeholders = ", ".join("?" for _ in regions)
        clauses.append(f"LOWER(region) IN ({placeholders})")
        params.extend(str(r).lower() for r in regions)

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    conn.row_factory = sqlite3.Row
    rows = conn.execute(f"SELECT * FROM ref_contacts{where_sql} ORDER BY name ASC", params).fetchall()

    required_tags = set(_normalize_tags(tags))
    out: List[Dict[str, Any]] = []
    for row in rows:
        d = dict(row)
        d["tags_list"] = _deserialize_list(d.get("tags"))
        d["folder_path_list"] = _deserialize_list(d.get("folder_path")) or [
            "Contacts",
            str(d.get("city") or d.get("region") or "General"),
        ]
        if required_tags and not required_tags.issubset(set(_normalize_tags(d["tags_list"]))):
            continue
        out.append(d)
    return out


def export_subset_to_roll20(
    conn: sqlite3.Connection,
    *,
    source_types: Optional[Sequence[str]] = None,
    seasons: Optional[Sequence[str]] = None,
    entity_kinds: Optional[Sequence[str]] = None,
    categories: Optional[Sequence[str]] = None,
    locations: Optional[Sequence[str]] = None,
    mission_codes: Optional[Sequence[str]] = None,
    tags: Optional[Sequence[str]] = None,
    include_contacts: bool = False,
    contact_seasons: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Export any tagged subset (e.g. 2081 Bestiary, 2083 Cast of Shadows, Core Rulebook grunts,
    or 2081+2083 Contacts) into Roll20 Genesis JSON entries with folder routing metadata.
    """
    bundle: List[Dict[str, Any]] = []

    adversaries = query_adversaries(
        conn,
        source_types=source_types,
        seasons=seasons,
        entity_kinds=entity_kinds,
        categories=categories,
        locations=locations,
        mission_codes=mission_codes,
        tags=tags,
    )
    # Map contact name -> Connection rating from ref_contacts so Bestiary-exported contacts inherit Connection
    contact_conn_map = {
        str(r[0]).strip().lower(): r[1]
        for r in conn.execute("SELECT name, connection FROM ref_contacts WHERE connection IS NOT NULL").fetchall()
    }
    for npc in adversaries:
        if npc.entity_kind == "contact" and npc.connection is None:
            mapped_conn = contact_conn_map.get(npc.name.strip().lower())
            if mapped_conn is not None:
                npc.connection = int(mapped_conn)
        folder = npc.folder_path or (
            ["Missions", npc.mission_code]
            if npc.mission_code
            else ["Bestiary", npc.category or npc.location or "General"]
        )
        overrides = build_npc_grunt_overrides(npc)
        bundle.append(
            {
                "id": npc.id,
                "name": npc.name,
                "entity_kind": npc.entity_kind,
                "source_type": npc.source_type,
                "season": npc.season,
                "folder_path": folder,
                "tags": npc.tags,
                "roll20_payload": build_npc_roll20_payload(npc),
                "roll20_abilities": build_npc_roll20_abilities(npc),
                "roll20_grunt_overrides": overrides,
                "roll20_token_spec": build_npc_token_spec(npc, overrides=overrides),
            }
        )

    if include_contacts:
        contacts = query_contacts(conn, seasons=contact_seasons or seasons)
        for c in contacts:
            if c.get("statblock_json"):
                npc = NPCStatBlock.model_validate_json(c["statblock_json"])
                npc.entity_kind = "contact"
                if c.get("connection") is not None:
                    npc.connection = c["connection"]
            else:
                npc = NPCStatBlock(
                    id=c["id"],
                    name=c["name"],
                    archetype=c.get("archetype"),
                    entity_kind="contact",
                    source_type=c.get("source_type") or "contact",
                    season=c.get("season"),
                    location=c.get("city") or c.get("region"),
                    metatype=c.get("metatype") or "Human",
                    connection=c.get("connection"),
                    folder_path=c["folder_path_list"],
                    bio=c.get("bio") or f"{c.get('archetype', '')} ({c.get('types', '')}). Uses: {c.get('uses', '')}".strip(),
                    notes=c.get("gm_notes"),
                    source_ref=c.get("source"),
                )
            c_overrides = build_npc_grunt_overrides(npc)
            bundle.append(
                {
                    "id": c["id"],
                    "name": c["name"],
                    "entity_kind": "contact",
                    "source_type": c.get("source_type") or "contact",
                    "season": c.get("season"),
                    "folder_path": c["folder_path_list"],
                    "tags": c["tags_list"],
                    "roll20_payload": build_npc_roll20_payload(npc),
                    "roll20_abilities": build_npc_roll20_abilities(npc),
                    "roll20_grunt_overrides": c_overrides,
                    "roll20_token_spec": build_npc_token_spec(npc, overrides=c_overrides),
                }
            )

    return bundle
