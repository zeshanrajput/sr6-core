"""
Canonical Autosoft Index & Routing Registry for Roll20 Exports.

Routes every network autosoft, e-soft, datasoft, knowsoft, and linguasoft to its
exact Roll20 sheet destination (`vehicle_tab`, `weapon_targeting`, `active_skill`,
`knowledge_skill`, or `macro_only`) and ensures none ever leak into `items`
(Gear) or `matrixItems[].programs` (Program Library).
"""

from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class AutosoftSpec:
    """Routing specification for a single autosoft / datasoft / e-soft type."""

    key: str
    route: str  # vehicle_tab | weapon_targeting | active_skill | knowledge_skill | macro_only
    target: str  # vehicle field, skill id, knowledge/language, or macro id
    display_name: str
    attribute: str = ""
    source: str = "CRB p.269"


AUTOSOFT_INDEX: Dict[str, AutosoftSpec] = {
    # 1. Vehicle Tab Autosofts
    "clearsight": AutosoftSpec("clearsight", "vehicle_tab", "clearsight", "Clearsight"),
    "evasion": AutosoftSpec("evasion", "vehicle_tab", "evasion", "Evasion"),
    "maneuvering": AutosoftSpec("maneuvering", "vehicle_tab", "maneuvering", "Maneuvering"),
    "stealth": AutosoftSpec("stealth", "vehicle_tab", "stealth", "Stealth"),
    "electronic warfare": AutosoftSpec(
        "electronic warfare", "vehicle_tab", "electronicWarfare", "Electronic Warfare", source="Double Clutch p.113"
    ),
    # 2. Weapon Targeting Autosofts
    "targeting": AutosoftSpec("targeting", "weapon_targeting", "targeting", "Targeting"),
    # 3. Active Skill-Like Autosofts
    "biotech": AutosoftSpec("biotech", "active_skill", "biotech", "Biotech", "@{logic}", "Double Clutch p.113"),
    "engineering": AutosoftSpec("engineering", "active_skill", "engineering", "Engineering", "@{logic}", "Double Clutch p.113"),
    "outdoors": AutosoftSpec("outdoors", "active_skill", "outdoors", "Outdoors", "@{intuition}", "Double Clutch p.113"),
    "con": AutosoftSpec("con", "active_skill", "con", "Con", "@{charisma}", "Double Clutch p.113"),
    "influence": AutosoftSpec("influence", "active_skill", "influence", "Influence", "@{charisma}", "Double Clutch p.113"),
    "athletics": AutosoftSpec("athletics", "active_skill", "athletics", "Athletics", "@{agility}", "Double Clutch p.113"),
    "close combat": AutosoftSpec("close combat", "active_skill", "close_combat", "Close Combat", "@{agility}", "Double Clutch p.113"),
    "firearms": AutosoftSpec("firearms", "active_skill", "firearms", "Firearms", "@{agility}", "Double Clutch p.113"),
    "perception": AutosoftSpec("perception", "active_skill", "perception", "Perception", "@{intuition}", "Double Clutch p.113"),
    "piloting": AutosoftSpec("piloting", "active_skill", "piloting", "Piloting", "@{reaction}", "Double Clutch p.113"),
    "cracking": AutosoftSpec("cracking", "active_skill", "cracking", "Cracking", "@{logic}", "Double Clutch p.113"),
    "electronics": AutosoftSpec("electronics", "active_skill", "electronics", "Electronics", "@{logic}", "Double Clutch p.113"),
    "exotic weapons": AutosoftSpec("exotic weapons", "active_skill", "exotic_weapons", "Exotic Weapons", "@{agility}", "Double Clutch p.113"),
    # 4. Knowledge & Language Autosofts / Datasofts
    "soft language": AutosoftSpec("soft language", "knowledge_skill", "language", "Language", "@{intuition}", "CRB p.272"),
    "linguasoft": AutosoftSpec("linguasoft", "knowledge_skill", "language", "Language", "@{intuition}", "CRB p.272"),
    "language autosoft": AutosoftSpec("language autosoft", "knowledge_skill", "language", "Language", "@{intuition}", "CRB p.272"),
    "knowsoft": AutosoftSpec("knowsoft", "knowledge_skill", "knowledge", "Knowledge", "@{logic}", "CRB p.272"),
    "knowledge autosoft": AutosoftSpec("knowledge autosoft", "knowledge_skill", "knowledge", "Knowledge", "@{logic}", "CRB p.272"),
    "mapsoft": AutosoftSpec("mapsoft", "knowledge_skill", "knowledge", "Mapsoft", "@{logic}", "CRB p.271"),
    "shopsoft": AutosoftSpec("shopsoft", "knowledge_skill", "knowledge", "Shopsoft", "@{logic}", "CRB p.271"),
    "datasoft": AutosoftSpec("datasoft", "knowledge_skill", "knowledge", "Datasoft", "@{logic}", "CRB p.271"),
    # 5. Macro-Only E-Softs
    "run silent, run deep": AutosoftSpec(
        "run silent, run deep", "macro_only", "Run-Silent-Run-Deep", "Run Silent, Run Deep", "", "Double Clutch p.146"
    ),
    "reroute signal": AutosoftSpec(
        "reroute signal", "macro_only", "Reroute-Signal", "Reroute Signal", "", "Double Clutch p.146"
    ),
    "emergency override": AutosoftSpec(
        "emergency override", "macro_only", "Emergency-Override", "Emergency Override", "", "Double Clutch p.146"
    ),
}


