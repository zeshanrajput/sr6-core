"""
Canonical SRM Contacts Registry backed by `reference/contacts.yaml`.
Provides immutable connection ratings, canonical descriptions, types, and regions for all official SRM contacts.
"""

import os
import re
import unicodedata
from pathlib import Path
from typing import Dict, Any, Optional, List, Union
import yaml

_CONTACTS_REGISTRY: Optional[Dict[str, Dict[str, Any]]] = None

# SRM Official 2081 Contact Types / Archetypes (Appendix C)
STANDARD_CONTACT_TYPES: List[str] = [
    "Academic",
    "Corporate",
    "Criminal",
    "Engineering",
    "Government",
    "Law Enforcement",
    "Magic",
    "Matrix",
    "Media",
    "Medical",
    "Street",
]

# Standard Campaign Regions
REGION_MAP: Dict[str, str] = {
    "SEA": "Seattle",
    "NOLA": "New Orleans",
    "AMS": "Amsterdam",
    "HK": "Hong Kong",
    "KY": "Kentucky",
    "DW": "Desert Wars",
    "CHI": "Chicago",
    "TYO": "Neo-Tokyo",
    "GEN": "General / Matrix / Other",
}


def _strip_diacritics(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def _slugify_contact(name: str) -> str:
    return name.lower().replace(" ", "_").replace("'", "").replace('"', "").replace(".", "").replace(",", "").replace("-", "_")


def parse_contact_types(val: Union[str, List[str], None]) -> List[str]:
    """
    Parses and normalizes contact types/categories into a clean list of strings.
    E.g. 'Criminal, Street' -> ['Criminal', 'Street']
         ['Criminal', 'Street'] -> ['Criminal', 'Street']
    """
    if not val:
        return []
    result: List[str] = []
    if isinstance(val, list):
        items = val
    elif isinstance(val, str):
        items = val.split(",")
    else:
        return []

    for item in items:
        if isinstance(item, str):
            p = item.strip().rstrip(".")
            # Strip prefixes like 'Types:' if embedded
            p = re.sub(r'^[Tt]ypes:\s*', '', p).strip()
            if p and p not in result:
                result.append(p)
    return result


def infer_contact_types(job: str = "", desc: str = "") -> List[str]:
    """Infers standard contact types from job title or description keywords."""
    combined = f"{job} {desc}".lower()
    inferred: List[str] = []

    keyword_map = [
        (["vory", "triad", "gang", "crime", "smuggler", "penose", "thief", "fencing", "fence", "borjevik", "bokor", "cutters"], "Criminal"),
        (["street", "samurai", "mercenary", "bartender", "ganger", "gladiator", "dive", "extra", "rapper", "courtesan", "informant"], "Street"),
        (["fixer"], ["Criminal", "Street"]),
        (["suit", "johnson", "corporate", "saeder-krupp", "knight errant", "wuxing", "conclave", "producer", "executive", "bureaucrat"], "Corporate"),
        (["spider", "decker", "technomancer", "matrix", "sysop", "emergent", "infobroker", "jackalope"], "Matrix"),
        (["talismonger", "spirit", "voodoo", "houngan", "mambo", "druid", "awakened", "dragon", "arcano", "naga"], "Magic"),
        (["doc", "street doc", "hospital", "clinic", "medical", "nurse", "paramedic"], "Medical"),
        (["mechanic", "modder", "cyber", "engineer", "rigging", "drones", "hardware"], "Engineering"),
        (["police", "detective", "knight errant", "nom", "officer", "patrol", "investigator"], "Law Enforcement"),
        (["academic", "archeologist", "professor", "researcher", "scholar", "journalist"], "Academic"),
        (["government", "royal", "house oranje", "official", "military", "corps"], "Government"),
    ]

    for keywords, cat in keyword_map:
        if any(kw in combined for kw in keywords):
            targets = [cat] if isinstance(cat, str) else cat
            for t in targets:
                if t not in inferred:
                    inferred.append(t)

    return inferred or ["Street"]


def _find_contacts_file() -> Optional[Path]:
    candidates = [
        Path(__file__).resolve().parents[2] / "reference" / "contacts.yaml",
        Path(__file__).resolve().parents[1] / "reference" / "contacts.yaml",
        Path.cwd() / "reference" / "contacts.yaml",
        Path.cwd().parent / "reference" / "contacts.yaml",
        Path.cwd().parents[1] / "reference" / "contacts.yaml",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def get_contacts_registry() -> Dict[str, Dict[str, Any]]:
    global _CONTACTS_REGISTRY
    if _CONTACTS_REGISTRY is not None:
        return _CONTACTS_REGISTRY

    _CONTACTS_REGISTRY = {}
    fpath = _find_contacts_file()
    if fpath and fpath.exists():
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                if isinstance(data, dict):
                    _CONTACTS_REGISTRY = data
        except Exception:
            pass

    # Normalize all entries in _CONTACTS_REGISTRY
    for slug, entry in _CONTACTS_REGISTRY.items():
        raw_types = entry.get("types")
        parsed = parse_contact_types(raw_types)
        if not parsed:
            parsed = infer_contact_types(entry.get("job", ""), entry.get("description", ""))
        entry["types"] = parsed
        entry["types_str"] = ", ".join(parsed) if parsed else "General"
        if not entry.get("region"):
            entry["region"] = "GEN"
        if not entry.get("tier"):
            entry["tier"] = "srmg_canon" if entry.get("canonical") else "non_canon"
        if not entry.get("ip_owner"):
            entry["ip_owner"] = "publisher" if entry.get("canonical") or entry.get("missions") else "player"
        entry["connection_locked"] = (entry["tier"] == "srmg_canon")

    return _CONTACTS_REGISTRY


CANONICAL_CONTACTS: Dict[str, Dict[str, Any]] = {
    entry["name"]: entry
    for entry in get_contacts_registry().values()
    if entry.get("canonical") and entry.get("name")
}


def get_contact(name_or_id: str) -> Optional[Dict[str, Any]]:
    """Resolves contact by id/slug, srm_id, or name (case- and diacritic-insensitive)."""
    reg = get_contacts_registry()
    key = name_or_id.strip()
    key_low = key.lower()
    slug = _slugify_contact(key)
    if slug in reg:
        return reg[slug]

    for c_slug, c_info in reg.items():
        if c_info.get("name", "").lower() == key_low:
            return c_info

    for c_slug, c_info in reg.items():
        srm_id = str(c_info.get("srm_id") or "").lower()
        if srm_id and srm_id in (key_low, slug):
            return c_info

    key_ascii = _strip_diacritics(key_low)
    slug_ascii = _strip_diacritics(slug)
    for c_slug, c_info in reg.items():
        if _strip_diacritics(c_slug.lower()) == slug_ascii:
            return c_info
        if _strip_diacritics(c_info.get("name", "").lower()) == key_ascii:
            return c_info

    return None


def get_canonical_contact(name: str) -> Optional[Dict[str, Any]]:
    """Returns canonical contact info if found, else None."""
    c = get_contact(name)
    if c and c.get("canonical", False):
        return c
    return CANONICAL_CONTACTS.get(name.strip())


def is_canonical_contact(name: str) -> bool:
    """Checks whether a contact name is an official SRM canonical contact."""
    c = get_contact(name)
    if c:
        return bool(c.get("canonical", False))
    return name.strip() in CANONICAL_CONTACTS


def is_connection_locked(name: str) -> bool:
    """Returns True only for Tier 1 SRMG canon contacts whose Connection rating cannot be raised."""
    c = get_contact(name)
    if c:
        return bool(c.get("connection_locked", c.get("tier") == "srmg_canon"))
    return False


def normalize_contacts_list(contacts_data: Any) -> List[Dict[str, Any]]:
    """
    Normalizes contacts data whether structured as:
      - A dictionary: {name: contact_dict, ...}
      - A list of dictionaries: [contact_dict, ...]
      - A list of string names: [name, ...]
    Guarantees a list of dictionaries with 'name' populated.
    """
    if not contacts_data:
        return []

    result: List[Dict[str, Any]] = []

    if isinstance(contacts_data, dict):
        for k, v in contacts_data.items():
            if isinstance(v, dict):
                item = dict(v)
                if not item.get("name"):
                    item["name"] = str(k)
                result.append(item)
            elif isinstance(v, str):
                result.append({"name": str(k), "notes": v})
            else:
                result.append({"name": str(k)})
        return result

    if isinstance(contacts_data, list):
        for item in contacts_data:
            if isinstance(item, dict):
                result.append(dict(item))
            elif isinstance(item, str):
                result.append({"name": item})
        return result

    return result


def calculate_total_karma_invested(contacts_data: Any) -> int:
    """Calculates total karma invested in contacts (Connection + Loyalty)."""
    normalized = normalize_contacts_list(contacts_data)
    total = 0
    for c in normalized:
        conn = int(c.get("connection", 1))
        loy = int(c.get("loyalty", 1))
        total += (conn + loy)
    return total


def search_contacts(
    contacts_pool: Optional[Union[Dict[str, Any], List[Dict[str, Any]], str]] = None,
    *,
    contact_type: Optional[str] = None,
    region: Optional[str] = None,
    query: Optional[str] = None,
    min_connection: Optional[int] = None,
    min_loyalty: Optional[int] = None,
    char_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Searches and filters contacts by type, region, query, and ratings.
    - If char_id is provided, searches that character's active contacts.
    - If contacts_pool is provided, searches that dictionary or list.
    - If neither is provided, searches the master contacts registry.
    """
    target_pool: List[Dict[str, Any]] = []

    # 1. Resolve source pool
    if char_id or (isinstance(contacts_pool, str) and contacts_pool.strip()):
        cid = char_id or str(contacts_pool).strip()
        from sr6core.character.model import load_character
        char = load_character(cid)
        target_pool = normalize_contacts_list(char.contacts)
    elif contacts_pool is not None:
        target_pool = normalize_contacts_list(contacts_pool)
    else:
        reg = get_contacts_registry()
        target_pool = [dict(v) for v in reg.values()]

    # 2. Enrich entries with master registry data where missing
    enriched_pool: List[Dict[str, Any]] = []
    for c in target_pool:
        item = dict(c)
        c_name = item.get("name", "")
        c_master = get_contact(c_name) if c_name else None
        if c_master:
            if not item.get("job") and c_master.get("job"):
                item["job"] = c_master.get("job")
            if not item.get("region") or item.get("region") == "GEN":
                item["region"] = c_master.get("region", "GEN")
            if not item.get("types"):
                item["types"] = list(c_master.get("types", []))
            if not item.get("uses") and c_master.get("uses"):
                item["uses"] = c_master.get("uses")
            if not item.get("description") and c_master.get("description"):
                item["description"] = c_master.get("description")
            if "canonical" not in item:
                item["canonical"] = c_master.get("canonical", False)

        # Ensure types are parsed
        parsed_types = parse_contact_types(item.get("types"))
        if not parsed_types:
            parsed_types = infer_contact_types(item.get("job", "") or item.get("type", ""), item.get("description", "") or item.get("notes", ""))
        item["types"] = parsed_types
        item["types_str"] = ", ".join(parsed_types) if parsed_types else "General"
        if not item.get("region"):
            item["region"] = "GEN"
        enriched_pool.append(item)

    # 3. Apply Filters
    results: List[Dict[str, Any]] = []

    req_type = contact_type.strip().lower() if contact_type else None
    req_reg = region.strip().lower() if region else None
    req_q = query.strip().lower() if query else None

    # Map region aliases if given (e.g. "seattle" -> "SEA")
    reg_code_matches = set()
    if req_reg:
        reg_code_matches.add(req_reg)
        for code, full_name in REGION_MAP.items():
            if req_reg == code.lower() or req_reg in full_name.lower() or full_name.lower() in req_reg:
                reg_code_matches.add(code.lower())
                reg_code_matches.add(full_name.lower())

    for c in enriched_pool:
        # Type filter
        if req_type:
            types_lower = [t.lower() for t in c.get("types", [])]
            job_lower = (c.get("job") or c.get("type") or "").lower()
            if not any(req_type in t for t in types_lower) and req_type not in job_lower:
                continue

        # Region filter
        if req_reg:
            c_reg_val = (c.get("region") or "").lower()
            c_reg_full = REGION_MAP.get(c.get("region", "").upper(), "").lower()
            if not any(m == c_reg_val or m == c_reg_full or m in c_reg_val for m in reg_code_matches):
                continue

        # Connection filter
        if min_connection is not None:
            if int(c.get("connection", 1)) < min_connection:
                continue

        # Loyalty filter
        if min_loyalty is not None:
            if int(c.get("loyalty", 1)) < min_loyalty:
                continue

        # Text query filter
        if req_q:
            searchable = " ".join([
                c.get("name", ""),
                c.get("job", "") or c.get("type", ""),
                c.get("region", ""),
                c.get("types_str", ""),
                c.get("notes", "") or "",
                c.get("uses", "") or "",
                c.get("description", "") or "",
                str(c.get("missions", "") or "")
            ]).lower()
            if req_q not in searchable:
                continue

        results.append(c)

    # 4. Sort results by Connection desc, Loyalty desc, Name asc
    def sort_key(item: Dict[str, Any]):
        conn = int(item.get("connection", 1))
        loy = int(item.get("loyalty", 0))
        name = item.get("name", "").lower()
        return (-conn, -loy, name)

    results.sort(key=sort_key)
    return results


def format_contacts_table(contacts: List[Dict[str, Any]], title: Optional[str] = None) -> str:
    """Formats a list of contacts into a clean markdown table."""
    if not contacts:
        msg = "No contacts found matching the specified criteria."
        return f"### {title}\n\n{msg}" if title else msg

    has_loyalty = any("loyalty" in c and c["loyalty"] is not None for c in contacts)
    has_favors = any(c.get("favors", 0) > 0 for c in contacts)

    headers = ["Contact Name", "Conn"]
    if has_loyalty:
        headers.append("Loy")
    if has_favors:
        headers.append("Favors")
    headers.extend(["Region", "Types", "Job / Archetype", "Notes / Uses"])

    sep = ["---", ":---:"]
    if has_loyalty:
        sep.append(":---:")
    if has_favors:
        sep.append(":---:")
    sep.extend(["---", "---", "---", "---"])

    lines = []
    if title:
        lines.append(f"### {title}\n")
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(sep) + " |")

    for c in contacts:
        row = [
            f"**{c.get('name', 'Unknown')}**",
            str(c.get("connection", 1))
        ]
        if has_loyalty:
            row.append(str(c.get("loyalty", 1)))
        if has_favors:
            row.append(str(c.get("favors", 0)))
        row.append(c.get("region", "GEN"))
        row.append(c.get("types_str", ", ".join(c.get("types", []))))
        job = c.get("job") or c.get("type") or ""
        row.append(job)
        notes = c.get("uses") or c.get("notes") or c.get("description") or ""
        if len(notes) > 80:
            notes = notes[:77] + "..."
        row.append(notes.replace("|", "/"))
        lines.append("| " + " | ".join(row) + " |")

    return "\n".join(lines)