@dataclass
class RoutedAutosofts:
    """Structured routing output for all autosofts/datasofts on a character."""

    vehicle_autosofts: Dict[str, int] = field(default_factory=dict)
    weapon_targeting: Dict[str, int] = field(default_factory=dict)
    active_skill_autosofts: List[Dict[str, Any]] = field(default_factory=list)
    knowledge_autosofts: List[Dict[str, Any]] = field(default_factory=list)
    macro_esofts: Dict[str, int] = field(default_factory=dict)


def _extract_rating(text: str, default: int = 9) -> int:
    m = re.search(r"\b(?:R|Rating)\s*(\d+)\b", text, re.IGNORECASE)
    return int(m.group(1)) if m else default


def _extract_bracket_scope(text: str) -> str:
    m = re.search(r"\[([^\]]+)\]", text)
    if m:
        return m.group(1).strip()
    return ""


def _strip_soft_decorators(text: str) -> str:
    s = re.sub(r"\[[^\]]*\]", "", text)
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"\b(?:Autosoft|Soft)\b", "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip()


def match_autosoft_spec(name: str, category: str = "") -> Optional[AutosoftSpec]:
    """Match an item or autosoft string to its canonical AutosoftSpec, if any."""
    low = (name or "").strip().lower()
    cat_low = (category or "").strip().lower()
    if not low:
        return None
    if low.startswith("soft language:") or "linguasoft" in low:
        return AUTOSOFT_INDEX["soft language"]
    if low.startswith("mapsoft"):
        return AUTOSOFT_INDEX["mapsoft"]
    if low.startswith("shopsoft"):
        return AUTOSOFT_INDEX["shopsoft"]
    if low.startswith("knowsoft"):
        return AUTOSOFT_INDEX["knowsoft"]

    cleaned = _strip_soft_decorators(low).lower()
    if cleaned in AUTOSOFT_INDEX:
        return AUTOSOFT_INDEX[cleaned]
    for key, spec in AUTOSOFT_INDEX.items():
        if cleaned.startswith(key + " ") or low.startswith(key + " ") or low.startswith(key + "["):
            return spec
    if cat_low == "autosoft":
        for key, spec in AUTOSOFT_INDEX.items():
            if key in low:
                return spec
    return None


def is_autosoft_or_routed_soft(item_name: str, category: str = "") -> bool:
    """Return True if the item is an autosoft/datasoft/linguasoft that must never appear in Gear or Programs."""
    cat_low = (category or "").strip().lower()
    if cat_low in ("autosoft", "datasoft", "linguasoft", "knowsoft"):
        return True
    return match_autosoft_spec(item_name, category) is not None


def classify_and_route_autosofts(
    raw_items: List[Any],
    raw_autosofts: Optional[List[Any]] = None,
    raw_knowledges: Optional[List[Any]] = None,
) -> RoutedAutosofts:
    """Classify all autosofts, e-softs, mapsofts, shopsofts, and linguasofts into their Roll20 destinations."""
    routed = RoutedAutosofts()
    candidates: List[Tuple[str, str, Optional[int]]] = []

    for it in raw_items or []:
        if isinstance(it, dict):
            candidates.append((str(it.get("name") or ""), str(it.get("category") or ""), it.get("rating")))
        elif isinstance(it, str):
            candidates.append((it, "", None))

    for a in raw_autosofts or []:
        if isinstance(a, dict):
            candidates.append((str(a.get("name") or ""), "Autosoft", a.get("rating")))
        elif isinstance(a, str):
            candidates.append((a, "Autosoft", None))

    seen_active: set = set()
    seen_know: set = set()

    for raw_name, cat, explicit_rating in candidates:
        spec = match_autosoft_spec(raw_name, cat)
        if spec is None:
            continue
        rating = int(explicit_rating) if explicit_rating not in (None, "") else _extract_rating(raw_name, 9)
        scope = _extract_bracket_scope(raw_name)

        if spec.route == "vehicle_tab":
            routed.vehicle_autosofts[spec.target] = max(routed.vehicle_autosofts.get(spec.target, 0), rating)
        elif spec.route == "weapon_targeting":
            target_key = scope.lower() if scope else "default"
            routed.weapon_targeting[target_key] = max(routed.weapon_targeting.get(target_key, 0), rating)
        elif spec.route == "macro_only":
            routed.macro_esofts[spec.target] = max(routed.macro_esofts.get(spec.target, 0), rating)
        elif spec.route == "active_skill":
            dedup_key = (spec.target, scope.lower())
            if dedup_key not in seen_active:
                seen_active.add(dedup_key)
                routed.active_skill_autosofts.append(
                    {
                        "id": spec.target,
                        "name": spec.display_name,
                        "rating": rating,
                        "attribute": spec.attribute,
                        "scope": scope,
                        "source": spec.source,
                    }
                )
        elif spec.route == "knowledge_skill":
            if spec.target == "language":
                lang_name = raw_name.split(":", 1)[-1].strip() if ":" in raw_name else raw_name
                lang_name = re.sub(r"\s*\([^)]*\)", "", lang_name).strip()
                k_name = f"{lang_name} (Linguasoft, R{rating})"
            else:
                k_name = raw_name.strip()
            if k_name.lower() not in seen_know:
                seen_know.add(k_name.lower())
                routed.knowledge_autosofts.append(
                    {
                        "id": spec.target,
                        "name": k_name,
                        "attribute": spec.attribute,
                        "description": f"{spec.display_name} ({spec.source})",
                    }
                )

    return routed
