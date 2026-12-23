"""
Roll20 Shadowrun Sixth World (Genesis JSON) Exporter for SR6 Core.

Generates a Genesis-compatible JSON payload specifically engineered to match
the `doImport(json)` sheet worker in the official Roll20 Shadowrun Sixth World
character sheet (`Shadowrun6thEdition.html`), plus a companion Roll20 Macros &
Effects copy-paste helper guide.
"""

import json
import math
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sr6core.publishing.autosoft_router import is_autosoft_or_routed_soft
from sr6core.publishing.virtual_character import (
    build_split_character_dossiers,
    discover_virtual_builds,
)


# Official Roll20 active skill IDs and canonical display names
ROLL20_ACTIVE_SKILLS: Dict[str, Tuple[str, str, str]] = {
    "astral": ("astral", "Astral", "intuition"),
    "athletics": ("athletics", "Athletics", "agility"),
    "biotech": ("biotech", "Biotech", "logic"),
    "close_combat": ("close_combat", "Close Combat", "agility"),
    "close combat": ("close_combat", "Close Combat", "agility"),
    "con": ("con", "Con", "charisma"),
    "conjuring": ("conjuring", "Conjuring", "magic"),
    "cracking": ("cracking", "Cracking", "logic"),
    "electronics": ("electronics", "Electronics", "logic"),
    "enchanting": ("enchanting", "Enchanting", "magic"),
    "engineering": ("engineering", "Engineering", "logic"),
    "exotic_weapons": ("exotic_weapons", "Exotic Weapons", "agility"),
    "exotic weapons": ("exotic_weapons", "Exotic Weapons", "agility"),
    "firearms": ("firearms", "Firearms", "agility"),
    "influence": ("influence", "Influence", "charisma"),
    "outdoors": ("outdoors", "Outdoors", "intuition"),
    "patterncraft": ("patterncraft", "Patterncraft", "magic"),
    "perception": ("perception", "Perception", "intuition"),
    "piloting": ("piloting", "Piloting", "reaction"),
    "sorcery": ("sorcery", "Sorcery", "magic"),
    "stealth": ("stealth", "Stealth", "agility"),
    "tasking": ("tasking", "Tasking", "resonance"),
}

# Valid Roll20 weapon skill IDs (for weapon_skills dictionary in doImport)
VALID_WEAPON_SKILLS = {
    "firearms",
    "exotic_weapons",
    "athletics",
    "close_combat",
    "engineering",
}

# Cumulative armor keywords (pieces that stack with primary body armor in SR6)
CUMULATIVE_ARMOR_KEYWORDS = (
    "helmet",
    "shield",
    "ballistic shield",
    "riot shield",
    "tactical shield",
    "forearm guard",
    "gel pack",
    "ballistic hood",
    "rapid adjustment clothing system",
    "racs",
)

# Gear items routed to the Augmentations section on Roll20 (with 0 Essence cost)
AUGMENTATION_GEAR_KEYWORDS = (
    "nanopaste",
    "nanocosmetics",
    "savior medkit",
)


def _get_db_connection() -> Optional[sqlite3.Connection]:
    """Connect to the centralized SQLite rules database if available."""
    env_path = os.environ.get("SR6_RULES_DB_PATH")
    db_path = Path(env_path) if env_path else Path.home() / ".sr6" / "rules_index.db"
    if not db_path.exists():
        return None
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        return conn
    except Exception:
        return None


def _strip_xml_tags(xml_str: str) -> str:
    """Extract human-readable text or description from raw XML if present."""
    if not xml_str:
        return ""
    m = re.search(r"<description>(.*?)</description>", xml_str, re.DOTALL | re.IGNORECASE)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    return ""


def _parse_xml_attr(xml_str: str, attr_name: str) -> str:
    """Extract an XML attribute value (e.g. page='132', type='MANA') from raw_xml."""
    if not xml_str:
        return ""
    m = re.search(rf'\b{re.escape(attr_name)}="([^"]*)"', xml_str, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def _lookup_db_row(
    conn: Optional[sqlite3.Connection],
    table: str,
    ref_id: Optional[str],
    name: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Look up a reference row by id or name (case-insensitive)."""
    if conn is None:
        return None
    try:
        cur = conn.cursor()
        if ref_id:
            cur.execute(f"SELECT * FROM {table} WHERE LOWER(id) = LOWER(?)", (str(ref_id),))
            row = cur.fetchone()
            if row:
                return dict(row)
        if name:
            clean_name = re.sub(r"\s*\(.*?\)", "", str(name)).strip()
            for candidate in (str(name).strip(), clean_name):
                if not candidate:
                    continue
                cur.execute(
                    f"SELECT * FROM {table} WHERE LOWER(name) = LOWER(?)",
                    (candidate,),
                )
                row = cur.fetchone()
                if row:
                    return dict(row)
    except Exception:
        return None
    return None


# Canonical rulebook descriptions for items whose two-column PDF extraction in `rules`
# interleaved adjacent entries (e.g., 6WC p.133/137, SW p.78/81, CRB p.223) or whose
# topic header is grouped under a broader section (e.g., Biotech / Optical & Audio Devices).
CANONICAL_RULE_DESCRIPTIONS: Dict[str, Tuple[str, str]] = {
    "metagenetic attribute improvement": (
        "You possess the metagenetic capability to raise one attribute beyond normal metahuman limits.\n"
        "• Cost: 15 Karma\n"
        "• Game Effect: Increase the natural and augmented maximum of the chosen attribute by 1.",
        "Sixth World Companion p.25",
    ),
    "exceptional attribute": (
        "You push one of your natural attributes beyond standard metatype limits.\n"
        "• Cost: 12 Karma\n"
        "• Game Effect: Increase the natural maximum of one Physical or Mental attribute by 1 (allowing you to raise it to the new maximum).",
        "CRB p.71",
    ),
    "inspire competence": (
        "You know how to motivate people to get the most out of their capabilities.\n"
        "• Cost: 11 Karma\n"
        "• Game Effect: For a Major Action, you may make an Influence (Leadership) + Charisma test to assist another character on a Teamwork test with any skill. Either you or the character that you assist (player choice) gains a point of Edge.",
        "Sixth World Companion p.133",
    ),
    "focused concentration": (
        "You know how to compartmentalize your mind and keep hold of arcane and emergent manipulations without straining yourself.\n"
        "• Cost: 12 Karma per level (max 3)\n"
        "• Game Effect: For each level of this quality, you may sustain one spell, ritual, or complex form without suffering the normal -2 sustaining penalty.",
        "CRB p.71",
    ),
    "injury prone": (
        "Whenever you get hurt, you get hurt bad.\n"
        "• Bonus: 15 Karma\n"
        "• Game Effect: Whenever you suffer damage from any source, take one extra box of the same type of damage (Physical or Stun).",
        "Sixth World Companion p.137",
    ),
    "hooder": (
        "You're driven to do what you can to help others.\n"
        "• Bonus: 5 Karma per level (max level 3)\n"
        "• Game Effect: You must donate at least 1,000 nuyen per level of this quality every month. The donation cannot go to other members of your team, and you take a -2 dice pool modifier on Negotiation tests to increase pay for runs that help the needy.",
        "Sixth World Companion p.137",
    ),
    "gear acquisition syndrome": (
        "When the going gets tough, the tough go shopping, or so they say. Well, it's certainly what you say!\n"
        "• Bonus: 5 Karma/level (max level 3)\n"
        "• Game Effect: You must have at least one skill specialization or expertise to be eligible for this quality. "
        "You are driven to purchase at least 1,000 nuyen per level of this quality in gear every month. "
        "If you fail to keep up with this, you become anxious or sad. Until you can satisfy your need to shop, "
        "you do not gain any bonus ranks from any skill specialization or expertise. "
        "The amount you must spend per month doesn't increase if you fall behind.",
        "Sixth World Companion p.137",
    ),
    "elemental attack": (
        "Type: P | Action: Major | Range: LOS | Duration: Instant\n"
        "Make a ranged combat attack using Magic + Agility. "
        "The attack has a DV of (Force)P Elemental and Attack Ratings of Near (Force x 2), Close (Force x 2) - 2, "
        "Medium (Force x 2) - 8, Far (Force x 2) - 10. Targets also suffer the elemental Status Effect: "
        "Zapped (Electricity), Burning (Fire), Corroded (Chemical), or Chilled (Cold).",
        "CRB p.223 / Street Wyrd p.121",
    ),
    "cosmetic control": (
        "Cost: 1.0 PP per level (max 2 levels) | Activation: Major Action\n"
        "Alter your body to change physical appearance (hair, gender markers, skin tone, facial features, height, weight). "
        "Level 1 allows changes within your metatype's normal range; Level 2 reaches beyond metaspecies limitations "
        "(ear shape, horns/tusks, height/size across human/elf/ork/dwarf/troll, and exotic skin/eye/hair patterns). "
        "Each level lowers the cost of Edge Boosts by 1 for Con tests (Acting, Disguise, Impersonation).",
        "Street Wyrd p.78-79",
    ),
    "linguistics": (
        "Cost: 0.25 PP | Activation: Passive\n"
        "Focus superhuman perception, memorization, mimicry, and empathy to learn languages after a minimum of 1 hour of exposure "
        "without spending Karma, gaining the Language skill at the Basic level. Also provides +1 bonus die to Perception tests "
        "to understand any language in which you are trained.",
        "Street Wyrd p.81",
    ),
    "contacts": (
        "Optical lenses worn directly on the eyes (Capacity 1–3). "
        "Equipped with Image Link (AR display), Flare Compensation (ignores glare/flash modifiers), and Thermographic Vision (heat-signature spectrum).",
        "CRB p.274",
    ),
    "earbuds": (
        "In-ear audio enhancement unit (Capacity 1–3) for wireless commlink audio routing and acoustic filtering.",
        "CRB p.275",
    ),
    "nanopaste disguise kit": (
        "Biotech cream filled with programmable nanites that adhere to skin and reshape facial contours, texture, and pigmentation for physical disguise.",
        "CRB p.280 / Body Shop",
    ),
    "nanocosmetics kit": (
        "Programmable cosmetic nanites that dynamically shift hair color, makeup, and skin tone on command to support social infiltration and identity masking.",
        "Smooth Operations / Body Shop",
    ),
    "savior medkit": (
        "Rating 6 advanced nanotech trauma medkit capable of stabilizing critical injuries and assisting Biotech/First Aid tests.",
        "Body Shop p.123",
    ),
    "virtual machine": (
        "Commlink/deck utility that expands concurrent program slots by +2 while increasing Matrix damage taken by +1 box.",
        "CRB p.185",
    ),
    "nanomask": (
        "Commlink app that coordinates programmable facial/cosmetic nanites to defeat biometric and facial recognition scanners.",
        "Smooth Operations p.118",
    ),
    "mefeed": (
        "Social media and persona-curation commlink application that continuously broadcasts and manages public SIN lifestyle feeds.",
        "Hack & Slash p.47",
    ),
    "natural hacker": (
        "Use Resonance in place of any non-Matrix mental attribute on Matrix actions and Matrix defense tests.",
        "Hack & Slash p.83",
    ),
    "sourceror": (
        "All Complex Form Threading tests reduce Fade Value by 2 (min 1); grants floor(Grade/2) free sustained CF slots and Control Virtual Life.",
        "Hack & Slash p.131",
    ),
    "sourcerors": (
        "All Complex Form Threading tests reduce Fade Value by 2 (min 1); grants floor(Grade/2) free sustained CF slots and Control Virtual Life.",
        "Hack & Slash p.131",
    ),
    "online fame": (
        "Gain +Rating dice on Influence or Con tests in the Matrix (+1 personal Heat at run end if invoked).",
        "Hack & Slash p.83",
    ),
    "fast friend": (
        "Newly acquired contacts start at Loyalty 2 instead of 1.",
        "Smooth Operations p.162",
    ),
    "candle in the darkness": (
        "Add +2 effective Loyalty to all individual (non-group) contacts.",
        "Smooth Operations p.161",
    ),
    "gear acquisition syndrome": (
        "Must spend 1,000 nuyen/level monthly on gear category or lose specialization/expertise bonuses until satisfied.",
        "Sixth World Companion p.137",
    ),
    "attack attribution": (
        "Major (Sustained, Fade: Hits) | Elec + RES | Willing persona ATK = hits (replaces lower)",
        "Hack & Slash p.62",
    ),
    "sleaze attribution": (
        "Major (Sustained, Fade: Hits) | Elec + RES | Willing persona SLZ = hits (replaces lower)",
        "Hack & Slash p.66",
    ),
    "hyperthreading": (
        "Major (Immediate, Fade: 3) | Elec + RES | Merge multiple CFs into 1 sustain slot (+1 Fade/extra CF)",
        "Hack & Slash p.131",
    ),
    "captivate audience": (
        "Major (Sustained) | Con [Perf] + RES vs INT + FW | 2x Edge cost for net hits rnds (100m VR; not silent)",
        "Hack & Slash p.73",
    ),
    "narcoject": (
        "Injection Toxin: Immediate, Power 15S Stun (no side effects).",
        "CRB p.122",
    ),
    "stream: technoshamans": (
        "Fade: WIL + CHA | CF: Loto | Compiling & Decompiling reduce Fade by 2; +1 service on Compiling; may compile hybrid sprites.",
        "Hack & Slash p.131 / CRB p.191",
    ),
    "designer": (
        "Self-designed home device grants +1 Data Processing or Pilot and 2 points of Noise Reduction.",
        "Hack & Slash p.119",
    ),
    "sensor upgrade": (
        "Adds +1 Sensor rating to any linked or inhabited vehicle, drone, or sensor array.",
        "Hack & Slash p.120",
    ),
    "pilot origins": (
        "Jump into drones/vehicles with Rating Control Rig bonus; load and run drone autosofts up to Data Processing rating.",
        "Hack & Slash p.120",
    ),
    "buddy system": (
        "Gain max 1 Edge/round when alone (negated in VR by nearby agent, sprite, or hitchhiker).",
        "Hack & Slash p.84",
    ),
    "sprite bane": (
        "Chosen sprite type gains +1 Edge against your Tasking tests, prioritizes you in combat, and imposes -2 dice on interactions/compiling.",
        "CRB p.79 / Berlin p.79",
    ),
    "hooder": (
        "Donate 1,000 nuyen/level monthly to non-teammates; -2 dice on Negotiation for extra pay on runs helping the needy.",
        "Sixth World Companion p.137",
    ),
    "new sprite type": (
        "Echo: Gain the ability to compile and register Assassin, Defender, Modular, and Primal sprites (see New Sprite Types, p. 72).",
        "Hack & Slash p.64",
    ),
    "sprite conduit": (
        "Echo: Able to form deep bonds with sprites, and through these bonds help register them into a more permanent form with expenditure of time and Karma.",
        "Hack & Slash p.65",
    ),
    "sprite symbiosis": (
        "Echo: Must have Sprite Conduit. Form a permanent symbiotic bond with registered ally sprite (Taz, Rating 6 Companion Sprite), sharing attributes (+4 augmented cap to ASDF), sprite powers, and continuous teamwork (+4d6). Ally sprite is undetectable except to entities with Resonance.",
        "Hack & Slash p.65 / p.79",
    ),
    "living network": (
        "Echo: Living Persona functions as a master PAN/WAN router capable of slaving devices and sharing network defense.",
        "Hack & Slash p.64",
    ),
    "transcendent network": (
        "Echo: Must have Living Network. When living persona functions as master device in a network, act as an advanced conduit for data, storing up to Submersion Grade in shared network Edge and broadcasting TacApps.",
        "Hack & Slash p.65",
    ),
    "overclocking": (
        "Echo: Accelerate living persona to act more quickly in the Matrix. Gain an additional Minor Action and +1D6 Initiative Dice while in hot-sim VR.",
        "CRB p.195",
    ),
    "resonance power: override": (
        "Major (Sustained, Fade: 3) | Elec + RES vs DR + FW | Take autopilot control; Pilot = RES",
        "CRB p.194 / Hack & Slash p.68",
    ),
    "override": (
        "Major (Sustained) | Elec + Lvl/RES vs DR + FW | Take autopilot control; Pilot = Lvl/RES",
        "CRB p.194 / Hack & Slash p.68",
    ),
    "phantom": (
        "Major (Sustained) | Elec + RES | Hides persona/device; hits = Matrix Percep threshold",
        "CRB p.194",
    ),
    "harmonize": (
        "Major (Sustained) | Con [Perf] + RES | -Hits Noise (100m, bypasses unnegatable); +Hits heal/repair; 1 box/rnd AI/Sprite",
        "Hack & Slash p.74",
    ),
    "death mark": (
        "Major (Sustained) | Crack + RES vs INT + FW | Link-lock VR target; biofeedback = Matrix DV + net hits direct",
        "Hack & Slash p.74",
    ),
    "diagnostics": (
        "Major (Sustained) | Elec + Lvl | +1 die/hit on Elec, Eng, or Pilot/repair for device",
        "CRB p.194",
    ),
    "fractal dream": (
        "Major (Sustained) | Crack + RES vs INT + DP | Traps VR persona / crashes IC for net hits rnds (VR only, SRMG p.66)",
        "Hack & Slash p.74",
    ),
    "blight": (
        "Injection Toxin: Immediate, Power 9S Stun (vs. Drain Resistance); strips Magic/powers & blocks Edge.",
        "Body Shop pp.112-113",
    ),
    "enhance autosofts": (
        "Major (Sustained, Fade: Hits) | Elec + RES | +1 die per 2 hits to autosofts on target device",
        "Hack & Slash p.64",
    ),
    "enhance autosoft": (
        "Major (Sustained, Fade: Hits) | Elec + RES | +1 die per 2 hits to autosofts on target device",
        "Hack & Slash p.64",
    ),
    "software emulator": (
        "Echo: Must have Living Network. Capable of running commlink apps, cyberprograms, and autosofts directly on living persona. Program slots equal to Submersion Grade.",
        "Hack & Slash p.68",
    ),
    "sprite link": (
        "Echo: Mind is more closely linked to sprites. When spending a task and a Minor Action to command a sprite to assist with a Matrix action, gain +1 Edge for that action.",
        "Hack & Slash p.64",
    ),
    "syntax error": (
        "Echo: When aware of a Matrix action targeting an icon you are also aware of, spend a Minor Anytime Action to provide the target with bonus dice equal to your Submersion Grade on their defense test. You may also attempt to reduce or cancel a sustained complex form or sprite power you are aware of (Electronics + Resonance + Submersion Grade vs. Logic + Resonance).",
        "Hack & Slash p.69",
    ),
    "technoregeneration": (
        "Major (Permanent, Fade: Hits) | Elec + RES | Heals 1 Matrix box/hit on device (1 Wild Die until 1h maintenance)",
        "Hack & Slash p.67",
    ),
    "cleaner": (
        "Major (Permanent, Fade: 2) | Elec + RES | -1 Overwatch Score per hit",
        "CRB p.190",
    ),
    "diffusion": (
        "Major (Sustained, Fade: 4) | Elec + RES vs WIL + FW | -1 target Firewall per net hit (min 1)",
        "CRB p.190 / Shadow Cast p.85",
    ),
    "puppeteer": (
        "Major (Sustained, Fade: 5) | Elec + RES vs WIL + FW | Control Device without required access",
        "CRB p.190",
    ),
    "cyber spike": (
        "Major (Sustained, Fade: Hits) | Elec + RES vs BOD + ESS | 1P/net hit + stresses wireless cyberware 1 rnd",
        "Hack & Slash p.63",
    ),
    "resonance wires": (
        "Major (Sustained, Fade: 2) | Elec + RES (2 + Noise) | Remote direct connection ignoring wireless-off",
        "Hack & Slash p.66",
    ),
    "enlighten automaton": (
        "Major (Sustained, Fade: Hits) | Elec + RES | +Hits Pilot/Sensor (up to 2x, +4 aug cap) on non-jumped drone",
        "Hack & Slash p.64",
    ),
    "resonance spike": (
        "Major (Immediate, Fade: 4) | Crack + RES vs WIL + FW | 1 unresisted Matrix DV per net hit",
        "CRB p.190 / Shadow Cast p.85",
    ),
    "dissonant technomancer": (
        "Cost: 15 Karma (30 Post-Chargen). Choose a preferred target category (Devices).\n"
        "• Game Effect: Halves/reduces Edge Boost costs by 1 (min 1) on Matrix actions and Complex Forms targeting Devices, adds +1 Wild Die to device-targeting tests, and reduces Fading by hits rolled on the Wild Die.",
        "Shadow Cast p.84-85 / SRMG p.37",
    ),
    "dissonance diffusion": (
        "Cost: 5 Karma (10 Post-Chargen).\n"
        "• Game Effect: Diffusion may affect multiple Matrix attributes simultaneously. At least 1 net hit must be applied to Firewall; additional net hits may reduce whichever Matrix attributes you choose by 1 (minimum 1) while sustained.",
        "Shadow Cast p.85",
    ),
    "dissonance spike": (
        "Cost: 5 Karma (10 Post-Chargen).\n"
        "• Game Effect: Resonance Spike also deals lethal biofeedback damage and inflicts 1 point of uncurable Matrix Noise per point of unresisted damage (Matrix and physical) for 1d6 minutes if the target survives, persisting even through reboot. Can be hyperthreaded with Resonance Spike.",
        "Shadow Cast p.85",
    ),
    "dissonance stigma": (
        "Bonus: 5 Karma.\n"
        "• Game Effect: Other technomancers easily detect your connection to the Dissonance; if observed by non-Dissonant technomancers during a run, apply +4 personal Heat modifier at run end and reduce Astral (Assensing) thresholds against you by Submersion Grade.",
        "Shadow Cast p.86-87",
    ),
}
CANONICAL_COMPLEX_FORMS: Dict[str, Dict[str, Any]] = {
    "attack attribution": {"fading": -1, "duration": "Sustained", "target": "Persona", "page": "Hack & Slash p.62"},
    "sleaze attribution": {"fading": -1, "duration": "Sustained", "target": "Persona", "page": "Hack & Slash p.66"},
    "hyperthreading": {"fading": 3, "duration": "Immediate", "target": "Persona", "page": "Hack & Slash p.131"},
    "puppeteer": {"fading": 5, "duration": "Sustained", "target": "Device", "page": "CRB p.190"},
    "diffusion": {"fading": 4, "duration": "Sustained", "target": "Device", "page": "CRB p.190"},
    "cleaner": {"fading": 2, "duration": "Permanent", "target": "Device", "page": "CRB p.190"},
    "cyber spike": {"fading": -1, "duration": "Immediate", "target": "Device", "page": "Hack & Slash p.63"},
    "resonance spike": {"fading": 4, "duration": "Immediate", "target": "Device", "page": "CRB p.190"},
    "technoregeneration": {"fading": -1, "duration": "Permanent", "target": "Electronic Device", "page": "Hack & Slash p.67"},
    "resonance wires": {"fading": 2, "duration": "Sustained", "target": "Device", "page": "Hack & Slash p.66"},
    "enlighten automaton": {"fading": -1, "duration": "Sustained", "target": "Device", "page": "Hack & Slash p.64"},
}



def _clean_rule_markdown(content: str) -> str:
    """Strip YAML frontmatter, neighboring spell bleed, and markdown headers from a `rules` chunk."""
    if not content:
        return ""
    # Remove YAML frontmatter
    text = re.sub(r"^---\s*\n.*?\n---\s*\n?", "", content, flags=re.DOTALL)
    # If this is a spell chunk containing "RANGE TYPE DURATION DV", trim any preceding
    # paragraph bleed from the previous spell on the same two-column page.
    m_spell_hdr = re.search(r"(RANGE\s+TYPE\s+DURATION\s+DV\b.*)", text, flags=re.DOTALL)
    if m_spell_hdr:
        text = m_spell_hdr.group(1)
    # Remove leading markdown headers (# / ## / ###)
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue
        lines.append(s)
    cleaned = "\n".join(lines).strip()
    # Rejoin two-column PDF hyphenation artifacts (e.g. "Electron- ics" -> "Electronics")
    cleaned = re.sub(r"([A-Za-z])-\s+([a-z])", r"\1\2", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    # Collapse 3+ newlines into 2
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned


def _lookup_rule_text_and_page(
    conn: Optional[sqlite3.Connection],
    name: str,
    chapter_hint: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Search `CANONICAL_RULE_DESCRIPTIONS` first (to avoid two-column PDF shifts),
    then query the `rules` vault table for the official rulebook description and
    page reference for a spell, adept power, quality, metamagic, or gear item.
    Returns (cleaned_description, source_and_page).
    """
    if not name:
        return "", ""
    clean_name = re.sub(r"\s*\(.*?\)", "", str(name)).strip()
    clean_name = re.sub(r"\s+(?:Rating|R)?\s*\d+$", "", clean_name, flags=re.I).strip()
    if not clean_name:
        return "", ""

    canon = CANONICAL_RULE_DESCRIPTIONS.get(clean_name.lower())
    if canon:
        return canon

    if conn is None:
        return "", ""

    try:
        cur = conn.cursor()
        # Try exact or prefix topic match first, prioritizing Hong Kong / Seattle / Core
        cur.execute(
            """
            SELECT source, page, chapter, topic, content
            FROM rules
            WHERE LOWER(topic) = LOWER(?)
               OR LOWER(topic) LIKE LOWER(?)
            ORDER BY
                CASE
                    WHEN LOWER(topic) = LOWER(?) THEN 0
                    ELSE 1
                END,
                CASE
                    WHEN source LIKE '%Hong Kong%' THEN 0
                    WHEN source LIKE '%Seattle%' THEN 1
                    WHEN source LIKE '%Berlin%' THEN 2
                    ELSE 3
                END
            LIMIT 8
            """,
            (clean_name, f"{clean_name}%", clean_name),
        )
        rows = [dict(r) for r in cur.fetchall()]
        if not rows:
            return "", ""

        chosen = rows[0]
        if chapter_hint:
            for r in rows:
                if chapter_hint.lower() in str(r.get("chapter") or "").lower():
                    chosen = r
                    break

        desc = _clean_rule_markdown(str(chosen.get("content") or ""))
        src = str(chosen.get("source") or "").strip()
        pg = str(chosen.get("page") or "").strip()
        page_label = f"{src} p.{pg}" if (src and pg and pg != "None") else src
        return desc, page_label
    except Exception:
        return "", ""


def _format_page(source: Any, page: Any = "", fallback_page: str = "") -> str:
    """Format book source and page string cleanly for Roll20 notes."""
    src_str = str(source or "").strip()
    pg_str = str(page or "").strip()
    fb_str = str(fallback_page or "").strip()

    def _has_book_ref(s: str) -> bool:
        if not s:
            return False
        if "/" in s:
            return True
        return bool(re.search(r"[A-Za-z]{2,}", re.sub(r"^p\.\s*", "", s)))

    if pg_str:
        if _has_book_ref(pg_str):
            return pg_str
        clean_pg = re.sub(r"^p\.\s*", "", pg_str)
        return f"{src_str} p.{clean_pg}" if src_str else pg_str
    if fb_str:
        if _has_book_ref(fb_str) or "p." in fb_str or not src_str:
            return fb_str
        return f"{src_str} p.{fb_str}"
    return src_str


def _combine_descriptions(char_notes: str, rule_desc: str) -> str:
    """Combine character-specific notes with official rulebook description cleanly."""
    c_clean = (char_notes or "").strip()
    r_clean = (rule_desc or "").strip()
    if c_clean and r_clean:
        if c_clean.lower() in r_clean.lower():
            return r_clean
        return f"{c_clean}\n\n{r_clean}"
    return c_clean or r_clean


def _parse_float(val: Any, default: float = 0.0) -> float:
    """Safely extract a float from int/float or strings like '2.0 PP' or '0.24'."""
    if isinstance(val, (int, float)):
        return float(val)
    if not val:
        return default
    m = re.search(r"[-+]?\d+(?:\.\d+)?", str(val))
    return float(m.group(0)) if m else default


def _parse_int(val: Any, default: int = 0) -> int:
    """Safely extract an integer from int/float or strings like 'Rating 4' or '3'."""
    if isinstance(val, (int, float)):
        return int(val)
    if not val:
        return default
    m = re.search(r"[-+]?\d+", str(val))
    return int(m.group(0)) if m else default


def _stringify_accessory_item(item: Any) -> str:
    """Convert an accessory/modification entry (str or dict) into a clean display string."""
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        if "name" in item:
            r = item.get("rating")
            return f"{item['name']} (R{r})" if r else str(item["name"]).strip()
        parts = [f"{k}: {v}" for k, v in item.items()]
        return ", ".join(parts).strip()
    return str(item).strip()


def _resolve_attribute_from_block(
    attrs_block: Dict[str, Any],
    sub_block_name: str,
    attr_key: str,
    default_val: int = 1,
) -> Tuple[int, int]:
    """
    Resolve (base, effective) integer values for an attribute, supporting both:
    - Flat schema: `attributes: {body: 2, charisma: 10, ...}`
    - Nested schema: `attributes: {physical: {body: {base: 2, effective: 4}}, ...}`
    """
    raw_val = attrs_block.get(attr_key)
    if raw_val is None:
        sub = attrs_block.get(sub_block_name)
        if isinstance(sub, dict):
            raw_val = sub.get(attr_key)

    if isinstance(raw_val, dict):
        base = _parse_int(raw_val.get("base", raw_val.get("value", default_val)), default_val)
        eff = _parse_int(
            raw_val.get("effective", raw_val.get("augmented", raw_val.get("total", base))),
            base,
        )
        return base, eff
    if isinstance(raw_val, (int, float)):
        val = int(raw_val)
        return val, val
    return default_val, default_val


def _normalize_aug_quality(grade: Any) -> str:
    """
    Map cyberware/bioware grade strings to Roll20's `aug_grades` lookup keys:
    'STANDARD', 'ALPHA', 'BETA', 'DELTA', 'USED'.
    """
    g = str(grade or "Standard").strip().upper()
    if "DELTA" in g:
        return "DELTA"
    if "BETA" in g:
        return "BETA"
    if "ALPHA" in g:
        return "ALPHA"
    if "USED" in g or "OMEGA" in g or "EXO" in g:
        return "USED"
    return "STANDARD"


def _normalize_spell_category(cat: Any) -> str:
    """
    Map spell category to Roll20's `spell_categories` lookup keys:
    'Combat spells', 'Detection spells', 'Heal spells', 'Illusion spells', 'Manipulation spells'.
    """
    c = str(cat or "").strip().lower()
    if "combat" in c:
        return "Combat spells"
    if "detect" in c:
        return "Detection spells"
    if "heal" in c or "health" in c:
        return "Heal spells"
    if "illusion" in c:
        return "Illusion spells"
    if "manipulat" in c:
        return "Manipulation spells"
    return "Manipulation spells"


def _normalize_spell_duration(dur: Any) -> str:
    """
    Map spell duration to Roll20's `spell_duration` lookup keys:
    'Instantaneous', 'Sustained', 'Limited', 'Permanent'.
    """
    d = str(dur or "").strip().lower()
    if "sustain" in d:
        return "Sustained"
    if "perm" in d:
        return "Permanent"
    if "limit" in d or "spec" in d:
        return "Limited"
    return "Instantaneous"


def _normalize_spell_range(rng: Any, is_area: bool = False) -> str:
    """
    Map spell range to Roll20's `spell_range` lookup keys:
    'Line of sight', 'Line of sight (Area)', 'Special', 'Touch'.
    """
    r = str(rng or "").strip().lower()
    if "touch" in r or r == "t":
        return "Touch"
    if "spec" in r:
        return "Special"
    if "(a)" in r or "area" in r or is_area:
        return "Line of sight (Area)"
    return "Line of sight"


def _normalize_spell_type(stype: Any) -> str:
    """
    Map spell type to Roll20's `spell_types` lookup keys: 'Physical', 'Mana'.
    """
    t = str(stype or "").strip().lower()
    if "phys" in t or t == "p":
        return "Physical"
    return "Mana"


def _extract_spell_features(
    spell: Dict[str, Any], db_row: Optional[Dict[str, Any]]
) -> List[str]:
    """
    Extract Roll20 spell feature keys:
    'direct', 'indirect', 'sense_single', 'sense_multi', 'area'.
    """
    features: List[str] = []
    raw_feats = spell.get("features") or []
    if isinstance(raw_feats, list):
        for f in raw_feats:
            fl = str(f).strip().lower()
            if fl in ("direct", "indirect", "sense_single", "sense_multi", "area"):
                features.append(fl)

    text_blob = " ".join(
        str(x or "")
        for x in (
            spell.get("name"),
            spell.get("range"),
            spell.get("effect"),
            spell.get("notes"),
            spell.get("description"),
            (db_row or {}).get("raw_xml"),
        )
    ).lower()

    if "indirect" in text_blob and "indirect" not in features:
        features.append("indirect")
    elif "direct" in text_blob and "direct" not in features:
        features.append("direct")

    if (
        "(a)" in str(spell.get("range", "")).lower()
        or "area" in str(spell.get("range", "")).lower()
        or "area" in str((db_row or {}).get("range", "")).lower()
    ) and "area" not in features:
        features.append("area")

    return features


def _normalize_adept_activation(act: Any, raw_xml: str = "") -> str:
    """
    Map adept power activation to Roll20's `power_activations` lookup keys:
    'MAJOR_ACTION', 'MINOR_ACTION', 'PASSIVE'.
    """
    text = f"{act or ''} {_parse_xml_attr(raw_xml, 'activation')}".strip().lower()
    if "major" in text:
        return "MAJOR_ACTION"
    if "minor" in text:
        return "MINOR_ACTION"
    return "PASSIVE"


def _normalize_cf_duration(dur: Any) -> str:
    """
    Map complex form duration to Roll20's `cf_durations` lookup keys:
    'Sustained', 'Immediate', 'Permanent'.
    """
    d = str(dur or "").strip().lower()
    if "sustain" in d:
        return "Sustained"
    if "perm" in d:
        return "Permanent"
    return "Immediate"


def _normalize_weapon_skill(skill: Any, category: Any = "", is_melee: bool = False) -> str:
    """
    Map weapon skill/category to one of Roll20's valid `weapon_skills` keys:
    'firearms', 'exotic_weapons', 'athletics', 'close_combat', 'engineering'.
    """
    s = str(skill or "").strip().lower().replace(" ", "_")
    if s in VALID_WEAPON_SKILLS:
        return s
    cat = str(category or "").strip().lower()
    if "exotic" in s or "exotic" in cat:
        return "exotic_weapons"
    if "throw" in s or "throw" in cat or "archery" in cat or "athletics" in s:
        return "athletics"
    if "gunnery" in s or "engineer" in s:
        return "engineering"
    if is_melee or any(k in cat for k in ("blade", "club", "unarmed", "melee", "close")):
        return "close_combat"
    return "firearms"


def _normalize_attack_rating(ar: Any, is_melee: bool = False) -> str:
    """
    Ensure weapon attackRating is always a 5-element slash-separated string
    'C/N/M/F/E' (e.g., '9/8/6/-/-' or '8/-/-/-/-').
    """
    if isinstance(ar, (list, tuple)):
        parts = [str(x).strip() if str(x).strip() not in ("", "0", "None") else "-" for x in ar]
    else:
        raw = str(ar or "").strip()
        if "/" in raw:
            parts = [p.strip() or "-" for p in raw.split("/")]
        elif raw and raw != "0":
            parts = [raw, "-", "-", "-", "-"]
        else:
            parts = ["-", "-", "-", "-", "-"]

    while len(parts) < 5:
        parts.append("-")
    return "/".join(parts[:5])


def _clean_qmd_line_text(line: str) -> str:
    """Strip inline Quarto `{python} ...` code, backticks, and markdown formatting."""
    cleaned = re.sub(r"`\s*\{?python[^`]*\}?\s*`", "", line)
    cleaned = re.sub(r"\{python[^}]*\}", "", cleaned)
    cleaned = re.sub(r"`[^`]*`", "", cleaned)
    cleaned = re.sub(r"\*+", "", cleaned)
    cleaned = re.sub(r"^[\s\-•*]+", "", cleaned)
    return cleaned.strip().rstrip(":").strip()


def _parse_chargen_contacts_from_build_qmd(char_repo_path: Optional[str]) -> List[Dict[str, Any]]:
    """
    Parse chargen contacts from `core/character_build.qmd` (e.g. `* Vincent Grisome (C5 L3)`)
    so starting contacts are included alongside mission contacts on the Roll20 Social tab.
    """
    contacts: List[Dict[str, Any]] = []
    if not char_repo_path or not os.path.exists(char_repo_path):
        return contacts

    build_path = os.path.join(char_repo_path, "core", "character_build.qmd")
    if not os.path.exists(build_path):
        return contacts

    try:
        with open(build_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        return contacts

    in_contacts = False
    current_region = ""
    region_code_map = {
        "seattle": "SEA",
        "new orleans": "NOLA",
        "hong kong": "HK",
        "amsterdam": "AMS",
        "other": "ORG",
    }

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            header = stripped[4:].strip().lower()
            if header == "contacts":
                in_contacts = True
                continue
            elif in_contacts and header == "other":
                current_region = "ORG"
                continue
            elif header.endswith("contacts"):
                in_contacts = True
                reg_prefix = header.replace("contacts", "").strip()
                current_region = region_code_map.get(reg_prefix, reg_prefix.upper())
                continue
            elif in_contacts:
                in_contacts = False
                continue

        if not in_contacts:
            continue

        if stripped.startswith("#### "):
            reg_title = stripped[5:].strip().lower().replace("contacts", "").strip()
            current_region = region_code_map.get(reg_title, reg_title.upper())
            continue

        if raw_line.startswith("* ") or raw_line.startswith("- "):
            clean_txt = _clean_qmd_line_text(stripped)
            m = re.match(
                r"^(.+?)\s*\((?:([^,()]+),\s*)?C\s*(\d+)\s+L\s*(\d+)\)(?:\s*:\s*(.*))?$",
                clean_txt,
                re.IGNORECASE,
            )
            if m:
                cname = m.group(1).strip()
                paren_role = (m.group(2) or "").strip()
                conn_val = int(m.group(3))
                loy_val = int(m.group(4))
                role_desc = (m.group(5) or paren_role or "").strip()
                contacts.append(
                    {
                        "name": cname,
                        "connection": conn_val,
                        "loyalty": loy_val,
                        "favors": 0,
                        "type": role_desc or "Chargen Contact",
                        "region": current_region,
                        "description": f"Character Creation Contact ({current_region})"
                        + (f" — {role_desc}" if role_desc else ""),
                    }
                )

    return contacts


def _parse_extra_purchases_matrix_and_gear(char_repo_path: Optional[str]) -> Dict[str, Any]:
    """
    Parse `character_purchases.qmd` (if available) to pick up commlinks, cyberdecks,
    software library programs (basic, hacking, rigger, autosofts, knowsofts, commlink apps),
    sensor sub-items, and special contracts/subscriptions.
    """
    result: Dict[str, Any] = {
        "matrix_devices": [],
        "commlink_apps": [],
        "programs": [],
        "extra_gear": [],
    }
    if not char_repo_path or not os.path.exists(char_repo_path):
        return result

    qmd_path = os.path.join(char_repo_path, "core", "character_purchases.qmd")
    if not os.path.exists(qmd_path):
        qmd_path = os.path.join(char_repo_path, "chapters", "character_purchases.qmd")
    if not os.path.exists(qmd_path):
        return result

    try:
        with open(qmd_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        return result

    current_section = ""
    current_sub_group = ""
    current_device: Optional[Dict[str, Any]] = None
    current_artifact: Optional[Dict[str, Any]] = None

    def _extract_gear_entry(raw_clean: str, category: str) -> Dict[str, Any]:
        txt = raw_clean.strip()
        notes_parts: List[str] = []
        m_note = re.search(
            r"\s*\(([^)]*(?:Initial|Restock|SRM|CMP|SMH|Provided by|Mission|Loot|Asset|Data|Glade)[^)]*)\)\s*$",
            txt,
            re.IGNORECASE,
        )
        if m_note:
            notes_parts.append(m_note.group(1).strip())
            txt = txt[: m_note.start()].strip()

        qty = 1
        m_qty = re.search(r"\s+\bx(\d+)\b", txt, re.IGNORECASE)
        if m_qty:
            qty = int(m_qty.group(1))
            txt = (txt[: m_qty.start()] + txt[m_qty.end() :]).strip()

        rating: Any = ""
        m_rat = re.search(r"\s*\((?:Rating|R)\s*(\d+)\)\s*$", txt, re.IGNORECASE)
        if m_rat:
            rating = int(m_rat.group(1))
            txt = txt[: m_rat.start()].strip()
        else:
            m_rat_bare = re.search(r"\s+(?:Rating|R)\s*(\d+)\b", txt, re.IGNORECASE)
            if m_rat_bare:
                rating = int(m_rat_bare.group(1))
                txt = (txt[: m_rat_bare.start()] + txt[m_rat_bare.end() :]).strip()

        return {
            "name": txt.strip(),
            "rating": rating,
            "quantity": qty,
            "category": category,
            "notes": " ".join(notes_parts).strip(),
        }

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("---"):
            continue
        if stripped.startswith("### "):
            current_section = stripped[4:].strip().lower()
            current_sub_group = ""
            current_device = None
            current_artifact = None
            continue

        is_top_bullet = bool(re.match(r"^[\*\-]\s+", raw_line))
        is_sub_bullet = bool(re.match(r"^\s+[\*\-]\s+", raw_line))

        if "electronic" in current_section and not any(
            k in current_section for k in ("matrix", "commlink", "software")
        ):
            if is_top_bullet:
                clean_txt = _clean_qmd_line_text(stripped)
                if clean_txt:
                    result["extra_gear"].append(_extract_gear_entry(clean_txt, "Electronics"))

        elif any(
            k in current_section
            for k in ("matrix", "electronic", "commlink", "software", "cyberprogram", "datasoft")
        ):
            if is_top_bullet:
                current_device = None
                current_sub_group = ""
                clean_txt = _clean_qmd_line_text(stripped)
                low_txt = clean_txt.lower()
                if "software library" in low_txt:
                    current_sub_group = "programs"
                    continue
                if "cyberprogram" in low_txt and "datasoft" not in low_txt:
                    current_sub_group = "cyberprograms_inline"
                    continue
                if "datasoft" in low_txt or "linguasoft" in low_txt:
                    current_sub_group = "datasofts"
                    continue
                if "autosoft" in low_txt:
                    current_sub_group = "autosofts"
                    continue
                if "knowsoft" in low_txt:
                    current_sub_group = "knowsofts"
                    continue
                if "commlink app" in low_txt or "utilities" in low_txt:
                    current_sub_group = "apps"
                    continue
                if "sensor" in low_txt or "audio / visual" in low_txt:
                    current_sub_group = "sensors"
                    continue
                if "data structure" in low_txt:
                    current_sub_group = "ignore"
                    continue
                if low_txt == "other" or low_txt.startswith("other "):
                    current_sub_group = "matrix_other"
                    continue

                m_dr = re.search(r"Device Rating\s*(\d+)", clean_txt, re.IGNORECASE)
                if m_dr:
                    dr = int(m_dr.group(1))
                    m_qty = re.search(r"\bx(\d+)\b", clean_txt, re.IGNORECASE)
                    qty = int(m_qty.group(1)) if m_qty else 1
                    dev_name = clean_txt.split("(")[0].strip()
                    if qty > 1:
                        dev_name = f"{dev_name} (x{qty})"
                    current_device = {
                        "name": dev_name,
                        "deviceRating": dr,
                        "subType": "CYBERDECK" if "deck" in low_txt else "COMMLINK",
                        "description": clean_txt,
                        "accessories": [],
                    }
                    result["matrix_devices"].append(current_device)
                    current_sub_group = "device_mods"
                    continue

                if current_section == "commlink apps":
                    app_name = re.sub(r"\s*\([^)]+\)\s*$", "", clean_txt).strip()
                    result["commlink_apps"].append(
                        {"name": app_name, "page": "CRB/HS", "description": ""}
                    )
            elif is_sub_bullet:
                sub_txt = _clean_qmd_line_text(stripped)
                if not sub_txt:
                    continue
                sub_low = sub_txt.lower()
                if current_sub_group == "datasofts":
                    backticks = re.findall(r"`([^`]+)`", stripped)
                    item_tok = (backticks[0] if backticks else sub_txt).strip()
                    if "personal assistant" in item_tok.lower():
                        result["programs"].append(
                            {
                                "name": item_tok,
                                "page": "Hack & Slash p.58",
                                "description": "Commlink App",
                            }
                        )
                        result["commlink_apps"].append(
                            {"name": item_tok, "page": "CRB/HS", "description": "Commlink App"}
                        )
                    continue
                if current_sub_group == "cyberprograms_inline":
                    rhs = re.split(r":\*?\s+", stripped, maxsplit=1)
                    body = rhs[1] if len(rhs) > 1 else stripped
                    body = re.sub(r"\*\([^)]*\)\*", "", body)
                    for p_tok in re.findall(r"`([^`]+)`", body):
                        p_name = p_tok.strip()
                        if p_name and "¥" not in p_name:
                            result["programs"].append(
                                {
                                    "name": p_name,
                                    "page": "CRB / Hack & Slash",
                                    "description": "Matrix Program",
                                }
                            )
                    continue
                if sub_low in ("basic programs", "hacking programs"):
                    if current_sub_group == "programs":
                        current_sub_group = "programs"
                    continue
                if sub_low == "rigger programs":
                    current_sub_group = "rigger_programs"
                    continue
                if sub_low == "knowledge":
                    continue
                if current_sub_group == "device_mods" and current_device is not None:
                    m_r = re.search(r"\((?:Rating|R)\s*(\d+)\)", sub_txt, re.I)
                    r_val = int(m_r.group(1)) if m_r else 0
                    mod_clean = re.sub(
                        r"\s*\((?:Rating|R)\s*\d+\)", "", sub_txt, flags=re.I
                    ).strip()
                    current_device["accessories"].append({"name": mod_clean, "rating": r_val})
                elif current_sub_group in ("programs", "apps"):
                    result["programs"].append(
                        {
                            "name": sub_txt,
                            "page": "CRB / Hack & Slash",
                            "description": f"Matrix Program ({'Commlink App' if current_sub_group == 'apps' else 'Basic / Hacking'})",
                        }
                    )
                    if current_sub_group == "apps":
                        result["commlink_apps"].append(
                            {"name": sub_txt, "page": "CRB/HS", "description": "Commlink App"}
                        )
                elif current_sub_group == "autosofts":
                    # Rating 9 Autosofts go on the Gear tab (Software Emulator rules);
                    # base Knowledge / Language autosoft templates live in Knowledge Skills.
                    if "r9" in sub_low or "rating 9" in sub_low:
                        is_emulated = any(
                            em in sub_low
                            for em in ("clearsight", "close combat", "evasion", "maneuvering", "stealth", "targeting", "tracking")
                        )
                        result["extra_gear"].append(
                            {
                                "name": sub_txt,
                                "rating": 9,
                                "quantity": 1,
                                "category": "AUTOSOFT",
                                "notes": (
                                    "Rating 9 Autosoft (learned via Software Emulator Echo, 1 Karma; always slotted across Living Persona / emulation slots)."
                                    if is_emulated
                                    else "Rating 9 Autosoft (always slotted via Living Persona / Software Emulator)."
                                ),
                            }
                        )
                elif current_sub_group == "sensors":
                    m_r = re.search(r"\((?:Rating|R)\s*(\d+)", sub_txt, re.I)
                    r_val = int(m_r.group(1)) if m_r else ""
                    result["extra_gear"].append(
                        {
                            "name": sub_txt,
                            "rating": r_val,
                            "quantity": 1,
                            "category": "Sensor / Audio-Visual",
                        }
                    )
                elif current_sub_group == "matrix_other":
                    if any(sw_k in sub_low for sw_k in ("linguasoft", "mapsoft", "shopsoft")):
                        continue
                    result["extra_gear"].append(
                        _extract_gear_entry(sub_txt, "Software / Matrix Asset")
                    )

        elif "other supplies" in current_section:
            if is_top_bullet:
                clean_txt = _clean_qmd_line_text(stripped)
                if clean_txt:
                    result["extra_gear"].append(
                        _extract_gear_entry(clean_txt, "Supplies / Medical & Toxins")
                    )

        elif "courtly regalia" in current_section or "mission artifact" in current_section:
            if is_top_bullet:
                clean_txt = _clean_qmd_line_text(stripped)
                if clean_txt:
                    current_artifact = _extract_gear_entry(clean_txt, "Mission Artifact / Regalia")
                    result["extra_gear"].append(current_artifact)
            elif is_sub_bullet and current_artifact is not None:
                sub_txt = _clean_qmd_line_text(stripped)
                if sub_txt:
                    prev_notes = current_artifact.get("notes") or ""
                    current_artifact["notes"] = (
                        f"{prev_notes} {sub_txt}".strip() if prev_notes else sub_txt
                    )
                    if current_artifact.get("rating", "") == "":
                        m_art_r = re.search(r"\bRating\s*(\d+)\b", sub_txt, re.IGNORECASE)
                        if m_art_r:
                            current_artifact["rating"] = int(m_art_r.group(1))

        elif (
            "special asset" in current_section
            or "subscription" in current_section
            or "contract" in current_section
        ):
            if is_top_bullet:
                clean_txt = _clean_qmd_line_text(stripped)
                if clean_txt:
                    name_part = clean_txt.split(":")[0].strip()
                    notes_part = clean_txt.split(":", 1)[1].strip() if ":" in clean_txt else ""
                    result["extra_gear"].append(
                        {
                            "name": name_part,
                            "rating": "",
                            "quantity": 1,
                            "category": "Contract / Service",
                            "notes": notes_part,
                        }
                    )

    return result


def _collect_skill_influences(char_data: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Build a mapping of active skill_id -> list of modifier descriptions from
    `modifiers`, `synergies` (foci, mentor spirit), `adept_powers`, `augmentations`,
    and equipped matrix devices.
    """
    influences: Dict[str, List[str]] = {}
    skill_ratings: Dict[str, int] = {}
    for sk in char_data.get("skills") or []:
        if not isinstance(sk, dict):
            continue
        sk_rating = _parse_int(sk.get("rating"), 0)
        for key_field in ("id", "name"):
            k = str(sk.get(key_field) or "").strip().lower().replace(" ", "_")
            if k:
                skill_ratings[k] = sk_rating

    def add_inf(skill_id: str, text: str) -> None:
        bucket = influences.setdefault(skill_id, [])
        if not any(text.lower() == x.lower() for x in bucket):
            bucket.append(text)

    def _format_mod_label(
        mname: str, val: int, mnotes: str, target_sk: Optional[str] = None
    ) -> str:
        clean_name = mname
        clean_notes = mnotes
        if target_sk:
            sk_display = target_sk.replace("_", " ")
            sk_pat = re.compile(rf"\s*\(\s*{re.escape(sk_display)}\s*\)", re.IGNORECASE)
            clean_name = sk_pat.sub("", clean_name).strip()
            clean_notes = sk_pat.sub("", clean_notes).strip()

        redundant_note_pat = re.compile(
            r"^(?:[+-]?\d+\s*(?:d6|dice)?(?:\s+(?:to|for)\s+(?:res|resonance)(?:\s+attribute)?)?|(?:res|resonance)\s*[+-]\d+)\.?$",
            re.IGNORECASE,
        )
        if redundant_note_pat.match(clean_notes) or clean_notes.lower() == clean_name.lower():
            clean_notes = ""

        eff_val = val
        if target_sk and "clamped to" in clean_notes.lower():
            sk_rating = skill_ratings.get(target_sk)
            if sk_rating is not None:
                if eff_val <= 0:
                    m_bonus = re.search(r"\+(\d+)", clean_notes)
                    if m_bonus:
                        eff_val = int(m_bonus.group(1))
                if eff_val > 0:
                    eff_val = min(eff_val, sk_rating)
                    return f"{clean_name} ({eff_val:+d}d6, clamped to skill rating {sk_rating})"

        val_str = f"{eff_val:+d}d6" if eff_val else ""
        if val_str and clean_notes:
            return f"{clean_name} ({val_str}: {clean_notes})"
        if val_str:
            return f"{clean_name} ({val_str})"
        if clean_notes:
            return f"{clean_name} ({clean_notes})"
        return clean_name

    for mod in char_data.get("modifiers") or []:
        if not isinstance(mod, dict) or not mod.get("enabled", True):
            continue
        mname = str(mod.get("name") or "Modifier").strip()
        target = str(mod.get("target") or "").strip().lower()
        val = _parse_int(mod.get("value"), 0)
        mnotes = str(mod.get("notes") or "").strip()

        if target.startswith("skill:"):
            sk_key = target.split(":", 1)[1].strip().replace(" ", "_")
            if sk_key in ROLL20_ACTIVE_SKILLS:
                # No ally sprite or teamwork bonus applies to Tasking itself.
                if sk_key == "tasking" and ("teamwork" in mname.lower() or "symbiosis" in mname.lower()):
                    continue
                add_inf(sk_key, _format_mod_label(mname, val, mnotes, sk_key))
        elif target == "attribute:magic":
            for m_sk in ("sorcery", "conjuring", "enchanting", "astral"):
                add_inf(m_sk, _format_mod_label(mname, val, mnotes, m_sk))
        elif target == "attribute:resonance":
            for r_sk in ("tasking", "cracking", "electronics"):
                add_inf(r_sk, _format_mod_label(mname, val, mnotes, r_sk))
        elif target in ("matrix_actions", "all_matrix_actions"):
            for r_sk in ("cracking", "electronics", "tasking"):
                add_inf(r_sk, _format_mod_label(mname, val, mnotes, r_sk))

    synergies = char_data.get("synergies") or {}
    if isinstance(synergies, dict):
        for focus in synergies.get("foci") or []:
            if not isinstance(focus, dict):
                continue
            fname = str(focus.get("name") or "Focus").strip()
            if "oracle" in fname.lower():
                continue
            fname_base = re.sub(r"\s*\([^)]*\)", "", fname).strip().lower() or fname.lower()
            frating = _parse_int(focus.get("rating", focus.get("force", 0)), 0)
            fmods = focus.get("modifiers") or {}
            bonus = _parse_int(
                fmods.get("magic_dice") if isinstance(fmods, dict) else frating, frating
            )
            if bonus > 0:
                label = f"{fname} (+{bonus}d6)"
                if "resonance" in fname.lower():
                    for r_skill in ("tasking", "cracking", "electronics"):
                        if not any(fname_base in x.lower() for x in influences.get(r_skill, [])):
                            add_inf(r_skill, label)
                else:
                    for m_skill in ("sorcery", "conjuring", "enchanting", "astral"):
                        if not any(
                            fname_base in x.lower() or "power focus" in x.lower()
                            for x in influences.get(m_skill, [])
                        ):
                            add_inf(m_skill, label)

        ms = synergies.get("mentor_spirit") or {}
        if isinstance(ms, dict) and ms.get("name"):
            ms_name = ms["name"]
            ms_mods = ms.get("modifiers") or {}
            if isinstance(ms_mods, dict):
                for sk_key, bonus in ms_mods.items():
                    norm_sk = sk_key.strip().lower().replace(" ", "_")
                    if norm_sk in ROLL20_ACTIVE_SKILLS:
                        add_inf(norm_sk, f"Mentor Spirit: {ms_name} (+{bonus}d6)")

    for ap in char_data.get("adept_powers") or []:
        if not isinstance(ap, dict):
            continue
        ap_name = str(ap.get("name") or "").strip()
        ap_low = ap_name.lower()
        if "command presence" in ap_low:
            add_inf("influence", f"{ap_name} (+2d6 & +1 Edge on Leadership)")
        elif "cosmetic control" in ap_low:
            add_inf("con", f"{ap_name} (-1 Edge cost on Con / Disguise)")
        elif "vocal control" in ap_low:
            add_inf("con", f"{ap_name} (+1d6)")
            add_inf("influence", f"{ap_name} (+1d6)")
        elif "traceless walk" in ap_low:
            add_inf("stealth", f"{ap_name} (Ignore sound/surface modifiers)")

    for aug in (char_data.get("augmentations") or []) + (char_data.get("cyberware") or []):
        if not isinstance(aug, dict):
            continue
        aug_name = str(aug.get("name") or "").strip()
        aug_rating = _parse_int(aug.get("rating"), 1)
        if "tailored pheromones" in aug_name.lower():
            add_inf("con", f"{aug_name} (+{aug_rating}d6 in aroma range)")
            add_inf("influence", f"{aug_name} (+{aug_rating}d6 in aroma range)")
        elif "smartlink" in aug_name.lower():
            add_inf("firearms", f"{aug_name} (+1d6 wireless Dice Pool, +2 AR)")

    # Attach ECM Warrior offensive Cracking bonus for M-TOC / ECM-equipped characters.
    if not any("ecm warrior" in x.lower() for x in influences.get("cracking", [])):
        ecm_chunks: List[str] = []
        for md in char_data.get("matrix_devices") or []:
            if isinstance(md, dict):
                ecm_chunks.append(
                    f"{md.get('name', '')} {md.get('notes', '')} {md.get('description', '')} "
                    + " ".join(str(a) for a in (md.get("accessories") or []))
                )
        for q_list in ((char_data.get("qualities") or {}).get("positive") or []):
            ecm_chunks.append(str(q_list))
        ecm_blob = " ".join(ecm_chunks)
        m_ecm = re.search(r"\bECM\s+Warrior\s*(III|II|I|\d+)\b", ecm_blob, re.IGNORECASE)
        if m_ecm:
            tier_raw = m_ecm.group(1).upper()
            tier_map = {"I": 1, "II": 2, "III": 3}
            bonus = tier_map.get(tier_raw) or _parse_int(tier_raw, 2)
            add_inf("cracking", f"ECM Warrior {tier_raw} (+{bonus}d6 Offensive Cracking)")
        elif "m-toc ii" in ecm_blob.lower() or "m-toc mark ii" in ecm_blob.lower():
            add_inf("cracking", "ECM Warrior II (+2d6 Offensive Cracking)")

    return influences


_PROGRAM_CATALOG: Dict[str, Tuple[str, str]] = {
    # Basic Matrix Programs (CRB p.184)
    "browse": ("CRB p.184", "Matrix Search tests take half the normal base time."),
    "baby monitor": (
        "CRB p.184",
        "Monitors your current Overwatch Score and alerts you before convergence.",
    ),
    "configurator": (
        "CRB p.184",
        "Reconfigure ASDF array and swap active Matrix programs with a single Minor Action.",
    ),
    "edit": (
        "CRB p.184",
        "Grants +2 Attack Rating to Edit File tests and automates routine file copying/tagging.",
    ),
    "encryption": (
        "CRB p.184",
        "Adds +1 Firewall (or +1 threshold against incoming Cracking tests on encrypted files).",
    ),
    "signal scrubber": ("CRB p.184", "Provides +2 Noise Reduction."),
    "toolbox": ("CRB p.184", "Increases Data Processing by +1."),
    "virtual machine": (
        "CRB p.184",
        "Adds +2 concurrent program slots; Matrix damage taken increases by +1 box.",
    ),
    # Hacking Programs (CRB p.185)
    "armor": ("CRB p.185", "Grants +2 dice to resist Matrix damage."),
    "directional shield": (
        "Hack & Slash p.58",
        "While on Full Matrix Defense, spend a Minor Anytime Action to add your Data Processing rating to a Matrix defense roll against an anticipated icon.",
    ),
    "biofeedback": (
        "CRB p.185",
        "Inflicts Biofeedback damage (Stun vs Cold-Sim, Physical vs Hot-Sim) alongside Matrix damage.",
    ),
    "biofeedback filter": ("CRB p.185", "Grants +2 dice to resist Biofeedback damage."),
    "blackout": (
        "CRB p.185",
        "Biofeedback damage dealt is always Stun regardless of VR mode.",
    ),
    "decryption": ("CRB p.185", "Increases Attack attribute by +1."),
    "defuse": ("CRB p.185", "Grants +4 dice to Disarm Data Bomb tests."),
    "exploit": ("CRB p.185", "Grants +2 Attack Rating on Hacking actions."),
    "fork": (
        "CRB p.185",
        "Execute a single Matrix action simultaneously against two valid targets.",
    ),
    "lockdown": (
        "CRB p.185",
        "Target persona becomes Link-Locked whenever you deal Matrix damage to it.",
    ),
    "mugger": ("CRB p.185", "Increases Matrix damage from Tar Pit / Crash Program by +1."),
    "overclock": ("CRB p.185", "Adds +2 Attack Rating (or +1 Attack/Sleaze bonus)."),
    "shell": ("CRB p.185", "Grants +1 die to resist both Matrix and Biofeedback damage."),
    "sneak": (
        "CRB p.185",
        "Adds +2 Attack Rating to defensive Matrix actions; blocks Trace Icon physical location.",
    ),
    "stealth": ("CRB p.185", "Increases Sleaze by +1."),
    "trace": ("CRB p.185", "Grants +2 Attack Rating on Trace Icon tests."),
    "track": ("CRB p.185", "Grants +2 dice on Trace Icon tests."),
    # Drone Autosofts (CRB p.269)
    "clearsight": ("CRB p.269", "Drone autosoft used in place of Perception."),
    "electronic warfare": (
        "CRB p.269",
        "Drone autosoft used in place of Electronics (Electronic Warfare).",
    ),
    "evasion": ("CRB p.269", "Drone autosoft used for defense and dodge tests."),
    "maneuvering": ("CRB p.269", "Drone autosoft used in place of Piloting."),
    "stealth (autosoft)": ("CRB p.269", "Drone autosoft used in place of Stealth."),
    "targeting": ("CRB p.269", "Weapon-linked drone autosoft used for autonomous Gunnery."),
    # Commlink Apps & M-TOC TacApps (Hack & Slash / 6WC / Firing Squad)
    "ticker": (
        "Hack & Slash p.58",
        "Automated AR feed pushing monitored alerts, OS warnings, and status telemetry.",
    ),
    "diagnostics": (
        "Hack & Slash p.58",
        "Tracks real-time PAN, drone, and chassis damage/condition monitors.",
    ),
    "mapper": (
        "Hack & Slash p.58",
        "Builds real-time physical and Matrix spatial overlays shared across the PAN.",
    ),
    "personal assistant": (
        "Hack & Slash p.58",
        "AI commlink agent (Bought Hits = Rating / 2) assisting Perception, Electronics, or Full Matrix Defense.",
    ),
    "social hud": (
        "Hack & Slash p.59",
        "AR social analysis overlay flagging micro-expressions, etiquette, and tactical social cues.",
    ),
    "p-ice spines": (
        "Hack & Slash p.59",
        "Retaliatory PAN defense app inflicting Matrix feedback damage against hostile intruders.",
    ),
    "facial scanner": (
        "Hack & Slash p.58",
        "Real-time facial recognition scanner querying SIN and public registries.",
    ),
    "thermal mood reading": (
        "Sixth World Companion p.131",
        "Micro-thermal facial imaging app reading stress, excitement, and deception cues.",
    ),
    "vocal tension detection": (
        "Sixth World Companion p.131",
        "Audio analyzer flagging stress and deception markers in spoken speech.",
    ),
    "nanomask": (
        "Sixth World Companion p.131",
        "Replaces outgoing AR/video commlink feeds with a synthetic persona mask.",
    ),
    "ecm warrior ii": (
        "Firing Squad p.68",
        "M-TOC TacApp granting +2d6 Offensive Cracking and -2 Noise to PAN deckers/technomancers.",
    ),
    "sneak-sneak": (
        "Firing Squad p.68",
        "M-TOC TacApp sharing +2d6 Stealth teamwork across networked PAN and drone assets.",
    ),
    "target artist": (
        "Firing Squad p.68",
        "M-TOC TacApp sharing LOS, reducing target cover by -1, and negating blind-fire penalties.",
    ),
    "artillery barrage": (
        "Firing Squad p.68",
        "M-TOC TacApp providing +1d6 indirect-fire and launcher coordination.",
    ),
    "mobile medic": (
        "Firing Squad p.68",
        "M-TOC TacApp providing +4d6 networked Biotech / First Aid triage support.",
    ),
}


def build_roll20_payload(
    char_data: Dict[str, Any],
    char_repo_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Construct the complete Roll20 Shadowrun Sixth World Genesis JSON dictionary
    from a compiled character dossier (`*_master.yaml`).
    """
    conn = _get_db_connection()
    identity = char_data.get("identity") or {}
    attrs_block = char_data.get("attributes") or {}
    resources = char_data.get("resources") or {}
    reputation_block = char_data.get("reputation") or {}

    ledger_totals: Dict[str, Any] = {}
    if char_repo_path and os.path.exists(char_repo_path):
        try:
            from sr6core.character.ledger import CharacterLedger

            ledger = CharacterLedger(char_repo_path)
            ledger_totals = ledger.get_totals() or {}
        except Exception:
            ledger_totals = {}

    extra_purchases = (
        {"extra_gear": [], "programs": [], "commlink_apps": [], "matrix_devices": [], "knowledges": []}
        if char_data.get("_split_role")
        else _parse_extra_purchases_matrix_and_gear(char_repo_path)
    )
    chargen_contacts = _parse_chargen_contacts_from_build_qmd(char_repo_path)

    # 1. Identity & Top-Level Fields
    street_name = str(
        identity.get("name")
        or identity.get("handle")
        or identity.get("street_name")
        or "Runner"
    )
    birth_name = str(
        identity.get("real_name")
        or identity.get("legal_name")
        or identity.get("birth_name")
        or street_name
    )
    metatype = str(identity.get("metatype") or "Human")
    age = str(identity.get("age") or "")
    gender = str(identity.get("gender") or identity.get("sex") or "")
    size = str(identity.get("size") or identity.get("height") or "")
    weight = str(identity.get("weight") or "")

    karma_block = resources.get("karma")
    if isinstance(karma_block, dict):
        free_karma = _parse_int(karma_block.get("available"), 0)
        total_karma = _parse_int(
            karma_block.get("career_total")
            or karma_block.get("total")
            or identity.get("lifetime_karma")
            or ledger_totals.get("Career_Karma")
            or free_karma,
            free_karma,
        )
    else:
        free_karma = _parse_int(
            identity.get("karma")
            if identity.get("karma") is not None
            else (ledger_totals.get("Karma") or identity.get("karma_available") or 0),
            0,
        )
        total_karma = _parse_int(
            identity.get("lifetime_karma")
            or ledger_totals.get("Lifetime_Karma")
            or ledger_totals.get("Career_Karma")
            or identity.get("karma_total")
            or free_karma,
            free_karma,
        )

    nuyen_block = resources.get("nuyen")
    if isinstance(nuyen_block, dict):
        nuyen = _parse_int(nuyen_block.get("available"), 0)
    elif isinstance(nuyen_block, (int, float)):
        nuyen = int(nuyen_block)
    else:
        nuyen = _parse_int(
            identity.get("nuyen")
            if identity.get("nuyen") is not None
            else (ledger_totals.get("Nuyen") or identity.get("nuyen_available") or 0),
            0,
        )

    metamagic_raw = char_data.get("metamagic") or []
    echoes_raw = char_data.get("echoes") or []
    initiation = _parse_int(
        identity.get("initiation")
        or identity.get("initiate_grade")
        or ledger_totals.get("Initiation_Grade")
        or len(metamagic_raw),
        0,
    )
    submersion = _parse_int(
        identity.get("submersion")
        or identity.get("submersion_grade")
        or ledger_totals.get("Submersion_Grade")
        or len(echoes_raw),
        0,
    )

    heat = _parse_int(
        identity.get("heat")
        if identity.get("heat") is not None
        else (
            reputation_block.get("heat")
            if isinstance(reputation_block, dict)
            else ledger_totals.get("Heat")
        ),
        0,
    )

    if char_data.get("total_reputation") is not None:
        reputation = _parse_int(char_data.get("total_reputation"), 0)
    elif isinstance(reputation_block, dict):
        if "total_reputation" in reputation_block or "reputation" in reputation_block:
            reputation = _parse_int(
                reputation_block.get("total_reputation", reputation_block.get("reputation")), 0
            )
        else:
            reputation = sum(
                int(v)
                for k, v in reputation_block.items()
                if isinstance(v, (int, float)) and k != "heat"
            )
    else:
        reputation = _parse_int(ledger_totals.get("Reputation"), 0)

    notes_lines: List[str] = []
    for label, key in (
        ("Concept", "concept"),
        ("Archetype", "mortype"),
        ("Role", "role"),
        ("Archetype", "archetype"),
        ("Tradition", "tradition"),
        ("Stream", "stream"),
        ("Heritage", "heritage"),
    ):
        if identity.get(key):
            line = f"{label}: {identity[key]}"
            if line not in notes_lines:
                notes_lines.append(line)

    if isinstance(reputation_block, dict) and any(
        k in reputation_block for k in ("SEA", "AMS", "HK")
    ):
        reg_str = ", ".join(
            f"{k}: {v}" for k, v in reputation_block.items() if isinstance(v, (int, float))
        )
        notes_lines.append(f"Regional Reputation: {reg_str} (Total: {reputation})")

    aug_attr_notes: List[str] = []
    for label, sub_name, key in (
        ("BOD", "physical", "body"),
        ("AGI", "physical", "agility"),
        ("REA", "physical", "reaction"),
        ("STR", "physical", "strength"),
        ("WIL", "mental", "willpower"),
        ("LOG", "mental", "logic"),
        ("INT", "mental", "intuition"),
        ("CHA", "mental", "charisma"),
    ):
        b_val, e_val = _resolve_attribute_from_block(attrs_block, sub_name, key, 1)
        if b_val != e_val:
            aug_attr_notes.append(f"{label}: {b_val} ({e_val})")
    if aug_attr_notes:
        notes_lines.append(
            "Augmented Attributes (Natural -> Effective): " + ", ".join(aug_attr_notes)
        )

    player_notes = "\n".join(notes_lines) if notes_lines else f"{street_name} ({metatype})"

    # 2. Attributes (`json.attributes`)
    is_ai = "ai" in metatype.lower()
    _echoes_raw = char_data.get("meta_echoes") or char_data.get("echoes") or []
    has_sprite_symbiosis = bool(char_data.get("sprite_powers")) or any(
        "sprite symbiosis" in str(e.get("name", e) if isinstance(e, dict) else e).lower()
        for e in _echoes_raw
    )
    _raw_w = char_data.get("weapons") or []
    _all_w = (_raw_w.get("ranged", []) + _raw_w.get("close_combat", []) + _raw_w.get("melee", [])) if isinstance(_raw_w, dict) else (_raw_w if isinstance(_raw_w, list) else [])
    has_red_fox = any(k in str(w.get("name", "")).lower() for w in _all_w if isinstance(w, dict) for k in ("red fox", "crimson wasp", "dual eye lasers", "eye beam"))
    attributes_list: List[Dict[str, Any]] = []
    core_attr_map = [
        ("BODY", "physical", "body", 1),
        ("AGILITY", "physical", "agility", 1),
        ("REACTION", "physical", "reaction", 1),
        ("STRENGTH", "physical", "strength", 1),
        ("WILLPOWER", "mental", "willpower", 1),
        ("LOGIC", "mental", "logic", 1),
        ("INTUITION", "mental", "intuition", 1),
        ("CHARISMA", "mental", "charisma", 1),
        ("EDGE", "special", "edge", 1),
    ]
    for r20_id, sub_name, attr_key, default_v in core_attr_map:
        _base, eff = _resolve_attribute_from_block(attrs_block, sub_name, attr_key, default_v)
        if is_ai and has_sprite_symbiosis and not char_data.get("_is_virtual_sprite"):
            # Per Hack & Slash Matrix-to-Physical Equivalence table (AGI = DP 7, REA = Sleaze 9,
            # STR = Attack 7) and Reiko's inhabited Shiawase Man-at-Arms (Body 10 + 5 = 15)
            if r20_id == "BODY":
                eff = 15
            elif r20_id == "AGILITY":
                eff = 7
            elif r20_id == "REACTION":
                eff = 9
            elif r20_id == "STRENGTH":
                eff = 7
        attributes_list.append(
            {
                "id": r20_id,
                "points": eff,
                "modifiedValue": eff,
            }
        )

    _, magic_eff = _resolve_attribute_from_block(attrs_block, "special", "magic", 0)
    _, res_eff = _resolve_attribute_from_block(attrs_block, "special", "resonance", 0)
    _, pp_eff = _resolve_attribute_from_block(attrs_block, "special", "power_points", 0)

    adept_powers_raw = char_data.get("adept_powers") or []
    if pp_eff <= 0 and adept_powers_raw:
        total_pp = sum(
            _parse_float(ap.get("cost_pp", ap.get("cost")), 0.0)
            for ap in adept_powers_raw
            if isinstance(ap, dict)
        )
        pp_eff = int(math.ceil(total_pp)) if total_pp > 0 else 0

    if magic_eff > 0:
        attributes_list.append(
            {
                "id": "MAGIC",
                "points": magic_eff,
                "modifiedValue": magic_eff,
            }
        )
    if res_eff > 0:
        attributes_list.append(
            {
                "id": "RESONANCE",
                "points": res_eff,
                "modifiedValue": res_eff,
            }
        )
    if pp_eff > 0:
        attributes_list.append(
            {
                "id": "POWER_POINTS",
                "points": pp_eff,
                "modifiedValue": pp_eff,
            }
        )

    # 3. Qualities (`json.qualities`) with full rulebook descriptions from `rules` vault
    qualities_list: List[Dict[str, Any]] = []
    seen_qualities = set()
    qualities_block = char_data.get("qualities") or {}

    def _process_quality_entry(q: Any, is_positive: bool) -> None:
        if isinstance(q, str):
            q = {"name": q}
        if not isinstance(q, dict):
            return
        raw_name = str(q.get("name") or "").strip()
        if not raw_name:
            return
        choice = str(q.get("choice") or "").strip()
        base_name = raw_name

        m_paren = re.search(r"^(.*?)\s*\(([^)]+)\)\s*$", raw_name)
        if m_paren and not re.match(r"^(?:Rating|R|Level)\s*\d+$", m_paren.group(2), re.I):
            base_name = m_paren.group(1).strip()
            paren_choice = m_paren.group(2).strip()
            if not choice or choice.lower() in paren_choice.lower():
                choice = paren_choice
        elif choice and f"({choice.lower()})" in raw_name.lower():
            base_name = re.sub(
                rf"\s*\({re.escape(choice)}\)", "", raw_name, flags=re.IGNORECASE
            ).strip()

        dedup_key = (base_name.lower(), choice.lower(), is_positive)
        if dedup_key in seen_qualities:
            return
        seen_qualities.add(dedup_key)

        db_row = _lookup_db_row(conn, "ref_qualities", q.get("ref"), base_name)
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, base_name, chapter_hint="Qualit")
        if base_name.lower() == "mentor spirit" and choice:
            ms_desc, ms_page = _lookup_rule_text_and_page(conn, choice, chapter_hint="Mentor")
            if ms_desc:
                rule_desc = ms_desc
                rule_page = ms_page or rule_page

        rating_val = q.get("rating", q.get("level", ""))
        rating_out: Any = (
            int(rating_val) if isinstance(rating_val, (int, float)) and rating_val > 0 else ""
        )

        page_str = _format_page(
            q.get("source") or (db_row or {}).get("source"),
            q.get("page") or _parse_xml_attr((db_row or {}).get("raw_xml", ""), "page"),
            fallback_page=rule_page,
        )
        char_q_notes = " | ".join(
            str(x).strip()
            for x in (
                q.get("effect"),
                q.get("notes"),
                q.get("description"),
                _strip_xml_tags((db_row or {}).get("raw_xml", "")),
            )
            if x and str(x).strip()
        )
        full_desc = _combine_descriptions(char_q_notes, rule_desc)

        qualities_list.append(
            {
                "name": base_name,
                "choice": choice,
                "positive": is_positive,
                "rating": rating_out,
                "page": page_str,
                "description": full_desc,
            }
        )

    if isinstance(qualities_block, dict):
        for q in qualities_block.get("positive") or []:
            _process_quality_entry(q, True)
        for q in qualities_block.get("negative") or []:
            _process_quality_entry(q, False)
    elif isinstance(qualities_block, list):
        for q in qualities_block:
            is_pos = bool(q.get("positive", True)) if isinstance(q, dict) else True
            _process_quality_entry(q, is_pos)

    # Compute active Living Persona stats once for non-Symbiosis AI (used by Qualities & Matrix Items)
    ai_persona_stats: Optional[Dict[str, Any]] = None
    if is_ai and not has_sprite_symbiosis:
        _base_a = _parse_int(attrs_block.get("strength"), 1)
        _base_s = _parse_int(attrs_block.get("reaction"), 1)
        _base_d = _parse_int(attrs_block.get("agility"), 3)
        _base_f = _parse_int(attrs_block.get("body"), 3)
        _cf_blob = " ".join(str(cf.get("name", cf)).lower() for cf in (char_data.get("complex_forms") or []))
        _all_progs = (
            list(char_data.get("programs") or [])
            + list(char_data.get("commlink_apps") or [])
            + list(extra_purchases.get("programs", []))
        )
        for _md in (char_data.get("matrix_devices") or []):
            if isinstance(_md, dict):
                _all_progs.extend(_md.get("programs") or [])
        _prog_blob = " ".join(
            str(p.get("name", p) if isinstance(p, dict) else p).lower()
            for p in _all_progs
        )
        _focus_r = next(
            (
                _parse_int(f.get("rating", f.get("force")), 0)
                for f in ((char_data.get("synergies") or {}).get("foci") or [])
                if isinstance(f, dict) and "resonance" in str(f.get("name", "")).lower()
            ),
            0,
        )
        _elec_sk = next(
            (
                _parse_int(s.get("rating"), 0)
                for s in (char_data.get("skills") or [])
                if isinstance(s, dict) and str(s.get("id") or s.get("name", "")).lower() == "electronics"
            ),
            0,
        )
        _cf_bh = (_elec_sk + res_eff + _focus_r) // 4
        _atk_pre = _cf_bh if "attack attribution" in _cf_blob and _cf_bh > _base_a else _base_a
        _slz_pre = _cf_bh if "sleaze attribution" in _cf_blob and _cf_bh > _base_s else _base_s
        _dp_prog = 1 if "toolbox" in _prog_blob else 0
        _fw_prog = 1 if "encryption" in _prog_blob else 0
        _rem_res = res_eff
        _atk_r = min(1, _rem_res); _rem_res -= _atk_r
        _slz_r = min(1, _rem_res); _rem_res -= _slz_r
        _dp_r = min(1, _rem_res); _rem_res -= _dp_r
        _fw_r = min(3, 4, _rem_res); _rem_res -= _fw_r
        if _rem_res > 0:
            _add_f = min(4 - _fw_r, _rem_res); _fw_r += _add_f; _rem_res -= _add_f
            _add_d = min(4 - _dp_r, _rem_res); _dp_r += _add_d; _rem_res -= _add_d
            _add_s = min(4 - _slz_r, _rem_res); _slz_r += _add_s; _rem_res -= _add_s
            _add_a = min(4 - _atk_r, _rem_res); _atk_r += _add_a; _rem_res -= _add_a
        _atk_act = _atk_pre + _atk_r
        _slz_act = _slz_pre + _slz_r
        _dp_act = _base_d + _dp_prog + _dp_r
        _fw_act = _base_f + _fw_prog + _fw_r
        _pa_r = 6 if "personal assistant" in _prog_blob else 0
        _pa_bh = _pa_r // 2
        _dir_shield = _dp_act if "directional shield" in _prog_blob else 0
        _has_armor_prog = "armor" in _prog_blob
        ai_persona_stats = {
            "base": (_base_a, _base_s, _base_d, _base_f),
            "pre": (_atk_pre, _slz_pre, _base_d + _dp_prog, _base_f + _fw_prog),
            "res_split": (_atk_r, _slz_r, _dp_r, _fw_r),
            "active": (_atk_act, _slz_act, _dp_act, _fw_act),
            "ar": _atk_act + _slz_act,
            "dr": _dp_act + _fw_act,
            "dr_armor": _dp_act + _fw_act + (2 if _has_armor_prog else 0),
            "focus_r": _focus_r,
            "pa_bh": _pa_bh,
            "dir_shield": _dir_shield,
            "has_armor": _has_armor_prog,
            "has_encryption": bool(_fw_prog),
            "has_toolbox": bool(_dp_prog),
            "cf_bh": _cf_bh,
            "std_def": _fw_act + res_eff + _focus_r,
            "full_def": _fw_act + res_eff + _focus_r + _pa_bh + _dir_shield,
            "dp_fw_def": _dp_act + _fw_act,
            "slz_def": _slz_act + res_eff + _focus_r,
            "fmd_spike_def": (_dp_act + _fw_act) + _fw_act,
            "fmd_res_def": (_fw_act + res_eff + _focus_r) + _fw_act,
            "fmd_ds_spike_def": (_dp_act + _fw_act) + _fw_act + _dir_shield,
            "fmd_ds_res_def": (_fw_act + res_eff + _focus_r) + _fw_act + _dir_shield,
        }

    if is_ai and has_sprite_symbiosis and not char_data.get("_is_virtual_sprite"):
        qualities_list.append(
            {
                "name": "Network Benefits",
                "choice": "Transcendent Network + M-TOC Mark II",
                "positive": True,
                "rating": "",
                "page": "Firing Squad p.68 / Hack & Slash p.65",
                "description": (
                    f"• {5 + (submersion or 9)} Edge Storage (5 M-TOC Mark II, {submersion or 9} Transcendent Network)\n"
                    "• -6 Noise Reduction (-2 Signal Scrubber program, -2 Home Device / Designer quality, -2 ECM Warrior II TacApp)\n"
                    "• +1 Sensor Rating to any connected drone/vehicle (Sensor Upgrade quality)\n"
                    "• Detect Ambush: -2 threshold (M-TOC Mark II)\n"
                    "• Smartguns: Extra +1 Attack Rating via Smartsoft array (drone target locks shared across PAN)\n"
                    "• Encryption: +1 threshold to incoming Cracking tests against any PAN device\n"
                    "• TacApps (4 Active on M-TOC Mark II):\n"
                    "  - ECM Warrior II (+2 Dice Pool to offensive Cracking tests, -2 Noise)\n"
                    "  - Sneak-Sneak (+2 Teamwork Dice to Stealth tests)\n"
                    "  - Target Artist (Shared LOS; reduce cover bonus by 1; ignore blind fire penalty)\n"
                    "  - Artillery Barrage (+1 Dice Pool to launcher/indirect fire tests)\n"
                    "  - [In Library: Mobile Medic (+1 First Aid / Medkit teamwork)]\n"
                    "• Coordination: Connected characters using Send Message (Minor Action) immediately gain 1 bonus Minor Action (1/round)."
                ),
            }
        )
        sub_g_val = submersion or 9
        res_v = res_eff or 9
        unaware_def = 9 + res_v + 4
        std_def_syn = unaware_def + sub_g_val
        full_def_cyber = std_def_syn + 3 + 7
        qualities_list.append(
            {
                "name": "Matrix Defense Umbrella",
                "choice": f"{std_def_syn}d6 Standard (w/ Syntax Error) / {full_def_cyber}d6 Full Defense (vs. Cybercombat & Res Spike)",
                "positive": True,
                "rating": "",
                "page": "CRB p.181 / SRMG p.32 / H&S p.33, 58, 69-70, 124",
                "description": (
                    "• Matrix Defense Rating (DR): 16 (Data Processing 7 + Firewall 9). Note: Designer Home Device (H&S p.124) treats Man-at-Arms physical Device Rating as +4 higher (Base 2 + 4 = 6) vs. Data Processing (7) for Edge comparison — it does NOT add +4 to Matrix DR.\n"
                    "• Encryption: +1 threshold to all incoming Cracking tests against any device on Reiko's PAN.\n"
                    f"• Standard Matrix Defense (All Matrix Actions, Complex Forms & Sprite Powers): {std_def_syn}d6 ({std_def_syn // 4} Bought Hits) = Firewall (9) + Natural Hacker Resonance ({res_v}) + Resonance Focus (+4) + Echo: Syntax Error (+{sub_g_val} Submersion Grade, Minor Anytime Action when aware; {unaware_def}d6 / {unaware_def // 4} Hits if surprised).\n"
                    f"• Full Matrix Defense (ONLY vs. Cybercombat & Resonance Spike, SRMG p.32): {full_def_cyber}d6 ({full_def_cyber // 4} Bought Hits) = {std_def_syn}d6 Standard + Personal Assistant R6 (+3 Bought Hits; {std_def_syn + 3}d6 passive) + Directional Shield (+7 Active Data Processing, Minor Anytime Action).\n"
                    "• Biofeedback / Matrix Soak: Firewall (9) + Armor Program (+2) + Biofeedback Filter (+2 vs Biofeedback)."
                ),
            }
        )
    elif is_ai and ai_persona_stats is not None:
        _ap = ai_persona_stats
        _atk_a, _slz_a, _dp_a, _fw_a = _ap["active"]
        _std_d = _ap["std_def"]
        _full_d = _ap["full_def"]
        _dr_line = f"{_ap['dr']}/{_ap['dr_armor']} w/ Armor" if _ap["has_armor"] else f"{_ap['dr']}"
        _mat_soak = _fw_a + (2 if _ap["has_armor"] else 0)
        _has_ln = any(
            "living network" in str(e.get("name", e) if isinstance(e, dict) else e).lower()
            for e in (char_data.get("echoes") or char_data.get("meta_echoes") or [])
        )
        _has_tn = any(
            "transcendent network" in str(e.get("name", e) if isinstance(e, dict) else e).lower()
            for e in (char_data.get("echoes") or char_data.get("meta_echoes") or [])
        )
        if _has_tn and not char_data.get("_is_virtual_sprite"):
            _sub_g = submersion or 1
            _tac_catalog = [
                ("sneak-sneak", "Sneak-Sneak", "+2 dice on all Stealth (Sneaking) tests"),
                ("mobile medic", "Mobile Medic", "+½ Device Rating to First Aid dice pool, or +1 to a medkit's Rating"),
                ("ecm warrior ii", "ECM Warrior II", "+2 teamwork dice specifically for Cybercombat (SRMG v2.4 p.91)"),
                ("target artist", "Target Artist", "Shared LOS; reduce cover bonus by 1; ignore blind fire penalty"),
                ("artillery barrage", "Artillery Barrage", "+1 dice pool to launcher/indirect fire tests"),
                ("co-pilot", "Co-Pilot", "Allow a connected teammate to control a linked vehicle/drone"),
                ("door gunner", "Door Gunner", "Allow a connected teammate to fire a linked vehicle weapon mount"),
                ("junk wall", "Junk Wall", "Temporary cover coordination bonus on network"),
                ("team leader", "Team Leader", "Tactical coordination bonuses across connected teammates"),
            ]
            _blob_parts: List[str] = []
            for _bk in ("gear", "software", "programs", "items", "matrix_items", "autosofts"):
                _bv = char_data.get(_bk)
                if isinstance(_bv, list):
                    for _bi in _bv:
                        _blob_parts.append(
                            str(_bi.get("name", "") if isinstance(_bi, dict) else _bi).lower()
                        )
                elif isinstance(_bv, dict):
                    _blob_parts.extend(str(_k).lower() for _k in _bv.keys())
            if char_repo_path:
                _purch_path = Path(char_repo_path) / "core" / "character_purchases.qmd"
                if _purch_path.exists():
                    _blob_parts.append(_purch_path.read_text(encoding="utf-8").lower())
            _owned_blob = " ".join(_blob_parts)
            _owned_tacs = [
                (label, desc) for needle, label, desc in _tac_catalog if needle in _owned_blob
            ]
            _has_su = any(
                "sensor upgrade" in str(q.get("name", q) if isinstance(q, dict) else q).lower()
                for q in (char_data.get("qualities") or {}).get("positive", [])
            )
            _nr_parts: List[str] = []
            _nr_total = 0
            if "signal scrubber" in _owned_blob:
                _nr_total += 2
                _nr_parts.append("-2 Signal Scrubber")
            if "ecm warrior ii" in _owned_blob:
                _nr_total += 2
                _nr_parts.append(f"-2 ECM Warrior II within {(res_eff or 1) * 5}m")
            _nb_lines = [f"• {_sub_g} Edge storage"]
            if _nr_total > 0:
                _nb_lines.append(f"• -{_nr_total} Noise Reduction ({', '.join(_nr_parts)})")
            if _has_su:
                _nb_lines.append("• Sensor Upgrade (+1 Sensor Rating to connected drones/vehicles)")
            _nb_lines.append("• Coordination: Send Message (Minor Action) grants +1 bonus Minor Action (1/round)")
            if _owned_tacs:
                _nb_lines.append(f"• Tac-Apps: {', '.join(label for label, _ in _owned_tacs)}")
            qualities_list.append(
                {
                    "name": "Network Benefits",
                    "choice": f"Transcendent Network (Grade {_sub_g})",
                    "positive": True,
                    "rating": "",
                    "page": "Hack & Slash p.69 / SRMG v2.4 p.69 / Firing Squad p.91",
                    "description": "\n".join(_nb_lines),
                }
            )
        _dp_fw_d = _ap["dp_fw_def"]
        _slz_d = _ap["slz_def"]
        _fmd_spike_d = _ap["fmd_spike_def"]
        _fmd_res_d = _ap["fmd_res_def"]
        _fmd_ds_spike_d = _ap["fmd_ds_spike_def"]
        _fmd_ds_res_d = _ap["fmd_ds_res_def"]
        _dr_eff = _ap["dr_armor"] if _ap["has_armor"] else _ap["dr"]
        _pa_bh_v = _ap["pa_bh"]
        _ds_v = _ap["dir_shield"]
        qualities_list.append(
            {
                "name": "Matrix Defense Umbrella",
                "choice": (
                    f"{_std_d}d6 ({_dp_fw_d} Spike/Tarpit/Spoof; {_slz_d} Trace/Squelch/Loud) | "
                    f"Cyber: +{_pa_bh_v} PA, +{_fw_a} FMD, +{_ds_v} DS -> {_fmd_ds_spike_d}/{_fmd_ds_res_d}d6 "
                    f"({_fmd_ds_spike_d + _pa_bh_v}/{_fmd_ds_res_d + _pa_bh_v} w/ PA) | Soak {_mat_soak}d6 (DR {_dr_eff})"
                ),
                "positive": True,
                "rating": "",
                "page": "CRB p.181 / SRMG p.32 / H&S p.43, 58, 69",
                "description": (
                    f"ASDF {'/'.join(map(str, _ap['active']))} (AR {_ap['ar']}, DR {_dr_line}). "
                    f"Base Pools: {_std_d}d6 (WIL/INT/LOG+FW, Crash Program DP+RES, Hide RES+DP, Silent Matrix Perception RES+Run Silent R9 [0 OS on Software Tags behind Phantom 3 BH thresh]); "
                    f"{_dp_fw_d}d6 (Data Spike/Tarpit/Spoof DP+FW); {_slz_d}d6 (Trace/Squelch/Loud Percep RES+SLZ {_slz_a}). "
                    f"Cybercombat & Res Spike ONLY (SRMG p.32): +{_pa_bh_v} PA R6 (0 Act), +{_fw_a} Full Matrix Defense [1 Maj -> {_fmd_spike_d}/{_fmd_res_d}d6], "
                    f"+{_ds_v} Directional Shield [1 Min/hit on Software Tags -> {_fmd_ds_spike_d}/{_fmd_ds_res_d}d6; {_fmd_ds_spike_d + _pa_bh_v}/{_fmd_ds_res_d + _pa_bh_v}d6 if GM stacks PA]. "
                    f"Matrix Soak {_mat_soak}d6 (FW {_fw_a} + Rigger Armor 2) + P-ICE: Spines retaliation."
                ),
            }
        )

    # 4. Skills, Knowledges & Languages (`json.skills`)
    skills_list: List[Dict[str, Any]] = []
    seen_active_skills = set()
    seen_knowledge_skills = set()
    skill_influences = _collect_skill_influences(char_data)

    raw_skills = char_data.get("skills") or []
    raw_knowledges = char_data.get("knowledge_skills") or []
    has_dedicated_knowledges = len(raw_knowledges) > 0

    for sk in raw_skills:
        if not isinstance(sk, dict):
            continue
        sk_id_raw = str(sk.get("id") or "").strip().lower()
        sk_name_raw = str(sk.get("name") or "").strip()
        is_know = (
            bool(sk.get("is_knowledge"))
            or sk_id_raw in ("knowledge", "language")
            or sk_id_raw.startswith("language_")
            or "language" in sk_name_raw.lower()
        )

        if is_know:
            if has_dedicated_knowledges:
                continue
            k_id = (
                "language"
                if ("lang" in sk_id_raw or "language" in sk_name_raw.lower())
                else "knowledge"
            )
            if (k_id, sk_name_raw.lower()) not in seen_knowledge_skills:
                seen_knowledge_skills.add((k_id, sk_name_raw.lower()))
                skills_list.append(
                    {
                        "id": k_id,
                        "name": sk_name_raw,
                        "rating": 0,
                        "attribute": "@{intuition}" if k_id == "language" else "@{logic}",
                        "specializations": [],
                        "influencedBy": [],
                        "description": str(sk.get("notes") or ""),
                    }
                )
            continue

        lookup_key = sk_id_raw if sk_id_raw in ROLL20_ACTIVE_SKILLS else sk_name_raw.lower()
        if lookup_key not in ROLL20_ACTIVE_SKILLS:
            lookup_key = lookup_key.replace("_", " ")
        if lookup_key not in ROLL20_ACTIVE_SKILLS:
            continue

        r20_skill_id, r20_display_name, default_attr = ROLL20_ACTIVE_SKILLS[lookup_key]
        if r20_skill_id in seen_active_skills:
            continue
        seen_active_skills.add(r20_skill_id)

        rating = _parse_int(sk.get("rating"), 0)
        attr_name = str(sk.get("attribute") or default_attr).strip().lower()
        if not attr_name.startswith("@{"):
            attr_name = f"@{{{attr_name}}}"

        specs_out: List[Dict[str, Any]] = []
        seen_specs = set()

        def _add_spec(s_name: str, is_exp: bool = False) -> None:
            s_clean = s_name.strip()
            if not s_clean or s_clean.lower() in seen_specs:
                return
            seen_specs.add(s_clean.lower())
            specs_out.append({"name": s_clean, "expertise": is_exp})

        if sk.get("expertise"):
            exp_val = sk["expertise"]
            if isinstance(exp_val, list):
                for e in exp_val:
                    _add_spec(str(e), True)
            else:
                _add_spec(str(exp_val), True)

        if sk.get("specialization"):
            _add_spec(str(sk["specialization"]), False)

        for sp in sk.get("specializations") or []:
            if isinstance(sp, dict):
                _add_spec(str(sp.get("name", "")), bool(sp.get("expertise", False)))
            else:
                sp_str = str(sp)
                is_exp = "expertise" in sp_str.lower()
                sp_clean = re.sub(r'\s*\(expertise\)', '', sp_str, flags=re.IGNORECASE).strip()
                _add_spec(sp_clean, is_exp)

        inf_list = list(skill_influences.get(r20_skill_id, []))
        skills_list.append(
            {
                "id": r20_skill_id,
                "name": r20_display_name,
                "rating": rating,
                "attribute": attr_name,
                "specializations": specs_out,
                "influencedBy": inf_list,
                "description": str(sk.get("notes") or ""),
            }
        )

    if is_ai and has_red_fox:
        # Add emulated autosoft skills (Pilot Origins / Software Emulator)
        if "biotech" not in seen_active_skills:
            seen_active_skills.add("biotech")
            skills_list.append(
                {
                    "id": "biotech",
                    "name": "Biotech",
                    "rating": 7,
                    "attribute": "@{logic}",
                    "specializations": [],
                    "influencedBy": [
                        "Pilot Origins / Software Emulator (H&S p.120, R9 capped at DP 7)",
                        "Mobile Medic (+4d6)",
                    ],
                    "description": "Meatspace skill: uses Real Logic 4 (not Matrix Logic 13) + Rating 7 + Mobile Medic 4 = 15d6 Pool. Set Modifier to -5 (-9 Natural Hacker/Focus + 4 Mobile Medic; or -1 if Focus Effect is toggled off).",
                }
            )
        if "engineering" not in seen_active_skills:
            seen_active_skills.add("engineering")
            skills_list.append(
                {
                    "id": "engineering",
                    "name": "Engineering",
                    "rating": 5,
                    "attribute": "@{logic}",
                    "specializations": [{"name": "Drones", "expertise": False}],
                    "influencedBy": [
                        "Pilot Origins / Software Emulator (H&S p.120, R5 + Drones Spec 2 = 7 cap)",
                        "Taz Teamwork (+4d6)",
                    ],
                    "description": "Usable only for Drones. Meatspace skill: uses Real Logic 4 (not Matrix Logic 13) + Rating 5 + Drones Spec 2 + Taz Teamwork 4 = 15d6 Pool. Set Modifier to -5 (-9 Natural Hacker/Focus + 4 Taz Teamwork; or -1 if Focus Effect is toggled off).",
                }
            )
        if "outdoors" not in seen_active_skills:
            seen_active_skills.add("outdoors")
            skills_list.append(
                {
                    "id": "outdoors",
                    "name": "Outdoors",
                    "rating": 5,
                    "attribute": "@{intuition}",
                    "specializations": [{"name": "Navigation", "expertise": False}],
                    "influencedBy": [
                        "Pilot Origins / Software Emulator (H&S p.120, R5 + Navigation Spec 2 = 7 cap)",
                    ],
                    "description": "Usable only for Navigation. Meatspace skill: uses Real Intuition 2 (not Matrix Intuition 13) + Rating 5 + Navigation Spec 2 = 9d6 Pool. Set Modifier to -11 (-7 Natural Hacker - 4 Focus; or -7 if Focus Effect is toggled off).",
                }
            )

    for ksk in raw_knowledges:
        if not isinstance(ksk, dict):
            continue
        k_name = str(ksk.get("name") or "").strip()
        if not k_name:
            continue
        k_cat = str(ksk.get("category") or "").strip().lower()
        k_notes = str(ksk.get("notes") or "").strip()
        k_level = str(ksk.get("level") or "").strip()

        is_lang = (
            "lang" in k_cat
            or bool(ksk.get("is_native"))
            or bool(ksk.get("is_linguasoft"))
            or bool(k_level)
            or "language" in k_notes.lower()
        )
        k_id = "language" if is_lang else "knowledge"

        display_k_name = k_name
        if k_id == "language":
            tier_label = k_level
            if not tier_label and k_notes:
                for tier in ("Native", "Expert", "Specialist", "Basic", "Competent"):
                    if tier.lower() in k_notes.lower():
                        tier_label = tier
                        break
            if tier_label and tier_label.lower() not in k_name.lower():
                display_k_name = f"{k_name} ({tier_label})"

        dedup_k = (k_id, display_k_name.lower())
        if dedup_k in seen_knowledge_skills:
            continue
        seen_knowledge_skills.add(dedup_k)

        skills_list.append(
            {
                "id": k_id,
                "name": display_k_name,
                "rating": 0,
                "attribute": "@{intuition}" if k_id == "language" else "@{logic}",
                "specializations": [],
                "influencedBy": [],
                "description": k_notes,
            }
        )

    if char_data.get("_use_indexed_autosofts") and char_data.get("_routed_autosofts") is not None:
        _routed = char_data["_routed_autosofts"]
        for ask in _routed.active_skill_autosofts:
            sk_id = ask["id"]
            sk_rat = ask["rating"]
            sk_scope = ask.get("scope") or ""
            spec_list = [{"name": sk_scope, "expertise": False}] if sk_scope else []
            existing_sk = next((s for s in skills_list if s["id"] == sk_id), None)
            if existing_sk is not None:
                is_exp = (sk_rat - int(existing_sk.get("rating") or 0)) >= 3
                if sk_scope:
                    matched_sp = next(
                        (sp for sp in existing_sk["specializations"] if sp["name"].lower() == sk_scope.lower()),
                        None,
                    )
                    if matched_sp is not None:
                        if is_exp:
                            matched_sp["expertise"] = True
                    else:
                        existing_sk["specializations"].append({"name": sk_scope, "expertise": is_exp})
                existing_sk["influencedBy"].append(
                    f"{ask['name']} [{sk_scope}] (R{sk_rat} Network Autosoft, {ask['source']})"
                    if sk_scope
                    else f"{ask['name']} (R{sk_rat} Network Autosoft, {ask['source']})"
                )
            else:
                seen_active_skills.add(sk_id)
                skills_list.append(
                    {
                        "id": sk_id,
                        "name": ask["name"],
                        "rating": max(1, sk_rat - 2) if sk_scope else sk_rat,
                        "attribute": ask["attribute"],
                        "specializations": spec_list,
                        "influencedBy": [],
                        "description": f"Network Autosoft R{sk_rat} ({ask['source']})" + (f" — {sk_scope} (+2)" if sk_scope else ""),
                    }
                )
        for kask in _routed.knowledge_autosofts:
            dedup_k = (kask["id"], kask["name"].lower())
            if dedup_k not in seen_knowledge_skills:
                seen_knowledge_skills.add(dedup_k)
                skills_list.append(
                    {
                        "id": kask["id"],
                        "name": kask["name"],
                        "rating": 0,
                        "attribute": kask["attribute"],
                        "specializations": [],
                        "influencedBy": [],
                        "description": kask["description"],
                    }
                )

    online_fame_r = next(
        (_parse_int(q.get("rating"), 0) for q in qualities_list if "online fame" in str(q.get("name") or "").lower()),
        0,
    )
    if online_fame_r > 0:
        of_note = f"Online Fame (R{online_fame_r}: +{online_fame_r}d6 Mod on Matrix; apply -{online_fame_r} in meatspace)"
        inf_sk = next((s for s in skills_list if s["id"] == "influence"), None)
        if inf_sk is None:
            skills_list.append(
                {
                    "id": "influence",
                    "name": "Influence",
                    "rating": -1,
                    "attribute": "@{charisma}",
                    "specializations": [],
                    "influencedBy": [of_note],
                    "description": f"Untrained (-1) + Online Fame (R{online_fame_r})",
                }
            )
            seen_active_skills.add("influence")
        elif not any("online fame" in str(x).lower() for x in inf_sk.get("influencedBy", [])):
            inf_sk["influencedBy"].append(of_note)
        con_sk_obj = next((s for s in skills_list if s["id"] == "con"), None)
        if con_sk_obj is not None and not any("online fame" in str(x).lower() for x in con_sk_obj.get("influencedBy", [])):
            con_sk_obj["influencedBy"].append(of_note)

    if any("natural hacker" in str(q.get("name") or "").lower() for q in qualities_list) and not char_data.get("_is_virtual_sprite"):
        _, _base_log = _resolve_attribute_from_block(attrs_block, "mental", "logic", 4)
        _nh_delta = max(0, (res_eff or 0) - _base_log)
        if _nh_delta > 0:
            nh_meat_note = f"Sheet LOG uses Override/Matrix RES; apply -{_nh_delta} in non-Override meatspace"
            for _sk_obj in skills_list:
                if _sk_obj.get("id") in ("engineering", "biotech") and not any("non-override" in str(x).lower() for x in _sk_obj.get("influencedBy", [])):
                    _sk_obj["influencedBy"].append(nh_meat_note)

    # 5. Armor (`json.armors`) - Split out cumulative sub-pieces (Ballistic Hood, RACS)
    # so Roll20 automatically checks Primary on SkinShield (+2) and Cumulative on
    # Ballistic Hood (+1) and RACS (+2)!
    armors_list: List[Dict[str, Any]] = []
    extra_wardrobe_items: List[Dict[str, Any]] = []
    raw_armors = char_data.get("armors") or char_data.get("armor") or []

    primary_idx = 0
    best_rating = -1
    for idx, arm in enumerate(raw_armors):
        if not isinstance(arm, dict):
            continue
        aname = str(arm.get("name") or "").lower()
        if any(k in aname for k in CUMULATIVE_ARMOR_KEYWORDS):
            continue
        r_val = _parse_int(arm.get("defense_rating", arm.get("rating", 0)), 0)
        if r_val > best_rating:
            best_rating = r_val
            primary_idx = idx

    extracted_cumulative_armors: List[Dict[str, Any]] = []

    for idx, arm in enumerate(raw_armors):
        if not isinstance(arm, dict):
            continue
        aname = str(arm.get("name") or "").strip()
        if not aname:
            continue
        arating = _parse_int(arm.get("defense_rating", arm.get("rating", 0)), 0)
        notes = str(arm.get("notes") or arm.get("description") or "").strip()

        accessories_out: List[Dict[str, Any]] = []
        for mod in arm.get("modifications") or arm.get("accessories") or []:
            mod_str = _stringify_accessory_item(mod)
            if not mod_str:
                continue
            mod_low = mod_str.lower()
            # Check if this accessory is a cumulative DR piece (Ballistic Hood or RACS)
            if "ballistic hood" in mod_low:
                extracted_cumulative_armors.append(
                    {
                        "name": "Ballistic Hood",
                        "rating": 1,
                        "socialrating": 0,
                        "isIgnored": False,
                        "primary": False,
                        "page": "Firing Squad p.55",
                        "description": "Cumulative +1 Defense Rating hood attachment.",
                        "accessories": [],
                    }
                )
                continue
            elif (
                "ruthenium armor" in mod_low
                or "rapid adjustment clothing system" in mod_low
                or "racs" in mod_low
            ):
                m_racs = re.search(r"(\d+)", mod_str)
                racs_r = int(m_racs.group(1)) if m_racs else 2
                extracted_cumulative_armors.append(
                    {
                        "name": f"Ruthenium Armor Concealment System (RACS {racs_r})",
                        "rating": 2,
                        "socialrating": 0,
                        "isIgnored": False,
                        "primary": False,
                        "page": "Firing Squad p.54",
                        "description": (
                            f"Ruthenium Armor Concealment System (Rating {racs_r}): Chameleon suit modification included with SecureTech SkinShield. "
                            f"Grants +2 Defense Rating during combat due to shifting patterns (Cumulative), +1 bonus Edge on Stealth tests, "
                            f"and a Perception threshold of {racs_r} to detect the wearer (drops by 1 per meter moved past 3m/round)."
                        ),
                        "accessories": [],
                    }
                )
                continue

            m_r = re.search(r"(?:x|R|Rating\s*)(\d+)\s*$", mod_str, re.I)
            r_val = (
                int(m_r.group(1))
                if m_r
                else (int(mod.get("rating", 0)) if isinstance(mod, dict) and "rating" in mod else 0)
            )
            accessories_out.append({"name": mod_str, "rating": r_val})

        social_rating = _parse_int(arm.get("social_rating", arm.get("socialrating", 0)), 0)
        if social_rating == 0:
            combined_armor_text = f"{notes} " + " ".join(a["name"] for a in accessories_out)
            m_soc = re.search(r"([+-]\d+)\s*Social", combined_armor_text, re.IGNORECASE)
            if m_soc:
                social_rating = int(m_soc.group(1))
            elif "très chic" in combined_armor_text.lower():
                m_tc = re.search(r"Très Chic\s*x?(\d+)?", combined_armor_text, re.IGNORECASE)
                social_rating = int(m_tc.group(1)) if (m_tc and m_tc.group(1)) else 1

        is_primary = idx == primary_idx
        is_cumulative = any(k in aname.lower() for k in CUMULATIVE_ARMOR_KEYWORDS)
        is_ignored = not (is_primary or is_cumulative)

        db_row = _lookup_db_row(conn, "ref_gear", arm.get("ref"), aname)
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, aname, chapter_hint="Armor")
        page_str = _format_page(
            arm.get("source") or (db_row or {}).get("source"),
            arm.get("page") or _parse_xml_attr((db_row or {}).get("raw_xml", ""), "page"),
            fallback_page=rule_page,
        )

        armors_list.append(
            {
                "name": aname,
                "rating": arating,
                "socialrating": social_rating,
                "isIgnored": is_ignored,
                "primary": is_primary,
                "page": page_str,
                "description": _combine_descriptions(notes, rule_desc),
                "accessories": accessories_out,
            }
        )

        if is_ignored and not char_data.get("_split_role"):
            soc_str = f", Social {social_rating:+d}" if social_rating else ""
            extra_wardrobe_items.append(
                {
                    "name": f"{aname} (Wardrobe - DR +{arating}{soc_str})",
                    "rating": arating,
                    "count": 1,
                    "type": "ARMOR",
                    "subType": "WARDROBE",
                    "page": page_str,
                    "description": notes
                    or f"Alternate outfit (Defense Rating +{arating}{soc_str})",
                    "accessories": [{"name": a["name"]} for a in accessories_out],
                }
            )

    # Append extracted cumulative armor pieces (Ballistic Hood, RACS)
    for c_arm in extracted_cumulative_armors:
        if not any(a["name"].lower() == c_arm["name"].lower() for a in armors_list):
            armors_list.append(c_arm)

    # For Emergent Intelligence characters inhabiting the Shiawase Man-at-Arms, export
    # the Man-At-Arms Base Armor (8) as Primary armor
    if is_ai and not armors_list:
        _maa_arm_desc = (
            "Shiawase Man-at-Arms Anthropomorphic Drone Chassis Base Armor (Armor 8). "
            "Combines with Man-at-Arms Body 15 (Base 10 + 5 Increased Structural Integrity) for 23 Physical Defense Rating."
            if has_sprite_symbiosis
            else "Shiawase Bi-Drone Man-at-Arms Anthropomorphic Drone Chassis Base Armor (Armor 8). "
            "Combines with stock Man-at-Arms Body 10 for 18 Physical Defense Rating (13-box single Condition Monitor; immune to non-electrical Stun <= 10)."
        )
        armors_list.append(
            {
                "name": "Man-At-Arms Base Armor",
                "rating": 8,
                "socialrating": 0,
                "isIgnored": False,
                "primary": True,
                "page": "Double Clutch p.140",
                "description": _maa_arm_desc,
                "accessories": [],
            }
        )

    # 6 & 7. Items (`json.items`) & Augmentations (`json.augmentations`)
    # Disguise/biotech/medical kits (Nanopaste, Nanocosmetics, Savior Medkit) are routed to
    # `json.augmentations` with `essence: 0.0`, while foci, sensors (Contacts, Earbuds,
    # Subvocal Mic), contracts, and Software Library go to `json.items`.
    items_list: List[Dict[str, Any]] = []
    seen_items = set()
    augmentations_list: List[Dict[str, Any]] = []
    seen_augs = set()

    synergies = char_data.get("synergies") or {}
    if isinstance(synergies, dict):
        for focus in synergies.get("foci") or []:
            if not isinstance(focus, dict):
                continue
            fname = str(focus.get("name") or "").strip()
            if not fname or "oracle" in fname.lower():
                continue
            frating = _parse_int(focus.get("rating", focus.get("force", 1)), 1)
            fnotes = str(
                focus.get("notes") or focus.get("effect") or "Bonded Focus"
            ).strip()
            rule_desc, rule_page = _lookup_rule_text_and_page(
                conn,
                "Resonance Focus" if "resonance" in fname.lower() else "Power Focus",
                chapter_hint="Foci",
            )
            seen_items.add(fname.lower())
            items_list.append(
                {
                    "name": fname,
                    "rating": frating,
                    "count": 1,
                    "type": "RESONANCE" if "resonance" in fname.lower() else "MAGICAL",
                    "subType": "FOCUS",
                    "page": rule_page or ("Hack & Slash p.70" if "resonance" in fname.lower() else "CRB p.147"),
                    "description": _combine_descriptions(fnotes, rule_desc),
                    "accessories": [],
                }
            )

    commlink_app_names_lower = set()
    for _app in extra_purchases.get("commlink_apps", []):
        _an = str(_app.get("name") or "").strip().lower()
        if _an:
            commlink_app_names_lower.add(_an)
            commlink_app_names_lower.add(re.sub(r"\s*\([^)]*\)\s*$", "", _an).strip())

    extra_medkit_rating = next(
        (
            eg.get("rating")
            for eg in extra_purchases.get("extra_gear", [])
            if isinstance(eg, dict)
            and "medkit" in str(eg.get("name") or "").lower()
            and isinstance(eg.get("rating"), int)
        ),
        "",
    )

    fallback_gear_info: Dict[str, Tuple[str, str]] = {
        "peak-discharge laser battery clips": (
            "Spare peak-discharge laser battery clips for Crimson Wasp eye mounts.",
            "Firing Squad p.44",
        ),
        "glitter grenades": (
            "Aerosol dispersal grenades releasing reflective chaff.",
            "Firing Squad p.36-37",
        ),
        "built-in medkit": (
            "Drone-integrated diagnostic and trauma stabilization medkit on the Man-at-Arms chassis.",
            "CRB p.119",
        ),
        "medkit": (
            "Portable medical diagnostic and trauma stabilization kit.",
            "CRB p.119",
        ),
        "laser jack": (
            "Line-of-sight optical transceiver for direct optical Matrix links.",
            "Hack & Slash p.41",
        ),
        "satellite link": (
            "Satellite uplink transceiver for remote Matrix access outside grid coverage.",
            "CRB p.268",
        ),
        "narcoject": (
            "Fast-acting non-lethal knockout toxin.",
            "CRB p.122",
        ),
        "cyanide": (
            "Fast-acting lethal toxin.",
            "Body Shop p.113",
        ),
        "mapsoft": (
            "Geospatial and regional navigation database software.",
            "CRB p.271",
        ),
        "shopsoft": (
            "Technical diagnostic and repair schematic software.",
            "CRB p.271",
        ),
        "coding facility": (
            "Dedicated software engineering and compilation facility for custom programming work.",
            "Hack & Slash",
        ),
    }

    all_gear_sources = list(char_data.get("gear") or []) + extra_purchases.get("extra_gear", [])
    for g in all_gear_sources:
        if isinstance(g, str):
            g = {"name": g}
        if not isinstance(g, dict):
            continue
        gname = str(g.get("name") or "").strip()
        if not gname:
            continue

        grating_raw = g.get("rating", g.get("capacity", ""))
        grating: Any = (
            int(grating_raw)
            if isinstance(grating_raw, (int, float)) and grating_raw > 0
            else ""
        )
        gcount = _parse_int(g.get("qty", g.get("quantity", g.get("count", 1))), 1)

        m_lead_qty = re.match(r"^(\d+)\s*x\s+(.+)$", gname, re.IGNORECASE)
        if m_lead_qty:
            parsed_qty = int(m_lead_qty.group(1))
            gname = m_lead_qty.group(2).strip()
            if gcount <= 1:
                gcount = parsed_qty

        gname_low = gname.lower()
        gname_base_low = re.sub(r"\s*\([^)]*\)\s*$", "", gname_low).strip()
        if gname_low in commlink_app_names_lower or gname_base_low in commlink_app_names_lower:
            continue
        if is_ai and any(sw_k in gname_low for sw_k in ("mapsoft", "shopsoft")):
            continue

        if "built-in medkit" in gname_low and grating == "" and extra_medkit_rating != "":
            grating = extra_medkit_rating
        elif (
            "medkit" in gname_low
            and "savior" not in gname_low
            and any("medkit" in s and "savior" not in s for s in seen_items)
        ):
            continue

        gnotes = str(g.get("notes") or g.get("description") or "").strip()

        lookup_gname = gname
        if "glitter grenades" in gname_low:
            lookup_gname = "Glitter Grenade"
        elif "built-in medkit" in gname_low:
            lookup_gname = "Medkit"
        elif gname_low == "mapsoft":
            lookup_gname = "Mapsofts"
        elif gname_low == "shopsoft":
            lookup_gname = "Shopsofts"

        db_row = _lookup_db_row(conn, "ref_gear", g.get("ref"), lookup_gname)
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, lookup_gname)
        fb_desc, fb_page = "", ""
        for fk, (fd, fp) in fallback_gear_info.items():
            if fk in gname_low:
                fb_desc, fb_page = fd, fp
                break

        page_str = _format_page(
            g.get("source") or (db_row or {}).get("source"),
            g.get("page") or _parse_xml_attr((db_row or {}).get("raw_xml", ""), "page"),
            fallback_page=rule_page or fb_page,
        )
        full_gdesc = _combine_descriptions(
            gnotes or _strip_xml_tags((db_row or {}).get("raw_xml", "")),
            rule_desc or fb_desc,
        )

        # Check if this gear item belongs in Augmentations (Nanopaste, Nanocosmetics, Savior Medkit)
        if any(k in gname.lower() for k in AUGMENTATION_GEAR_KEYWORDS):
            clean_aug_gname = re.sub(r"\s*\((?:Rating|R)\s*\d+\)", "", gname, flags=re.I).strip()
            if clean_aug_gname.lower() not in seen_augs:
                seen_augs.add(clean_aug_gname.lower())
                augmentations_list.append(
                    {
                        "name": clean_aug_gname,
                        "level": grating,
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": page_str or "Body Shop",
                        "description": full_gdesc,
                        "accessories": [],
                    }
                )
            continue

        base_gname = gname.split("(")[0].strip().lower()
        if gname.lower() in seen_items or (
            base_gname and any(base_gname == s.split("(")[0].strip().lower() for s in seen_items)
        ):
            continue
        seen_items.add(gname.lower())

        acc_out: List[Dict[str, str]] = []
        for mod in g.get("modifications") or g.get("accessories") or []:
            acc_out.append({"name": _stringify_accessory_item(mod)})

        items_list.append(
            {
                "name": gname,
                "rating": grating,
                "count": gcount,
                "type": str(g.get("category") or (db_row or {}).get("category") or "GEAR"),
                "subType": "",
                "page": page_str,
                "description": full_gdesc,
                "accessories": acc_out,
            }
        )

    # Add consolidated Software Library item to Gear if commlink apps exist (for non-AI characters)
    if extra_purchases.get("commlink_apps") and not is_ai:
        app_names = [a["name"] for a in extra_purchases["commlink_apps"] if a.get("name")]
        if app_names and "software library" not in seen_items:
            seen_items.add("software library")
            items_list.append(
                {
                    "name": "Commlink Software Library",
                    "rating": "",
                    "count": len(app_names),
                    "type": "SOFTWARE",
                    "subType": "APPS",
                    "page": "CRB / Hack & Slash / Smooth Operations",
                    "description": "Installed Commlink Apps & Utilities: " + ", ".join(app_names),
                    "accessories": [{"name": an} for an in app_names],
                }
            )

    for w_item in extra_wardrobe_items:
        if w_item["name"].lower() not in seen_items:
            seen_items.add(w_item["name"].lower())
            items_list.append(w_item)

    # Process standard Cyberware / Bioware Augmentations
    for aug in (char_data.get("augmentations") or []) + (char_data.get("cyberware") or []):
        if not isinstance(aug, dict):
            continue
        aug_name = str(aug.get("name") or "").strip()
        if not aug_name or aug_name.lower() in seen_augs:
            continue
        seen_augs.add(aug_name.lower())
        clean_aug_name = re.sub(r"\s*\((?:Rating|R)\s*\d+\)", "", aug_name, flags=re.I).strip()
        level_raw = aug.get("rating", aug.get("level", ""))
        if not level_raw:
            m_lvl = re.search(r"\((?:Rating|R)\s*(\d+)\)", aug_name, re.I)
            if m_lvl:
                level_raw = int(m_lvl.group(1))
        level_out: Any = (
            int(level_raw) if isinstance(level_raw, (int, float)) and level_raw > 0 else ""
        )

        quality_key = _normalize_aug_quality(aug.get("grade") or aug.get("quality"))
        essence_val = _parse_float(aug.get("essence", aug.get("essence_cost")), 0.0)

        db_row = _lookup_db_row(conn, "ref_cyberware", aug.get("ref"), clean_aug_name)
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, clean_aug_name)
        page_str = _format_page(
            aug.get("source") or (db_row or {}).get("source"),
            aug.get("page") or _parse_xml_attr((db_row or {}).get("raw_xml", ""), "page"),
            fallback_page=rule_page,
        )
        char_aug_desc = str(
            aug.get("notes")
            or aug.get("effect")
            or aug.get("description")
            or _strip_xml_tags((db_row or {}).get("raw_xml", ""))
            or ""
        ).strip()

        acc_out = [
            {"name": _stringify_accessory_item(m)}
            for m in (aug.get("modifications") or aug.get("accessories") or [])
        ]

        augmentations_list.append(
            {
                "name": clean_aug_name,
                "level": level_out,
                "quality": quality_key,
                "essence": essence_val,
                "page": page_str,
                "description": _combine_descriptions(char_aug_desc, rule_desc),
                "accessories": acc_out,
            }
        )

    # Route inhabited anthrodrone (Shiawase Man-at-Arms) chassis upgrades into Augmentations
    if is_ai:
        maa_drone = next(
            (
                d
                for d in (char_data.get("drones") or [])
                if isinstance(d, dict) and "man-at-arms" in str(d.get("name", "")).lower()
            ),
            None,
        )
        if maa_drone is not None:
            from sr6core.rules.vehicles import parse_vehicle_modifications

            maa_prof = parse_vehicle_modifications(maa_drone, char_data=char_data)
            maa_mods_blob = " | ".join(
                str(m) for m in (maa_drone.get("modifications") or [])
            ).lower()
            body_gain = max(0, maa_prof["augmented_body"] - maa_prof["base_body"]) or 5
            maa_chassis_entries: List[Tuple[str, Dict[str, Any]]] = [
                (
                    "structural integrity",
                    {
                        "name": "Increased Structural Integrity",
                        "level": body_gain,
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.125",
                        "description": (
                            f"Chassis reinforcement (+{body_gain} Body: Base {maa_prof['base_body']} -> Body {maa_prof['augmented_body']}; 5 Chassis slots). "
                            f"Physical Condition Monitor {8 + (maa_prof['augmented_body'] + 1) // 2} and Physical DR {maa_prof['augmented_body'] + maa_prof['base_armor']}."
                        ),
                        "accessories": [],
                    },
                ),
                (
                    "vector thrust",
                    {
                        "name": "Secondary Propulsion: Vector Thrust (LAV) & Thruster Tuning",
                        "level": "",
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.134, 136-138",
                        "description": (
                            "Forearm/calf vector thrusters with scapular wing spars (5 Powertrain slots; flight speed/handling), "
                            "Improved Acceleration (2 Ranks: +60% -> 41 m/rd), Top Speed Increase (3 Ranks: +60% -> 480 / 576 km/h), "
                            "plus thigh Nitro Boost capacitors (RP) and Hydrocarbon Fuel Converter (RP)."
                        ),
                        "accessories": [
                            {"name": "Improved Acceleration (2 Ranks)"},
                            {"name": "Top Speed Increase (3 Ranks)"},
                            {"name": "Nitro Boost (RP)"},
                            {"name": "Hydrocarbon Fuel Converter (RP)"},
                        ],
                    },
                ),
                (
                    "chameleon coating",
                    {
                        "name": "Chameleon Coating & Passive Stealth",
                        "level": 4,
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.138",
                        "description": (
                            "Chameleon Coating 4 (2 Electronics slots; grants Improved Invisibility 4 below second speed interval) "
                            "paired with Passive Stealth Features (1 Electronics slot; +1 threshold or -1 to opposing tests)."
                        ),
                        "accessories": [{"name": "Passive Stealth Features"}],
                    },
                ),
                (
                    "electrochromic paint",
                    {
                        "name": "Electrochromic Paint",
                        "level": "",
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.138 / CRB p.265",
                        "description": "1 Electronics slot. Duplicates CRB p.265 Electrochromic Feature across exterior hull/Realistic Features (wireless free Minor Action to shift color, livery, patterns, or commlink visuals).",
                        "accessories": [],
                    },
                ),
                (
                    "wheeled",
                    {
                        "name": "Secondary Propulsion: Wheeled",
                        "level": "",
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.139",
                        "description": (
                            "2 Powertrain slots; grants wheeled ground propulsion (Accel 10, Speed 15/120)."
                        ),
                        "accessories": [],
                    },
                ),
                (
                    "realistic features",
                    {
                        "name": "Realistic Features",
                        "level": (
                            _rf_lvl := max(
                                [int(r) for r in re.findall(r"realistic features\s*\((?:rating|r)?\s*(\d+)\)", maa_mods_blob, re.IGNORECASE)]
                                or [4 if (has_sprite_symbiosis and not char_data.get("_is_virtual_sprite")) else 1]
                            )
                        ),
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.131-132",
                        "description": f"Realistic anthropomorphic mimicry ({_rf_lvl} Chassis slots, Rating {_rf_lvl}; Perception Threshold {_rf_lvl} to recognize as artificial).",
                        "accessories": [],
                    },
                ),
                (
                    "cyberarm (right",
                    {
                        "name": "Synthetic Cyberarm (Right) — 12 Capacity",
                        "level": "",
                        "quality": "USED",
                        "essence": 0.0,
                        "page": "CRB p.282, 289 / DC p.131 / BS p.35, 44, 49",
                        "description": (
                            "Used Synthetic Cyberarm replacing factory right anthroform cyberlimb (0 vehicle mod slots); "
                            "Bulk Modification R4 expands capacity 8 -> 12 [c]. Houses Tesla Coil (8 Cap) and Sensor Dazzler (4 Cap)."
                        ),
                        "accessories": [
                            {"name": "Bulk Modification R4 (+4 Cap)"},
                            {"name": "Tesla Coil (Cyberweapon, 8 Cap)"},
                            {"name": "Sensor Dazzler (4 Cap)"},
                        ],
                    },
                ),
                (
                    "cyberarm (left",
                    {
                        "name": "Synthetic Cyberarm (Left) — 12 Capacity",
                        "level": "",
                        "quality": "USED",
                        "essence": 0.0,
                        "page": "CRB p.282, 289 / DC p.131 / BS p.44, 49",
                        "description": (
                            "Used Synthetic Cyberarm replacing factory left anthroform cyberlimb (0 vehicle mod slots); "
                            "Bulk Modification R4 expands capacity 8 -> 12 [c]. Houses Wrist Shield (10 Cap, +4 DR) and Built-In Utility Kit (2 Cap)."
                        ),
                        "accessories": [
                            {"name": "Bulk Modification R4 (+4 Cap)"},
                            {"name": "Wrist Shield (10 Cap, +4 DR)"},
                            {"name": "Built-In Utility Kit (2 Cap)"},
                        ],
                    },
                ),
                (
                    "enhanced sensors",
                    {
                        "name": "Enhanced Sensors Array",
                        "level": max(
                            [maa_prof["hardware_sensor"]]
                            + [int(r) for r in re.findall(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", maa_mods_blob, re.IGNORECASE)]
                        ),
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.142",
                        "description": (
                            f"Base Sensor 2 upgraded to Hardware Sensor "
                            f"{max([maa_prof['hardware_sensor']] + [int(r) for r in re.findall(r'enhanced sensors\\s*\\((?:rating|r)?\\s*(\\d+)\\)', maa_mods_blob, re.IGNORECASE)])} "
                            f"(Passive {maa_prof['augmented_sensor']} w/ Sensor Upgrade, "
                            f"{maa_prof['enlightened_sensor']} w/ Enlighten Automaton)."
                        ),
                        "accessories": [
                            {"name": "Camera w/ Image Link"},
                            {"name": "Omni-Directional Mic w/ Sound Link"},
                            {"name": "Ultrasound"},
                            {"name": "Low-Light Vision"},
                            {"name": "Flare Compensation"},
                        ],
                    },
                ),
                (
                    "weapon mount",
                    {
                        "name": "Weapon Mount (Small) x2 & Ocular Pop-Out Concealment" if ("crimson wasp" in maa_mods_blob or "pop-out" in maa_mods_blob or "ocular" in maa_mods_blob) else "Weapon Mount (Small)",
                        "level": "",
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.124, 142-144" if ("crimson wasp" in maa_mods_blob or "pop-out" in maa_mods_blob or "ocular" in maa_mods_blob) else "Double Clutch p.142",
                        "description": (
                            "1 Standard Hardpoint split into 2 Small Hardpoints (DC p.124) with ocular Pop-Out Concealment "
                            "(0.5 Chassis slots each, DC p.143-144) mounting 2x Crimson Wasp eye lasers."
                            if ("crimson wasp" in maa_mods_blob or "pop-out" in maa_mods_blob or "ocular" in maa_mods_blob)
                            else "Forearm-mounted Small Weapon Mount under sleeve for second Parashield DART Pistol (Blight)."
                        ),
                        "accessories": (
                            [
                                {"name": "Pop-Out Concealment (Small) x2"},
                                {"name": "Crimson Wasp x2 (Eye Mounts)"},
                            ]
                            if ("crimson wasp" in maa_mods_blob or "pop-out" in maa_mods_blob or "ocular" in maa_mods_blob)
                            else []
                        ),
                    },
                ),
                (
                    "ram plate",
                    {
                        "name": "Ram Plate (Left Forearm Wrist-Shield)",
                        "level": "",
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.144",
                        "description": (
                            f"3rd Standard Hardpoint on left forearm wrist-shield mount; adds Body ({maa_prof['augmented_body']}) "
                            "to Ramming Attack Rating and halves return collision damage."
                        ),
                        "accessories": [],
                    },
                ),
                (
                    "drone rack",
                    {
                        "name": "Drone Rack (Small) & Integrated Hardline Comms",
                        "level": "",
                        "quality": "STANDARD",
                        "essence": 0.0,
                        "page": "Double Clutch p.143",
                        "description": (
                            "2nd Standard Hardpoint abdominal bay storing Federated-Boeing Sky Commander "
                            "(foldable swing-wing geometry). Includes integrated Satellite Link and Laser Jack hardpoints."
                        ),
                        "accessories": [
                            {"name": "Stores: Federated-Boeing Sky Commander"},
                            {"name": "Satellite Link"},
                            {"name": "Laser Jack"},
                        ],
                    },
                ),
            ]
            for mod_key, aug_entry in maa_chassis_entries:
                if (mod_key in maa_mods_blob or (not maa_mods_blob and has_sprite_symbiosis)) and aug_entry["name"].lower() not in seen_augs:
                    seen_augs.add(aug_entry["name"].lower())
                    augmentations_list.append(aug_entry)

    # 8. Vehicles & Drones (`json.vehicles`, `json.drones`)
    vehicles_list: List[Dict[str, Any]] = []
    drones_list: List[Dict[str, Any]] = []

    def _format_vehicle_or_drone(v: Dict[str, Any], is_drone: bool) -> Dict[str, Any]:
        vname = str(v.get("name") or "Vehicle").strip()
        db_row = _lookup_db_row(conn, "ref_vehicles", v.get("ref"), vname)
        handling_raw = str(v.get("handling") or (db_row or {}).get("handling") or "4/4")
        h_parts = handling_raw.split("/")
        handl_on = int(re.sub(r"\D", "", h_parts[0]) or 4)
        handl_off = int(re.sub(r"\D", "", h_parts[1]) or handl_on) if len(h_parts) > 1 else handl_on

        vtype = "VEHICLES"
        if is_drone:
            sz = str(
                v.get("size") or v.get("category") or (db_row or {}).get("category") or ""
            ).upper()
            if "MICRO" in sz:
                vtype = "DRONE_MICRO"
            elif "MINI" in sz:
                vtype = "DRONE_MINI"
            elif "LARGE" in sz:
                vtype = "DRONE_LARGE"
            elif "MED" in sz:
                vtype = "DRONE_MEDIUM"
            else:
                vtype = "DRONE_SMALL"

        def _clean_drone_mod_label(raw_mod: Any) -> Tuple[str, str, int]:
            s = _stringify_accessory_item(raw_mod).strip()
            # Strip trailing purchase-ledger metadata paren `(Double Clutch, p. ...)`
            s = re.sub(r"\s*\((?:Double Clutch|CRB|SR6|Hack|Firing Squad|Sixth World|SRMG)[^)]*.*$", "", s, flags=re.I).strip()
            m_rat = re.search(r"^(.*?)\s*\((?:Rating|R)\s*(\d+)\)\s*$", s, flags=re.I)
            if m_rat:
                base = m_rat.group(1).strip()
                rat = int(m_rat.group(2))
                return f"{base} (R{rat})", base.lower(), rat
            return s, s.lower(), 0

        _dedup_mods: Dict[str, Tuple[int, str]] = {}
        _mod_order: List[str] = []
        for m in (v.get("modifications") or v.get("accessories") or []):
            lbl, key, rat = _clean_drone_mod_label(m)
            if not lbl:
                continue
            if key not in _dedup_mods:
                _mod_order.append(key)
                _dedup_mods[key] = (rat, lbl)
            elif rat >= _dedup_mods[key][0]:
                _dedup_mods[key] = (rat, lbl)
        acc_out = [{"name": _dedup_mods[k][1]} for k in _mod_order]
        page_str = _format_page(
            v.get("source") or (db_row or {}).get("source"),
            v.get("page") or "",
        )

        body_val = _parse_int(v.get("body") or (db_row or {}).get("body"), 4)
        armor_val = _parse_int(v.get("armor") or (db_row or {}).get("armor"), 4)
        pilot_val = _parse_int(v.get("pilot"), 2)
        sensor_val = _parse_int(v.get("sensor") or (db_row or {}).get("sensor"), 2)
        desc_str = str(v.get("notes") or v.get("description") or "").strip()
        extra_autosofts: Dict[str, int] = {}

        if is_ai and is_drone:
            from sr6core.rules.vehicles import parse_vehicle_modifications, calculate_drone_action_pools

            v_prof = parse_vehicle_modifications(v, char_data=char_data)
            has_reiko_maa_weapons = (not char_data.get("_is_virtual_sprite")) and (
                bool(char_data.get("sprite_powers"))
                or any(
                    "sprite symbiosis" in str(e.get("name", "")).lower()
                    for e in (char_data.get("echoes") or char_data.get("meta_echoes") or [])
                    if isinstance(e, dict)
                )
            )
            if "man-at-arms" in vname.lower() and has_reiko_maa_weapons:
                # Primary Inhabited Chassis via Override Sprite Power (Reiko outfitted chassis)
                vtype = "DRONE_MEDIUM"
                body_val = v_prof["base_body"]
                armor_val = v_prof["base_armor"]
                pilot_val = v_prof["inhabited_pilot"]
                sensor_val = v_prof["hardware_sensor"]
                res_val = res_eff or 9
                des_val = 1 if any("designer" in q.get("name", "").lower() for q in char_data.get("qualities", {}).get("positive", [])) else 0
                aug_sen = v_prof["augmented_sensor"]
                enl_sen = v_prof["enlightened_sensor"]
                enl_delta = enl_sen - aug_sen
                pools = calculate_drone_action_pools(char_data, v, mode="inhabited_override")
                acc_out = [
                    {"name": "Chassis mods listed in Augmentations tab (10 systems)"},
                    {"name": "Dual Eye Lasers / Eye Beam (2x Small Eye Mounts)"},
                    {"name": "Lightning Breath (Tesla Coil in Right Synthetic Cyberarm)"},
                    {"name": "Drone Rack: Federated-Boeing Sky Commander"},
                    {"name": f"Sensor Array (Hardware Rating {sensor_val} -> {aug_sen} Passive / {enl_sen} Enlightened)"},
                ]
                desc_str = (
                    f"{desc_str}\n"
                    f"Primary Inhabited Chassis (Override Sprite Power): Base Pilot {pilot_val} ({res_val} Resonance + {des_val} Designer) +4 Resonance Focus = {pilot_val + 4}; "
                    f"Body {body_val} +{v_prof['augmented_body'] - body_val} Structural Integrity = {v_prof['augmented_body']}; "
                    f"Sensor {sensor_val} (Hardware) +{aug_sen - sensor_val} (+1 Sensor Upgrade, +1 Home Device) = {aug_sen} Passive (+{enl_delta} Enlighten Automaton = {enl_sen} Sustained).\n"
                    f"Pilot Origins (Control Rig R1 Equiv.): +1d6 and -1 Threshold on all inhabited drone tests "
                    f"(Piloting {pools['piloting']['pool']}d6 [-1 Thresh], Gunnery {pools['gunnery']['pool']}d6 [{pools['gunnery']['pool'] + enl_delta}d6], "
                    f"Evasion {pools['evasion']['pool']}d6, Clearsight {pools['perception']['pool']}d6 [{pools['perception']['pool'] + enl_delta}d6], "
                    f"Stealth {pools['stealth']['pool']}d6)."
                ).strip()
            elif "man-at-arms" in vname.lower():
                # Generic / Stock AI-Pilot Inhabited Man-at-Arms Chassis (e.g., AshE twin hulls)
                vtype = "DRONE_MEDIUM"
                body_val = v_prof["base_body"]
                armor_val = v_prof["base_armor"]
                pilot_val = _parse_int(v.get("pilot"), res_eff or v_prof["base_pilot"]) if char_data.get("_is_virtual_sprite") else (res_eff or v_prof["base_pilot"])
                sensor_val = v_prof["hardware_sensor"]
                has_su = any("sensor upgrade" in str(q.get("name", q)).lower() for q in (char_data.get("qualities") or {}).get("positive", []))
                aug_sen = sensor_val + (1 if has_su else 0)
                enl_sen = min((sensor_val * 2) + (1 if has_su else 0), sensor_val + 4)
                auto_r = 9
                # Pilot Origins' Control Rig bonus only applies when jumped in, not when using Override.
                po_b = 0
                rf_b = next(
                    (
                        _parse_int(i.get("rating"), 4)
                        for i in items_list
                        if isinstance(i, dict) and "resonance focus" in str(i.get("name", "")).lower()
                    ),
                    4 if any(isinstance(m, dict) and "resonance focus" in str(m.get("name", "")).lower() for m in (char_data.get("modifiers") or [])) else 0,
                )
                if char_data.get("_use_indexed_autosofts") and char_data.get("_routed_autosofts") is not None:
                    extra_autosofts = dict(char_data["_routed_autosofts"].vehicle_autosofts)
                    wt_map = getattr(char_data["_routed_autosofts"], "weapon_targeting", None) or {}
                    if wt_map and "targeting" not in extra_autosofts:
                        extra_autosofts["targeting"] = max(int(v) for v in wt_map.values())
                _sneak_blob = " ".join(
                    str(q.get("description", "")) for q in qualities_list
                ).lower()
                if char_repo_path:
                    _p_path = Path(char_repo_path) / "core" / "character_purchases.qmd"
                    if _p_path.exists():
                        _sneak_blob += " " + _p_path.read_text(encoding="utf-8").lower()
                if "sneak-sneak" in _sneak_blob and "stealth" in extra_autosofts:
                    extra_autosofts["stealth"] = int(extra_autosofts["stealth"]) + 2
                acc_out = acc_out or (
                    [
                        {"name": "Anthroform Cyberlimbs (Strength 3)"},
                        {"name": "1x Factory Standard Weapon Mount (Right Arm)"},
                        {"name": "3x Standard Hardpoints Total (10 Chassis / 10 Powertrain / 10 Electronics slots)"},
                        {"name": f"Sensor Array (Hardware Rating {sensor_val} -> {enl_sen} Always-On [+1 Sensor Upgrade, +{enl_sen - aug_sen} Enlighten Automaton; +4 aug cap])"},
                    ]
                    if char_data.get("_always_on_enlighten")
                    else [
                        {"name": "Anthroform Cyberlimbs (Strength 3)"},
                        {"name": "1x Factory Standard Weapon Mount (Right Arm)"},
                        {"name": "3x Standard Hardpoints Total (10 Chassis / 10 Powertrain / 10 Electronics slots)"},
                        {"name": f"Sensor Array (Hardware Rating {sensor_val} -> {aug_sen} w/ Sensor Upgrade, {enl_sen} Enlightened)"},
                    ]
                )
                owner_lbl = street_name if char_data.get("_is_virtual_sprite") else "Étaín"
                desc_str = (
                    f"DR {body_val + armor_val} (non-elec Stun <= {body_val} immune) | "
                    f"Pilot {pilot_val + rf_b} | Sensor {enl_sen} (Enlighten Automaton always sustained)."
                    if char_data.get("_always_on_enlighten")
                    else (
                        f"DR {body_val + armor_val} (non-elec Stun <= {body_val} immune) | "
                        f"Pilot {pilot_val + rf_b} | Sensor {aug_sen} ({enl_sen} Enl)."
                    )
                )
            else:
                hw_sen = v_prof["hardware_sensor"]
                sensor_val = v_prof["augmented_sensor"]
                shared_auto = 9
                sneak_chunks = [
                    str(v.get("modifications") or ""),
                    str(v.get("accessories") or ""),
                ]
                for md in char_data.get("matrix_devices") or []:
                    if isinstance(md, dict):
                        sneak_chunks.append(
                            f"{md.get('name', '')} {md.get('notes', '')} {md.get('description', '')} {md.get('accessories', '')}"
                        )
                sneak_bonus = 2 if "sneak-sneak" in " ".join(sneak_chunks).lower() else 0
                stealth_auto = shared_auto + sneak_bonus
                sprite_pilot = 8
                sprite_mod = max(0, sprite_pilot - pilot_val)
                extra_autosofts = {
                    "clearsight": shared_auto,
                    "electronicWarfare": shared_auto,
                    "evasion": shared_auto,
                    "maneuvering": shared_auto,
                    "targeting": shared_auto,
                    "stealth": stealth_auto,
                }
                desc_str = (
                    f"{desc_str}\n"
                    f"Autonomous Secondary Drone (Own Pilot {pilot_val}, Sensor {hw_sen} +1 Sensor Upgrade = {sensor_val}; "
                    f"R{shared_auto} Shared Autosofts via RCC/Software Emulator, +{sneak_bonus} Stealth from Sneak-Sneak = {stealth_auto}): "
                    f"Piloting/Evasion {pilot_val + shared_auto}d6, Targeting/Clearsight {sensor_val + shared_auto}d6, Stealth {pilot_val + stealth_auto}d6. "
                    f"If Sprite-inhabited (set Pilot Mod +{sprite_mod} -> Pilot {sprite_pilot}): Piloting/Evasion {sprite_pilot + shared_auto}d6, Stealth {sprite_pilot + stealth_auto}d6."
                ).strip()

        _mod_blob = " ".join(str(m).lower() for m in (v.get("modifications") or []))
        _is_wheeled = "wheeled" in _mod_blob
        _has_smart_tires = "smart tires" in _mod_blob
        _accel_out = (15 if _has_smart_tires else 10) if _is_wheeled else _parse_int(v.get("accel") or v.get("acceleration") or (db_row or {}).get("accel"), 10)
        _speed_int_out = (25 if _has_smart_tires else 15) if _is_wheeled else _parse_int(v.get("speed_interval"), 20)
        _speed_out = 120 if _is_wheeled else _parse_int(v.get("speed") or (db_row or {}).get("speed"), 100)
        out_veh = {
            "name": vname,
            "type": vtype,
            "subtype": str(
                v.get("subtype") or v.get("category") or (db_row or {}).get("category") or ""
            ),
            "handlOn": handl_on,
            "handlOff": handl_off,
            "accelOn": _accel_out,
            "speedIntOn": _speed_int_out,
            "speed": _speed_out,
            "body": body_val,
            "armor": armor_val,
            "pilot": pilot_val,
            "sensor": sensor_val,
            "seats": _parse_int(v.get("seats") or (db_row or {}).get("seats"), 0),
            "page": page_str,
            "description": desc_str,
            "accessories": acc_out,
        }
        out_veh.update(extra_autosofts)
        return out_veh

    for veh in char_data.get("vehicles") or []:
        if isinstance(veh, dict):
            vehicles_list.append(_format_vehicle_or_drone(veh, False))
    for drn in char_data.get("drones") or []:
        if isinstance(drn, dict):
            dname = str(drn.get("name") or "").lower()
            if is_ai and "man-at-arms" in dname:
                # Place primary inhabited chassis at index 0 of drones_list for top visibility
                formatted_drone = _format_vehicle_or_drone(drn, True)
                formatted_drone["type"] = "DRONE_MEDIUM"
                formatted_drone["subtype"] = "Anthropomorphic Drone"
                drones_list.insert(0, formatted_drone)
            else:
                drones_list.append(_format_vehicle_or_drone(drn, True))

    # 9. SINs, Lifestyles & Licenses (`json.sins`, `json.lifestyles`, `json.licenses`)
    sins_list: List[Dict[str, Any]] = []
    sin_names_set = set()
    raw_to_clean_sin: Dict[str, str] = {}

    for s in char_data.get("sins") or []:
        if isinstance(s, str):
            s = {"name": s, "rating": 1}
        if not isinstance(s, dict):
            continue
        raw_sname = str(s.get("name") or "").strip()
        if not raw_sname:
            continue
        clean_sname = re.sub(r":\s+\(", " (", raw_sname)
        clean_sname = re.sub(r"\s{2,}", " ", clean_sname).strip()
        raw_to_clean_sin[raw_sname] = clean_sname
        if clean_sname in sin_names_set:
            continue
        sin_names_set.add(clean_sname)
        srating = _parse_int(s.get("rating", s.get("quality", 4)), 4)
        sins_list.append(
            {
                "name": clean_sname,
                "quality": srating,
                "description": str(
                    s.get("notes") or s.get("description") or f"Rating {srating} Identity"
                ),
            }
        )

    if not sins_list:
        default_sin_name = f"{street_name} (Primary Identity)"
        sins_list.append(
            {
                "name": default_sin_name,
                "quality": 4,
                "description": "Primary Runner Identity",
            }
        )
        sin_names_set.add(default_sin_name)

    primary_sin_name = sins_list[0]["name"]

    lifestyles_list: List[Dict[str, Any]] = []
    raw_lifestyles = list(char_data.get("lifestyles") or [])
    if not raw_lifestyles and resources.get("lifestyle"):
        raw_lifestyles = [resources["lifestyle"]]
    if not raw_lifestyles:
        raw_lifestyles = [
            {
                "type": "Low",
                "custom_name": "Primary Safehouse / Lifestyle",
                "months_paid": 1,
                "sin": primary_sin_name,
            }
        ]

    for lf in raw_lifestyles:
        if isinstance(lf, str):
            lf = {"type": lf, "months_paid": 1}
        if not isinstance(lf, dict):
            continue
        lf_type = str(lf.get("type") or lf.get("name") or "Middle").strip()
        lf_custom = str(
            lf.get("custom_name") or lf.get("location") or lf.get("notes") or lf_type
        ).strip()
        lf_months = _parse_int(lf.get("months_paid", lf.get("paidMonths", 1)), 1)
        raw_lf_sin = str(lf.get("sin") or primary_sin_name).strip()
        lf_sin = raw_to_clean_sin.get(raw_lf_sin, re.sub(r":\s+\(", " (", raw_lf_sin).strip())
        if lf_sin not in sin_names_set:
            lf_sin = primary_sin_name

        lifestyles_list.append(
            {
                "name": lf_type,
                "customName": lf_custom,
                "paidMonths": lf_months,
                "sin": lf_sin,
            }
        )

    licenses_list: List[Dict[str, Any]] = []
    for lic in char_data.get("licenses") or []:
        if isinstance(lic, str):
            lic = {"name": lic}
        if not isinstance(lic, dict):
            continue
        lic_name = str(lic.get("name") or "").strip()
        if not lic_name:
            continue
        lic_rating = lic.get("rating")
        if (
            lic_rating
            and f"r{lic_rating}" not in lic_name.lower()
            and f"rating {lic_rating}" not in lic_name.lower()
        ):
            lic_display = f"{lic_name} (R{lic_rating})"
        else:
            lic_display = lic_name

        raw_lic_sin = str(lic.get("sin") or primary_sin_name).strip()
        lic_sin = raw_to_clean_sin.get(raw_lic_sin, re.sub(r":\s+\(", " (", raw_lic_sin).strip())
        if lic_sin not in sin_names_set:
            lic_sin = primary_sin_name

        licenses_list.append(
            {
                "name": lic_display,
                "sin": lic_sin,
            }
        )

    # 10. Contacts (`json.contacts`) - Merge chargen contacts + mission contacts
    contacts_list: List[Dict[str, Any]] = []
    raw_contacts = char_data.get("contacts") or []
    if isinstance(raw_contacts, dict):
        contact_iter = list(raw_contacts.values())
    elif isinstance(raw_contacts, list):
        contact_iter = list(raw_contacts)
    else:
        contact_iter = []

    seen_contacts: Dict[str, Dict[str, Any]] = {}
    for c in contact_iter:
        if not isinstance(c, dict):
            continue
        cname = str(c.get("name") or c.get("canonical_name") or "").strip()
        if not cname:
            continue
        seen_contacts[cname.lower()] = dict(c)

    # Merge chargen contacts from `character_build.qmd`, preserving higher C/L ratings
    for cc in chargen_contacts:
        cc_name = str(cc.get("name") or "").strip()
        if not cc_name:
            continue
        key = cc_name.lower()
        if key not in seen_contacts:
            seen_contacts[key] = cc
        else:
            existing = seen_contacts[key]
            existing["connection"] = max(
                _parse_int(existing.get("connection", existing.get("influence", 1)), 1),
                _parse_int(cc.get("connection", 1), 1),
            )
            existing["loyalty"] = max(
                _parse_int(existing.get("loyalty", 1), 1),
                _parse_int(cc.get("loyalty", 1), 1),
            )

    pos_qual_names = {
        str(q.get("name", q) if isinstance(q, dict) else q).strip().lower()
        for q in (char_data.get("qualities") or {}).get("positive", [])
    }
    has_candle = any("candle in the dark" in qn for qn in pos_qual_names)
    has_fast_friend = any("fast friend" in qn for qn in pos_qual_names)

    for c in seen_contacts.values():
        cname = str(c.get("name") or c.get("canonical_name") or "").strip()
        favors = _parse_int(c.get("favors"), 0)
        if favors > 0 and "fp)" not in cname.lower():
            cname = f"{cname} ({favors} FP)"

        ctype = str(c.get("archetype") or c.get("type") or c.get("role") or "Contact").strip()
        types_str = str(c.get("types_str") or ", ".join(c.get("types") or [])).strip()
        if types_str and f"[{types_str}]" not in ctype and types_str.lower() not in ctype.lower():
            ctype = f"{ctype} [{types_str}]"
        if c.get("region") and f"({c['region']})" not in ctype:
            ctype = f"{ctype} ({c['region']})"

        is_group = any(k in f"{ctype} {cname}".lower() for k in ("mug", "conclave", "coven", "group", "network"))
        base_loyalty = _parse_int(c.get("loyalty"), 1)
        loyalty = (base_loyalty + 2) if (has_candle and not is_group) else base_loyalty
        connection = _parse_int(c.get("connection", c.get("influence", 1)), 1)
        raw_cdesc = str(c.get("notes") or c.get("description") or "").strip()
        # Strip verbose SRM boilerplate ("Uses: ... (Shadowrun Missions ...) | Types: ...")
        cdesc_parts = [
            p.strip()
            for p in raw_cdesc.split("|")
            if p.strip()
            and not p.strip().lower().startswith("uses:")
            and not p.strip().lower().startswith("types:")
        ]
        cdesc = " | ".join(cdesc_parts)
        cdesc = re.sub(r"^(?:Character Creation|(?:SRM|CMP|PM|SMH)[.\s-]*\d{4}[.\s-]*\d+)\s*[—\-:]\s*", "", cdesc).strip()
        if has_candle and not is_group:
            candle_tag = f"L{base_loyalty}->{loyalty} (Candle in the Darkness +2)"
            cdesc = f"{cdesc} | {candle_tag}" if cdesc else candle_tag

        contacts_list.append(
            {
                "name": cname,
                "type": ctype,
                "loyalty": loyalty,
                "influence": connection,
                "connection": connection,
                "favors": favors,
                "favor": favors,
                "description": cdesc,
            }
        )

    contacts_list.sort(key=lambda c: str(c.get("name") or "").lower())

    # 11. Weapons (`json.longRangeWeapons`, `json.closeCombatWeapons`, and `json.grenades`)
    ranged_weapons_list: List[Dict[str, Any]] = []
    melee_weapons_list: List[Dict[str, Any]] = []
    grenades_list: List[Dict[str, Any]] = []

    raw_weapons = char_data.get("weapons") or []
    ranged_items: List[Dict[str, Any]] = []
    melee_items: List[Dict[str, Any]] = []
    grenade_items: List[Dict[str, Any]] = []

    if isinstance(raw_weapons, dict):
        ranged_items.extend(raw_weapons.get("ranged") or [])
        melee_items.extend(raw_weapons.get("close_combat") or raw_weapons.get("melee") or [])
        grenade_items.extend(raw_weapons.get("grenades") or [])
    elif isinstance(raw_weapons, list):
        for w in raw_weapons:
            if not isinstance(w, dict):
                continue
            wcat = str(w.get("category") or w.get("type") or "").lower()
            wskill = str(w.get("skill") or "").lower()
            if "grenade" in wcat and "launcher" not in wcat:
                grenade_items.append(w)
            elif any(
                k in wcat or k in wskill
                for k in ("melee", "blade", "club", "unarmed", "close")
            ):
                melee_items.append(w)
            else:
                ranged_items.append(w)

    _, _weap_agi_eff = _resolve_attribute_from_block(attrs_block, "physical", "agility", 3)
    _, _weap_log_eff = _resolve_attribute_from_block(attrs_block, "mental", "logic", 3)
    _weap_skill_ratings = {
        s["id"]: int(s.get("rating") or 0)
        for s in skills_list
        if s.get("id") not in ("knowledge", "language")
    }

    def _default_weapon_pool(wskill_id: str, accessories: List[Dict[str, str]]) -> int:
        attr_val = _weap_log_eff if wskill_id == "engineering" else _weap_agi_eff
        sk_val = _weap_skill_ratings.get(wskill_id, 0)
        sk_eff = sk_val if sk_val > 0 else -1
        smart_b = 1 if any("martgun" in a["name"].lower() or "martlink" in a["name"].lower() for a in accessories) else 0
        return max(0, int(attr_val) + int(sk_eff) + smart_b)

    has_crimson_wasp = any(
        k in str(rw.get("name", "")).lower()
        for rw in ranged_items
        for k in ("crimson wasp", "dual eye lasers", "eye beam")
    )
    has_red_fox = any("red fox" in str(rw.get("name", "")).lower() for rw in ranged_items)
    if is_ai and has_crimson_wasp:
        from sr6core.rules.vehicles import calculate_drone_action_pools

        maa_src = next(
            (d for d in (char_data.get("drones") or []) if isinstance(d, dict) and "man-at-arms" in str(d.get("name", "")).lower()),
            {"name": "Shiawase Man-at-Arms", "sensor": 2, "pilot": 2, "body": 10},
        )
        maa_pools = calculate_drone_action_pools(char_data, maa_src, mode="inhabited_override")
        wasp_pool = maa_pools["gunnery"]["pool"]
        # Tesla Coil is an internal cyberweapon without a Smartgun System (-1 vs smartlinked Targeting pool)
        has_smartlink_mod = any(
            isinstance(m, dict) and m.get("enabled", True) and m.get("id") == "smartlink_wireless"
            for m in (char_data.get("modifiers") or [])
        )
        tesla_pool = wasp_pool - (1 if has_smartlink_mod else 0)
        ranged_weapons_list.extend(
            [
                {
                    "name": "Dual Eye Lasers",
                    "skill": "exotic_weapons",
                    "pool": wasp_pool,
                    "damage": "7P*",
                    "attackRating": "22/20/17/12/-",
                    "mode": "SS",
                    "ammunition": "30",
                    "page": "FS 44 / DC 143",
                    "description": "Weapon: FS 44 / DC 143. Dual Crimson Wasps (Crimson Wasp Array, 2x Link-Fired). Link Fire: DC 143 (+2 DV, +1 AR). Costs 1 major & 1 minor action to fire. 1 Wild Die. Decreases by 2P at Medium.",
                    "wifi": [],
                    "accessories": [{"name": "Smartgun System (Internal)"}, {"name": "Peak-Discharge Laser Battery Clips"}],
                },
                {
                    "name": "Lightning Breath",
                    "skill": "exotic_weapons",
                    "pool": tesla_pool,
                    "damage": "5S(e)",
                    "attackRating": "10/12*/-/-/-",
                    "mode": "SS",
                    "ammunition": "20",
                    "page": "BS 49 / SR6 117",
                    "description": "Weapon: BS 49 / SR6 117. Tesla Coil (single target / Straight). Flamethrower rules: SR6 117. Direct 20m stream.",
                    "wifi": [],
                    "accessories": [],
                },
                {
                    "name": "Eye Beam",
                    "skill": "exotic_weapons",
                    "pool": wasp_pool,
                    "damage": "5P*",
                    "attackRating": "21/19/16/11/-",
                    "mode": "SS",
                    "ammunition": "30",
                    "page": "FS 44",
                    "description": "Weapon: FS 44. Single Crimson Wasp (Eye Mount). Independent eye mount. 1 Wild Die. Decreases to 3P at Medium.",
                    "wifi": [],
                    "accessories": [{"name": "Smartgun System (Internal)"}],
                },
                {
                    "name": "Mega Lightning Breath",
                    "skill": "exotic_weapons",
                    "pool": tesla_pool,
                    "damage": "4S(e)",
                    "attackRating": "12/14*/-/-/-",
                    "mode": "SS",
                    "ammunition": "20",
                    "page": "BS 49 / SR6 117",
                    "description": "Weapon: BS 49 / SR6 117. Tesla Coil (narrow cone / Wobbly). Flamethrower rules: SR6 117. Fires in a cone 20m long, 3m at base (apex angle 8.58). May use wild die.",
                    "wifi": [],
                    "accessories": [],
                },
                {
                    "name": "Giga Lightning Breath",
                    "skill": "exotic_weapons",
                    "pool": tesla_pool,
                    "damage": "2S(e)",
                    "attackRating": "14/16*/-/-/-",
                    "mode": "SS",
                    "ammunition": "20",
                    "page": "BS 49 / SR6 117",
                    "description": "Weapon: BS 49 / SR6 117. Tesla Coil (wide cone / Sweeping). Flamethrower rules: SR6 117. Fires in a cone 20m long, 10m at base (apex angle 28.07). May use wild die.",
                    "wifi": [],
                    "accessories": [],
                },
            ]
        )
    elif is_ai and has_red_fox:
        ranged_weapons_list.extend(
            [
                {
                    "name": "Red Fox Array (2x Link-Fired)",
                    "skill": "exotic_weapons",
                    "pool": 20,
                    "damage": "8P",
                    "attackRating": "21/23/21/14/-",
                    "mode": "SS",
                    "ammunition": "30",
                    "page": "FS 44",
                    "description": "Weapon: FS 44. Link Fire: DC 143. Costs 1 major & 1 minor action to fire. 2 Wild Dice.",
                    "wifi": [],
                    "accessories": [{"name": "Smartgun System (Internal)"}, {"name": "Peak-Discharge Laser Battery Clips"}],
                },
                {
                    "name": "Tesla Coil (Straight)",
                    "skill": "exotic_weapons",
                    "pool": 20,
                    "damage": "5S(e)",
                    "attackRating": "10/12*/-/-/-",
                    "mode": "SS",
                    "ammunition": "20",
                    "page": "BS 49",
                    "description": "Weapon: BS 49. Flamethrower rules: SR6 117.",
                    "wifi": [],
                    "accessories": [],
                },
                {
                    "name": "Red Fox (single beam)",
                    "skill": "exotic_weapons",
                    "pool": 20,
                    "damage": "6P",
                    "attackRating": "20/22/20/13/-",
                    "mode": "SS",
                    "ammunition": "30",
                    "page": "FS 44",
                    "description": "Weapon: FS 44. 1 Wild Die.",
                    "wifi": [],
                    "accessories": [{"name": "Smartgun System (Internal)"}],
                },
                {
                    "name": "Tesla Coil (Wobbly)",
                    "skill": "exotic_weapons",
                    "pool": 20,
                    "damage": "4S(e)",
                    "attackRating": "12/14*/-/-/-",
                    "mode": "SS",
                    "ammunition": "20",
                    "page": "BS 49",
                    "description": "Weapon: BS 49. Flamethrower rules: SR6 117. Fires in a cone 20m long, 3m at base (apex angle 8.58). May use wild die.",
                    "wifi": [],
                    "accessories": [],
                },
                {
                    "name": "Tesla Coil (Sweep)",
                    "skill": "exotic_weapons",
                    "pool": 20,
                    "damage": "2S(e)",
                    "attackRating": "14/16*/-/-/-",
                    "mode": "SS",
                    "ammunition": "20",
                    "page": "BS 49",
                    "description": "Weapon: BS 49. Flamethrower rules: SR6 117. Fires in a cone 20m long, 10m at base (apex angle 28.07). May use wild die.",
                    "wifi": [],
                    "accessories": [],
                },
            ]
        )
    else:
        for rw in ranged_items:
            wname = str(rw.get("name") or "Ranged Weapon").strip()
            db_row = _lookup_db_row(conn, "ref_weapons", rw.get("ref"), wname)
            wcat = str(rw.get("category") or (db_row or {}).get("category") or "")
            wskill = _normalize_weapon_skill(rw.get("skill"), wcat, is_melee=False)
            wdmg = str(rw.get("damage") or rw.get("dv") or (db_row or {}).get("damage") or "3P").strip()
            war = _normalize_attack_rating(
                rw.get("attack_rating") or rw.get("attackRating") or rw.get("ar") or (db_row or {}).get("attack_rating"),
                is_melee=False,
            )
            wmode = str(
                rw.get("modes") or rw.get("mode") or (db_row or {}).get("modes") or "SA"
            ).strip()
            wammo = str(
                rw.get("ammo") or rw.get("ammunition") or (db_row or {}).get("ammo") or "10(c)"
            ).strip()
            page_str = _format_page(
                rw.get("source") or (db_row or {}).get("source"),
                rw.get("page") or "",
            )
            acc_out = [
                {"name": _stringify_accessory_item(m)}
                for m in (rw.get("modifications") or rw.get("accessories") or [])
            ]
            rw_pool = (
                int(rw["pool"])
                if rw.get("pool") is not None
                else _default_weapon_pool(wskill, acc_out)
            )
            ranged_weapons_list.append(
                {
                    "name": wname,
                    "skill": wskill,
                    "pool": rw_pool,
                    "primary": bool(rw.get("primary", False)),
                    "damage": wdmg,
                    "attackRating": war,
                    "mode": wmode,
                    "ammunition": wammo,
                    "page": page_str,
                    "description": str(rw.get("notes") or rw.get("description") or ""),
                    "wifi": [str(x) for x in (rw.get("wifi") or [])],
                    "accessories": acc_out,
                }
            )

    # If the character has the Channeling metamagic, include `Elemental Attack` as a
    # ranged weapon macro card so the GM gets the full range-band AR & DV display in chat!
    # (Per Street Wyrd p.121, channeling mages do not gain access to Engulf.)
    has_channeling = any(
        "channeling" in str(m.get("name", m) if isinstance(m, dict) else m).lower()
        for m in metamagic_raw
    )
    if has_channeling and not any(
        "elemental attack" in rw["name"].lower() for rw in ranged_weapons_list
    ):
        _, cha_eff = _resolve_attribute_from_block(attrs_block, "mental", "charisma", 6)
        _, agi_eff = _resolve_attribute_from_block(attrs_block, "physical", "agility", 3)
        exotic_rating = next(
            (s["rating"] for s in skills_list if s["id"] == "exotic_weapons"), 0
        )
        # Per CRB p.223, Elemental Attack uses Magic + Agility.
        # Roll20 computes Ranged Weapon Pool as Agility + Exotic Weapons (-1 if unskilled) + Mod.
        elem_pool = magic_eff + agi_eff
        recommended_mod = magic_eff - (exotic_rating if exotic_rating > 0 else -1)
        ar_val = magic_eff + cha_eff
        elem_desc, elem_page = _lookup_rule_text_and_page(conn, "Elemental Attack", chapter_hint="Critter")
        ranged_weapons_list.append(
            {
                "name": "Elemental Attack",
                "skill": "exotic_weapons",
                "pool": int(elem_pool),
                "primary": True,
                "damage": f"{magic_eff}P",
                "attackRating": f"{ar_val}/{ar_val}/{ar_val}/-/-",
                "mode": "SS",
                "ammunition": "0",
                "page": elem_page or "CRB p.223 / Street Wyrd p.121",
                "description": _combine_descriptions(
                    f"Channeled Spirit Ranged Attack (DV = Force P Elemental, AR = 2x Force). "
                    f"Pool: {elem_pool}d6 (Magic + Agility; Mod +{recommended_mod}).",
                    elem_desc,
                ),
                "wifi": [],
                "accessories": [],
            }
        )

    for mw in melee_items:
        wname = str(mw.get("name") or "Melee Weapon").strip()
        if is_ai and has_sprite_symbiosis and not char_data.get("_split_role") and ("drone martial arts" in wname.lower() or "ramming" in wname.lower()):
            from sr6core.rules.vehicles import parse_vehicle_modifications, calculate_drone_action_pools

            maa_src = next(
                (d for d in (char_data.get("drones") or []) if isinstance(d, dict) and "man-at-arms" in str(d.get("name", "")).lower()),
                {"name": "Shiawase Man-at-Arms", "sensor": 2, "pilot": 2, "body": 10},
            )
            maa_prof = parse_vehicle_modifications(maa_src, char_data=char_data)
            maa_pools = calculate_drone_action_pools(char_data, maa_src, mode="inhabited_override")
            ram_pool = maa_pools["piloting"]["pool"]
            ram_ar = 7 + maa_prof["augmented_sensor"] + maa_prof["augmented_body"]
            ram_ar_enl = 7 + maa_prof["enlightened_sensor"] + maa_prof["augmented_body"]
            ram_dv = f"{(maa_prof['augmented_body'] + 1) // 2}P*"
            melee_weapons_list.append(
                {
                    "name": "Drone Martial Arts",
                    "skill": "close_combat",
                    "pool": ram_pool,
                    "primary": True,
                    "damage": ram_dv,
                    "attackRating": f"{ram_ar}/-/-/-/-",
                    "page": "CRB p.201 / DC p.144",
                    "description": (
                        f"Weapon: CRB p.201 / DC p.144. Vehicle Ramming w/ Ram Plate (Shiawase Man-at-Arms). "
                        f"{ram_pool}d6 Piloting test (-1 Threshold via Pilot Origins); {ram_ar} Passive / {ram_ar_enl} Enlightened AR. "
                        f"Base DV {ram_dv} (+1/Speed Interval). Ram Plate moves blowback damage to BOD/8 (vehicles) and BOD/16 (non-vehicles)."
                    ),
                    "wifi": [],
                    "accessories": [{"name": "Ram Plate (Standard Hardpoint)"}, {"name": "Wrist Shield (10 Cap)"}],
                }
            )
            continue

        db_row = _lookup_db_row(conn, "ref_weapons", mw.get("ref"), wname)
        wcat = str(mw.get("category") or (db_row or {}).get("category") or "Melee")
        wskill = _normalize_weapon_skill(mw.get("skill"), wcat, is_melee=True)
        wdmg = str(mw.get("damage") or mw.get("dv") or (db_row or {}).get("damage") or "2P").strip()
        war = _normalize_attack_rating(
            mw.get("attack_rating") or mw.get("attackRating") or mw.get("ar") or (db_row or {}).get("attack_rating"),
            is_melee=True,
        )
        page_str = _format_page(
            mw.get("source") or (db_row or {}).get("source"),
            mw.get("page") or "",
        )
        if not page_str and "amalgam" in wname.lower():
            page_str = "Scotophobia p.181"
        acc_out = [
            {"name": _stringify_accessory_item(m)}
            for m in (mw.get("modifications") or mw.get("accessories") or [])
        ]
        if mw.get("pool") is not None:
            mw_pool = int(mw["pool"])
        elif is_ai:
            # Man-at-Arms close-combat attacks use Targeting (DP, 7) + Sensors (10) + Ally TW (4) = 21d6
            mw_pool = 21
        else:
            mw_pool = _default_weapon_pool(wskill, acc_out)
        mw_entry: Dict[str, Any] = {
            "name": wname,
            "skill": wskill,
            "pool": mw_pool,
            "primary": bool(mw.get("primary", False)),
            "damage": wdmg,
            "attackRating": war,
            "page": page_str,
            "description": str(mw.get("notes") or mw.get("description") or ""),
            "wifi": [str(x) for x in (mw.get("wifi") or [])],
            "accessories": acc_out,
        }
        melee_weapons_list.append(mw_entry)

    if not melee_weapons_list:
        _, str_eff = _resolve_attribute_from_block(attrs_block, "physical", "strength", 2)
        _, rea_eff = _resolve_attribute_from_block(attrs_block, "physical", "reaction", 2)
        melee_weapons_list.append(
            {
                "name": "Unarmed",
                "skill": "close_combat",
                "pool": _default_weapon_pool("close_combat", []),
                "primary": True,
                "damage": "2S",
                "attackRating": f"{str_eff + rea_eff}/-/-/-/-",
                "page": "CRB p.109",
                "description": "Unarmed melee attack",
                "wifi": [],
                "accessories": [],
            }
        )

    for gw in grenade_items:
        gname = str(gw.get("name") or "Grenade").strip()
        gtype = str(gw.get("type") or "@{athletics}+@{agility}").strip()
        if gtype not in ("custom", "@{athletics}+@{agility}", "@{exotic weapons}+@{logic}", "@{engineering}+@{logic}"):
            gtype = "@{athletics}+@{agility}"
        gpool = (
            int(gw["pool"])
            if gw.get("pool") is not None
            else _default_weapon_pool("athletics", [])
        )
        grenades_list.append(
            {
                "name": gname,
                "type": gtype,
                "pool": gpool,
                "ground_zero": str(gw.get("ground_zero") or gw.get("damage") or "10S").strip(),
                "close": str(gw.get("close") or "8S").strip(),
                "near": str(gw.get("near") or "6S").strip(),
                "blast": str(gw.get("blast") or "15m").strip(),
                "page": _format_page(gw.get("source"), gw.get("page") or ""),
                "description": str(gw.get("notes") or gw.get("description") or ""),
            }
        )

    # 12. Spells (`json.spells`) - Deduplicated + Enriched with full rulebook descriptions
    spells_by_key: Dict[str, Dict[str, Any]] = {}
    for sp in char_data.get("spells") or []:
        if not isinstance(sp, dict):
            continue
        sname = str(sp.get("name") or "").strip()
        if not sname:
            continue
        key = str(sp.get("ref") or sname).strip().lower()
        existing = spells_by_key.get(key)
        if existing is None:
            spells_by_key[key] = sp
        else:
            old_cat = str(existing.get("category") or "General")
            new_cat = str(sp.get("category") or "General")
            if (old_cat == "General" and new_cat != "General") or (
                len(str(sp.get("effect") or sp.get("notes") or ""))
                > len(str(existing.get("effect") or existing.get("notes") or ""))
            ):
                merged = dict(existing)
                merged.update({k: v for k, v in sp.items() if v not in (None, "", "General")})
                spells_by_key[key] = merged

    spells_list: List[Dict[str, Any]] = []
    spell_influences = list(skill_influences.get("sorcery", []))

    for sp in spells_by_key.values():
        sname = str(sp.get("name") or "").strip()
        db_row = _lookup_db_row(conn, "ref_spells", sp.get("ref"), sname)
        raw_xml = (db_row or {}).get("raw_xml", "")
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, sname, chapter_hint="Spell")

        raw_cat = sp.get("category")
        if not raw_cat or str(raw_cat).lower() == "general":
            raw_cat = (db_row or {}).get("category") or "Manipulation"
        cat_out = _normalize_spell_category(raw_cat)

        raw_dur = sp.get("duration") or (db_row or {}).get("duration") or "Sustained"
        dur_out = _normalize_spell_duration(raw_dur)

        feats_out = _extract_spell_features(sp, db_row)
        raw_rng = sp.get("range") or (db_row or {}).get("range") or "LOS"
        rng_out = _normalize_spell_range(raw_rng, is_area=("area" in feats_out))

        raw_type = sp.get("type") or _parse_xml_attr(raw_xml, "type") or "Mana"
        type_out = _normalize_spell_type(raw_type)

        drain_val = _parse_int(sp.get("drain", (db_row or {}).get("drain", 2)), 2)
        page_str = _format_page(
            sp.get("source") or (db_row or {}).get("source"),
            sp.get("page") or _parse_xml_attr(raw_xml, "page"),
            fallback_page=rule_page,
        )
        char_sp_desc = str(
            sp.get("effect")
            or sp.get("notes")
            or sp.get("description")
            or _strip_xml_tags(raw_xml)
            or ""
        ).strip()

        spells_list.append(
            {
                "name": sname,
                "category": cat_out,
                "type": type_out,
                "range": rng_out,
                "duration": dur_out,
                "drain": drain_val,
                "isAlchemistic": bool(sp.get("isAlchemistic", False)),
                "features": feats_out,
                "influencedBy": spell_influences,
                "page": page_str,
                "description": _combine_descriptions(char_sp_desc, rule_desc),
            }
        )

    # 13. Rituals (`json.rituals`)
    rituals_list: List[Dict[str, Any]] = []
    for rit in char_data.get("rituals") or []:
        if not isinstance(rit, dict):
            continue
        rname = str(rit.get("name") or "").strip()
        if not rname:
            continue
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, rname, chapter_hint="Ritual")
        rituals_list.append(
            {
                "name": rname,
                "threshold": _parse_int(rit.get("threshold"), 4),
                "page": _format_page(rit.get("source"), rit.get("page"), fallback_page=rule_page),
                "description": _combine_descriptions(
                    str(rit.get("notes") or rit.get("effect") or rit.get("description") or ""),
                    rule_desc,
                ),
                "features": [str(f) for f in (rit.get("features") or [])],
            }
        )

    # 14. Adept Powers (`json.adeptPowers`) - Enriched with full rulebook descriptions
    adept_powers_list: List[Dict[str, Any]] = []
    for ap in adept_powers_raw:
        if not isinstance(ap, dict):
            continue
        ap_name = str(ap.get("name") or "").strip()
        if not ap_name:
            continue
        clean_ap_name = re.sub(r"\s+\d+$", "", ap_name).strip()
        db_row = _lookup_db_row(conn, "ref_adept_powers", ap.get("ref"), clean_ap_name)
        raw_xml = (db_row or {}).get("raw_xml", "")
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, clean_ap_name, chapter_hint="Adept")

        lvl_raw = ap.get("rating", ap.get("level", ""))
        if not lvl_raw:
            m_end = re.search(r"\s+(\d+)$", ap_name)
            if m_end:
                lvl_raw = int(m_end.group(1))
        lvl_out: Any = int(lvl_raw) if isinstance(lvl_raw, (int, float)) and lvl_raw > 0 else ""

        cost_val = _parse_float(
            ap.get("cost_pp", ap.get("cost", (db_row or {}).get("cost", 0.5))), 0.0
        )
        act_key = _normalize_adept_activation(ap.get("action") or ap.get("activation"), raw_xml)
        page_str = _format_page(
            ap.get("source") or (db_row or {}).get("source"),
            ap.get("page") or _parse_xml_attr(raw_xml, "page"),
            fallback_page=rule_page,
        )
        char_ap_desc = str(
            ap.get("effect")
            or ap.get("notes")
            or ap.get("description")
            or _strip_xml_tags(raw_xml)
            or ""
        ).strip()

        adept_powers_list.append(
            {
                "name": clean_ap_name,
                "level": lvl_out,
                "cost": cost_val,
                "activation": act_key,
                "page": page_str,
                "description": _combine_descriptions(char_ap_desc, rule_desc),
            }
        )

    # 15. Metamagic & Echoes (`json.metamagic`, `json.echoes`) - Enriched with rulebook text
    metamagic_list: List[Dict[str, Any]] = []
    seen_mm = set()
    for mm in metamagic_raw:
        if isinstance(mm, str):
            mm = {"name": mm}
        if not isinstance(mm, dict):
            continue
        mm_name = str(mm.get("name") or "").strip()
        if not mm_name or mm_name.lower() in seen_mm:
            continue
        seen_mm.add(mm_name.lower())
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, mm_name)
        metamagic_list.append(
            {
                "name": mm_name,
                "page": _format_page(
                    mm.get("source"), mm.get("page"), fallback_page=rule_page or "CRB / Street Wyrd"
                ),
                "description": _combine_descriptions(
                    str(mm.get("effect") or mm.get("notes") or mm.get("description") or ""),
                    rule_desc,
                ),
            }
        )

    echoes_list: List[Dict[str, Any]] = []
    seen_echoes = set()
    for ec in echoes_raw:
        if isinstance(ec, str):
            ec = {"name": ec}
        if not isinstance(ec, dict):
            continue
        ec_name = str(ec.get("name") or "").strip()
        if not ec_name or ec_name.lower() in seen_echoes:
            continue
        seen_echoes.add(ec_name.lower())
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, ec_name)
        echoes_list.append(
            {
                "name": ec_name,
                "page": _format_page(ec.get("source"), ec.get("page"), fallback_page=rule_page or "CRB"),
                "description": _combine_descriptions(
                    str(ec.get("effect") or ec.get("notes") or ec.get("description") or ""),
                    rule_desc,
                ),
            }
        )

    # 16. Complex Forms (`json.complexForms`) - Includes Complex Forms & Symbiosed Sprite Powers
    complex_forms_list: List[Dict[str, Any]] = []
    seen_cfs = set()
    elec_sk = next((s for s in skills_list if s["id"] == "electronics"), {})
    elec_rat = _parse_int(elec_sk.get("rating"), 5)
    has_cf_spec = any(
        "complex forms" in sp.get("name", "").lower() for sp in elec_sk.get("specializations", [])
    )
    cf_spec_b = 2 if has_cf_spec else 0
    crack_sk = next((s for s in skills_list if s["id"] == "cracking"), {})
    crack_rat = _parse_int(crack_sk.get("rating"), 5)
    has_cybercombat_spec = any(
        "cybercombat" in sp.get("name", "").lower() for sp in crack_sk.get("specializations", [])
    )
    cybercombat_spec_b = 2 if has_cybercombat_spec else 0
    res_focus_b = next(
        (
            _parse_int(i.get("rating"), 4)
            for i in items_list
            if "resonance focus" in i["name"].lower() and i.get("rating") not in ("", None)
        ),
        4 if is_ai else 0,
    )
    taz_b = (
        4
        if (
            char_data.get("sprite_powers")
            or any("sprite symbiosis" in e["name"].lower() for e in echoes_list)
        )
        else 0
    )
    ecm_b = (
        2
        if any(
            "ecm warrior" in str(a).lower() or "m-toc" in str(md.get("name", "")).lower()
            for md in (char_data.get("matrix_devices") or char_data.get("matrixItems") or [])
            if isinstance(md, dict)
            for a in ([md.get("name", "")] + list(md.get("accessories") or []))
        )
        else 0
    )
    effective_res = res_eff or 9
    elec_cf_pool = elec_rat + cf_spec_b + effective_res + res_focus_b + taz_b
    crack_cf_pool = crack_rat + cybercombat_spec_b + effective_res + res_focus_b + taz_b + ecm_b

    ally_ht_b = 0
    for _sp in char_data.get("sprites") or []:
        if isinstance(_sp, dict) and (_sp.get("is_ally") or "ally" in str(_sp.get("name", "")).lower() or "ally" in str(_sp.get("type", "")).lower()):
            _sp_lvl = _parse_int(_sp.get("level") or _sp.get("rating"), 0)
            if _sp_lvl > 0:
                _sp_res = _parse_int(_sp.get("resonance"), _sp_lvl + 1)
                ally_ht_b = max(ally_ht_b, min(_sp_res, elec_rat))
    if not ally_ht_b and not char_data.get("_is_virtual_sprite") and char_repo_path:
        from sr6core.publishing.virtual_character import discover_virtual_builds
        for _vcfg in discover_virtual_builds(char_repo_path):
            _sp_cfg = (_vcfg or {}).get("sprite") or {}
            _sp_lvl = _parse_int(_sp_cfg.get("level") or _sp_cfg.get("rating") or (_vcfg or {}).get("level") or (_vcfg or {}).get("rating"), 0)
            if _sp_lvl > 0:
                _sp_res = _parse_int(_sp_cfg.get("resonance"), _sp_lvl + 1)
                ally_ht_b = max(ally_ht_b, min(_sp_res, elec_rat))

    for cf in char_data.get("complex_forms") or []:
        if not isinstance(cf, dict):
            continue
        cf_name = str(cf.get("name") or "").strip()
        if not cf_name or cf_name.lower() in seen_cfs:
            continue
        seen_cfs.add(cf_name.lower())
        db_row = _lookup_db_row(conn, "ref_complex_forms", cf.get("ref"), cf_name)
        raw_xml = (db_row or {}).get("raw_xml", "")
        rule_desc, rule_page = _lookup_rule_text_and_page(conn, cf_name)
        canon_cf = CANONICAL_COMPLEX_FORMS.get(cf_name.lower()) or {}
        dur_out = _normalize_cf_duration(canon_cf.get("duration") or cf.get("duration") or (db_row or {}).get("duration"))
        fading_val = canon_cf.get("fading") if "fading" in canon_cf else _parse_int(cf.get("fading", cf.get("fade", (db_row or {}).get("fade", 2))), 2)
        page_str = canon_cf.get("page") or _format_page(
            cf.get("source") or (db_row or {}).get("source"),
            cf.get("page") or _parse_xml_attr(raw_xml, "page"),
            fallback_page=rule_page,
        )
        char_cf_desc = str(
            cf.get("effect")
            or cf.get("notes")
            or cf.get("description")
            or _strip_xml_tags(raw_xml)
            or ""
        ).strip()
        char_cf_desc = re.sub(r"^Source:\s*[^|.\n]+[|.\n]*\s*", "", char_cf_desc, flags=re.IGNORECASE).strip()

        cf_infs = [str(x) for x in (cf.get("influences") or [])]
        if is_ai:
            spec_str = f" + Complex Forms Spec (+{cf_spec_b})" if cf_spec_b else ""
            if cf_name.lower() == "cyber spike":
                cf_infs.append(f"Electronics ({elec_rat}){spec_str} + Resonance ({effective_res})")
                if res_focus_b:
                    cf_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
                if taz_b:
                    cf_infs.append(f"Taz Sprite Symbiosis (+{taz_b}d6)")
                cf_infs.append(f"Total Pool: {elec_cf_pool}d6 vs Body + Essence (ECM Warrior II N/A; Electronics test)")
            elif cf_name.lower() == "resonance spike":
                cf_infs.append(f"Cracking ({crack_rat}) + Resonance ({effective_res})")
                if res_focus_b:
                    cf_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
                if taz_b:
                    cf_infs.append(f"Taz Sprite Symbiosis (+{taz_b}d6)")
                if ecm_b:
                    cf_infs.append(f"ECM Warrior II TacApp (+{ecm_b}d6 Offensive Cracking)")
                cf_infs.append(f"Total Pool: {crack_cf_pool}d6 vs Willpower + Firewall")
            else:
                cf_infs.append(f"Electronics ({elec_rat}){spec_str} + Resonance ({effective_res})")
                if res_focus_b:
                    cf_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
                if taz_b:
                    cf_infs.append(f"Taz Sprite Symbiosis (+{taz_b}d6)")
                if ally_ht_b:
                    cf_infs.append(f"Ally Hyperthreading Cmd (+{ally_ht_b}d6, H&S p.75 / SRMG Teamwork cap; non-combat)")
                cf_infs.append(f"Total Pool: {elec_cf_pool + ally_ht_b}d6")

        pos_qual_blob = " ".join(
            str(q.get("name", q) if isinstance(q, dict) else q).lower()
            for q in (char_data.get("qualities") or {}).get("positive", [])
        )
        if cf_name.lower().startswith("diffusion"):
            base_cf = (
                "Fade: 4 | Duration: Sustained\n"
                "Make an Electronics + Resonance vs. Willpower + Firewall opposed test. Each net hit reduces the target's Matrix attribute (Firewall) by 1 (to a minimum of 1)."
            )
            extras_cf: List[str] = []
            if "dissonance diffusion" in pos_qual_blob:
                extras_cf.append(
                    "Dissonance Diffusion (Shadow Cast p.85): May affect multiple Matrix attributes simultaneously. At least 1 net hit must be applied to Firewall, and additional net hits may reduce whichever Matrix attributes you choose by 1 (to a minimum of 1) while sustained."
                )
            if "dissonant technomancer" in pos_qual_blob:
                extras_cf.append(
                    "Dissonant Technomancer (Control, Shadow Cast p.84 / SRMG p.37): When targeting Devices, gain +1 Wild Die, Edge boosts cost 1 less, and hits rolled on the Wild Die reduce Fading."
                )
            cf_final_desc = "\n".join([base_cf] + extras_cf)
            if not page_str:
                page_str = "CRB p.190"
            if "dissonance diffusion" in pos_qual_blob and "Shadow Cast" not in page_str:
                page_str = f"{page_str} / Shadow Cast p.85"
        elif cf_name.lower() == "resonance spike":
            base_cf = (
                "Fade: 4 | Duration: Immediate\n"
                "Make a Cracking + Resonance vs. Willpower + Firewall test; each net hit causes 1 box of unresisted Matrix damage."
            )
            extras_cf = []
            if "dissonance spike" in pos_qual_blob:
                extras_cf.append(
                    "Dissonance Spike (Shadow Cast p.85): Also deals lethal biofeedback damage. If the target takes any damage (and survives), it suffers 1 point of Matrix Noise per point of unresisted damage (Matrix and physical) for 1d6 minutes. This noise cannot be reduced by any noise reduction and persists even if the target reboots. Can be hyperthreaded with Resonance Spike."
                )
            if "dissonant technomancer" in pos_qual_blob:
                extras_cf.append(
                    "Dissonant Technomancer (Control, Shadow Cast p.84 / SRMG p.37): When targeting Devices, gain +1 Wild Die, Edge boosts cost 1 less, and hits rolled on the Wild Die reduce Fading."
                )
            cf_final_desc = "\n".join([base_cf] + extras_cf)
            if "dissonance spike" in pos_qual_blob and "Shadow Cast" not in page_str:
                page_str = f"{page_str} / Shadow Cast p.85"
        elif CANONICAL_RULE_DESCRIPTIONS.get(cf_name.lower()):
            cf_final_desc = rule_desc
        elif rule_desc and len(char_cf_desc) < 90:
            cf_final_desc = rule_desc
        else:
            cf_final_desc = _combine_descriptions(char_cf_desc, rule_desc)

        complex_forms_list.append(
            {
                "name": cf_name,
                "duration": dur_out,
                "fading": fading_val,
                "page": page_str,
                "description": cf_final_desc,
                "influences": cf_infs,
            }
        )

    # Add Hyperthreaded combo shortcuts on Matrix Tab for characters carrying Hyperthreading
    if "hyperthreading" in seen_cfs:
        ht_base_infs = [f"Electronics ({elec_rat}) + Resonance ({effective_res})"]
        if res_focus_b:
            ht_base_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
        if taz_b:
            ht_base_infs.append(f"Taz Sprite Symbiosis (+{taz_b}d6)")
        if ally_ht_b:
            ht_base_infs.append(f"Ally Hyperthreading Cmd (+{ally_ht_b}d6, H&S p.75 / SRMG Teamwork cap; non-combat)")
        ht_base_infs.append(f"Total Pool: {elec_cf_pool + ally_ht_b}d6 (Sourceror -2 Fade, min 1)")

        if "attack attribution" in seen_cfs and "sleaze attribution" in seen_cfs:
            combo_atk_slz = "Hyperthreaded: Attack + Sleaze Attribution"
            if combo_atk_slz.lower() not in seen_cfs:
                seen_cfs.add(combo_atk_slz.lower())
                complex_forms_list.append(
                    {
                        "name": combo_atk_slz,
                        "duration": "Sustained",
                        "fading": -1,
                        "page": "Hack & Slash p.62, 66, 131",
                        "description": "Major (Sustained, Fade: Hits - 1) | Elec + RES | 1 slot; sets ATK & SLZ = hits",
                        "influences": list(ht_base_infs),
                    }
                )
        if "diffusion [firewall]" in seen_cfs and "diffusion [data processing]" in seen_cfs:
            combo_diff_fwdp = "Hyperthreaded: Diffusion [Firewall + Data Processing]"
            if combo_diff_fwdp.lower() not in seen_cfs:
                seen_cfs.add(combo_diff_fwdp.lower())
                complex_forms_list.append(
                    {
                        "name": combo_diff_fwdp,
                        "duration": "Sustained",
                        "fading": 3,
                        "page": "CRB p.190, Hack & Slash p.131",
                        "description": (
                            "1 sustaining slot (FV 3 w/ Sourceror). Electronics + Resonance vs. WIL + FW; "
                            "reduces both Firewall and Data Processing by net hits (min 1), priming VR targets for Fractal Dream (vs. INT + DP)."
                        ),
                        "influences": list(ht_base_infs),
                    }
                )
        if "resonance spike" in seen_cfs:
            combo_spike = "Hyperthreaded: Resonance Spikes"
            if combo_spike.lower() not in seen_cfs:
                seen_cfs.add(combo_spike.lower())
                spike_infs = [f"Cracking ({crack_rat}) + Resonance ({effective_res})"]
                if res_focus_b:
                    spike_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
                spike_infs.append(f"Total Pool: {crack_cf_pool}d6 vs Willpower + Firewall")
                complex_forms_list.append(
                    {
                        "name": combo_spike,
                        "duration": "Immediate",
                        "fading": 3,
                        "page": "CRB p.190, Hack & Slash p.131",
                        "description": "Major (Immediate, Fade: 3) | Crack + RES vs WIL + FW | 2 unresisted Matrix DV per net hit",
                        "influences": spike_infs,
                    }
                )
        if "enlighten automaton" in seen_cfs and "enhance autosofts" in seen_cfs:
            combo_enl_enh = "Hyperthread: Enl. Automaton + Enh. Autosoft"
            if combo_enl_enh.lower() not in seen_cfs:
                seen_cfs.add(combo_enl_enh.lower())
                _enl_hw_sen = int(drones_list[0].get("sensor") or 2) if drones_list else 2
                _enl_cap_sen = min(_enl_hw_sen * 2, _enl_hw_sen + 4)
                complex_forms_list.append(
                    {
                        "name": combo_enl_enh,
                        "duration": "Sustained",
                        "fading": -1,
                        "page": "Hack & Slash p.64, 75, 131",
                        "description": (
                            f"Major (Sustained, Fade: Hits - 1) | Elec + RES | 1 slot; "
                            f"roll w/ Edge at session start (8+ hits = +4 autosofts, "
                            f"Sensor {_enl_hw_sen} -> {_enl_cap_sen} and/or Pilot +4)"
                        ),
                        "influences": list(ht_base_infs),
                    }
                )
        elif "enhance autosofts" in seen_cfs:
            combo_enh = "Hyperthreaded: Enhance Autosofts"
            if combo_enh.lower() not in seen_cfs:
                seen_cfs.add(combo_enh.lower())
                enh_infs = [f"Electronics ({elec_rat}) + Resonance ({effective_res})"]
                if res_focus_b:
                    enh_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
                enh_infs.append(f"Total Pool: {elec_cf_pool}d6")
                complex_forms_list.append(
                    {
                        "name": combo_enh,
                        "duration": "Sustained",
                        "fading": -1,
                        "page": "Hack & Slash p.64, 131",
                        "description": (
                            "Hack & Slash p.64. FV: Hits -1 (hits [base] + 1 [hyperthreading] - 2 [sourceror]). "
                            "Targets two devices. Add +1 bonus die per 2 hits to any test using an autosoft running on the devices."
                        ),
                        "influences": enh_infs,
                    }
                )
        elif "enlighten automaton" in seen_cfs:
            combo_enl = "Hyperthreaded: Enlighten Automaton (x2)"
            if combo_enl.lower() not in seen_cfs:
                seen_cfs.add(combo_enl.lower())
                _enl_hw_sen = int(drones_list[0].get("sensor") or 2) if drones_list else 2
                _enl_cap_sen = min(_enl_hw_sen * 2, _enl_hw_sen + 4)
                complex_forms_list.append(
                    {
                        "name": combo_enl,
                        "duration": "Sustained",
                        "fading": -1,
                        "page": "Hack & Slash p.64, 131",
                        "description": (
                            f"Major (Sustained, 4 BH) | Elec + RES | Sensor {_enl_hw_sen} -> {_enl_cap_sen} (+4 cap, pre-applied) + sapient awareness"
                            if char_data.get("_always_on_enlighten")
                            else (
                                f"Major (Sustained, Fade: Hits - 1) | Elec + RES | 1 slot; boosts Sensor ({_enl_hw_sen} -> {_enl_cap_sen}) or Pilot on both drones"
                            )
                        ),
                        "influences": list(ht_base_infs),
                    }
                )
        if "diffusion [firewall]" in seen_cfs and "diffusion [data processing]" in seen_cfs:
            combo_diff_fwdp = "Hyperthreaded: Diffusion [Firewall + Data Processing]"
            if combo_diff_fwdp.lower() not in seen_cfs:
                seen_cfs.add(combo_diff_fwdp.lower())
                complex_forms_list.append(
                    {
                        "name": combo_diff_fwdp,
                        "duration": "Sustained",
                        "fading": 3,
                        "page": "CRB p.190, Hack & Slash p.131",
                        "description": (
                            "1 sustaining slot (FV 3 w/ Sourceror). Electronics + Resonance vs. WIL + FW; "
                            "reduces both Firewall and Data Processing by net hits (min 1), priming VR targets for Fractal Dream (vs. INT + DP)."
                        ),
                        "influences": list(ht_base_infs),
                    }
                )

    # Also export Resonance Power echoes (e.g., Resonance Power: Override) onto `json.complexForms`
    if not char_data.get("_is_virtual_sprite"):
        for _echo_obj in char_data.get("echoes") or []:
            _e_raw = str(_echo_obj.get("name", _echo_obj) if isinstance(_echo_obj, dict) else _echo_obj).strip()
            _m_rp = re.match(r"resonance\s+power:\s*(.+)", _e_raw, re.IGNORECASE)
            if not _m_rp:
                continue
            _rp_label = f"Resonance Power: {_m_rp.group(1).strip()}"
            if _rp_label.lower() in seen_cfs:
                continue
            seen_cfs.add(_rp_label.lower())
            _rp_key = _m_rp.group(1).strip().lower()
            _rp_canon = CANONICAL_RULE_DESCRIPTIONS.get(_rp_key)
            _rp_desc = (
                "Major (Sustained, Fade: 3; Echo, no Sourceror -2) | Elec + RES vs DR + FW | Take autopilot control; Pilot = RES"
                if _rp_key == "override"
                else (
                    "Fade: 3 (Echo, no Sourceror -2) | "
                    + (_rp_canon[0] if _rp_canon else "Elec + RES vs DR + FW | Take autopilot control; Pilot = RES")
                )
            )
            _rp_infs = [f"Electronics ({elec_rat}) + Resonance ({effective_res})"]
            if res_focus_b:
                _rp_infs.append(f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)")
            _rp_infs.append(f"Total Pool: {elec_cf_pool}d6 vs Device Rating + Firewall")
            complex_forms_list.append(
                {
                    "name": _rp_label,
                    "duration": "Sustained",
                    "fading": 3,
                    "page": "CRB p.194 / Hack & Slash p.68",
                    "description": _rp_desc,
                    "influences": _rp_infs,
                }
            )

    # Also export Symbiosed Sprite Powers into `json.complexForms` for AI / Sprite Symbiosis characters
    for sp_pow in char_data.get("sprite_powers") or []:
        if not isinstance(sp_pow, dict):
            continue
        sp_name = str(sp_pow.get("name") or "").strip()
        if not sp_name:
            continue
        display_sp_name = sp_name if "sprite power" in sp_name.lower() else f"Sprite Power: {sp_name}"
        if display_sp_name.lower() in seen_cfs:
            continue
        seen_cfs.add(display_sp_name.lower())
        sp_dur = _normalize_cf_duration(sp_pow.get("duration") or "Sustained")
        sp_desc = " | ".join(
            str(x).strip()
            for x in (
                sp_pow.get("category"),
                sp_pow.get("action") and f"Action: {sp_pow.get('action')}",
                sp_pow.get("test") and f"Test: {sp_pow.get('test')}",
                sp_pow.get("effect"),
                sp_pow.get("notes"),
            )
            if x and str(x).strip()
        )
        sp_infs = [f"Sprite Symbiosis (Taz — Companion Sprite R6, +{taz_b}d6)"] if not char_data.get("_is_virtual_sprite") else []
        if is_ai and not char_data.get("_is_virtual_sprite") and "death mark" in sp_name.lower():
            sp_infs = [
                f"Cracking ({crack_rat}) + Resonance ({effective_res})",
                f"Resonance Focus R{res_focus_b} (+{res_focus_b}d6)",
                f"Sprite Symbiosis (Taz — Companion Sprite R6, +{taz_b}d6)",
                f"ECM Warrior II TacApp (+{ecm_b}d6 Offensive Cracking)",
                f"Total Pool: {crack_cf_pool}d6 vs Intuition + Firewall",
            ]

        if char_data.get("_is_virtual_sprite"):
            _s_lvl = _parse_int(char_data.get("_sprite_level"), 6)
            _s_res = _parse_int(res_eff, _s_lvl)
            _s_is_ally = bool(char_data.get("_sprite_is_ally", False))
            _is_act = bool(sp_pow.get("active"))
            _status_tag = " [Active]" if (_is_act or _s_is_ally) else " [Swap: 1 Task]"
            _sp_low = sp_name.lower()
            _perf_sk = _s_lvl
            for _sk_obj in skills_list:
                if _sk_obj.get("id") == "con":
                    for _inf in _sk_obj.get("influencedBy") or []:
                        _m_perf = re.search(r"con\s*\[?performance\]?\s*\(r(\d+)", str(_inf), re.IGNORECASE)
                        if _m_perf:
                            _perf_sk = max(_perf_sk, int(_m_perf.group(1)))
            canon = CANONICAL_RULE_DESCRIPTIONS.get(_sp_low)
            sp_page = _format_page(sp_pow.get("source"), sp_pow.get("page")) or (canon[1] if canon else "Hack & Slash p.73")
            if not sp_desc and canon:
                sp_desc = canon[0]
            if _sp_low == "override":
                sp_infs = [f"Electronics ({_s_lvl}) + Resonance ({_s_res})", f"Total Pool: {_s_lvl + _s_res}d6 vs Device Rating + Firewall"]
                sp_dur = "Sustained"
            elif _sp_low == "phantom":
                sp_infs = [f"Electronics ({_s_lvl}) + Resonance ({_s_res})", f"Total Pool: {_s_lvl + _s_res}d6 (Threshold for Matrix Perception)"]
                sp_dur = "Sustained"
            elif _sp_low == "captivate audience":
                sp_infs = [f"Con [Performance] ({_perf_sk}) + Resonance ({_s_res})", f"Total Pool: {_perf_sk + _s_res}d6 vs Intuition + Firewall"]
                sp_dur = "Sustained"
            elif _sp_low == "harmonize":
                sp_infs = [f"Con [Performance] ({_perf_sk}) + Resonance ({_s_res})", f"Total Pool: {_perf_sk + _s_res}d6 (-Hits Noise, +Hits Heal/Repair)"]
                sp_dur = "Sustained"
            elif _sp_low == "death mark":
                sp_infs = [f"Cracking ({_s_lvl}) + Resonance ({_s_res})", f"Total Pool: {_s_lvl + _s_res}d6 vs Intuition + Firewall"]
                sp_dur = "Sustained"
            elif _sp_low == "diagnostics":
                sp_infs = [f"Electronics ({_s_lvl}) + Resonance ({_s_res})", f"Total Pool: {_s_lvl + _s_res}d6 (+1 die/hit to device tests)"]
                sp_dur = "Sustained"
            elif _sp_low == "fractal dream":
                sp_infs = [f"Cracking ({_s_lvl}) + Resonance ({_s_res})", f"Total Pool: {_s_lvl + _s_res}d6 vs Intuition + Data Processing (VR only; crashes IC)"]
                sp_dur = "Sustained"
            complex_forms_list.append(
                {
                    "name": f"Sprite Power: {sp_name}{_status_tag}",
                    "duration": sp_dur,
                    "fading": 0,
                    "page": sp_page,
                    "description": sp_desc,
                    "influences": sp_infs,
                }
            )
            continue

        complex_forms_list.append(
            {
                "name": display_sp_name,
                "duration": sp_dur,
                "fading": 0,
                "page": _format_page(sp_pow.get("source") or "Hack & Slash", sp_pow.get("page") or "65"),
                "description": sp_desc,
                "influences": sp_infs,
            }
        )

    # 17. Martial Arts (`json.martialArts`)
    martial_arts_list: List[Dict[str, Any]] = []
    for ma in char_data.get("martial_arts") or []:
        if not isinstance(ma, dict):
            continue
        ma_name = str(ma.get("name") or "").strip()
        if not ma_name:
            continue
        martial_arts_list.append(
            {
                "name": ma_name,
                "page": _format_page(ma.get("source"), ma.get("page")),
                "description": str(ma.get("notes") or ma.get("description") or ""),
                "techniques": [str(t) for t in (ma.get("techniques") or [])],
            }
        )

    # 18. Matrix Devices & Programs (`json.matrixItems`)
    matrix_items_list: List[Dict[str, Any]] = []
    seen_matrix_devices = set()

    programs_out: List[Dict[str, str]] = []
    seen_programs = set()

    for prog in (
        (char_data.get("programs") or [])
        + (char_data.get("commlink_apps") or [])
        + extra_purchases.get("programs", [])
        + extra_purchases.get("commlink_apps", [])
    ):
        if isinstance(prog, str):
            prog = {"name": prog}
        if not isinstance(prog, dict):
            continue
        pname = str(prog.get("name") or "").strip()
        if not pname or pname.lower() in seen_programs:
            continue
        if char_data.get("_roll20_disable_overclock") and pname.lower() == "overclock":
            continue
        if char_data.get("_use_indexed_autosofts") and is_autosoft_or_routed_soft(pname):
            continue
        seen_programs.add(pname.lower())
        db_row = _lookup_db_row(conn, "ref_programs", prog.get("ref"), pname)
        raw_xml = (db_row or {}).get("raw_xml", "")
        pname_base = re.sub(r"\s*\([^)]*\)", "", pname).strip().lower()
        cat_key = f"{pname_base} (autosoft)" if "autosoft" in pname.lower() else pname_base
        cat_page, cat_desc = _PROGRAM_CATALOG.get(
            cat_key,
            _PROGRAM_CATALOG.get(pname_base, ("", "")),
        )
        yaml_desc = str(
            prog.get("description") or prog.get("notes") or _strip_xml_tags(raw_xml) or ""
        ).strip()
        programs_out.append(
            {
                "name": pname,
                "page": _format_page(
                    prog.get("source") or (db_row or {}).get("source"),
                    prog.get("page") or _parse_xml_attr(raw_xml, "page"),
                    fallback_page=cat_page,
                ),
                "description": _combine_descriptions(yaml_desc, cat_desc),
            }
        )

    raw_matrix_devices = list(char_data.get("matrix_devices") or char_data.get("matrixItems") or [])
    raw_matrix_devices.extend(extra_purchases.get("matrix_devices", []))

    if is_ai and has_sprite_symbiosis and not char_data.get("_is_virtual_sprite"):
        ai_matrix_devices = [
            {
                "name": "Living Persona (r31-K0 / Pilot AI)",
                "deviceRating": res_eff or 8,
                "subType": "CYBERDECK",
                "concurrentPrograms": res_eff or 8,
                "attack": 7,
                "sleaze": 9,
                "dataProcessing": 7,
                "firewall": 9,
                "source": "CRB / Hack & Slash",
                "page": "116, 124",
                "description": (
                    "Emergent Intelligence Living Persona: Base ASDF 3/5/3/5 increased by +4 augmented cap "
                    "(Resonance 9 [+1/+2/+2/+4] + Taz Sprite Symbiosis [+3/+2/+1/+0] + Toolbox [+1 DP]) to 7/9/7/9. "
                    "Matrix AR 16 (Attack 7 + Sleaze 9), Matrix DR 16 (DP 7 + FW 9; Designer Home Device raises Man-at-Arms Device Rating 2 -> 6 vs. DP 7 so opponents gain no Edge)."
                ),
                "accessories": [
                    {"name": "Resonance Focus (Bonded)", "rating": 4},
                    {"name": "Software Emulator Echo", "rating": submersion or res_eff or 9},
                ],
            },
            {
                "name": "M-TOC Mark II",
                "deviceRating": 6,
                "subType": "TAC_NET",
                "concurrentPrograms": 4,
                "attack": 0,
                "sleaze": 0,
                "dataProcessing": 6,
                "firewall": 6,
                "source": "Firing Squad",
                "page": "68",
                "description": (
                    "Mobile Tactical Operations Center Mark II (slaved in Sky Commander Integrated Matrix Dock). "
                    "Stores 5 Edge, -2 Ambush threshold, runs 4 active TacApps: ECM Warrior II (+2 offensive Cracking, -2 Noise), "
                    "Sneak-Sneak (+2 Stealth TW), Target Artist (shared LOS; -1 cover; ignore blind fire), Artillery Barrage (+1 Launcher). "
                    "[In Library: Mobile Medic]."
                ),
                "accessories": [],
            },
            {
                "name": "Essy Motors DroneMaster",
                "deviceRating": 3,
                "subType": "RIGGER_CONSOLE",
                "concurrentPrograms": 3,
                "attack": 0,
                "sleaze": 0,
                "dataProcessing": 4,
                "firewall": 4,
                "source": "CRB",
                "page": "269",
                "description": "Rigger Command Console (Noise Reduction 3, Sharing 3) used for secondary drone autosoft slaving and Swarm operations.",
                "accessories": [],
            },
            {
                "name": "The Holy Wild Sanctuary Host (~)",
                "deviceRating": 2,
                "subType": "CYBERDECK",
                "concurrentPrograms": 2,
                "attack": 2,
                "sleaze": 3,
                "dataProcessing": 4,
                "firewall": 5,
                "source": "Hack & Slash",
                "page": "125",
                "description": (
                    "Rating 2 Mobile Sanctuary Host integrated into the Federated-Boeing Sky Commander. "
                    "Houses dormant Data Structure: Oracle (Rating 4) in its optical cluster substrate "
                    "(inactive on character sheet while Resonance Focus R4 is active, per SRM single Data Structure rule for EIs)."
                ),
                "accessories": [],
            },
        ]
        raw_matrix_devices = ai_matrix_devices + raw_matrix_devices
    elif is_ai and ai_persona_stats is not None:
        _ap = ai_persona_stats
        _atk_a, _slz_a, _dp_a, _fw_a = _ap["active"]
        _base_str = "/".join(map(str, _ap["base"]))
        _split_str = "/".join(f"+{v}" for v in _ap["res_split"])
        _act_str = "/".join(map(str, _ap["active"]))
        _dr_txt = f"{_ap['dr']} ({_ap['dr_armor']} w/ Armor)" if _ap["has_armor"] else f"{_ap['dr']}"
        _lp_accs = [
            {
                "name": f"{f.get('name')} (Bonded)" if "focus" in str(f.get("name", "")).lower() else str(f.get("name")),
                "rating": _parse_int(f.get("rating", f.get("force")), 0),
            }
            for f in ((char_data.get("synergies") or {}).get("foci") or [])
            if isinstance(f, dict) and f.get("name")
        ]
        raw_matrix_devices = [
            {
                "name": f"Living Persona ({street_name} / Pilot AI)",
                "deviceRating": res_eff or 6,
                "subType": "CYBERDECK",
                "concurrentPrograms": res_eff or 6,
                "attack": _atk_a,
                "sleaze": _slz_a,
                "dataProcessing": _dp_a,
                "firewall": _fw_a,
                "source": "CRB / Hack & Slash",
                "page": "116, 124",
                "description": (
                    f"Emergent Intelligence Living Persona: Base ASDF {_base_str} raised by Attack/Sleaze Attribution ({_ap['cf_bh']} BH -> 4/4) "
                    f"+ Toolbox (+1 DP) + Rigger Encryption (+1 FW) + Resonance {res_eff} ({_split_str}) = {_act_str}. "
                    f"Matrix AR {_ap['ar']} ({_atk_a}+{_slz_a}), Matrix DR {_dr_txt}."
                ),
                "accessories": _lp_accs,
            }
        ] + raw_matrix_devices

    for idx, dev in enumerate(raw_matrix_devices):
        if not isinstance(dev, dict):
            continue
        dname = str(dev.get("name") or "").strip()
        dname_norm = re.sub(r"\bmark\s+", "", dname.lower()).strip()
        if not dname or dname_norm in seen_matrix_devices:
            continue
        seen_matrix_devices.add(dname_norm)

        dr = _parse_int(dev.get("deviceRating", dev.get("device_rating", dev.get("rating", 3))), 3)
        subtype = str(dev.get("subType") or dev.get("type") or "COMMLINK").upper()
        if subtype not in (
            "COMMLINK",
            "CYBERDECK",
            "CYBER_HEADWARE",
            "RIGGER_CONSOLE",
            "CONTROL_RIG",
            "TAC_NET",
        ):
            subtype = "COMMLINK"

        default_dp = max(1, dr // 2)
        default_fw = max(1, dr // 2)
        if "scratch-built junk" in dname.lower():
            dr = 1
            subtype = "RIGGER_CONSOLE"
            default_dp, default_fw = 1, 1
        elif "erika elite" in dname.lower():
            default_dp, default_fw = 2, 1
        elif "renraku sensei" in dname.lower():
            default_dp, default_fw = 2, 0
        elif "hermes ikon" in dname.lower():
            default_dp, default_fw = 3, 0
        elif "transys avalon" in dname.lower():
            default_dp, default_fw = 3, 1
        elif "fairlight excalibur" in dname.lower():
            default_dp, default_fw = 3, 2

        atk = _parse_int(dev.get("attack"), 0)
        slz = _parse_int(dev.get("sleaze"), 0)
        dp = _parse_int(dev.get("dataProcessing", dev.get("data_processing")), default_dp)
        fw = _parse_int(dev.get("firewall"), default_fw)
        prog_slots = _parse_int(dev.get("concurrentPrograms", dev.get("programs_max")), dr)

        matrix_items_list.append(
            {
                "name": dname,
                "deviceRating": dr,
                "subType": subtype,
                "concurrentPrograms": prog_slots,
                "attack": atk,
                "sleaze": slz,
                "dataProcessing": dp,
                "firewall": fw,
                "page": _format_page(dev.get("source") or "CRB", dev.get("page")),
                "description": str(dev.get("description") or dev.get("notes") or ""),
                "accessories": [
                    {
                        "name": str(a.get("name", a) if isinstance(a, dict) else a),
                        "rating": _parse_int(a.get("rating", 0) if isinstance(a, dict) else 0, 0),
                    }
                    for a in (dev.get("accessories") or [])
                ],
                "programs": programs_out if idx == 0 else [],
            }
        )

    if conn is not None:
        conn.close()

    raw_payload = {
        "name": birth_name,
        "streetName": street_name,
        "metaType": metatype,
        "age": age,
        "gender": gender,
        "size": size,
        "weight": weight,
        "karma": total_karma,
        "freeKarma": free_karma,
        "nuyen": nuyen,
        "initiation": initiation,
        "submersion": submersion,
        "heat": heat,
        "reputation": reputation,
        "notes": player_notes,
        "attributes": attributes_list,
        "qualities": qualities_list,
        "skills": skills_list,
        "armors": armors_list,
        "items": items_list,
        "augmentations": augmentations_list,
        "vehicles": vehicles_list,
        "drones": drones_list,
        "sins": sins_list,
        "lifestyles": lifestyles_list,
        "licenses": licenses_list,
        "contacts": contacts_list,
        "longRangeWeapons": ranged_weapons_list,
        "closeCombatWeapons": melee_weapons_list,
        "grenades": grenades_list,
        "spells": spells_list,
        "rituals": rituals_list,
        "adeptPowers": adept_powers_list,
        "metamagic": metamagic_list,
        "echoes": echoes_list,
        "complexForms": complex_forms_list,
        "martialArts": martial_arts_list,
        "matrixItems": matrix_items_list,
    }
    return _sanitize_do_import_payload(raw_payload)


def _sanitize_do_import_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Strictly enforce the upstream `doImport(json)` contract from Chuz's Roll20
    `Shadowrun6thEdition.html` (lines 13767-14688).

    Roll20's `setAttrs(rowattrs)` calls `.toString()` on every value in `rowattrs`;
    any `None` (`undefined`) field in `doImport` causes an uncaught `TypeError` that
    silently drops or corrupts sheet rows.
    """
    for str_key in ("name", "streetName", "metaType", "age", "gender", "size", "weight"):
        payload[str_key] = str(payload.get(str_key) or "")
    for int_key in ("karma", "freeKarma", "nuyen", "initiation", "submersion", "heat", "reputation"):
        payload[int_key] = _parse_int(payload.get(int_key), 0)
    payload["notes"] = str(payload.get("notes") or "").strip() or f"{payload['streetName'] or 'Runner'} dossier."

    for rw in payload.get("longRangeWeapons") or []:
        rw["name"] = str(rw.get("name") or "Ranged Weapon")
        rw["pool"] = _parse_int(rw.get("pool"), 0)
        rw["damage"] = str(rw.get("damage") or "2P")
        rw["skill"] = rw["skill"] if rw.get("skill") in VALID_WEAPON_SKILLS else "firearms"
        rw["attackRating"] = _normalize_attack_rating(rw.get("attackRating"), is_melee=False)
        rw["ammunition"] = str(rw.get("ammunition") if rw.get("ammunition") is not None else "0")
        rw["mode"] = str(rw.get("mode") or rw.get("modes") or "SA")
        rw["page"] = str(rw.get("page") or "")
        rw["description"] = str(rw.get("description") or "")
        rw["wifi"] = [str(w) for w in (rw.get("wifi") or []) if w is not None]
        rw["accessories"] = [{"name": str(a.get("name", a) if isinstance(a, dict) else a)} for a in (rw.get("accessories") or [])]

    for mw in payload.get("closeCombatWeapons") or []:
        mw["name"] = str(mw.get("name") or "Melee Weapon")
        mw["pool"] = _parse_int(mw.get("pool"), 0)
        mw["damage"] = str(mw.get("damage") or "2S")
        mw["skill"] = mw["skill"] if mw.get("skill") in VALID_WEAPON_SKILLS else "close_combat"
        mw["attackRating"] = _normalize_attack_rating(mw.get("attackRating"), is_melee=True)
        mw["page"] = str(mw.get("page") or "")
        mw["description"] = str(mw.get("description") or "")
        mw["wifi"] = [str(w) for w in (mw.get("wifi") or []) if w is not None]
        mw["accessories"] = [{"name": str(a.get("name", a) if isinstance(a, dict) else a)} for a in (mw.get("accessories") or [])]

    for veh_list_key in ("vehicles", "drones"):
        for veh in payload.get(veh_list_key) or []:
            veh["name"] = str(veh.get("name") or "Vehicle")
            veh["type"] = str(veh.get("type") or ("DRONE_SMALL" if veh_list_key == "drones" else "VEHICLES"))
            veh["subtype"] = str(veh.get("subtype") or " ")
            for num_k in ("handlOn", "handlOff", "accelOn", "speedIntOn", "speed", "body", "armor", "pilot", "sensor", "seats"):
                veh[num_k] = _parse_int(veh.get(num_k), 0)
            veh["page"] = str(veh.get("page") or "")
            veh["description"] = str(veh.get("description") or "")
            veh["accessories"] = [{"name": str(a.get("name", a) if isinstance(a, dict) else a)} for a in (veh.get("accessories") or [])]

    return payload


def generate_roll20_helper_guide(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> str:
    """
    Generate a companion Markdown cheat sheet with ready-to-paste Roll20 Effects
    (`repeating_effects` Modifications strings), post-import setup steps, and
    custom Roll20 chat macros for the character.
    """
    street_name = payload.get("streetName", "Runner")
    if char_data.get("_split_role") or char_data.get("_is_virtual_sprite"):
        from sr6core.publishing.roll20_macros import render_deterministic_roll20_guide
        return render_deterministic_roll20_guide(char_data, payload)

    attr_map = {a["id"]: a["modifiedValue"] for a in payload.get("attributes", [])}
    agi = attr_map.get("AGILITY", 3)
    magic = attr_map.get("MAGIC", 0)
    resonance = attr_map.get("RESONANCE", 0)

    lines = [
        f"# Roll20 Setup, Effects & Macros Guide — {street_name}",
        "",
        "## 1. Pre-Import & Post-Import Quick Checklist",
        "1. **Automatic Clean on Re-Import (`clean()`)**: Roll20's importer (`doImport`) automatically calls `clean()` (`lines 14690–14698`), wiping and replacing all 20 repeating sections (`quality`, `skills`, `knowledges`, `armor`, `items`, `augmentations`, `vehicle`, `lifestyle`, `contacts`, `range`, `melee`, `spell`, `ritual`, `powers`, `metamagic`, `echoes`, `forms`, `martial`, `devices`, `programs`) while **preserving `repeating_effects`**! That means your custom Effects in `Attributes -> Effects` survive re-imports.",
        "2. **Enable Modifiers (Options Tab)**: On the **Options** tab (gear icon), check **`Enable Modifiers`** so toggleable items in the `Attributes -> Effects` sub-tab automatically update your attributes and derived pools. *(Note: if you manually typed `+3` into an attribute's `Mod` box before creating an Effect for it, zero out the manual `Mod` box first so the Effect doesn't stack `+3 + +3 = +6`.)*",
    ]

    if magic > 0:
        lines.extend(
            [
                "3. **Select Tradition (Magic Tab)**: On the **Magic** tab, select **`Shamanism (Charisma)`** from the Tradition dropdown so Roll20 computes Magic Attack Rating (`Charisma + Magic`) and Drain Resistance (`Willpower + Charisma`).",
                "4. **Elemental Attack (Core / Arms Tab)**:",
            ]
        )
        exotic_sk = next((s["rating"] for s in payload.get("skills", []) if s["id"] == "exotic_weapons"), 0)
        elem_pool = magic + agi
        elem_mod = magic - (exotic_sk if exotic_sk > 0 else -1)
        lines.extend(
            [
                f"   - Check **Primary** next to **`Elemental Attack`** on the Arms tab so it appears on your Core tab.",
                f"   - Because Roll20's weapon macro rolls `Agility + Exotic Weapons (-1 unskilled) + Mod`, set the weapon's **`Mod`** field to **`+{elem_mod}`** so the macro rolls **`{elem_pool}d6`** (`Magic + Agility`, CRB p. 223).",
            ]
        )

    if resonance > 0:
        from sr6core.rules.vehicles import parse_vehicle_modifications, calculate_drone_action_pools

        sub_lvl = _parse_int(payload.get("submersion"), 0) or _parse_int(char_data.get("identity", {}).get("submersion"), 2)
        wil = attr_map.get("WILLPOWER", 5)
        log = attr_map.get("LOGIC", 4)
        intu = attr_map.get("INTUITION", 5)
        cha = attr_map.get("CHARISMA", 4)
        atk_base = attr_map.get("ATTACK", 1)
        slz_base = attr_map.get("SLEAZE", 1)
        dp_base = attr_map.get("DATA_PROCESSING", 7)
        fw_base = attr_map.get("FIREWALL", 5)
        res_focus_r = next(
            (
                _parse_int(i.get("rating"), 4)
                for i in payload.get("items", [])
                if "resonance focus" in i["name"].lower() and i.get("rating") not in ("", None)
            ),
            next(
                (
                    _parse_int(m.get("value"), 4)
                    for m in (char_data.get("modifiers") or [])
                    if isinstance(m, dict) and "resonance focus" in str(m.get("name", "")).lower()
                ),
                0,
            ),
        )
        eff_res = resonance + res_focus_r
        nh_wil = max(0, resonance - wil)
        nh_log = max(0, resonance - log)
        nh_int = max(0, resonance - intu)
        nh_ji_mod = nh_int + nh_wil
        nh_log_init = nh_log + nh_int
        crack_sk = next((s["rating"] for s in payload.get("skills", []) if s["id"] == "cracking"), 5)
        elec_sk = next((s["rating"] for s in payload.get("skills", []) if s["id"] == "electronics"), 5)
        task_sk = next((s["rating"] for s in payload.get("skills", []) if s["id"] == "tasking"), 5)

        has_symbiosis_wasp = bool(char_data.get("sprite_powers")) or any(
            "sprite symbiosis" in str(e.get("name", "")).lower()
            for e in (char_data.get("echoes") or char_data.get("meta_echoes") or [])
            if isinstance(e, dict)
        )

        if has_symbiosis_wasp:
            taz_b = 4
            ecm_b = 2
            overclock_b = 2
            hacking_p = crack_sk + 2 + eff_res + taz_b + ecm_b + overclock_b
            cybercombat_p = crack_sk + eff_res + taz_b + ecm_b + overclock_b
            hide_p = cybercombat_p
            software_p = elec_sk + 3 + eff_res + taz_b + overclock_b
            elec_base_p = elec_sk + eff_res + taz_b + overclock_b
            pa_b = 3
            oracle_search_p = elec_base_p + pa_b
            sprite_oracle_p = 16 + 4 + pa_b
            cf_p = elec_sk + 2 + eff_res + taz_b
            res_spike_p = crack_sk + eff_res + taz_b + ecm_b
            std_mdef_p = 9 + eff_res + sub_lvl
            unaware_mdef_p = 9 + eff_res
            base_mdef_p = std_mdef_p + 3
            allin_mdef_p = base_mdef_p + 7
            fade_compile_p = wil + cha + sub_lvl
            fade_cf_p = wil + cha
            eng_mod_val = -(eff_res - log) + 4
            bio_mod_val = -(eff_res - log) + 4
            out_mod_val = -(eff_res - intu)

            maa_src = next(
                (d for d in (char_data.get("drones") or []) if isinstance(d, dict) and "man-at-arms" in str(d.get("name", "")).lower()),
                {"name": "Shiawase Man-at-Arms", "sensor": 2, "pilot": 2, "body": 10},
            )
            maa_prof = parse_vehicle_modifications(maa_src, char_data=char_data)
            maa_pools = calculate_drone_action_pools(char_data, maa_src, mode="inhabited_override")
            enl_delta = maa_prof["enlightened_sensor"] - maa_prof["augmented_sensor"]
            wasp_p = maa_pools["gunnery"]["pool"]
            wasp_p_enl = wasp_p + enl_delta
            tesla_p = wasp_p - 1
            tesla_p_enl = tesla_p + enl_delta
            clr_p = maa_pools["perception"]["pool"]
            clr_p_enl = clr_p + enl_delta
            plt_p = maa_pools["piloting"]["pool"]
            eva_p = maa_pools["evasion"]["pool"]
            stl_p = maa_pools["stealth"]["pool"]
            start_exotic = agi - 1
            wasp_mod = wasp_p - start_exotic
            wasp_mod_enl = wasp_p_enl - start_exotic
            tesla_mod = tesla_p - start_exotic
            tesla_mod_enl = tesla_p_enl - start_exotic
            lines.extend(
                [
                    f"3. **Select Technomancer Stream (Matrix Tab)**: On the **Matrix** tab, select **`Technoshamans (Charisma)`** so Fade Resistance uses `Willpower + Charisma` (`{wil} + {cha} = {fade_cf_p}d6` base, `{fade_compile_p}d6` Compiling/Registering with Sprite Conduit +{sub_lvl}; Resonance Focus does not apply to Fade Resistance).",
                    "4. **Enable Overclock (Matrix Tab)**: Check the **`Overclock`** toggle on the **Matrix** tab so Roll20's native Matrix Action buttons automatically add **`+2d6`** (`@{matrix_overclock}*2`) and **`+1 Wild Die`**.",
                    "",
                    "---",
                    "",
                    "## 2. Post-Flight Adjustments (Native Roll20 Sheet Sync)",
                    "",
                    "Every time you re-import `reiko_roll20.json`, Roll20's `clean()` wipes repeating rows and restores default values. Apply these adjustments so native sheet buttons, GM opposition links, and custom Abilities all match:",
                    "",
                    "### 1) Skill Modifiers & Overclock (`Skills` & `Matrix` Tabs)",
                    "Roll20's `repeating_effects` cannot directly modify active skill ranks (`Cracking`, `Electronics`, `Tasking`), **but setting each skill's `Mod` box (`x` settings on the Skills tab) DOES update every native Matrix Action button, Complex Form, and Sprite roll!**",
                    "",
                    f"Assuming **Effects 1–4** below are active (`RES {eff_res}`, `LOG {eff_res}`, `INT {eff_res}`, `WIL {wil + nh_wil + res_focus_r}`) and **`Overclock` is checked (`+2d6`, `1w`)** on the Matrix tab:",
                    "",
                    "- **Matrix Skills (`Skills` Tab -> Settings `x` -> `Mod`)**:",
                    f"  - **`Cracking`**: Set **`Mod`** to **`+{taz_b + ecm_b}`** (`+4` Taz Symbiosis + `+2` ECM Warrior II = effective rating `{crack_sk + taz_b + ecm_b}`).",
                    f"  - **`Electronics`**: Set **`Mod`** to **`+{taz_b}`** (`+4` Taz Symbiosis = effective rating `{elec_sk + taz_b}`).",
                    "  - **`Tasking`**: Keep **`Mod`** at **`0`** (rating `6`; **no ally sprite can learn or assist with Tasking**).",
                    "- **Native Matrix Action Dropdown (`Training Level?`) Lookup Table**:",
                    f"  - **Hacking Actions** (`Backdoor Entry`, `Brute Force`, `Crack File`, `Probe`, `Spoof Command`): choose **`Specialized (+2)`** -> **`{hacking_p}d6 (1w)`**",
                    f"  - **Cybercombat / EW Actions** (`Data Spike`, `Snoop`, `Tar Pit`, `Jam Signals`, `Disarm Data Bomb`, `Crash Program`, `Check OS`, `Hide`): choose **`Trained (0)`** -> **`{cybercombat_p}d6 (1w)`** *(note: `Hide` is defensive Cracking; subtract 2 -> `24d6 (1w)` if GM excludes `ECM Warrior II`)*",
                    f"  - **Software Actions** (`Edit File`, `Encrypt File`, `Hash Check`, `Erase Matrix Signature`): choose **`Expertise (+3)`** -> **`{software_p}d6 (1w)`**",
                    f"  - **Computer / Hardware / Search** (`Control Device`, `Matrix Perception`, `Matrix Search`, `Format Device`, `Trace Icon`, `Reboot Device`): choose **`Trained (0)`** -> **`{elec_base_p}d6 (1w)`**",
                    f"- **Meatspace Emulated Skills (`Skills` Tab `Mod` to cancel Matrix `LOG {eff_res}` / `INT {eff_res}`)**:",
                    f"  - **`Engineering (Drones)`**: Set **`Mod`** to **`{eng_mod_val}`** (`-{eff_res - log}` LOG offset + `4` Taz = **`15d6`** pool; use **`-1`** if `Resonance Focus` Effect is toggled off).",
                    f"  - **`Biotech`**: Set **`Mod`** to **`{bio_mod_val}`** (`-{eff_res - log}` LOG offset + `4` Mobile Medic = **`15d6`** pool; use **`-1`** if `Resonance Focus` Effect is toggled off).",
                    f"  - **`Outdoors (Navigation)`**: Set **`Mod`** to **`{out_mod_val}`** (`-{eff_res - intu}` INT offset = **`9d6`** pool; use **`-7`** if `Resonance Focus` Effect is toggled off).",
                    "",
                    "### 2) Complex Form Rolls (`Matrix` Tab)",
                    "Open settings (`x`) on each Complex Form row:",
                    f"- **Electronics Forms** (`Puppeteer`, `Cleaner`, `Diffusion of Firewall`, `Technoregeneration`, `Resonance Wires`, `Enlighten Automaton`, `Cyber Spike`): Skill = **`Electronics`** (effective `{elec_sk + taz_b}` w/ `Mod +4`), check **Specialization (`+2`)**, Modifier = **`0`** (or **`+{res_focus_r}`** if `Resonance Focus` Effect is toggled off) -> **`{cf_p}d6`** (`6` bought hits).",
                    f"- **Resonance Spike** (`Cracking`): Skill = **`Cracking`** (effective `{crack_sk + taz_b + ecm_b}` w/ `Mod +6`), leave Specialization unchecked (`0`), Modifier = **`0`** (or **`+{res_focus_r}`** if `Resonance Focus` Effect is toggled off) -> **`{res_spike_p}d6`** (`6` bought hits).",
                    "",
                    "### 3) Drone Autosofts (`Vehicles` Tab)",
                    "- **Inhabited Man-at-Arms Autosofts** (Emulated Rating 7 + 4 Sprite Symbiosis + **1 Pilot Origins** = **`12`** base effective autosoft/rig contribution; click power toggle ON):",
                    "  - **Clearsight**: `12` (`7` Clearsight + `4` Taz + `1` Pilot Origins; click power toggle ON)",
                    "  - **Evasion**: `12` (`7` Evasion + `4` Taz + `1` Pilot Origins; click power toggle ON)",
                    "  - **Maneuvering**: `11` (`7` Maneuvering + `3` Taz Diagnosis + `1` Pilot Origins, **-1 Threshold**; click power toggle ON)",
                    "  - **Stealth**: `14` (`7` Stealth + `4` Taz + `2` Sneak-Sneak + `1` Pilot Origins; click power toggle ON)",
                    "  - **Targeting (Crimson Wasps)**: `13` (`7` Targeting + `4` Taz + `1` Smartlink + `1` Pilot Origins; click power toggle ON)",
                    "  - **Targeting (Tesla Coil)**: `12` (`7` Targeting + `4` Taz + `1` Pilot Origins; un-smartlinked)",
                    "- **Shiawase Man-at-Arms (Overridden Drone Body)**:",
                    f"  - **Pilot Mod**: `+{res_focus_r}` (Resonance Focus R{res_focus_r} -> Effective Pilot {maa_prof['inhabited_pilot'] + res_focus_r})",
                    f"  - **Body Mod**: `+{maa_prof['augmented_body'] - maa_prof['base_body']}` (Reinforced Frame -> Body {maa_prof['augmented_body']})",
                    f"  - **Sensor Mod**: `+{maa_prof['augmented_sensor'] - maa_prof['hardware_sensor']}` Passive (Hardware {maa_prof['hardware_sensor']} + 1 Sensor Upgrade + 1 Home Device -> Sensor {maa_prof['augmented_sensor']}), or **`+{maa_prof['enlightened_sensor'] - maa_prof['hardware_sensor']}`** with **Enlighten Automaton** (`+{enl_delta}` -> Sensor {maa_prof['enlightened_sensor']})",
                    "- **Secondary Drones** (`Sky Commander`, `MCT Hornet`, `MCT Gnat` — Autonomous Pilot, never inhabited by Reiko):",
                    "  - **Pilot**: Own Pilot (`3` Sky Commander, `2` Hornet, `2` Gnat). If a Sprite inhabits the drone, set **Pilot Mod** to **`+5`** (`Sky Commander`) or **`+6`** (`Hornet`/`Gnat`) for **Pilot `8`** (`17d6` Piloting/Evasion, `19d6` Stealth).",
                    "  - **Sensor**: Hardware + `1` (`Sensor Upgrade` quality -> Sky Commander `6`, Hornet `3`, Gnat `2`).",
                    "  - **Autosofts**: `9` (`Clearsight 9`, `Electronic Warfare 9`, `Evasion 9`, `Maneuvering 9`, `Targeting 9` shared via RCC/Software tags) and **Stealth `11`** (`9` + `2` from `Sneak-Sneak`).",
                    "",
                    "### 4) Weapon Pools (`Arms` & `Core` Tabs)",
                    f"The Man-at-Arms ranged weapons are exported using skill **`Exotic Weapons`** (`{wasp_p}d6` / `{tesla_p}d6`) and **`Drone Martial Arts`** uses **`Close Combat`** (`{plt_p}d6` Piloting test). Starting Roll20 ranged pool = `Agility ({agi}) + Exotic Weapons (-1 unskilled) = {start_exotic}`:",
                    f"- **Dual Eye Lasers & Eye Beam (Crimson Wasps, Smartlinked)**: `Targeting (7) + Sensor ({maa_prof['augmented_sensor']}) + Taz (4) + Pilot Origins (1) + Smartlink (1) = {wasp_p}d6` Passive (`{wasp_p_enl}d6` w/ Enlighten Automaton) -> Set Mod to **`+{wasp_mod}`** (`+{wasp_mod_enl}` sustained).",
                    f"- **Lightning Breath Modes (Tesla Coil, No Smartlink)**: `Targeting (7) + Sensor ({maa_prof['augmented_sensor']}) + Taz (4) + Pilot Origins (1) = {tesla_p}d6` Passive (`{tesla_p_enl}d6` w/ Enlighten Automaton) -> Set Mod to **`+{tesla_mod}`** (`+{tesla_mod_enl}` sustained).",
                    "",
                    "- Click the settings toggle (`x`) on each of the weapons:",
                    f"  1. **Dual Eye Lasers** (`Crimson Wasp Array (2x Link-Fired)`): Set **Modifier** to **`+{wasp_mod}`** (Pool = **{wasp_p}d6** Passive / **{wasp_p_enl}d6** Sustained, 7P* DV [SS] / 8P* DV [SA], 1 Wild Die, AR 22/20/17/12/-).",
                    f"  2. **Eye Beam** (`Single Crimson Wasp (Eye Mount)`): Set **Modifier** to **`+{wasp_mod}`** (Pool = **{wasp_p}d6** Passive / **{wasp_p_enl}d6** Sustained, 5P* DV [SS] / 6P* DV [SA], 1 Wild Die, AR 21/19/16/11/-).",
                    f"  3. **Lightning Breath** (`Tesla Coil (single target / Straight)`): Set **Modifier** to **`+{tesla_mod}`** (Pool = **{tesla_p}d6** Passive / **{tesla_p_enl}d6** Sustained, 5S(e) DV, AR 10/12/-/-/-).",
                    f"  4. **Mega Lightning Breath** (`Tesla Coil (narrow cone / Wobbly)`): Set **Modifier** to **`+{tesla_mod}`** (Pool = **{tesla_p}d6** Passive / **{tesla_p_enl}d6** Sustained, 4S(e) DV, Cone 20m x 3m base, Apex 8.58°).",
                    f"  5. **Giga Lightning Breath** (`Tesla Coil (wide cone / Sweeping)`): Set **Modifier** to **`+{tesla_mod}`** (Pool = **{tesla_p}d6** Passive / **{tesla_p_enl}d6** Sustained, 2S(e) DV, Cone 20m x 10m base, Apex 28.07°).",
                    f"  6. **Drone Martial Arts** (`Vehicle Ramming w/ Ram Plate`, `CRB p.201 / DC p.144`): Piloting test (**{plt_p}d6**, `-1` Threshold, 33 Passive / 39 Enlightened AR, 8P* Base DV + 1/Speed Interval; Ram Plate moves blowback damage to `BOD/8` [vehicles] and `BOD/16` [non-vehicles]).",
                ]
            )
        else:
            pos_quals = [q for q in (char_data.get("qualities") or {}).get("positive", []) if isinstance(q, dict)]
            online_fame_r = next(
                (_parse_int(q.get("rating"), 0) for q in pos_quals if "online fame" in str(q.get("name", "")).lower()),
                0,
            )
            has_overclock_prog = not bool(char_data.get("_roll20_disable_overclock"))
            overclock_b = 2 if has_overclock_prog else 0
            pa_r = next(
                (
                    _parse_int(md.get("rating"), 6)
                    for md in (char_data.get("matrix_devices") or [])
                    if isinstance(md, dict) and "personal assistant" in str(md.get("name", "")).lower()
                ),
                6,
            )
            pa_b = pa_r // 2
            elec_base_p = elec_sk + eff_res + overclock_b
            crack_base_p = crack_sk + eff_res + overclock_b
            search_p = elec_base_p + pa_b
            cf_elec_p = elec_sk + eff_res
            cf_crack_p = crack_sk + eff_res
            task_p = task_sk + eff_res
            fade_cf_p = wil + log
            atk_active = min(atk_base + 4, 5)
            slz_active = min(slz_base + 4, 5)
            dp_active = min(dp_base + 2, dp_base + 4) if "ai" in str(char_data.get("identity", {}).get("metatype", "")).lower() else dp_base
            fw_active = min(fw_base + 4, fw_base + 4) if "ai" in str(char_data.get("identity", {}).get("metatype", "")).lower() else fw_base
            std_mdef_p = fw_active + eff_res
            full_mdef_p = std_mdef_p + pa_b + dp_active
            _prog_blob_m = " ".join(str(p).lower() for p in char_data.get("programs", []))
            has_armor_prog = "armor" in _prog_blob_m
            mat_soak_p = fw_active + (2 if has_armor_prog else 0)
            social_matrix_p = max(0, cha - 1) + online_fame_r
            eng_soft_p = 9 + log
            cid_slug = str(char_data.get("identity", {}).get("id", "char")).lower()

            lines.extend(
                [
                    f"3. **Select Technomancer Stream (Matrix Tab)**: On the **Matrix** tab, select **`Sourcerors (Logic)`** so Fade Resistance uses `Willpower + Logic` (`{wil} + {log} = {fade_cf_p}d6`), all Complex Forms reduce Fade Value by `2` (min `1`), and you can sustain `floor(Submersion/2)` forms penalty-free (`1` free slot — or `1` hyperthreaded combo — at Submersion {sub_lvl}).",
                    (
                        "4. **No Overclock**: Overclock is intentionally excluded from both Étaín and Aisling's Roll20 sheets and macros (retained in `character_purchases.qmd` solely for SRM downtime Matrix purchasing)."
                        if char_data.get("_roll20_disable_overclock")
                        else f"4. **Enable Overclock (Matrix Tab)**: Check the **`Overclock`** toggle on the **Matrix** tab so Roll20's native Matrix Action buttons automatically add **`+{overclock_b}d6`** (`@{{matrix_overclock}}*2`) and **`+1 Wild Die`** *(Complex Forms do not use Overclock)*."
                    ),
                    f"5. **Hyperthreaded Complex Forms (Matrix Tab)**: Pre-loaded **`Hyperthreaded: Attack + Sleaze Attribution`** and **`Hyperthreaded: Enlighten Automaton (x2)`** rows appear right on the **Matrix** tab (rolling **`{cf_elec_p}d6`** directly from the sheet — no Complex Form macros needed).",
                    "",
                    "---",
                    "",
                    "## 2. Post-Flight Adjustments (Native Roll20 Sheet Sync & 3-Sheet Setup)",
                    "",
                    f"Every time you re-import `{cid_slug}_roll20.json`, Roll20's `clean()` wipes repeating rows and restores default values. Because this character operates twin **`Shiawase Bi-Drone Man-at-Arms`** chassis alongside the unified **`{street_name}`** sheet, use **three Roll20 character/token sheets**:",
                    f"- **Sheet 1 — `{street_name}` (Master Joint Persona Sheet):** Holds all Living Persona attributes, Skills, Matrix Tab (`Hyperthreaded` CFs), Programs, Contacts, SINs, and **both `Shiawase Bi-Drone Man-at-Arms` drones** on the Vehicles tab.",
                    "- **Sheet 2 — `Étaín — Man-at-Arms` (Drone Token Sheet):** Linked to Étaín's physical token (`Override` Pilot `10`, Physical `DR 18`, `19d6` Piloting/Ramming/Evasion/Stealth, `13d6`/`15d6` Perception/Targeting).",
                    "- **Sheet 3 — `Aisling — Man-at-Arms` (Drone Token Sheet):** Linked to Aisling's physical token (Day-1 **Level 6 Machine Sprite Proxy** -> Session 4 **Music Ally Sprite**, Pilot `6`, Physical `DR 18`, `15d6` Piloting/Evasion/Stealth, `12d6`/`14d6` Perception/Targeting).",
                    "",
                    "### 1) Skill Modifiers & Overclock (`Skills` & `Matrix` Tabs)",
                    f"Assuming **Effects 1–3** below are active (`RES {eff_res}`, `LOG {eff_res}`, `INT {eff_res}`, `WIL {eff_res}`) and **`Overclock` is checked (`+{overclock_b}d6`, `1w`)** on the Matrix tab:",
                    "- **Matrix Skills (`Skills` Tab -> Settings `x` -> `Mod`)**: Keep **`Cracking`**, **`Electronics`**, and **`Tasking`** at **`0`** (unless adding a teammate's Teamwork bonus).",
                    "- **Native Matrix Action Dropdown (`Training Level?`) Lookup Table**:",
                    f"  - **Electronics Actions** (`Matrix Perception`, `Control Device`, `Edit File`, `Encrypt File`, `Erase Matrix Signature`, `Format Device`, `Reboot Device`, `Trace Icon`): choose **`Trained (0)`** -> **`{elec_base_p}d6 (1w)`** *(note: `Matrix Search` adds `+3` from Personal Assistant R6 -> **`{search_p}d6 (1w)`**)*.",
                    f"  - **Cracking Actions** (`Backdoor Entry`, `Brute Force`, `Crack File`, `Probe`, `Spoof Command`, `Snoop`, `Jam Signals`, `Hide`, `Check OS`): choose **`Trained (0)`** -> **`{crack_base_p}d6 (1w)`** *(always thread `Hyperthreaded: Attack + Sleaze Attribution` first so ATK/SLZ start above `1`)*.",
                    f"  - **Matrix Social (`Online Fame R{online_fame_r}`)**: Roll the **`Matrix-Social`** Ability (**`{social_matrix_p}d6`** = `CHA {cha} - 1 + {online_fame_r}`; adds `+1` personal Heat if invoked).",
                    "- **Complex Form Rows (`Matrix` Tab)**: Keep Specialization unchecked (`0`); `Hyperthreaded: Attack + Sleaze Attribution` and `Hyperthreaded: Enlighten Automaton (x2)` roll **`{cf_elec_p}d6`** (`4` bought hits); `Resonance Spike` rolls **`{cf_crack_p}d6`**.",
                    "- **Twin Chassis (`Vehicles` Tab — Both `Shiawase Bi-Drone Man-at-Arms` Listed)**:",
                    f"  - **Pilot Mod**: `+{res_focus_r}` on Étaín's hull (`Override` RES `{resonance} + {res_focus_r} = {resonance + res_focus_r}`).",
                    f"  - **Sensor Mod**: `+1` Passive (`Sensor 2` hardware + `1` *Sensor Upgrade* = `3`), or **`+3`** with *Enlighten Automaton* (`Sensor 5`).",
                ]
            )
    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. One-Time Setup: Copy-Paste Effects (`Core Tab -> Attributes -> Effects`)",
            "",
            "> **Clean Modular Effects (`repeating_effects` survive JSON re-imports)**:",
            "> Separating modifiers into clean Effects lets you toggle pieces (such as the bonded Resonance Focus) independently without breaking ASDF, Stun, derived mental tests, or Initiative.",
            "",
        ]
    )

    if magic > 0:
        lines.extend(
            [
                "### Effect 1: Channeled Spirit (Force 4+)",
                "- **Name**: `Channeled Spirit (F4+)`",
                "- **Duration**: `Sustained / Services`",
                "- **Source**: `Channeling Metamagic`",
                "- **Modifications** *(copy-paste as a single line)*:",
                "```text",
                "body_modifier: +2, agility_modifier: +2, reaction_modifier: +2, strength_modifier: +2",
                "```",
                "",
                "### Effect 2: Sustained Increase Attribute (Willpower & Charisma +4)",
                "- **Name**: `Increase Attribute (WIL +4, CHA +4)`",
                "- **Duration**: `Sustained (Focused Concentration R3)`",
                "- **Source**: `Spellcasting`",
                "- **Modifications** *(copy-paste as a single line)*:",
                "```text",
                "willpower_modifier: +4, charisma_modifier: +4",
                "```",
                "",
                "### Effect 3: Power Focus (Rating 3)",
                "- **Name**: `Power Focus (Rating 3)`",
                "- **Duration**: `Active (Bonded)`",
                "- **Source**: `Focus`",
                "- **Modifications** *(copy-paste as a single line)*:",
                "```text",
                "magic_modifier: +3",
                "```",
                "",
                "### Effect 4: Increase Reflexes (+2 REA, +2d6 Initiative)",
                "- **Name**: `Increase Reflexes`",
                "- **Duration**: `Sustained`",
                "- **Source**: `Spellcasting`",
                "- **Modifications** *(copy-paste as a single line)*:",
                "```text",
                "reaction_modifier: +2, initiative_dice_mod: +2",
                "```",
            ]
        )

    if resonance > 0:
        if has_symbiosis_wasp:
            lines.extend(
                [
                    "### Effect 1: `Living Persona ASDF & Overclocking`",
                    "- **Duration**: `Permanent` | **Source**: `Living Persona (7/9/7/9) + Designer Home Device + Overclocking`",
                    "- **What it does**: Sets Living Persona ASDF to **`7/9/7/9`** (`attack: 4+3=7`, `sleaze: 2+7=9`, `data_processing: 4+3=7`, `firewall: 6+3=9`), keeping **Matrix DR at `16`** (`DP 7 + FW 9`) while adding **`+1d6` Hot-Sim Initiative Dice** (`Overclocking`). *(Designer Home Device raises Man-at-Arms physical Device Rating `2 -> 6` vs. DP `7` for Edge comparison, rather than adding `+4` to Matrix DR.)*",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    "attack_modifier: +3, sleaze_modifier: +7, data_processing_modifier: +3, firewall_modifier: +3, hot_sim_initiative_dice_mod: +1",
                    "```",
                    "",
                    f"### Effect 2: `Natural Hacker (Subikari Stream — RES {resonance} Sub)`",
                    "- **Duration**: `Permanent` | **Source**: `Natural Hacker (H&S p.83)`",
                    f"- **What it does**: Replaces `Willpower` (`{wil} -> {resonance}`, `+{nh_wil}`), `Logic` (`{log} -> {resonance}`, `+{nh_log}`), and `Intuition` (`{intu} -> {resonance}`, `+{nh_int}`) with `Resonance {resonance}` for Matrix actions and defense tests (`WIL + FW`, `WIL + SLZ`, `Jack Out`). Cleanly offsets ASDF (`-{nh_wil} FW`, `-{nh_log} DP`, `-{nh_int} SLZ`), Stun boxes (`-2`), Composure (`-{nh_wil}`), Judge Intentions (`-{nh_ji_mod}`), Lift/Carry (`-{nh_wil}`), Compiling Fade (`-{nh_wil}`), Memory (`-{nh_log_init}`), and all 4 Initiative buttons (`-{nh_int}` / `-{nh_log_init}` Astral) so meatspace stats stay exact.",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    f"willpower_modifier: +{nh_wil}, logic_modifier: +{nh_log}, intuition_modifier: +{nh_int}, firewall_modifier: -{nh_wil}, data_processing_modifier: -{nh_log}, sleaze_modifier: -{nh_int}, stun_modifier: -2, composure_modifier: -{nh_wil}, judge_intentions_modifier: -{nh_ji_mod}, lift_carry_modifier: -{nh_wil}, fade_compiling_modifier: -{nh_wil}, memory_modifier: -{nh_log_init}, initiative_mod: -{nh_int}, astral_initiative_mod: -{nh_log_init}, matrix_initiative_mod: -{nh_int}, cold_sim_initiative_mod: -{nh_int}, hot_sim_initiative_mod: -{nh_int}",
                    "```",
                    "",
                    f"### Effect 3: `Resonance Focus (Rating {res_focus_r} — Bonded Data Structure)`",
                    "- **Duration**: `Bonded (Toggleable)` | **Source**: `Resonance Focus R4 (Man-at-Arms)`",
                    f"- **What it does**: Adds **`+{res_focus_r}` Resonance** (`{resonance} -> {eff_res}`), **`+{res_focus_r}` Willpower** (`{resonance} -> {eff_res}` for Matrix/Full Defense vs `WIL + FW`/`WIL + SLZ`), **`+{res_focus_r}` Logic**, and **`+{res_focus_r}` Intuition** (`{resonance} -> {eff_res}` for Natural Hacker), while offsetting ASDF (`-{res_focus_r}`), Stun (`-2`), `Composure` (`-{res_focus_r}`), `Judge Intentions` (`-{res_focus_r * 2}`), `Memory` (`-{res_focus_r * 2}`), `Lift/Carry` (`-{res_focus_r}`), Initiatives (`-{res_focus_r}` / `-{res_focus_r * 2}` Astral), and `fade_compiling_modifier` (`-{res_focus_r}`). Toggle OFF if unbonded — zero residual drift!",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    f"resonance_modifier: +{res_focus_r}, willpower_modifier: +{res_focus_r}, logic_modifier: +{res_focus_r}, intuition_modifier: +{res_focus_r}, firewall_modifier: -{res_focus_r}, data_processing_modifier: -{res_focus_r}, sleaze_modifier: -{res_focus_r}, stun_modifier: -2, composure_modifier: -{res_focus_r}, judge_intentions_modifier: -{res_focus_r * 2}, memory_modifier: -{res_focus_r * 2}, lift_carry_modifier: -{res_focus_r}, initiative_mod: -{res_focus_r}, astral_initiative_mod: -{res_focus_r * 2}, matrix_initiative_mod: -{res_focus_r}, cold_sim_initiative_mod: -{res_focus_r}, hot_sim_initiative_mod: -{res_focus_r}, fade_compiling_modifier: -{res_focus_r}",
                    "```",
                    "",
                    "### Effect 4: `Sprite Conduit, Taz Symbiosis & Technoshaman`",
                    "- **Duration**: `Permanent / Symbiosis` | **Source**: `Sprite Conduit (Sub 9) + Technoshamans`",
                    f"- **What it does**: Adds **`+{sub_lvl}` Compiling/Registering Fade Resistance** (`+{sub_lvl}` Sprite Conduit, making `WIL {wil} + CHA {cha} + {sub_lvl} = {fade_compile_p}d6` on `~fade_compiling` chat buttons; Resonance Focus does not apply because Fade Resistance does not use Resonance) and **`+1` Sprite Resist DV** (`Technoshamans`). *(Note: Roll20's direct Submersion `Resist Fade` button omits `fade_compiling_modifier`, so use Section 4's `Fade-Resistance` Ability for direct one-click Fade rolls.)*",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    f"fade_compiling_modifier: +{sub_lvl}, sprite_resist_dv_modifier: +1",
                    "```",
                ]
            )
        else:
            focus_effect_lines = []
            if res_focus_r > 0:
                focus_effect_lines = [
                    "",
                    f"### Effect 3: `Resonance Focus (Rating {res_focus_r} — Bonded Data Structure)`",
                    "- **Duration**: `Bonded (Toggleable)` | **Source**: `Resonance Focus (H&S p.71)`",
                    f"- **What it does**: Adds **`+{res_focus_r}` Resonance** (`{resonance} -> {eff_res}`), **`+{res_focus_r}` Willpower**, **`+{res_focus_r}` Logic**, and **`+{res_focus_r}` Intuition** (`{resonance} -> {eff_res}` via Natural Hacker) while cleanly offsetting ASDF (`-{res_focus_r}`), Stun (`-{res_focus_r // 2}`), Composure (`-{res_focus_r}`), Judge Intentions (`-{res_focus_r * 2}`), Memory (`-{res_focus_r * 2}`), Lift/Carry (`-{res_focus_r}`), Initiatives (`-{res_focus_r}` / `-{res_focus_r * 2}` Astral), and `fade_compiling_modifier` (`-{res_focus_r}`).",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    f"resonance_modifier: +{res_focus_r}, willpower_modifier: +{res_focus_r}, logic_modifier: +{res_focus_r}, intuition_modifier: +{res_focus_r}, firewall_modifier: -{res_focus_r}, data_processing_modifier: -{res_focus_r}, sleaze_modifier: -{res_focus_r}, stun_modifier: -{res_focus_r // 2}, composure_modifier: -{res_focus_r}, judge_intentions_modifier: -{res_focus_r * 2}, memory_modifier: -{res_focus_r * 2}, lift_carry_modifier: -{res_focus_r}, initiative_mod: -{res_focus_r}, astral_initiative_mod: -{res_focus_r * 2}, matrix_initiative_mod: -{res_focus_r}, cold_sim_initiative_mod: -{res_focus_r}, hot_sim_initiative_mod: -{res_focus_r}, fade_compiling_modifier: -{res_focus_r}",
                    "```",
                ]
            atk_mod = atk_active - atk_base
            slz_mod = slz_active - slz_base
            dp_mod = dp_active - dp_base
            fw_mod = fw_active - fw_base
            lines.extend(
                [
                    "### Effect 1: `Living Persona ASDF & Overclocking`",
                    f"- **Duration**: `Permanent` | **Source**: `Active {atk_active}/{slz_active}/{dp_active}/{fw_active} (Base {atk_base}/{slz_base}/{dp_base}/{fw_base} -> 4/4/7/5 Attributions -> 4/4/8/6 Toolbox + Rigger Encryption -> {atk_active}/{slz_active}/{dp_active}/{fw_active} w/ RES 1/1/1/3)`",
                    f"- **What it does**: Applies **`+{atk_mod} ATK / +{slz_mod} SLZ / +{dp_mod} DP / +{fw_mod} FW`** (`{atk_base}/{slz_base}/{dp_base}/{fw_base} -> {atk_active}/{slz_active}/{dp_active}/{fw_active}`, Matrix **DR {dp_active + fw_active}** / **{dp_active + fw_active + 2} w/ Armor**) plus **`+1d6` Hot-Sim Initiative Dice** (`Overclocking`, `14 + 5D6`). *(Toggle ATK/SLZ `+4` off only if dropping Hyperthreaded Attributions.)*",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    f"attack_modifier: +{atk_mod}, sleaze_modifier: +{slz_mod}, data_processing_modifier: +{dp_mod}, firewall_modifier: +{fw_mod}, hot_sim_initiative_dice_mod: +1",
                    "```",
                    "",
                    f"### Effect 2: `Natural Hacker (Sourcerors — RES {resonance} Sub)`",
                    "- **Duration**: `Permanent` | **Source**: `Natural Hacker (H&S p.80)`",
                    f"- **What it does**: Replaces `Willpower` (`{wil} -> {resonance}`, `+{nh_wil}`), `Logic` (`{log} -> {resonance}`, `+{nh_log}`), and `Intuition` (`{intu} -> {resonance}`, `+{nh_int}`) with `Resonance {resonance}` for Matrix actions & defense while offsetting ASDF (`-{nh_wil} FW`, `-{nh_log} DP`, `-{nh_int} SLZ`), Stun (`-1`), Composure (`-{nh_wil}`), Judge Intentions (`-{nh_ji_mod}`), Lift/Carry (`-{nh_wil}`), Compiling Fade (`-{nh_wil}`), Memory (`-{nh_log_init}`), and Initiatives (`-{nh_int}` / `-{nh_log_init}` Astral).",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    f"willpower_modifier: +{nh_wil}, logic_modifier: +{nh_log}, intuition_modifier: +{nh_int}, firewall_modifier: -{nh_wil}, data_processing_modifier: -{nh_log}, sleaze_modifier: -{nh_int}, stun_modifier: -1, composure_modifier: -{nh_wil}, judge_intentions_modifier: -{nh_ji_mod}, lift_carry_modifier: -{nh_wil}, fade_compiling_modifier: -{nh_wil}, memory_modifier: -{nh_log_init}, initiative_mod: -{nh_int}, astral_initiative_mod: -{nh_log_init}, matrix_initiative_mod: -{nh_int}, cold_sim_initiative_mod: -{nh_int}, hot_sim_initiative_mod: -{nh_int}",
                    "```",
                    *focus_effect_lines,
                ]
            )

    c_ref = street_name
    lines.extend(
        [
            "",
            "---",
            "",
            f"## 4. Permanent Alternative: Character Sheet Abilities (`Attributes & Abilities` Tab)",
            "",
            f"> **Why did \"No character was found for any of the attributes\" happen?**",
            f"> When you paste a macro into Roll20's global **Collections -> Macros** tab and click \"Test Macro\", Roll20 checks the attribute against the exact character name in your Journal (`@{{{c_ref}|...}}`). If your character sheet in Roll20 is named `Reiko` rather than `{c_ref}`, Roll20 cannot find the character!",
            f">",
            f"> **The Best Solution: Character Sheet Abilities (`Attributes & Abilities` Tab)**:",
            f"> Open your character sheet in Roll20 -> go to the **Attributes & Abilities** tab -> click **+ Add** under Abilities -> paste any macro below and check **\"Show in Macro Bar\"** or **\"Show as Token Action\"**! Because it is an Ability on the sheet, it NEVER requires a character name, works 100% reliably, and survives JSON re-imports!",
        ]
    )

    def _r20_ability(
        base: str,
        pool_expr: str,
        dice_count_expr: Optional[str] = None,
        wild_die: Any = False,
        overclock: Any = False,
        fade: Optional[int] = None,
        desc: str = "",
        tip: str = "",
        opp: str = "",
        include_wounds: bool = True,
        include_toggles: bool = True,
        gm_whisper: bool = True,
    ) -> str:
        """Build a Roll20 `rolls-computed` Ability macro with explicit pool/wilddie rendering."""
        prefix = "@{gm_toggle} " if gm_whisper else ""
        if include_toggles:
            wounds_part = "+@{wounds_toggle}" if include_wounds else ""
            toggles_part = f"{wounds_part}+@{{modifiers_toggle}}+@{{edge_toggle}}"
            explode_part = "@{explode_toggle}"
            bad_luck_part = "[[(1+@{bad_luck})]]"
        else:
            toggles_part = ""
            explode_part = ""
            bad_luck_part = "1"

        full_pool = f"({pool_expr}{toggles_part})"
        if dice_count_expr is not None:
            roll_cnt = f"({dice_count_expr}{toggles_part})"
        elif wild_die is True:
            roll_cnt = f"(({pool_expr})-1{toggles_part})"
        else:
            roll_cnt = full_pool

        parts = [
            f"{prefix}&{{template:rolls-computed}}",
            "{{header=@{character_name}}}",
            f"{{{{base={base}}}}}",
            f"{{{{dicepool=[[{full_pool}]]}}}}",
            f"{{{{dice=[[{roll_cnt}d6>5{explode_part}cs>5cf<{bad_luck_part}]]}}}}",
        ]
        if include_toggles:
            parts.append("{{mod=[[@{modifiers_toggle}]]}}")
            if include_wounds:
                parts.append("{{wound=[[@{wounds_toggle}]]}}")
            parts.append("{{edge=[[@{edge_toggle}]]}}")
            if isinstance(wild_die, str):
                parts.append(f"{{{{wilddie=[[{wild_die}]]}}}}")
            elif wild_die:
                parts.append("{{wilddie=[[1+@{wild_die}]]}}")
            else:
                parts.append("{{wilddie=[[@{wild_die}]]}}")
            parts.append("{{wilddie_dice=[[1d6@{explode_toggle}cs>5cf<1]]}}")
        else:
            parts.append("{{wilddie=[[0]]}}")
        if isinstance(overclock, str):
            parts.append(f"{{{{overclock=[[{overclock}]]}}}}")
        elif overclock:
            parts.append("{{overclock=[[2]]}}")
        if fade is not None:
            parts.append(f"{{{{fade=[[{fade}]]}}}}")
        if desc:
            parts.append(f"{{{{desc={desc}}}}}")
        if tip:
            parts.append(f"{{{{tip={tip}}}}}")
        if opp:
            parts.append(f"{{{{opp={opp}}}}}")
        return "".join(parts)

    if magic > 0:
        init_grade = _parse_int(payload.get("initiation"), 0)
        has_centering = any(
            "centering" in str(m.get("name", "")).lower()
            for m in payload.get("metamagic", [])
            if isinstance(m, dict)
        )
        center_b = init_grade if has_centering else 0
        center_query = f"+?{{Centering?|Yes (+{center_b} IG),{center_b}|No,0}}" if center_b > 0 else ""
        center_desc = f" (+{center_b} Centering optional)" if center_b > 0 else ""
        lines.extend(
            [
                "",
                "### Leadership / Command Presence Roll (`Influence + Charisma + 2`)",
                "```text",
                f"@{{{c_ref}|gm_toggle}} &{{template:rolls-computed}}{{{{header=@{{{c_ref}|character_name}}}}}}{{{{base=Influence (Leadership + Command Presence)}}}}{{{{dicepool=[[(@{{{c_ref}|influence}}+@{{{c_ref}|charisma}}+2+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})]]}}}}{{{{dice=[[(@{{{c_ref}|influence}}+@{{{c_ref}|charisma}}+2+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<[[(1+@{{{c_ref}|bad_luck}})]]]]}}}}{{{{mod=[[@{{{c_ref}|modifiers_toggle}}]]}}}}{{{{wound=[[@{{{c_ref}|wounds_toggle}}]]}}}}{{{{edge=[[@{{{c_ref}|edge_toggle}}]]}}}}{{{{desc=Wise Warrior (-1 Edge cost, min 1) + Command Presence (+2d6, +1 Edge) + Inspire Competence}}}}",
                "```",
                "",
                "### Con / Cosmetic Control Disguise Roll (`Con + Charisma`)",
                "```text",
                f"@{{{c_ref}|gm_toggle}} &{{template:rolls-computed}}{{{{header=@{{{c_ref}|character_name}}}}}}{{{{base=Con (Cosmetic Control R2)}}}}{{{{dicepool=[[(@{{{c_ref}|con}}+@{{{c_ref}|charisma}}+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})]]}}}}{{{{dice=[[(@{{{c_ref}|con}}+@{{{c_ref}|charisma}}+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<[[(1+@{{{c_ref}|bad_luck}})]]]]}}}}{{{{mod=[[@{{{c_ref}|modifiers_toggle}}]]}}}}{{{{wound=[[@{{{c_ref}|wounds_toggle}}]]}}}}{{{{edge=[[@{{{c_ref}|edge_toggle}}]]}}}}{{{{desc=Cosmetic Control R2 (-1 Edge boost cost on Con tests) + Nanopaste/Nanocosmetics}}}}",
                "```",
                "",
                "### Spellcasting (`Sorcery + Magic + Specialization +2 + Wise Warrior +1`)",
                "```text",
                f"@{{{c_ref}|gm_toggle}} &{{template:rolls-computed}}{{{{header=@{{{c_ref}|character_name}}}}}}{{{{base=Spellcasting (Sorcery + Magic)}}}}{{{{dicepool=[[(@{{{c_ref}|sorcery}}+@{{{c_ref}|magic}}+3+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})]]}}}}{{{{dice=[[(@{{{c_ref}|sorcery}}+@{{{c_ref}|magic}}+3+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<[[(1+@{{{c_ref}|bad_luck}})]]]]}}}}{{{{mod=[[@{{{c_ref}|modifiers_toggle}}]]}}}}{{{{wound=[[@{{{c_ref}|wounds_toggle}}]]}}}}{{{{edge=[[@{{{c_ref}|edge_toggle}}]]}}}}{{{{desc=Includes +2 Spellcasting Spec & +1 Improved Ability (Sorcery)}}}}",
                "```",
                "",
                "### Drain Resistance (`Willpower + Charisma`)",
                "```text",
                f"@{{{c_ref}|gm_toggle}} &{{template:rolls-computed}}{{{{header=@{{{c_ref}|character_name}}}}}}{{{{base=Drain Resistance (WIL + CHA)}}}}{{{{dicepool=[[(@{{{c_ref}|willpower}}+@{{{c_ref}|charisma}}{center_query}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})]]}}}}{{{{dice=[[(@{{{c_ref}|willpower}}+@{{{c_ref}|charisma}}{center_query}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<[[(1+@{{{c_ref}|bad_luck}})]]]]}}}}{{{{mod=[[@{{{c_ref}|modifiers_toggle}}]]}}}}{{{{edge=[[@{{{c_ref}|edge_toggle}}]]}}}}{{{{desc=Shinto / Musok Tradition Drain Resistance{center_desc}}}}}",
                "```",
            ]
        )
        has_channeling = any(
            "channeling" in str(m.get("name", "")).lower()
            for m in payload.get("metamagic", [])
            if isinstance(m, dict)
        )
        if has_channeling:
            center_label = f" + Centering +{center_b}" if center_b > 0 else ""
            spirit_q = "?{Spirit Type|Air|Beasts|Earth|Fire|Guardian|Guidance|Kin (Kindred)|Plant|Task|Water}"
            force_q = "?{Force|5}"
            summon_pool = f"@{{{c_ref}|conjuring}}+@{{{c_ref}|magic}}+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}}"
            channel_pool = f"@{{{c_ref}|conjuring}}+@{{{c_ref}|magic}}+{init_grade}+@{{{c_ref}|wounds_toggle}}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}}"
            drain_pool = f"@{{{c_ref}|willpower}}+@{{{c_ref}|charisma}}+{center_b}+@{{{c_ref}|modifiers_toggle}}+@{{{c_ref}|edge_toggle}}"
            lines.extend(
                [
                    "",
                    f"### Spirit Summoning & Channeling (All 6 Tests + Summary — Initiate Grade {init_grade}{center_label})",
                    "```text",
                    (
                        f"@{{{c_ref}|gm_toggle}} &{{template:default}}"
                        f"{{{{name=@{{{c_ref}|character_name}} — F{force_q} {spirit_q} Spirit (Channeling)}}}}"
                        f"{{{{1. Summoning=[[({summon_pool})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<1]]}}}}"
                        f"{{{{2. Spirit Resist (Summon, 2xF)=[[(2*{force_q})d6>5cs>5cf<1]]}}}}"
                        f"{{{{3. Summon Drain Soak (WIL+CHA{center_label})=[[({drain_pool})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<1]]}}}}"
                        f"{{{{4. Channeling (+{init_grade} IG)=[[({channel_pool})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<1]]}}}}"
                        f"{{{{5. Spirit Resist (Channel, 2xF)=[[(2*{force_q})d6>5cs>5cf<1]]}}}}"
                        f"{{{{6. Channel Drain Soak (On Drop, WIL+CHA{center_label})=[[({drain_pool})d6>5@{{{c_ref}|explode_toggle}}cs>5cf<1]]}}}}"
                        f"{{{{Buffs=+[[floor({force_q}/2)]] BOD/AGI/REA/STR (if < F{force_q}), Ignore {force_q} Wound boxes, Dual Natured}}}}"
                    ),
                    "```",
                ]
            )

    if resonance > 0:
        if has_symbiosis_wasp:
            compile_p = task_sk + 2 + eff_res
            compile_link_p = compile_p + 2
            register_p = compile_p
            ew_q = (
                f"?{{EW Action?"
                f"|Snoop ({cybercombat_p}d6 + 1w),{cybercombat_p}"
                f"|Jam Signals ({cybercombat_p}d6 + 1w),{cybercombat_p}"
                f"|Hide w/ ECM II ({cybercombat_p}d6 + 1w),{cybercombat_p}"
                f"|Hide Defensive ({cybercombat_p - 2}d6 + 1w),{cybercombat_p - 2}"
                f"|Check Overwatch Score ({cybercombat_p - 2}d6 + 1w),{cybercombat_p - 2}"
                f"}}"
            )
            oracle_q = (
                f"?{{Oracle Searcher?"
                f"|Yuriko ({oracle_search_p}d6 -> {oracle_search_p - 1}d6 + 1w),1"
                f"|Level 8 Sprite ({sprite_oracle_p}d6 -> {sprite_oracle_p - 1}d6),0"
                f"}}"
            )
            oracle_delta = oracle_search_p - sprite_oracle_p
            task_q = (
                f"?{{Tasking Action?"
                f"|Compile Sprite ({compile_link_p}d6 w/ +2 Resonance Link),2"
                f"|Register Sprite ({register_p}d6),0"
                f"}}"
            )
            fade_q = (
                f"?{{Fade Type?"
                f"|Compiling / Registering ({fade_compile_p}d6 w/ Conduit +{sub_lvl}),{fade_compile_p}"
                f"|Complex Form Threading ({fade_cf_p}d6 = WIL + CHA),{fade_cf_p}"
                f"}}"
            )
            mdef_q = (
                f"?{{Defense Mode?"
                f"|Full Matrix Defense vs. Cybercombat & Res Spike ({allin_mdef_p}d6 -> 10 Bought Hits),{allin_mdef_p}"
                f"|Cybercombat Defense w/ Syntax Error + PA R6 ({base_mdef_p}d6 -> 8 Bought Hits),{base_mdef_p}"
                f"|Standard Matrix Defense w/ Syntax Error ({std_mdef_p}d6 -> 7 Bought Hits),{std_mdef_p}"
                f"|Unaware Standard Matrix Defense ({unaware_mdef_p}d6 -> 5 Bought Hits),{unaware_mdef_p}"
                f"|Matrix Soak: FW + Armor (11d6 / 13d6 vs Biofeedback),11"
                f"}}"
            )
            meat_q = (
                f"?{{Meatspace Skill?"
                f"|Engineering: Drones (15d6),15"
                f"|Biotech: First Aid & Mobile Medic (15d6),15"
                f"|Outdoors: Navigation (9d6),9"
                f"}}"
            )

            lines.extend(
                [
                    "",
                    "### Yuriko's Active Roll20 Macros",
                    "",
                    f"### `Erase-Matrix-Signature` (`{software_p}d6 [1w]`)",
                    "```text",
                    _r20_ability(
                        base="Erase Matrix Signature (Software Expertise)",
                        pool_expr=f"{software_p}",
                        wild_die=True,
                        overclock=True,
                        desc="(Legal), Major Action, CRB p.181. Scrubs a Matrix signature (1 hit erases standard signature; complex forms/sprites require hits > Rating).",
                        tip=f"Pool {software_p}d6 ({software_p - 1}d6 + 1w): Electronics ({elec_sk}) + Software Expertise (+3) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + Overclock (+{overclock_b}, 1w).",
                        opp="Threshold (Signature Rating)",
                    ),
                    "```",
                    "",
                    f"### `Cleaner` (`{cf_p}d6` Complex Form — Reduce OS & Autoroll Fade)",
                    "```text",
                    _r20_ability(
                        base="Cleaner (Complex Form — Reduce OS)",
                        pool_expr=f"{cf_p}",
                        wild_die=False,
                        overclock=False,
                        fade=2,
                        desc="(Complex Form), Permanent, Fade 2, CRB p.190. Each hit reduces your Overwatch Score by 1.",
                        tip=f"Pool {cf_p}d6: Electronics ({elec_sk}) + Complex Forms Spec (+2) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}). Fade 2.",
                    ),
                    _r20_ability(
                        base="Resist Fade: Cleaner (Fade 2)",
                        pool_expr=f"{fade_cf_p}",
                        wild_die=False,
                        overclock=False,
                        include_wounds=False,
                        desc=f"Fade DV 2 (Drain: Stun damage if hits < 2). Technoshamans: WIL ({wil}) + CHA ({cha}) = {fade_cf_p}d6 (ignores wound penalties).",
                    ),
                    "```",
                    "",
                    f"### `Electronics-Computer` (`{elec_base_p}d6 [1w]`: Matrix Perception | Control Device | Threat Analysis | Trace Icon)",
                    "```text",
                    _r20_ability(
                        base="Electronics-Computer: ?{Computer Action?|Matrix Perception|Control Device|Threat Analysis|Trace Icon}",
                        pool_expr=f"{elec_base_p}",
                        wild_die=True,
                        overclock=True,
                        desc="(Legal/Mixed). Matrix Perception (Minor/Major, CRB p.182) | Control Device (Major/Minor, CRB p.180) | Threat Analysis (Major, H&S p.31: PAN allies gain hits as Defense bonus dice) | Trace Icon (Major, CRB p.184).",
                        tip=f"Pool {elec_base_p}d6 ({elec_base_p - 1}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + Overclock (+{overclock_b}, 1w).",
                        opp="Perception/Trace: [Willpower + Sleaze](~selected|matrixresist_w_s) | Control Device: [Willpower + Firewall](~selected|matrixresist_w_f)",
                    ),
                    "```",
                    "",
                    f"### `Electronics-Hardware` (`{elec_base_p}d6 [1w]`: Squelch | Subvert Infrastructure | Jack Out)",
                    "```text",
                    _r20_ability(
                        base="Electronics-Hardware: ?{Hardware Action?|Squelch|Subvert Infrastructure|Jack Out}",
                        pool_expr=f"{elec_base_p}",
                        wild_die=True,
                        overclock=True,
                        desc="(H&S p.31 / CRB p.182). Squelch (Minor, Outsider): blocks transmissions for Net Hits min | Subvert Infrastructure (Major sustain, Admin): control 1 group of similar slaved simple devices per net hit | Jack Out (Major vs Logic+Attack if link-locked).",
                        tip=f"Pool {elec_base_p}d6 ({elec_base_p - 1}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + Overclock (+{overclock_b}, 1w).",
                        opp="Squelch: [Intuition + Sleaze](~selected|matrixresist_int_s) / [Sleaze x2](~selected|matrixresist_s_s) | Subvert: [Willpower + Firewall](~selected|matrixresist_w_f)",
                    ),
                    "```",
                    "",
                    f"### `Electronics-Software` (`{software_p}d6 [1w]`: Edit File | Encrypt File | Hash Check | Format Device | Reboot Device | Disarm Data Bomb)",
                    "```text",
                    _r20_ability(
                        base="Electronics-Software: ?{Software Action?|Edit File|Encrypt File|Hash Check|Format Device|Reboot Device|Disarm Data Bomb}",
                        pool_expr=f"{software_p}",
                        wild_die=True,
                        overclock=True,
                        desc="(CRB p.181-183 / H&S p.30). Edit File (+2 AR w/ Edit) | Encrypt File (+1 FW/Thresh) | Hash Check (Minor) | Format Device (Admin) | Reboot Device (Admin) | Disarm Data Bomb vs Rating x2.",
                        tip=f"Pool {software_p}d6 ({software_p - 1}d6 + 1w): Electronics ({elec_sk}) + Software Expertise (+3) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + Overclock (+{overclock_b}, 1w).",
                        opp="Edit: [Intuition + Firewall](~selected|matrixresist_int_f) | Format/Reboot: [Willpower + Firewall](~selected|matrixresist_w_f)",
                    ),
                    "```",
                    "",
                    f"### `Cracking-ElecWar` (`{cybercombat_p}d6 [1w]` w/ ECM II / `{cybercombat_p - 2}d6 [1w]` Defensive: Snoop | Jam Signals | Hide | Check OS)",
                    "```text",
                    _r20_ability(
                        base=f"Cracking-ElecWar ({cybercombat_p}d6 Snoop/Jam/Hide | {cybercombat_p - 2}d6 Defensive)",
                        pool_expr=ew_q,
                        dice_count_expr=f"({ew_q})-1",
                        wild_die=True,
                        overclock=True,
                        desc="(CRB p.180-184). Snoop (Major, intercept comms) | Jam Signals (Major, area noise) | Hide (Minor, evasive concealment) | Check Overwatch Score (Minor, Legal).",
                        tip=f"Cracking ({crack_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + Overclock (+{overclock_b}, 1w) = {cybercombat_p - 2}d6 (+2 ECM Warrior II = {cybercombat_p}d6).",
                        opp="Snoop: [Willpower + Firewall](~selected|matrixresist_w_f) | Hide: [Intuition + DP](~selected|matrixresist_int_dp) / [DP + Sleaze](~selected|matrixresist_dp_s)",
                    ),
                    "```",
                    "",
                    f"### `Cracking-Hacking` (`{hacking_p}d6 [1w]`: Backdoor Entry | Known Exploit Backdoor Entry | Probe | Brute Force | Crack File | Spoof Command)",
                    "```text",
                    _r20_ability(
                        base="Cracking-Hacking: ?{Hacking Action?|Backdoor Entry|Known Exploit Backdoor Entry|Probe|Brute Force|Crack File|Spoof Command}",
                        pool_expr=f"{hacking_p}",
                        wild_die=True,
                        overclock=True,
                        desc="(Illegal), AR 16. Backdoor/Probe/Brute Force (Major/Extended, Admin/User access) | Known Exploit Backdoor (H&S p.30: no prior Probe, cannot gain/spend Edge, target +1 Edge) | Crack File | Spoof Command (Major vs DP+FW).",
                        tip=f"Pool {hacking_p}d6 ({hacking_p - 1}d6 + 1w): Cracking ({crack_sk}) + Hacking Spec (+2) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + ECM Warrior II (+{ecm_b}) + Overclock (+{overclock_b}, 1w).",
                        opp="Backdoor/Probe/Brute: [Willpower + Firewall](~selected|matrixresist_w_f) | Spoof: [DP + Firewall](~selected|matrixresist_dp_f)",
                    ),
                    "```",
                    "",
                    f"### `Oracle` (Combined `Oracle-Search` [{oracle_search_p}d6 -> {oracle_search_p - 1}d6 w/ 1w] & `Oracle-Sprites` [{sprite_oracle_p}d6 -> {sprite_oracle_p - 1}d6])",
                    "```text",
                    (
                        f"@{{gm_toggle}} &{{template:rolls-computed}}"
                        f"{{{{header=@{{character_name}}}}}}"
                        f"{{{{base=Oracle Search — Major Action 1/2 (1 Combat Round)}}}}"
                        f"{{{{dicepool=[[{sprite_oracle_p}+{oracle_delta}*{oracle_q}+{oracle_q}*(@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}})]]}}}}"
                        f"{{{{dice=[[({sprite_oracle_p}+{oracle_delta - 1}*{oracle_q}+{oracle_q}*(@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}}))d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                        f"{{{{mod=[[@{{modifiers_toggle}}]]}}}}{{{{wound=[[@{{wounds_toggle}}]]}}}}{{{{edge=[[@{{edge_toggle}}]]}}}}"
                        f"{{{{wilddie=[[{oracle_q}*(1+@{{wild_die}})]]}}}}"
                        f"{{{{wilddie_dice=[[1d6@{{explode_toggle}}cs>5cf<1]]}}}}"
                        f"{{{{overclock=[[2*{oracle_q}]]}}}}"
                        f"{{{{desc=(Legal), Extended Search Interval 1 (10 min base; 1 Major Action w/ Oracle R4), CRB p.183.}}}}"
                        f"{{{{tip=Yuriko: {oracle_search_p}d6 ({oracle_search_p - 1}d6+1w = Elec {elec_sk}+RES {resonance}+Focus {res_focus_r}+Taz {taz_b}+Overclock {overclock_b}+PA {pa_b}) | Level 8 Sprite: {sprite_oracle_p}d6 (L8 x2 + Oracle 4 + PA {pa_b}).}}}}"
                        f"{{{{opp=Availability / Obscurity Threshold}}}}"
                    ),
                    (
                        f"@{{gm_toggle}} &{{template:rolls-computed}}"
                        f"{{{{header=@{{character_name}}}}}}"
                        f"{{{{base=Oracle Search — Major Action 2/2 (-1d6 Decay)}}}}"
                        f"{{{{dicepool=[[{sprite_oracle_p - 1}+{oracle_delta}*{oracle_q}+{oracle_q}*(@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}})]]}}}}"
                        f"{{{{dice=[[({sprite_oracle_p - 1}+{oracle_delta - 1}*{oracle_q}+{oracle_q}*(@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}}))d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                        f"{{{{mod=[[@{{modifiers_toggle}}]]}}}}{{{{wound=[[@{{wounds_toggle}}]]}}}}{{{{edge=[[@{{edge_toggle}}]]}}}}"
                        f"{{{{wilddie=[[{oracle_q}*(1+@{{wild_die}})]]}}}}"
                        f"{{{{wilddie_dice=[[1d6@{{explode_toggle}}cs>5cf<1]]}}}}"
                        f"{{{{overclock=[[2*{oracle_q}]]}}}}"
                        f"{{{{desc=(Legal), Extended Search Interval 2 (completes 1 Combat Round / 2 Major Actions, -1d6 cumulative decay), CRB p.183.}}}}"
                        f"{{{{opp=Availability / Obscurity Threshold}}}}"
                    ),
                    "```",
                    "",
                    "---",
                    "",
                    "### Reference Abilities (Defense, Tasking, Drone & Weapons)",
                    "",
                    f"### `Compile-Register-Sprite` (`{compile_link_p}d6` Compiling w/ Resonance Link | `{register_p}d6` Registering)",
                    "```text",
                    _r20_ability(
                        base=f"Tasking (Compile {compile_link_p}d6 | Register {register_p}d6)",
                        pool_expr=f"{compile_p}+{task_q}",
                        wild_die=False,
                        overclock=False,
                        desc="Level ?{Level?|8} Sprite. Technoshamans: -2 Fade Value (+1 Service if Compiling >= 1 hit).",
                        tip=f"Tasking ({task_sk}) + Spec (+2) + RES ({resonance}) + Focus (+{res_focus_r}) = {compile_p}d6 (+2 Resonance Link when Compiling = {compile_link_p}d6). No ally sprite can learn or assist with Tasking.",
                        opp="Sprite Resistance (Level / Level x2)",
                    ),
                    "```",
                    "",
                    f"### `Fade-Resistance` (`{fade_compile_p}d6` Compiling/Registering | `{fade_cf_p}d6` Complex Form Threading)",
                    "```text",
                    _r20_ability(
                        base=f"Resist Fade (Compiling {fade_compile_p}d6 | Complex Form {fade_cf_p}d6)",
                        pool_expr=fade_q,
                        wild_die=False,
                        overclock=False,
                        include_wounds=False,
                        desc="Fade Resistance ignores Wound modifiers (Resonance Focus does not apply). Technoshamans: -2 Fade Value on Compiling/Decompiling.",
                        tip=f"Compiling/Registering = WIL ({wil}) + CHA ({cha}) + Sprite Conduit (+{sub_lvl}) = {fade_compile_p}d6. Complex Form Threading = WIL ({wil}) + CHA ({cha}) = {fade_cf_p}d6.",
                    ),
                    "```",
                    "",
                    f"### `Matrix-Defense` (`{std_mdef_p}d6` Standard w/ Syntax Error | `{allin_mdef_p}d6` Full Defense vs. Cybercombat & Res Spike | `11d6` Soak)",
                    "```text",
                    _r20_ability(
                        base="Matrix Defense Umbrella",
                        pool_expr=mdef_q,
                        wild_die=False,
                        overclock=False,
                        desc=f"All Matrix Defenses ({std_mdef_p}d6 = 7 BH w/ Syntax Error +{sub_lvl}; {unaware_mdef_p}d6 unaware): FW 9 + RES {eff_res} + Syntax Error {sub_lvl}. Full Matrix Defense (ONLY vs. Cybercombat & Resonance Spike, SRMG p.32): {allin_mdef_p}d6 (10 BH) = +{pa_b} PA R6 + 7 Directional Shield DP ({base_mdef_p}d6 passive w/ PA R6). Soak: FW 9 + Armor 2 (+2 Biofeedback Filter).",
                    ),
                    "```",
                    "",
                    f"### `Death-Mark` (`{res_spike_p}d6` Sprite Power — Offensive Cracking vs Intuition + Firewall)",
                    "```text",
                    _r20_ability(
                        base="Sprite Power: Death Mark (Cracking + RES)",
                        pool_expr=f"{res_spike_p}",
                        wild_die=False,
                        overclock=False,
                        desc="Sustained Sprite Power (Offensive Cracking).",
                        tip=f"Pool {res_spike_p}d6: Cracking ({crack_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Taz (+{taz_b}) + ECM Warrior II (+{ecm_b}).",
                        opp="[Intuition + Firewall](~selected|matrixresist_int_f)",
                    ),
                    "```",
                    "",
                    f"### Drone Perception / Clearsight (`{clr_p}d6` Passive / `{clr_p_enl}d6` Sustained — `-1` Threshold)",
                    "```text",
                    _r20_ability(
                        base="Drone Perception (Clearsight + Sensor)",
                        pool_expr=f"{clr_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc=f"{clr_p}d6 Passive ({clr_p_enl}d6 w/ +{enl_delta} Enlighten Automaton), -1 Threshold via Pilot Origins.",
                        tip=f"Clearsight (7) + Sensor ({maa_prof['augmented_sensor']}/{maa_prof['enlightened_sensor']}) + Taz (+4) + Pilot Origins (+1).",
                    ),
                    "```",
                    "",
                    f"### Drone Piloting / Maneuvering & `Drone Martial Arts` (`{plt_p}d6` — `-1` Threshold, `33/39` AR, `8P*` DV)",
                    "```text",
                    _r20_ability(
                        base="Drone Martial Arts / Piloting (Maneuvering + Pilot/RES)",
                        pool_expr=f"{plt_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc=f"CRB p.201 / DC p.144. Vehicle Ramming w/ Ram Plate (-1 Threshold; Effective Handling 3). AR 33 Passive / 39 Enlightened, Base DV 8P* (+1/Speed Interval). Ram Plate moves blowback damage to BOD/8 (vehicles) and BOD/16 (non-vehicles).",
                        tip=f"Maneuvering (7) + Pilot/RES ({maa_prof['inhabited_pilot']}) + Focus (+{res_focus_r}) + Taz Diagnosis (+3) + Pilot Origins (+1).",
                    ),
                    "```",
                    "",
                    f"### Drone Evasion (`{eva_p}d6` Defense Test)",
                    "```text",
                    _r20_ability(
                        base="Drone Evasion (Evasion + Pilot/RES)",
                        pool_expr=f"{eva_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Add +4 Defense Dice for Full Defense or Dodge.",
                        tip=f"Evasion (7) + Pilot/RES ({maa_prof['inhabited_pilot']}) + Focus (+{res_focus_r}) + Taz Symbiosis (+4) + Pilot Origins (+1).",
                    ),
                    "```",
                    "",
                    f"### Drone Stealth (`{stl_p}d6` — `-1` Threshold)",
                    "```text",
                    _r20_ability(
                        base="Drone Stealth (Stealth + Pilot/RES)",
                        pool_expr=f"{stl_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="-1 Threshold via Pilot Origins.",
                        tip=f"Stealth (7) + Pilot/RES ({maa_prof['inhabited_pilot']}) + Focus (+{res_focus_r}) + Taz Symbiosis (+4) + Sneak-Sneak (+2) + Pilot Origins (+1).",
                    ),
                    "```",
                    "",
                    f"### `Dual Eye Lasers` (`{wasp_p}d6` Passive / `{wasp_p_enl}d6` Sustained — 1 Wild Die, 7P* SS / 8P* SA)",
                    "```text",
                    _r20_ability(
                        base="Dual Eye Lasers",
                        pool_expr=f"{wasp_p}",
                        wild_die=True,
                        overclock=False,
                        gm_whisper=False,
                        desc="FS 44 / DC 143. Dual Crimson Wasps (Crimson Wasp Array, 2x Link-Fired). Mode: SS/SA, Damage: 7P* (SS) / 8P* (SA), AR: 22/20/17/12/- (SS) or 21/19/16/11/- (SA), Ammo: 30(c). 1 Wild Die; -2P at Medium range.",
                        tip=f"FS 44 / DC 143 / SRMG 51. {wasp_p}d6 Passive ({wasp_p_enl}d6 w/ +{enl_delta} Enlighten Automaton): Targeting (7) + Sensor ({maa_prof['augmented_sensor']}/{maa_prof['enlightened_sensor']}) + Taz (+4) + Pilot Origins (+1) + Smartlink (+1).",
                    ),
                    "```",
                    "",
                    f"### `Eye Beam` (`{wasp_p}d6` Passive / `{wasp_p_enl}d6` Sustained — 1 Wild Die, 5P* SS / 6P* SA)",
                    "```text",
                    _r20_ability(
                        base="Eye Beam",
                        pool_expr=f"{wasp_p}",
                        wild_die=True,
                        overclock=False,
                        gm_whisper=False,
                        desc="FS 44. Single Crimson Wasp (Eye Mount). Mode: SS/SA, Damage: 5P* (SS) / 6P* (SA), AR: 21/19/16/11/- (SS) or 20/18/15/10/- (SA), Ammo: 30(c). Independent Eye Mount; 1 Wild Die; -2P at Medium range.",
                        tip=f"FS 44 / SRMG 51. {wasp_p}d6 Passive ({wasp_p_enl}d6 w/ +{enl_delta} Enlighten Automaton): Targeting (7) + Sensor ({maa_prof['augmented_sensor']}/{maa_prof['enlightened_sensor']}) + Taz (+4) + Pilot Origins (+1) + Smartlink (+1).",
                    ),
                    "```",
                    "",
                    f"### `Lightning Breath` / `Mega Lightning Breath` / `Giga Lightning Breath` (`{tesla_p}d6` Passive / `{tesla_p_enl}d6` Sustained)",
                    "```text",
                    _r20_ability(
                        base="?{Lightning Mode?|Lightning Breath — Straight (5S(e) AR 10/12)|Mega Lightning Breath — Wobbly Cone (4S(e) AR 12/14)|Giga Lightning Breath — Sweeping Cone (2S(e) AR 14/16)}",
                        pool_expr=f"{tesla_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="BS 49 / SR6 117. Tesla Coil (Straight 20m line / Wobbly narrow cone 3m base 8.58° / Sweeping wide cone 10m base 28.07°, may toggle Wild Die).",
                        tip=f"{tesla_p}d6 Passive ({tesla_p_enl}d6 w/ +{enl_delta} Enlighten Automaton): Targeting (7) + Sensor ({maa_prof['augmented_sensor']}/{maa_prof['enlightened_sensor']}) + Taz (+4) + Pilot Origins (+1).",
                    ),
                    "```",
                    "",
                    "### Engineering: Drones (`15d6`), Biotech (`15d6`) & Outdoors: Navigation (`9d6`) — Meatspace Emulated Skills",
                    "```text",
                    _r20_ability(
                        base="Meatspace Emulated Skill (Engineering 15d6 | Biotech 15d6 | Outdoors 9d6)",
                        pool_expr=meat_q,
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc=f"Uses Real Logic ({log}) / Real Intuition ({intu}) instead of Natural Hacker. Engineering = LOG {log} + 5 + Spec 2 + Taz 4 = 15d6; Biotech = LOG {log} + 7 + Mobile Medic 4 = 15d6; Outdoors = INT {intu} + 5 + Spec 2 = 9d6.",
                    ),
                    "```",
                ]
            )
        else:
            _dp_fw_p = dp_active + fw_active
            _slz_def_p = eff_res + 5
            _fmd_spike_p = _dp_fw_p + fw_active
            _fmd_res_p = std_mdef_p + fw_active
            _fmd_ds_spike_p = _fmd_spike_p + dp_active
            _fmd_ds_res_p = _fmd_res_p + dp_active
            mdef_q = (
                f"?{{Defense Mode?"
                f"|Standard PAN / Silent Percep / Crash / Hide ({std_mdef_p}d6 -> {std_mdef_p // 4} BH),{std_mdef_p}"
                f"|Data Spike / Tarpit / Spoof — DP+FW ({_dp_fw_p}d6 -> {_dp_fw_p // 4} BH),{_dp_fw_p}"
                f"|Passive PA R{pa_r} vs Spike/Tarpit ({_dp_fw_p + pa_b}d6),{_dp_fw_p + pa_b}"
                f"|Passive PA R{pa_r} vs Brute/Crash/ResSpike ({std_mdef_p + pa_b}d6),{std_mdef_p + pa_b}"
                f"|FMD [1 Maj] vs Spike/Tarpit ({_fmd_spike_p}d6; +PA={_fmd_spike_p + pa_b}),{_fmd_spike_p}"
                f"|FMD [1 Maj] vs Brute/Crash/ResSpike ({_fmd_res_p}d6; +PA={_fmd_res_p + pa_b}),{_fmd_res_p}"
                f"|FMD + DirShield [1 Maj+1 Min] vs Spike/Tarpit ({_fmd_ds_spike_p}d6; +PA={_fmd_ds_spike_p + pa_b}),{_fmd_ds_spike_p}"
                f"|FMD + DirShield [1 Maj+1 Min] vs Brute/Crash ({_fmd_ds_res_p}d6; +PA={_fmd_ds_res_p + pa_b}),{_fmd_ds_res_p}"
                f"|Trace / Squelch / Loud Percep ({_slz_def_p}d6 -> {_slz_def_p // 4} BH),{_slz_def_p}"
                f"|Matrix Soak: Firewall + Rigger Armor ({mat_soak_p}d6 -> {mat_soak_p // 4} BH),{mat_soak_p}"
                f"}}"
            )
            etain_sen = 3
            etain_sen_enl = 5
            etain_pilot_p = 9 + eff_res + 1
            etain_sen_p = 9 + etain_sen + 1
            etain_sen_enl_p = 9 + etain_sen_enl + 1
            etain_perc_q = (
                f"?{{Mode?"
                f"|Clearsight Perception ({etain_sen_p}d6 — -1 Thresh),{etain_sen_p}"
                f"|Clearsight Enlightened ({etain_sen_enl_p}d6 — -1 Thresh),{etain_sen_enl_p}"
                f"|Targeting: Close Combat / Handheld ({etain_sen_p}d6),{etain_sen_p}"
                f"|Targeting Enlightened ({etain_sen_enl_p}d6),{etain_sen_enl_p}"
                f"}}"
            )
            proxy_pilot = 6
            proxy_pilot_p = 9 + proxy_pilot
            proxy_sen_p = 9 + etain_sen
            proxy_sen_enl_p = 9 + etain_sen_enl
            proxy_perc_q = (
                f"?{{Mode?"
                f"|Clearsight Perception ({proxy_sen_p}d6),{proxy_sen_p}"
                f"|Clearsight Enlightened ({proxy_sen_enl_p}d6),{proxy_sen_enl_p}"
                f"|Targeting: Close Combat / Handheld ({proxy_sen_p}d6),{proxy_sen_p}"
                f"|Targeting Enlightened ({proxy_sen_enl_p}d6),{proxy_sen_enl_p}"
                f"}}"
            )
            lines.extend(
                [
                    "",
                    f"### {street_name} Main Sheet — Joint Persona Abilities *(Matrix Tab covers Hyperthreaded Complex Forms)*",
                    "",
                    f"### `Erase-Matrix-Signature` (`{elec_base_p}d6 [1w]`)",
                    "```text",
                    _r20_ability(
                        base="Erase Matrix Signature",
                        pool_expr=f"{elec_base_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(Legal), Major Action, CRB p.181. Scrubs a Matrix signature (1 hit erases standard signature; complex forms/sprites require hits > Rating).",
                        tip=f"Pool {elec_base_p}d6 ({elec_base_p - overclock_b // 2}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w).",
                        opp="Threshold (Signature Rating)",
                    ),
                    "```",
                    "",
                    f"### `Electronics-Computer` (`{elec_base_p}d6 [1w]`: Matrix Perception | Control Device | Threat Analysis | Trace Icon)",
                    "```text",
                    _r20_ability(
                        base="Electronics-Computer: ?{Computer Action?|Matrix Perception|Control Device|Threat Analysis|Trace Icon}",
                        pool_expr=f"{elec_base_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(Legal/Mixed). Matrix Perception (Minor/Major, CRB p.182) | Control Device (Major/Minor, CRB p.180) | Threat Analysis (Major, H&S p.31: PAN allies gain hits as Defense bonus dice) | Trace Icon (Major, CRB p.184).",
                        tip=f"Pool {elec_base_p}d6 ({elec_base_p - overclock_b // 2}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w).",
                        opp="Perception/Trace: [Willpower + Sleaze](~selected|matrixresist_w_s) | Control Device: [Willpower + Firewall](~selected|matrixresist_w_f)",
                    ),
                    "```",
                    "",
                    f"### `Electronics-Hardware` (`{elec_base_p}d6 [1w]`: Squelch | Subvert Infrastructure | Jack Out)",
                    "```text",
                    _r20_ability(
                        base="Electronics-Hardware: ?{Hardware Action?|Squelch|Subvert Infrastructure|Jack Out}",
                        pool_expr=f"{elec_base_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(H&S p.31 / CRB p.182). Squelch (Minor, Outsider) | Subvert Infrastructure (Major sustain, Admin) | Jack Out (Major vs Logic+Attack if link-locked).",
                        tip=f"Pool {elec_base_p}d6 ({elec_base_p - overclock_b // 2}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w).",
                        opp="Squelch: [Intuition + Sleaze](~selected|matrixresist_int_s) / [Sleaze x2](~selected|matrixresist_s_s) | Subvert: [Willpower + Firewall](~selected|matrixresist_w_f)",
                    ),
                    "```",
                    "",
                    f"### `Electronics-Software` (`{elec_base_p}d6 [1w]`: Edit File | Encrypt File | Hash Check | Format Device | Reboot Device | Disarm Data Bomb)",
                    "```text",
                    _r20_ability(
                        base="Electronics-Software: ?{Software Action?|Edit File|Encrypt File|Hash Check|Format Device|Reboot Device|Disarm Data Bomb}",
                        pool_expr=f"{elec_base_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(CRB p.181-183 / H&S p.30). Edit File | Encrypt File (+1 FW/Thresh) | Hash Check (Minor) | Format Device (Admin) | Reboot Device (Admin) | Disarm Data Bomb vs Rating x2.",
                        tip=f"Pool {elec_base_p}d6 ({elec_base_p - overclock_b // 2}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w).",
                        opp="Edit: [Intuition + Firewall](~selected|matrixresist_int_f) | Format/Reboot: [Willpower + Firewall](~selected|matrixresist_w_f)",
                    ),
                    "```",
                    "",
                    f"### `Matrix-Search` (`{search_p}d6 [1w]` w/ Personal Assistant R{pa_r})",
                    "```text",
                    _r20_ability(
                        base="Matrix Search (w/ Personal Assistant R6)",
                        pool_expr=f"{search_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(Legal), Extended 10 min, CRB p.183. Adds +3 from Personal Assistant R6.",
                        tip=f"Pool {search_p}d6 ({search_p - overclock_b // 2}d6 + 1w): Electronics ({elec_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w) + PA (+{pa_b}).",
                        opp="Obscurity Threshold",
                    ),
                    "```",
                    "",
                    f"### `Cracking-ElecWar` (`{crack_base_p}d6 [1w]`: Snoop | Jam Signals | Hide | Check OS)",
                    "```text",
                    _r20_ability(
                        base="Cracking-ElecWar: ?{EW Action?|Snoop|Jam Signals|Hide|Check Overwatch Score}",
                        pool_expr=f"{crack_base_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(CRB p.180-184). Snoop (Major, intercept comms) | Jam Signals (Major, area noise) | Hide (Minor, evasive concealment) | Check Overwatch Score (Minor, Legal).",
                        tip=f"Pool {crack_base_p}d6 ({crack_base_p - overclock_b // 2}d6 + 1w): Cracking ({crack_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w).",
                        opp="Snoop: [Willpower + Firewall](~selected|matrixresist_w_f) | Hide: [Intuition + DP](~selected|matrixresist_int_dp)",
                    ),
                    "```",
                    "",
                    f"### `Cracking-Hacking` (`{crack_base_p}d6 [1w]`: Backdoor Entry | Known Exploit | Probe | Brute Force | Crack File | Spoof Command)",
                    "```text",
                    _r20_ability(
                        base="Cracking-Hacking: ?{Hacking Action?|Backdoor Entry|Known Exploit Backdoor Entry|Probe|Brute Force|Crack File|Spoof Command}",
                        pool_expr=f"{crack_base_p}",
                        wild_die=has_overclock_prog,
                        overclock=has_overclock_prog,
                        desc="(Illegal). Backdoor/Probe/Brute Force (User/Admin access) | Known Exploit Backdoor (H&S p.30) | Crack File | Spoof Command vs DP+FW. Thread Attack + Sleaze Attribution first!",
                        tip=f"Pool {crack_base_p}d6 ({crack_base_p - overclock_b // 2}d6 + 1w): Cracking ({crack_sk}) + RES ({resonance}) + Focus (+{res_focus_r}) + Overclock (+{overclock_b}, 1w).",
                        opp="Backdoor/Probe/Brute: [Willpower + Firewall](~selected|matrixresist_w_f) | Spoof: [DP + Firewall](~selected|matrixresist_dp_f)",
                    ),
                    "```",
                    "",
                    f"### `Compile-Register-Sprite` (`{task_p}d6` — Level 6 Machine Sprite Default)",
                    "```text",
                    _r20_ability(
                        base="Tasking: ?{Tasking Action?|Compile Level 6 Machine Sprite|Register Sprite}",
                        pool_expr=f"{task_p}",
                        wild_die=False,
                        overclock=False,
                        desc="Level ?{Level?|6} Machine Sprite (Twin Hull B proxy until Session 4 Aisling bond).",
                        tip=f"Pool {task_p}d6: Tasking ({task_sk}) + RES ({resonance}) + Focus (+{res_focus_r}).",
                        opp="Sprite Resistance (Level / Level x2)",
                    ),
                    "```",
                    "",
                    f"### `Fade-Resistance` (`{fade_cf_p}d6` = WIL {wil} + LOG {log})",
                    "```text",
                    _r20_ability(
                        base=f"Resist Fade (Sourcerors WIL + LOG = {fade_cf_p}d6)",
                        pool_expr=f"{fade_cf_p}",
                        wild_die=False,
                        overclock=False,
                        include_wounds=False,
                        desc="Fade Resistance ignores Wound penalties; Resonance Focus does not apply. Sourceror reduces all Complex Form Fade Values by 2 (min 1).",
                        tip=f"Pool {fade_cf_p}d6: Willpower ({wil}) + Logic ({log}).",
                    ),
                    "```",
                    "",
                    f"### `Matrix-Defense` (`{std_mdef_p}d6` Std / `{_dp_fw_p}d6` Spike / `{_slz_def_p}d6` SLZ | `{_fmd_ds_spike_p}/{_fmd_ds_res_p}d6` FMD+DS | `{mat_soak_p}d6` Soak)",
                    "```text",
                    _r20_ability(
                        base="Matrix Defense Umbrella",
                        pool_expr=mdef_q,
                        wild_die=False,
                        overclock=False,
                        desc=f"MDef: {std_mdef_p}d6 ({_dp_fw_p} Spike/Tarpit/Spoof; {_slz_def_p} Trace/Squelch/Loud Percep) | Cybercombat: +{pa_b} PA, +{fw_active} FMD [1 Maj], +{dp_active} DirShield [1 Min] -> {_fmd_ds_spike_p}/{_fmd_ds_res_p}d6 ({_fmd_ds_spike_p + pa_b}/{_fmd_ds_res_p + pa_b} w/ PA) | Soak {mat_soak_p}d6 (DR {dp_active + fw_active + 2}).",
                    ),
                    "```",
                    "",
                    f"### `Run-Silent-Run-Deep` (`{eff_res + 9}d6` Silent | `{_slz_def_p}d6` Loud / Trace / Squelch)",
                    "```text",
                    _r20_ability(
                        base="Running Silent vs. Matrix Perception",
                        pool_expr=f"?{{Matrix Stealth Mode?|Silent vs. Matrix Perception — RES {eff_res} + RSRD 9 ({eff_res + 9}d6 -> {(eff_res + 9) // 4} BH),{eff_res + 9}|Loud Percep / Trace / Squelch — RES {eff_res} + SLZ 5 ({_slz_def_p}d6 -> {_slz_def_p // 4} BH),{_slz_def_p}}}",
                        wild_die=False,
                        overclock=False,
                        desc=f"Always Running Silent behind Aisling Phantom (13d6 -> 3 BH thresh) unless negotiating; RSRD R9 runs on Software Tags (0 OS). No FMD/+PA on Matrix Perception (SRMG p.32).",
                    ),
                    "```",
                    "",
                    f"### `Matrix-Social` (`{social_matrix_p}d6` — Online Fame R{online_fame_r})",
                    "```text",
                    _r20_ability(
                        base="Matrix Social: ?{Skill?|Influence (Embers / Matrix Rep)|Con (Social Engineering in Matrix)}",
                        pool_expr=f"{social_matrix_p}",
                        wild_die=False,
                        overclock=False,
                        desc=f"Hack & Slash p.83. CHA ({cha}) - 1 (unskilled) + Online Fame R{online_fame_r} (+{online_fame_r}) = {social_matrix_p}d6 while in the Matrix (#NotAGunAdept). Note: Invoking Online Fame during a run adds +1 personal Heat at run's end.",
                        opp="NPC Willpower + Charisma",
                    ),
                    "```",
                    "",
                    f"### `Engineering-Drones` (`{eng_soft_p}d6` — Soft Engineering R9 + Real LOG {log})",
                    "```text",
                    _r20_ability(
                        base="Engineering: Industrial Mechanic (Drones — DIY Repairs & Mods)",
                        pool_expr=f"{eng_soft_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc=f"Uses Real Logic ({log}) instead of Natural Hacker. Soft Engineering [Industrial Mechanic] (R9) + LOG ({log}) = {eng_soft_p}d6. Supports Gear Acquisition Syndrome (R3 — Drones) & 50% DIY Double Clutch mods.",
                    ),
                    "```",
                    "",
                    f"### `Con-Performance` (`{cha + 9}d6` Real CHA {cha} | `{eff_res + 9}d6` Override)",
                    "```text",
                    _r20_ability(
                        base="Con [Performance]",
                        pool_expr=f"?{{Mode?|Real CHA {cha} + Autosoft 9 ({cha + 9}d6),{cha + 9}|Override RES {eff_res} + Autosoft 9 ({eff_res + 9}d6),{eff_res + 9}}}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc=f"Con [Performance] (R9 Autosoft): {cha + 9}d6 using Real CHA ({cha}), or {eff_res + 9}d6 via Override.",
                    ),
                    "```",
                    "",
                    "---",
                    "",
                    f"## 5. `Étaín — Man-at-Arms` Integrated Abilities (`Override` Pilot {resonance + res_focus_r}, Sensor {etain_sen}/{etain_sen_enl}, Body 10, Armor 8, DR 18)",
                    "",
                    f"#### `Drone-Piloting-Ramming` (`{etain_pilot_p}d6` — `-1` Threshold, Ram AR 13 / 5P)",
                    "```text",
                    _r20_ability(
                        base="Étaín Man-at-Arms: Piloting / Drone Ramming",
                        pool_expr=f"{etain_pilot_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="CRB p.201. Maneuvering R9 + Override Pilot 10 (RES 6 + Focus 4) + Pilot Origins 1 = 20d6 (-1 Threshold; Handling 3 -> 2). Ramming AR 13 (Pilot 10 + Sensor 3; 15 w/ Enlighten), Base DV 5P (+1/Speed Interval).",
                    ),
                    "```",
                    "",
                    f"#### `Drone-Evasion` (`{etain_pilot_p}d6` — Add `+4` for Full Defense)",
                    "```text",
                    _r20_ability(
                        base="Étaín Man-at-Arms: Evasion",
                        pool_expr=f"{etain_pilot_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Evasion R9 + Override Pilot 10 + Pilot Origins 1 = 20d6 (add +4 -> 24d6 for Full Defense / Dodge).",
                    ),
                    "```",
                    "",
                    f"#### `Drone-Stealth` (`{etain_pilot_p}d6` — `-1` Threshold)",
                    "```text",
                    _r20_ability(
                        base="Étaín Man-at-Arms: Stealth",
                        pool_expr=f"{etain_pilot_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Stealth R9 + Override Pilot 10 + Pilot Origins 1 = 20d6 (-1 Threshold via Pilot Origins).",
                    ),
                    "```",
                    "",
                    f"#### `Drone-Perception-Targeting` (`{etain_sen_p}d6` Passive / `{etain_sen_enl_p}d6` Enlightened)",
                    "```text",
                    _r20_ability(
                        base="Étaín Man-at-Arms: Clearsight / Targeting",
                        pool_expr=etain_perc_q,
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Autosoft R9 + Sensor 3 (2 HW + 1 Sensor Upgrade) + Pilot Origins 1 = 13d6 (15d6 w/ Enlighten Automaton Sensor 5). -1 Threshold via Pilot Origins.",
                    ),
                    "```",
                    "",
                    "#### `Drone-Physical-Soak` (`10d6` — Physical DR 18, Stun <= 10 Immune)",
                    "```text",
                    _r20_ability(
                        base="Étaín Man-at-Arms: Physical Soak (DR 18)",
                        pool_expr="10",
                        wild_die=False,
                        overclock=False,
                        include_wounds=False,
                        gm_whisper=False,
                        desc="Body 10 + Armor 8 = Physical DR 18. Single Condition Monitor (13 boxes; immune to non-electrical Stun <= 10, CRB p.197).",
                    ),
                    "```",
                    "",
                    "---",
                    "",
                    f"### Sheet 3: `Aisling — Man-at-Arms` (`Day-1 L6 Machine Sprite Proxy -> Session 4 Ally Sprite`, Pilot {proxy_pilot}, Sensor {etain_sen}/{etain_sen_enl}, Body 10, Armor 8, DR 18)",
                    "",
                    f"#### `Proxy-Piloting-Ramming` (`{proxy_pilot_p}d6` — Ram AR 9 / 5P)",
                    "```text",
                    _r20_ability(
                        base="Aisling Man-at-Arms (Proxy): Piloting / Ramming",
                        pool_expr=f"{proxy_pilot_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Maneuvering R9 + Sprite Override Pilot 6 = 15d6. Ramming AR 9 (Pilot 6 + Sensor 3), Base DV 5P (+1/Speed Interval).",
                    ),
                    "```",
                    "",
                    f"#### `Proxy-Evasion` (`{proxy_pilot_p}d6` — Add `+4` for Full Defense)",
                    "```text",
                    _r20_ability(
                        base="Aisling Man-at-Arms (Proxy): Evasion",
                        pool_expr=f"{proxy_pilot_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Evasion R9 + Sprite Override Pilot 6 = 15d6 (add +4 -> 19d6 for Full Defense).",
                    ),
                    "```",
                    "",
                    f"#### `Proxy-Stealth` (`{proxy_pilot_p}d6`)",
                    "```text",
                    _r20_ability(
                        base="Aisling Man-at-Arms (Proxy): Stealth",
                        pool_expr=f"{proxy_pilot_p}",
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Stealth R9 + Sprite Override Pilot 6 = 15d6.",
                    ),
                    "```",
                    "",
                    f"#### `Proxy-Perception-Targeting` (`{proxy_sen_p}d6` Passive / `{proxy_sen_enl_p}d6` Enlightened)",
                    "```text",
                    _r20_ability(
                        base="Aisling Man-at-Arms (Proxy): Clearsight / Targeting",
                        pool_expr=proxy_perc_q,
                        wild_die=False,
                        overclock=False,
                        gm_whisper=False,
                        desc="Autosoft R9 + Sensor 3 (2 HW + 1 Sensor Upgrade) = 12d6 (14d6 w/ Enlighten Automaton Sensor 5).",
                    ),
                    "```",
                    "",
                    "#### `Proxy-Diagnostics-Soak` (`12d6` Engineering/Diagnostics | `10d6` Physical Soak / DR 18)",
                    "```text",
                    _r20_ability(
                        base="Aisling Man-at-Arms (Proxy): ?{Test?|Diagnostics / Engineering (12d6),12|Physical Soak DR 18 (10d6),10}",
                        pool_expr="?{Test?|Diagnostics / Engineering (12d6),12|Physical Soak DR 18 (10d6),10}",
                        wild_die=False,
                        overclock=False,
                        include_wounds=False,
                        gm_whisper=False,
                        desc="Level 6 Machine Sprite: Level x2 = 12d6 Engineering/Gunnery/Diagnostics; Chassis Body 10 + Armor 8 = Physical DR 18 (10d6 Soak, immune non-electrical Stun <= 10).",
                    ),
                    "```",
                ]
            )
    return "\n".join(lines) + "\n"


def export_roll20_json(
    char_data: Dict[str, Any],
    char_repo_path: Optional[str] = None,
    indent: int = 2,
) -> str:
    """
    Serialize the compiled character dossier into a formatted Roll20 Genesis JSON string.
    Also writes `<char_id>_roll20.json` and the companion `<char_id>_roll20_macros.md`
    guide to the character's output directory when `char_repo_path` is provided.
    """
    if char_repo_path and os.path.exists(char_repo_path):
        virtual_configs = discover_virtual_builds(char_repo_path)
        if virtual_configs:
            primary_data, virtual_data = build_split_character_dossiers(char_data, virtual_configs[0])
            primary_payload = build_roll20_payload(primary_data, char_repo_path=char_repo_path)
            virtual_payload = build_roll20_payload(virtual_data, char_repo_path=char_repo_path)
            primary_json = json.dumps(primary_payload, indent=indent, ensure_ascii=False)
            virtual_json = json.dumps(virtual_payload, indent=indent, ensure_ascii=False)
            try:
                cid = str((char_data.get("identity") or {}).get("id") or "character").lower()
                p_id = str((primary_data.get("identity") or {}).get("id") or "primary").lower()
                v_id = str((virtual_data.get("identity") or {}).get("id") or "virtual").lower()
                out_dir = os.path.join(char_repo_path, "output")
                roll20_dir = os.path.join(out_dir, "roll20")
                os.makedirs(roll20_dir, exist_ok=True)

                with open(os.path.join(roll20_dir, f"{p_id}_roll20_macros.md"), "w", encoding="utf-8") as f:
                    f.write(generate_roll20_helper_guide(primary_data, primary_payload))
                with open(os.path.join(roll20_dir, f"{p_id}_roll20.json"), "w", encoding="utf-8") as f:
                    f.write(primary_json)

                with open(os.path.join(roll20_dir, f"{v_id}_roll20_macros.md"), "w", encoding="utf-8") as f:
                    f.write(generate_roll20_helper_guide(virtual_data, virtual_payload))
                with open(os.path.join(roll20_dir, f"{v_id}_roll20.json"), "w", encoding="utf-8") as f:
                    f.write(virtual_json)

                from sr6core.publishing.roll20_macros import build_roll20_sync_payload

                def _escape_angle_brackets_in_json(json_text: str) -> str:
                    esc_ab = str.maketrans({"<": "\\u003c", ">": "\\u003e"})
                    return re.sub(r'"(?:\\.|[^"\\])*"', lambda m: m.group(0).translate(esc_ab), json_text)

                p_sync = build_roll20_sync_payload(primary_data, primary_payload)
                v_sync = build_roll20_sync_payload(virtual_data, virtual_payload)
                with open(os.path.join(roll20_dir, f"{p_id}_roll20_sync.json"), "w", encoding="utf-8") as f:
                    f.write(_escape_angle_brackets_in_json(json.dumps(p_sync, indent=indent, ensure_ascii=False)))
                with open(os.path.join(roll20_dir, f"{v_id}_roll20_sync.json"), "w", encoding="utf-8") as f:
                    f.write(_escape_angle_brackets_in_json(json.dumps(v_sync, indent=indent, ensure_ascii=False)))
                bundle_obj = {"characters": [p_sync, v_sync]}
                with open(os.path.join(roll20_dir, "sr6_sync_bundle.json"), "w", encoding="utf-8") as f:
                    f.write(_escape_angle_brackets_in_json(json.dumps(bundle_obj, indent=indent, ensure_ascii=False)))
                def _encode_roll20_chat_json(obj: Any) -> str:
                    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
                    esc = str.maketrans(
                        {
                            "@": "\\u0040",
                            "[": "\\u005b",
                            "]": "\\u005d",
                            "?": "\\u003f",
                            "&": "\\u0026",
                            "<": "\\u003c",
                            ">": "\\u003e",
                        }
                    )
                    return re.sub(r'"(?:\\.|[^"\\])*"', lambda m: m.group(0).translate(esc), raw)

                def _strip_bio_notes(sync_obj: Dict[str, Any]) -> Dict[str, Any]:
                    return {k: v for k, v in sync_obj.items() if k not in ("bio_html", "gmnotes_html")}

                cmd_bundle = {"characters": [_strip_bio_notes(p_sync), _strip_bio_notes(v_sync)]}
                with open(os.path.join(roll20_dir, "sr6_sync_cmd.txt"), "w", encoding="utf-8") as f:
                    f.write("!sr6-sync-json " + _encode_roll20_chat_json(cmd_bundle))

                bio_lines: List[str] = []
                for s in (p_sync, v_sync):
                    if s.get("bio_html"):
                        bio_lines.append(
                            "!sr6-sync-bio "
                            + _encode_roll20_chat_json({"character_name": s["character_name"], "bio_html": s["bio_html"]})
                        )
                    if s.get("gmnotes_html"):
                        bio_lines.append(
                            "!sr6-sync-bio "
                            + _encode_roll20_chat_json({"character_name": s["character_name"], "gmnotes_html": s["gmnotes_html"]})
                        )
                with open(os.path.join(roll20_dir, "sr6_sync_bio_cmd.txt"), "w", encoding="utf-8") as f:
                    f.write("\n".join(bio_lines))

                for stale_path in [
                    os.path.join(roll20_dir, f"{cid}_roll20_macros.md"),
                    os.path.join(roll20_dir, f"{cid}_roll20.json"),
                    os.path.join(out_dir, f"{cid}_roll20_macros.md"),
                    os.path.join(out_dir, f"{cid}_roll20.json"),
                ]:
                    if os.path.isfile(stale_path):
                        try:
                            os.remove(stale_path)
                        except Exception:
                            pass
            except Exception:
                pass
            return primary_json

    payload = build_roll20_payload(char_data, char_repo_path=char_repo_path)
    json_str = json.dumps(payload, indent=indent, ensure_ascii=False)

    if char_repo_path and os.path.exists(char_repo_path):
        try:
            cid = str((char_data.get("identity") or {}).get("id") or "character").lower()
            out_dir = os.path.join(char_repo_path, "output")
            roll20_dir = os.path.join(out_dir, "roll20")
            os.makedirs(roll20_dir, exist_ok=True)

            # 1. Write Roll20 Macros & Effects markdown helper guide
            guide_path = os.path.join(roll20_dir, f"{cid}_roll20_macros.md")
            with open(guide_path, "w", encoding="utf-8") as f:
                f.write(generate_roll20_helper_guide(char_data, payload))

            # 2. Write Roll20 Genesis JSON payload
            json_path = os.path.join(roll20_dir, f"{cid}_roll20.json")
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(json_str)

            # 3. Clean up any legacy loose files from the root of output/
            for legacy_name in [f"{cid}_roll20_macros.md", f"{cid}_roll20.json"]:
                legacy_file = os.path.join(out_dir, legacy_name)
                if os.path.isfile(legacy_file):
                    try:
                        os.remove(legacy_file)
                    except Exception:
                        pass
        except Exception:
            pass

    return json_str


def _parse_npc_weapon_string(raw: str) -> Dict[str, Any]:
    """
    Parse a standard SR6 Bestiary weapon line such as:
    - 'Defiance Super Shock [Firearms, DV 6S(e), SS, AR 10/6/-/-/-]'
    - '[5] Unarmed strike [Close Combat, DV 2S, 8/—/—/—/—]'
    """
    text = raw.strip()
    explicit_pool: Optional[int] = None
    pool_m = re.match(r"^\[(\d+)\]\s*", text)
    if pool_m:
        explicit_pool = int(pool_m.group(1))
        text = text[pool_m.end():].strip()

    bracket_m = re.search(r"\[([^\]]+)\]\s*$", text)
    name = text[: bracket_m.start()].strip() if bracket_m else text
    meta = bracket_m.group(1).strip() if bracket_m else ""

    skill_raw = "Firearms"
    dv = ""
    mode = ""
    ar = ""
    if meta:
        parts = [p.strip() for p in meta.split(",") if p.strip()]
        for idx, part in enumerate(parts):
            low = part.lower()
            if idx == 0 and not low.startswith(("dv ", "ar ")):
                skill_raw = part
            elif low.startswith("dv "):
                dv = part[3:].strip()
            elif low.startswith("ar "):
                ar = part[3:].strip().replace("—", "-")
            elif "/" in part and re.match(r"^[\d\-—/]+$", part):
                ar = part.replace("—", "-")
            elif re.match(r"^(SS|SA|BF|FA)(/(SS|SA|BF|FA))*$", part, re.IGNORECASE):
                mode = part.upper()

    return {
        "name": name or raw.strip(),
        "skill": skill_raw,
        "dv": dv,
        "modes": mode,
        "attack_ratings": ar,
        "pool": explicit_pool,
    }


def _parse_npc_armor_string(raw: str) -> Dict[str, Any]:
    """Parse an armor string like 'Armor vest (+3, Social -1)' or 'Full body armor w/ helmet (+7)'."""
    text = raw.strip()
    rating = 0
    social = 0
    m_rating = re.search(r"\+(\d+)", text)
    if m_rating:
        rating = int(m_rating.group(1))
    m_soc = re.search(r"social\s*([+-]?\d+)", text, re.IGNORECASE)
    if m_soc:
        social = int(m_soc.group(1))
    name = re.sub(r"\s*\([^)]*\)\s*$", "", text).strip() or text
    return {
        "name": name,
        "rating": rating,
        "socialrating": social,
        "isIgnored": False,
        "primary": True,
        "page": "",
        "description": text,
        "accessories": [],
    }


def build_npc_roll20_payload(npc: Any) -> Dict[str, Any]:
    """
    Build a Roll20 Shadowrun Sixth World (`doImport(json)` Genesis-compatible) payload
    directly from an `NPCStatBlock` (or equivalent dict) for Bestiary grunts, Contacts,
    Critters, and Cast of Shadows NPCs.
    """
    data = npc.model_dump() if hasattr(npc, "model_dump") else dict(npc)
    conn = _get_db_connection()

    name = str(data.get("name") or "Unnamed NPC")
    metatype = str(data.get("metatype") or "Human")
    attrs_raw = data.get("attributes") or {}
    aug_attrs = data.get("augmented_attributes") or {}

    attr_map = [
        ("body", "BODY"),
        ("agility", "AGILITY"),
        ("reaction", "REACTION"),
        ("strength", "STRENGTH"),
        ("willpower", "WILLPOWER"),
        ("logic", "LOGIC"),
        ("intuition", "INTUITION"),
        ("charisma", "CHARISMA"),
    ]
    attributes_list: List[Dict[str, Any]] = []
    attr_totals: Dict[str, int] = {}
    for key, r20_id in attr_map:
        base_val = _parse_int(attrs_raw.get(key), 1)
        mod_val = _parse_int(aug_attrs.get(key), base_val)
        attr_totals[key] = mod_val
        attributes_list.append({"id": r20_id, "points": base_val, "modifiedValue": mod_val})

    edge_val = _parse_int(data.get("edge") if data.get("edge") is not None else attrs_raw.get("edge"), 1)
    attributes_list.append({"id": "EDGE", "points": edge_val, "modifiedValue": edge_val})
    attr_totals["edge"] = edge_val

    magic_val = _parse_int(data.get("magic") if data.get("magic") is not None else attrs_raw.get("magic"), 0)
    if magic_val > 0:
        attributes_list.append({"id": "MAGIC", "points": magic_val, "modifiedValue": magic_val})
        attr_totals["magic"] = magic_val

    res_val = _parse_int(data.get("resonance") if data.get("resonance") is not None else attrs_raw.get("resonance"), 0)
    if res_val > 0:
        attributes_list.append({"id": "RESONANCE", "points": res_val, "modifiedValue": res_val})
        attr_totals["resonance"] = res_val

    # Skills + specializations
    raw_skills = data.get("skills") or {}
    raw_specs = data.get("specializations") or {}
    skills_list: List[Dict[str, Any]] = []
    skill_ratings: Dict[str, int] = {}
    for sk_name, sk_rating in raw_skills.items():
        rating_int = _parse_int(sk_rating, 0)
        norm_key = str(sk_name).strip().lower()
        spec_list: List[Dict[str, Any]] = []
        # Extract inline specialization e.g. "Firearms (Pistols +2)"
        inline_spec = re.search(r"\(([^)]+)\)", str(sk_name))
        base_label = re.sub(r"\s*\([^)]*\)", "", str(sk_name)).strip()
        base_norm = base_label.lower()
        if inline_spec:
            raw_sp = inline_spec.group(1).strip()
            is_exp = bool(re.search(r"\+\s*3\b", raw_sp))
            spec_clean = re.sub(r"\s*\+\d+\s*$", "", raw_sp).strip()
            if spec_clean:
                spec_list.append({"name": spec_clean, "expertise": is_exp})
        if sk_name in raw_specs or base_label in raw_specs:
            sp = str(raw_specs.get(sk_name) or raw_specs.get(base_label) or "").strip()
            if sp:
                is_exp = bool(re.search(r"\+\s*3\b", sp))
                sp_clean = re.sub(r"\s*\+\d+\s*$", "", sp).strip()
                if sp_clean and not any(x["name"].lower() == sp_clean.lower() for x in spec_list):
                    spec_list.append({"name": sp_clean, "expertise": is_exp})

        r20_id, display_name, linked_attr = ROLL20_ACTIVE_SKILLS.get(
            base_norm,
            (re.sub(r"[^a-z0-9]+", "_", base_norm).strip("_"), base_label, "agility"),
        )
        skill_ratings[r20_id] = rating_int
        skills_list.append(
            {
                "id": r20_id,
                "name": display_name,
                "rating": rating_int,
                "attribute": f"@{{{linked_attr}}}",
                "specializations": spec_list,
                "influencedBy": [],
                "description": "",
            }
        )

    # Weapons (ranged vs melee)
    ranged_weapons_list: List[Dict[str, Any]] = []
    melee_weapons_list: List[Dict[str, Any]] = []
    for w in data.get("weapons") or []:
        if isinstance(w, str):
            w_dict = _parse_npc_weapon_string(w)
        else:
            w_dict = dict(w)
        w_name = str(w_dict.get("name") or "Weapon")
        w_skill_raw = str(w_dict.get("skill") or "Firearms")
        if any(k in w_name.lower() for k in ("antioch", "grenade launcher", "rocket", "missile", "mortar")):
            w_skill_raw = "Exotic Weapons"
        is_melee = "close" in w_skill_raw.lower() or "unarmed" in w_name.lower() or "blade" in w_skill_raw.lower()
        r20_skill = _normalize_weapon_skill(w_skill_raw, is_melee=is_melee)

        # Optional SQLite enrichment for missing DV/AR/mode
        db_row = _lookup_db_row(conn, "ref_weapons", None, w_name) if conn else None
        dv = str(w_dict.get("dv") or w_dict.get("damage") or (db_row.get("damage") if db_row else "") or "")
        ar = _normalize_attack_rating(
            w_dict.get("attack_ratings") or w_dict.get("ar") or w_dict.get("attackRating") or (db_row.get("attack_rating") if db_row else ""),
            is_melee=is_melee,
        )
        mode = str(w_dict.get("modes") or w_dict.get("mode") or (db_row.get("modes") if db_row else "") or "")
        ammo = str(w_dict.get("ammo") or (db_row.get("ammo") if db_row else "") or "")
        pool = w_dict.get("pool")
        if pool is None:
            pool = skill_ratings.get(r20_skill, 0) + attr_totals.get("agility", 1)

        entry = {
            "name": w_name,
            "skill": r20_skill,
            "pool": _parse_int(pool, 0),
            "damage": dv,
            "attackRating": ar,
            "page": _format_page(db_row.get("source") if db_row else data.get("source_ref") or ""),
            "description": str(w_dict.get("notes") or ""),
            "wifi": [],
            "accessories": [],
        }
        if is_melee:
            melee_weapons_list.append(entry)
        else:
            entry["mode"] = mode
            entry["ammunition"] = ammo
            ranged_weapons_list.append(entry)

    # Armor & Gear
    armors_list: List[Dict[str, Any]] = []
    items_list: List[Dict[str, Any]] = []
    if data.get("armor"):
        armors_list.append(_parse_npc_armor_string(str(data["armor"])))
    for g in data.get("gear") or []:
        g_str = str(g).strip()
        if not g_str:
            continue
        if re.search(r"\(\+\d+", g_str) and any(
            kw in g_str.lower() for kw in ("armor", "vest", "jacket", "coat", "clothes", "helmet", "shield", "suit")
        ):
            armors_list.append(_parse_npc_armor_string(g_str))
        else:
            items_list.append(
                {
                    "name": g_str,
                    "count": 1,
                    "rating": 0,
                    "page": "",
                    "description": "",
                    "accessories": [],
                }
            )

    # Qualities, Augmentations, Spells, Adept Powers, Complex Forms
    qualities_list = [
        {
            "name": str(q),
            "choice": "",
            "positive": True,
            "rating": "",
            "page": "",
            "description": "",
        }
        for q in (data.get("qualities") or [])
    ]
    augmentations_list = [
        {
            "name": str(a),
            "level": 0,
            "quality": "STANDARD",
            "essence": 0.0,
            "page": "",
            "description": "",
            "accessories": [],
        }
        for a in (data.get("augmentations") or [])
    ]
    spells_list = [
        {
            "name": str(s),
            "category": "COMBAT",
            "type": "MANA",
            "range": "LOS",
            "duration": "INSTANTANEOUS",
            "drain": 0,
            "features": [],
            "page": "",
            "description": "",
        }
        for s in (data.get("spells") or [])
    ]
    adept_powers_list = [
        {
            "name": str(p),
            "level": 1,
            "cost": 0.0,
            "activation": "PASSIVE",
            "page": "",
            "description": "",
        }
        for p in (data.get("adept_powers") or [])
    ]
    complex_forms_list = [
        {
            "name": str(cf),
            "duration": "INSTANTANEOUS",
            "fading": 2,
            "page": "",
            "description": "",
        }
        for cf in (data.get("complex_forms") or [])
    ]

    # Compose structured GM notes block (PR, DR, Init, Actions, Move, Alternate Modes, Powers, Bio)
    note_lines: List[str] = []
    meta_bits: List[str] = []
    if data.get("professional_rating") is not None:
        meta_bits.append(f"PR {data['professional_rating']}")
    if data.get("connection") is not None:
        meta_bits.append(f"Connection {data['connection']}")
    if data.get("defense_rating") is not None:
        meta_bits.append(f"DR {data['defense_rating']}")
    if data.get("initiative"):
        meta_bits.append(f"Init {data['initiative']}")
    if data.get("actions"):
        meta_bits.append(f"Actions {data['actions']}")
    if data.get("movement"):
        meta_bits.append(f"Move {data['movement']}")
    if meta_bits:
        note_lines.append(" | ".join(meta_bits))
    if data.get("alternate_modes"):
        for mode_name, mode_vals in data["alternate_modes"].items():
            summary = ", ".join(f"{k}: {v}" for k, v in mode_vals.items())
            note_lines.append(f"{mode_name}: {summary}")
    if data.get("programs"):
        note_lines.append("Programs: " + ", ".join(str(p) for p in data["programs"]))
    if data.get("critter_powers"):
        note_lines.append("Critter Powers: " + ", ".join(str(p) for p in data["critter_powers"]))
    if data.get("bio"):
        note_lines.append(str(data["bio"]))
    if data.get("notes"):
        note_lines.append(str(data["notes"]))
    if data.get("source_ref"):
        note_lines.append(f"Source: {data['source_ref']}")

    if conn is not None:
        conn.close()

    return {
        "name": name,
        "streetName": name,
        "metaType": metatype,
        "age": "",
        "gender": "",
        "size": "",
        "weight": "",
        "karma": 0,
        "freeKarma": 0,
        "nuyen": 0,
        "initiation": 0,
        "submersion": 0,
        "heat": 0,
        "reputation": 0,
        "notes": "\n".join(note_lines),
        "attributes": attributes_list,
        "qualities": qualities_list,
        "skills": skills_list,
        "armors": armors_list,
        "items": items_list,
        "augmentations": augmentations_list,
        "vehicles": [],
        "drones": [],
        "sins": [],
        "lifestyles": [],
        "licenses": [],
        "contacts": [],
        "longRangeWeapons": ranged_weapons_list,
        "closeCombatWeapons": melee_weapons_list,
        "spells": spells_list,
        "rituals": [],
        "adeptPowers": adept_powers_list,
        "metamagic": [],
        "echoes": [],
        "complexForms": complex_forms_list,
        "martialArts": [],
        "matrixItems": [],
    }


def export_npc_roll20_json(npc: Any, indent: int = 2) -> str:
    """Serialize an `NPCStatBlock` into a formatted Roll20 Genesis JSON string."""
    return json.dumps(build_npc_roll20_payload(npc), indent=indent, ensure_ascii=False)


def _roll20_computed_macro(
    base_label: str,
    pool: int,
    desc: str = "",
    *,
    include_wounds: bool = True,
    gm_whisper: bool = False,
) -> str:
    """Build an official Roll20 SR6e `rolls-computed` template macro string."""
    prefix = "/w gm " if gm_whisper else "@{gm_toggle} "
    wound_expr = "+@{wounds_toggle}" if include_wounds else ""
    wound_field = "{{wound=[[@{wounds_toggle}]]}}" if include_wounds else ""
    safe_pool = max(1, int(pool))
    desc_clean = desc.replace("}", ")").replace("{", "(").strip()
    return (
        f"{prefix}&{{template:rolls-computed}}"
        f"{{{{header=@{{character_name}}}}}}"
        f"{{{{base={base_label}}}}}"
        f"{{{{dicepool=[[({safe_pool}{wound_expr}+@{{modifiers_toggle}}+@{{edge_toggle}})]]}}}}"
        f"{{{{dice=[[({safe_pool}{wound_expr}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
        f"{{{{mod=[[@{{modifiers_toggle}}]]}}}}"
        f"{wound_field}"
        f"{{{{edge=[[@{{edge_toggle}}]]}}}}"
        f"{{{{wilddie=[[@{{wild_die}}]]}}}}"
        f"{{{{wilddie_dice=[[1d6@{{explode_toggle}}cs>5cf<1]]}}}}"
        f"{{{{desc={desc_clean}}}}}"
    )


def build_npc_roll20_abilities(npc: Any, *, gm_whisper: bool = False) -> List[Dict[str, Any]]:
    """
    Generate Roll20 Character Abilities (Token Action macros) for an `NPCStatBlock`:
    - Adversaries / Grunts / Critters / Spirits / Drones: Init, Defense, Soak, Perception,
      one `Atk: <Weapon>` macro per weapon, plus Sorcery/Cracking when applicable.
    - Contacts (Fixers, Johnsons, etc.): Negotiation (Influence), Con, plus combat macros
      when the contact has a full statblock.
    """
    data = npc.model_dump() if hasattr(npc, "model_dump") else dict(npc)
    payload = build_npc_roll20_payload(data)

    attr_map = {a["id"]: _parse_int(a.get("modifiedValue", a.get("points")), 1) for a in payload.get("attributes", [])}
    bod = attr_map.get("BODY", 1)
    agi = attr_map.get("AGILITY", 1)
    rea = attr_map.get("REACTION", 1)
    wil = attr_map.get("WILLPOWER", 1)
    log = attr_map.get("LOGIC", 1)
    intu = attr_map.get("INTUITION", 1)
    cha = attr_map.get("CHARISMA", 1)
    mag = attr_map.get("MAGIC", 0)

    skill_map: Dict[str, int] = {}
    spec_map: Dict[str, List[str]] = {}
    for sk in payload.get("skills", []):
        sid = sk.get("id", "")
        skill_map[sid] = _parse_int(sk.get("rating"), 0)
        spec_map[sid] = [sp.get("name", "") for sp in sk.get("specializations", []) if sp.get("name")]

    dr = _parse_int(data.get("defense_rating"), bod)
    entity_kind = str(data.get("entity_kind") or "adversary").lower()
    abilities: List[Dict[str, Any]] = []

    # 1. Social / Contact macros (Negotiation / Influence & Con)
    inf_rating = skill_map.get("influence", 0)
    con_rating = skill_map.get("con", 0)
    is_contact = entity_kind == "contact" or data.get("connection") is not None
    if is_contact or inf_rating > 0:
        has_neg_spec = any("negotiation" in s.lower() for s in spec_map.get("influence", []))
        neg_pool = cha + inf_rating + (2 if has_neg_spec else 0)
        conn_note = f"Connection {data['connection']} | " if data.get("connection") else ""
        spec_note = " (+2 Negotiation spec)" if has_neg_spec else ""
        abilities.append(
            {
                "name": "Negotiation",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Influence (Negotiation)",
                    neg_pool,
                    f"{conn_note}CHA ({cha}) + Influence ({inf_rating}){spec_note}",
                    gm_whisper=gm_whisper,
                ),
            }
        )
    if (is_contact and con_rating > 0) or con_rating >= 3:
        con_pool = cha + con_rating
        abilities.append(
            {
                "name": "Con",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Con",
                    con_pool,
                    f"CHA ({cha}) + Con ({con_rating})",
                    gm_whisper=gm_whisper,
                ),
            }
        )

    # 2. Combat Core: Initiative, Defense, Soak (skip if pure social contact with no combat stats)
    is_vehicle = entity_kind in ("vehicle_drone", "vehicle", "drone")
    if entity_kind == "host":
        hstats = (data.get("alternate_modes") or {}).get("HostStats") or {}
        hr = _parse_int(hstats.get("host_rating"), _parse_int(data.get("professional_rating"), 4))
        atk = _parse_int(hstats.get("attack"), hr)
        slz = _parse_int(hstats.get("sleaze"), hr + 1)
        dp = _parse_int(hstats.get("data_processing"), hr + 2)
        fw = _parse_int(hstats.get("firewall"), hr + 3)
        prefix = "/w gm " if gm_whisper else "@{gm_toggle} "
        abilities.append(
            {
                "name": "Host-Init",
                "istokenaction": True,
                "action": (
                    f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}"
                    f"{{{{base=Host / IC Initiative ({dp * 2} + 4D6)}}}}"
                    f"{{{{dice=[[{dp * 2}+4d6 &{{tracker}}]]}}}}"
                    f"{{{{desc=Host R{hr} | ASDF {atk}/{slz}/{dp}/{fw} | Matrix DR {dp + fw}}}}}"
                ),
            }
        )
        abilities.append(
            {
                "name": "Matrix-Perc",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Host Matrix Perception (R x 2)",
                    hr * 2,
                    f"Host R{hr} | Data Processing {dp} | Firewall {fw}",
                    include_wounds=False,
                    gm_whisper=gm_whisper,
                ),
            }
        )
        for ic in hstats.get("ic") or []:
            ic_obj = ic if isinstance(ic, dict) else {"name": str(ic)}
            ic_name = str(ic_obj.get("name") or "Patrol IC").strip()
            ic_pool = _parse_int(ic_obj.get("dice"), hr * 2)
            ic_ar = _parse_int(ic_obj.get("ar"), atk + slz)
            ic_def = str(ic_obj.get("defense") or "Willpower + Firewall")
            abilities.append(
                {
                    "name": f"IC: {ic_name[:24]}",
                    "istokenaction": True,
                    "action": _roll20_computed_macro(
                        f"IC: {ic_name}",
                        ic_pool,
                        f"AR {ic_ar} | Resisted w/ {ic_def} | {ic_obj.get('notes', '')}".strip(" |"),
                        include_wounds=False,
                        gm_whisper=gm_whisper,
                    ),
                }
            )
        return abilities

    if entity_kind == "sprite":
        smeta = (data.get("alternate_modes") or {}).get("SpriteMeta") or {}
        lvl = _parse_int(smeta.get("level"), _parse_int(data.get("resonance"), 4))
        dp = _parse_int(smeta.get("data_processing"), lvl + 2)
        fw = _parse_int(smeta.get("firewall"), lvl + 1)
        prefix = "/w gm " if gm_whisper else "@{gm_toggle} "
        abilities.append(
            {
                "name": "Init",
                "istokenaction": True,
                "action": (
                    f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}"
                    f"{{{{base=Sprite Initiative ({lvl * 2 + 2} + 4D6)}}}}"
                    f"{{{{dice=[[{lvl * 2 + 2}+4d6 &{{tracker}}]]}}}}"
                    f"{{{{desc=Level {lvl} {smeta.get('sprite_type', 'Sprite')} | Matrix DR {dp + fw}}}}}"
                ),
            }
        )
        for sk_name in smeta.get("skills") or ["Electronics", "Cracking"]:
            abilities.append(
                {
                    "name": str(sk_name)[:24],
                    "istokenaction": True,
                    "action": _roll20_computed_macro(
                        f"Sprite {sk_name} (L x 2)",
                        lvl * 2,
                        f"Level {lvl} | Matrix DR {dp + fw}",
                        include_wounds=False,
                        gm_whisper=gm_whisper,
                    ),
                }
            )
        return abilities

    has_combat_stats = bool(payload.get("longRangeWeapons") or payload.get("closeCombatWeapons") or not is_contact)
    if is_vehicle:
        vstats = _extract_vehicle_stats(data, eff_rea=rea)
        pilot_r = _parse_int(vstats.get("pilot"), max(1, rea))
        sensor_r = _parse_int(vstats.get("sensor"), pilot_r)
        armor_r = _parse_int(vstats.get("armor"), 0)
        man_r = _parse_int(vstats.get("maneuvering"), 0)
        eva_r = _parse_int(vstats.get("evasion"), 0)
        tgt_r = _parse_int(vstats.get("targeting"), 0)
        auto_man = pilot_r + man_r
        auto_eva = pilot_r + eva_r
        auto_tgt = sensor_r + tgt_r
        prefix = "/w gm " if gm_whisper else "@{gm_toggle} "

        abilities.append(
            {
                "name": "Init",
                "istokenaction": True,
                "action": (
                    f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}"
                    f"{{{{base=Vehicle Initiative}}}}"
                    f"{{{{dice=[[?{{Control Mode|Autonomous (Pilot {pilot_r*2}+4D6),{pilot_r*2}+4d6|Remote Control (Rigger REA+INT+1D6),8+1d6|Jumped-In Hot VR (Rigger INT+DP+4D6),11+4d6}} &{{tracker}}]]}}}}"
                    f"{{{{desc=Autopilot Base: {pilot_r*2}+4D6 | Body: {bod} | Armor: {armor_r} | DR: {dr}}}}}"
                ),
            }
        )
        man_q = f"?{{Control Mode|Autonomous (Pilot {pilot_r} + Maneuvering {man_r} = {auto_man}),{auto_man}|Made Rigger PR1 (9),9|Security Rigger PR3 (12),12|HTR Rigger PR6 (16),16}}"
        abilities.append(
            {
                "name": "Maneuver",
                "istokenaction": True,
                "action": (
                    f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}"
                    f"{{{{base=Pilot / Maneuver}}}}"
                    f"{{{{dicepool=[[{man_q}+@{{modifiers_toggle}}+@{{edge_toggle}}]]}}}}"
                    f"{{{{dice=[[({man_q}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                    f"{{{{desc=Handling: {vstats.get('handling','3')} | Accel: {vstats.get('acceleration','15')} | Top Speed: {vstats.get('top_speed','120')}}}}}"
                ),
            }
        )
        eva_q = f"?{{Control Mode|Autonomous (Pilot {pilot_r} + Evasion {eva_r} = {auto_eva}),{auto_eva}|Made Rigger PR1 (8),8|Security Rigger PR3 (10),10|HTR Rigger PR6 (14),14}}"
        abilities.append(
            {
                "name": "Defense",
                "istokenaction": True,
                "action": (
                    f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}"
                    f"{{{{base=Vehicle Defense / Evasion}}}}"
                    f"{{{{dicepool=[[{eva_q}+@{{modifiers_toggle}}+@{{edge_toggle}}]]}}}}"
                    f"{{{{dice=[[({eva_q}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                    f"{{{{desc=Defense Rating: {dr} | Body: {bod} | Armor: {armor_r}}}}}"
                ),
            }
        )
        abilities.append(
            {
                "name": "Soak",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Vehicle Damage Resistance (BOD + Armor)",
                    bod + armor_r,
                    f"Body ({bod}) + Armor ({armor_r}) | DR: {dr}",
                    include_wounds=False,
                    gm_whisper=gm_whisper,
                ),
            }
        )
        all_weapons = [*payload.get("longRangeWeapons", []), *payload.get("closeCombatWeapons", [])]
        for w in all_weapons:
            wname = str(w.get("name") or "Weapon").strip()
            dv = w.get("damage") or "-"
            ar = w.get("attackRating") or "-"
            mode = f" | Mode: {w['mode']}" if w.get("mode") else ""
            w_pool = _parse_int(w.get("pool"), 0)
            eff_auto_tgt = w_pool if w_pool > 0 and tgt_r == 0 else auto_tgt
            tgt_q = f"?{{Control Mode|Autonomous ({eff_auto_tgt}),{eff_auto_tgt}|Made Rigger PR1 (8),8|Security Rigger PR3 (11),11|HTR Rigger PR6 (15),15}}"
            abilities.append(
                {
                    "name": f"Atk: {wname[:26].strip()}",
                    "istokenaction": True,
                    "action": (
                        f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}"
                        f"{{{{base={wname}}}}}"
                        f"{{{{dicepool=[[{tgt_q}+@{{modifiers_toggle}}+@{{edge_toggle}}]]}}}}"
                        f"{{{{dice=[[({tgt_q}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                        f"{{{{desc=DV: {dv}{mode} | AR: {ar}}}}}"
                    ),
                }
            )
        return abilities

    if has_combat_stats:
        init_str = str(data.get("initiative") or f"{rea + intu} + 1D6")
        m_init = re.match(r"^\s*(\d+)\s*(?:\+|/)\s*(\d+)", init_str)
        init_base = int(m_init.group(1)) if m_init else (rea + intu)
        init_dice = int(m_init.group(2)) if m_init else 1
        prefix = "/w gm " if gm_whisper else "@{gm_toggle} "
        abilities.append(
            {
                "name": "Init",
                "istokenaction": True,
                "action": f"{prefix}&{{template:rolls-computed}}{{{{header=@{{character_name}}}}}}{{{{base=Initiative ({init_base} + {init_dice}D6)}}}}{{{{dice=[[{init_base}+{init_dice}d6 &{{tracker}}]]}}}}{{{{desc=Actions: {data.get('actions') or f'A1,I{1 + init_dice}'} | DR: {dr}}}}}",
            }
        )
        abilities.append(
            {
                "name": "Defense",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Defense (REA + INT)",
                    rea + intu,
                    f"Defense Rating: {dr} | REA ({rea}) + INT ({intu})",
                    gm_whisper=gm_whisper,
                ),
            }
        )
        soak_desc = f"Body ({bod}) | Defense Rating: {dr}"
        powers_list = [str(p) for p in (data.get("powers") or data.get("critter_powers") or [])]
        for p_str in powers_list:
            m_ha = re.search(r"Hardened Armor(?:\s*\([^)]*\))?\s+(\d+)", p_str, re.IGNORECASE)
            if m_ha:
                ha_val = int(m_ha.group(1))
                soak_desc += f" | Hardened Armor {ha_val} ({(ha_val + 1) // 2} auto-hits)"
                break
        if any(p_str.strip().lower().startswith("regeneration") for p_str in powers_list):
            soak_desc += " | Regeneration"
        abilities.append(
            {
                "name": "Soak",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Damage Resistance (BOD)",
                    bod,
                    soak_desc,
                    include_wounds=False,
                    gm_whisper=gm_whisper,
                ),
            }
        )

    # 3. Perception (if present)
    perc_rating = skill_map.get("perception", 0)
    if perc_rating > 0:
        abilities.append(
            {
                "name": "Perception",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Perception (INT + Perception)",
                    intu + perc_rating,
                    f"INT ({intu}) + Perception ({perc_rating})",
                    gm_whisper=gm_whisper,
                ),
            }
        )

    # 4. One Token Action macro per Weapon (Ranged + Melee)
    all_weapons = [*payload.get("longRangeWeapons", []), *payload.get("closeCombatWeapons", [])]
    seen_w_names: Dict[str, int] = {}
    for w in all_weapons:
        wname = str(w.get("name") or "Weapon").strip()
        short_name = wname[:28].strip()
        seen_w_names[short_name] = seen_w_names.get(short_name, 0) + 1
        label = f"Atk: {short_name}" if seen_w_names[short_name] == 1 else f"Atk: {short_name} #{seen_w_names[short_name]}"
        pool = _parse_int(w.get("pool"), agi + skill_map.get(w.get("skill", "firearms"), 0))
        dv = w.get("damage") or "-"
        ar = w.get("attackRating") or "-"
        mode = f" | Mode: {w['mode']}" if w.get("mode") else ""
        abilities.append(
            {
                "name": label,
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    wname,
                    pool,
                    f"DV: {dv}{mode} | AR: {ar}",
                    gm_whisper=gm_whisper,
                ),
            }
        )

    # 5. Magic / Matrix quick macros if applicable
    if mag > 0 and skill_map.get("sorcery", 0) > 0:
        abilities.append(
            {
                "name": "Spellcasting",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Sorcery (MAG + Sorcery)",
                    mag + skill_map["sorcery"],
                    f"MAG ({mag}) + Sorcery ({skill_map['sorcery']})",
                    gm_whisper=gm_whisper,
                ),
            }
        )
    if skill_map.get("cracking", 0) > 0:
        abilities.append(
            {
                "name": "Cracking",
                "istokenaction": True,
                "action": _roll20_computed_macro(
                    "Cracking (LOG + Cracking)",
                    log + skill_map["cracking"],
                    f"LOG ({log}) + Cracking ({skill_map['cracking']})",
                    gm_whisper=gm_whisper,
                ),
            }
        )

    return abilities


_SPELL_DB_CACHE: Optional[Dict[str, Dict[str, str]]] = None

_SPELL_NAME_ALIASES: Dict[str, str] = {
    "stun bolt": "stunbolt",
    "flame strike": "flamestrike",
    "chaotic world": "chaos",
    "burst": "blast",
}

# Curated, bleed-free SR6 spell mechanical summaries (CRB + Street Wyrd)
_SR6_SPELL_SUMMARIES: Dict[str, str] = {
    "acid stream": "Indirect Combat (Acid, single target). Target resists with Body + Armor; deals Acid damage (half Magic rounded up + net hits) and inflicts Corroded status.",
    "agony": "Illusion (Single-Sense). Opposed Sorcery + Magic vs. Willpower + Logic; each net hit acts as an additional box of damage on both Condition Monitors for wound penalties only.",
    "analyze magic": "Detection. Treats subject as assensing a magical object, focus, spell, or aura; net hits reveal Force, tradition, and function.",
    "analyze truth": "Detection. Opposed vs. target's Willpower + Intuition; subject senses whether the target believes their own statements to be true.",
    "animal sense": "Detection. Subject perceives through the senses of a willing or targeted animal within range.",
    "animate plastic": "Manipulation. Animates an unliving plastic object (up to Magic x 50 kg), allowing it to move and act under the caster's direction.",
    "animate wood": "Manipulation. Animates an unliving wooden object (up to Magic x 50 kg), allowing it to move and act under the caster's direction.",
    "antidote": "Health. Sorcery + Magic test; each hit reduces the Power/virulence of a toxin currently affecting the target by 1.",
    "armor": "Manipulation. Adds net hits from Sorcery + Magic to the target's Defense Rating (visible shimmering field).",
    "blast": "Indirect Combat (Area, Stun). Area blast of concussive kinetic force; targets resist with Body + Armor, taking Stun damage equal to half Magic (rounded up) + net hits.",
    "chaos": "Illusion (Multi-Sense, Physical). Opposed vs. Willpower + Logic (or Object Resistance); net hits apply as a dice pool penalty to all target actions (affects sensors too).",
    "clairaudience": "Detection. Subject hears distant sounds from a chosen point within range (can shift point as a Minor Action).",
    "clairvoyance": "Detection. Subject sees distant scenes from a chosen point within range (can shift point as a Minor Action).",
    "cleansing heal": "Health. Works like Heal (Sorcery + Magic [5 - Essence], heals 1 box per net hit) and also purges a toxin or disease.",
    "clout": "Indirect Combat (Single target, Stun). Focused kinetic punch; target resists with Body + Armor, taking Stun damage equal to half Magic (rounded up) + net hits.",
    "combat sense": "Detection. Adds net hits from Sorcery + Magic to the subject's Defense dice pool and Perception against surprise.",
    "confusion": "Illusion (Multi-Sense, Mana). Opposed vs. Willpower + Logic; net hits apply as a dice pool penalty to all target actions.",
    "control actions": "Manipulation. Opposed Sorcery + Magic vs. Willpower + Logic; caster controls the target's physical actions while the target remains aware.",
    "cooling heal": "Health. Works like Heal (Sorcery + Magic [5 - Essence]) and also extinguishes flames / relieves heat or Burning status.",
    "darkness": "Manipulation (Area). Fills area with opaque darkness; imposes dice pool penalties equal to net hits on sight-based tests.",
    "death replay": "Detection. Subject experiences the final moments (up to net hits x 1 minute) of a corpse's life.",
    "decrease attribute": "Health. Opposed Sorcery + Magic vs. Willpower + targeted Attribute; lowers chosen attribute by net hits (min 1).",
    "detect enemies": "Detection. Subject senses any beings within range (Magic x net hits meters) who harbor hostile intentions toward them.",
    "detect life": "Detection. Subject senses all living beings within range (Magic x net hits meters), pinpointing general direction and count.",
    "detect magic": "Detection. Subject senses active spells, foci, spirits, wards, and awakened auras within range.",
    "dream": "Illusion. Sends a vivid dream or sensory message to a sleeping target.",
    "evil eye": "Illusion. Opposed vs. Willpower + Logic; unnerves the target and inflicts dice pool penalties / misfortune while sustained.",
    "fashion": "Manipulation. Permanently alters the style, cut, and color of worn clothing or armor (does not change armor stats).",
    "fireball": "Indirect Combat (Area, Fire). Blazing explosion; targets resist with Body + Armor, taking Physical Fire damage (half Magic rounded up + net hits) and risk Burning status.",
    "flamestrike": "Indirect Combat (Single target, Fire). Column of fire; target resists with Body + Armor, taking Physical Fire damage (half Magic rounded up + net hits) and risk Burning status.",
    "heal": "Health. Sorcery + Magic (Threshold 5 - target's Essence); each net hit heals 1 box of Physical or Stun damage (once per set of injuries).",
    "ice spear": "Indirect Combat (Single target, Cold). Lance of jagged ice; target resists with Body + Armor, taking Physical Cold damage (half Magic rounded up + net hits) and risk Chilled status.",
    "ice storm": "Indirect Combat (Area, Cold). Blizzard blast; targets resist with Body + Armor, taking Physical Cold damage (half Magic rounded up + net hits) and risk Chilled status.",
    "improved invisibility": "Illusion (Physical). Target becomes invisible to living eyes and cameras/sensors; observers resist with Intuition + Logic (or Object Resistance) vs. caster's hits.",
    "increase attribute": "Health. Sorcery + Magic (Threshold = target's current attribute); each net hit raises the chosen attribute by +1 (up to +4 augmented limit).",
    "increase reflexes": "Health. Sorcery + Magic; each net hit adds +1 to Initiative Score and +1 Initiative Die (up to +4 dice, max 5D6 total).",
    "invisibility": "Illusion (Mana). Target becomes invisible to living observers (not cameras/sensors); observers resist with Intuition + Logic vs. caster's hits.",
    "levitate": "Manipulation. Lifts and moves a target/object (up to net hits x 50 kg) at Magic meters per combat round; unwilling targets resist with Strength + Reaction.",
    "lightning ball": "Indirect Combat (Area, Electricity). Sphere of lightning; targets resist with Body + Armor, taking Physical Electrical damage (half Magic rounded up + net hits) and Zapped status.",
    "lightning bolt": "Indirect Combat (Single target, Electricity). Bolt of electricity; target resists with Body + Armor, taking Physical Electrical damage (half Magic rounded up + net hits) and Zapped status.",
    "mana barrier": "Manipulation (Area). Creates an astral/mana barrier with Structure and Armor equal to net hits; blocks spells, spirits, and astral forms.",
    "manaball": "Direct Combat (Area, Mana). Targets resist with Willpower; deals Physical damage equal to net hits directly to all living targets in the area.",
    "manabolt": "Direct Combat (Single target, Mana). Target resists with Willpower; deals Physical damage equal to net hits directly to a living target.",
    "manascape": "Illusion (Multi-Sense, Mana, Area). Alters the perceived environment for living minds in the area; observers resist with Willpower + Logic.",
    "mind probe": "Detection. Opposed Sorcery + Magic vs. Willpower + Logic; reads surface thoughts (1 net hit) up to deep secrets/memories (3+ net hits).",
    "mystic armor": "Manipulation. Adds net hits from Sorcery + Magic to the target's Defense Rating (invisible mana field; stacks with worn armor).",
    "nutrition": "Health. Sustains the target with magical nourishment, fulfilling daily food and water needs.",
    "overclock": "Manipulation. Boosts a targeted electronic device's Matrix Data Processing / Initiative by net hits while sustained.",
    "phantasm": "Illusion (Multi-Sense, Mana, Area). Projects an illusory image/sound/smell to living minds in the area; observers resist with Willpower + Logic.",
    "physical barrier": "Manipulation (Area). Creates a translucent physical force wall/dome with Structure and Armor equal to net hits; blocks physical attacks and movement.",
    "powerbolt": "Direct Combat (Single target, Physical). Target resists with Body; deals Physical damage equal to net hits (affects living and non-living targets).",
    "resist pain": "Health. Target ignores wound modifiers equal to net hits from Sorcery + Magic while sustained.",
    "rosebush": "Manipulation (Area). Causes thorny vines/briars to erupt across the area, creating difficult terrain and inflicting Physical damage to those moving through.",
    "sending": "Detection. Sends a short mental message to a known target within range.",
    "sensor sneak": "Illusion (Physical). Conceals the target from electronic sensors, cameras, and radar; sensors resist with Device Rating x 2.",
    "shape stone": "Manipulation. Reshapes stone or concrete within the area (volume based on Magic and net hits).",
    "shape wood": "Manipulation. Reshapes wood within the area (volume based on Magic and net hits).",
    "stabilize": "Health. Sorcery + Magic (Threshold = Overflow boxes taken); stabilizes a dying character so they stop taking Overflow damage.",
    "stunball": "Direct Combat (Area, Mana, Stun). Targets resist with Willpower; deals Stun damage equal to net hits to all living targets in the area.",
    "stunbolt": "Direct Combat (Single target, Mana, Stun). Target resists with Willpower; deals Stun damage equal to net hits to a living target.",
    "trid phantasm": "Illusion (Multi-Sense, Physical, Area). Projects an illusory image/sound/smell visible to both living eyes and cameras/sensors; resisted with Willpower + Logic.",
    "warming heal": "Health. Works like Heal (Sorcery + Magic [5 - Essence]) and also relieves hypothermia / Chilled status.",
}


def _clean_spell_list(raw_spells: List[Any]) -> List[str]:
    """Clean raw spell strings: strip leaked Initiation headers, expand parenthetical lists, drop prose notes."""
    out: List[str] = []
    for raw in raw_spells or []:
        s = str(raw or "").strip()
        if not s:
            continue
        s = re.sub(r"\s*\bInitiat(?:ion|e)\s+(?:Grade|Level)\s*:.*$", "", s, flags=re.IGNORECASE).strip()
        if len(s) > 48 and " " in s and not s.startswith("("):
            continue
        if s.lower().startswith("the ") and s.endswith("."):
            continue
        if s.startswith("(") and s.endswith(")") and "," in s:
            for part in s[1:-1].split(","):
                p = part.strip()
                if p:
                    out.append(p)
        elif s:
            out.append(s)
    return out


def _load_spell_db_cache() -> Dict[str, Dict[str, str]]:
    """Load and cache all SR6 spells (mechanics from ref_spells + descriptions from rules) from ~/.sr6/rules_index.db."""
    global _SPELL_DB_CACHE
    if _SPELL_DB_CACHE is not None:
        return _SPELL_DB_CACHE

    cache: Dict[str, Dict[str, str]] = {}
    db_path = Path.home() / ".sr6" / "rules_index.db"
    if not db_path.exists():
        _SPELL_DB_CACHE = cache
        return cache

    cat_map = {
        "COMBAT": "Combat",
        "DETECTION": "Detection",
        "HEALTH": "Health",
        "ILLUSION": "Illusion",
        "MANIPULATION": "Manipulation",
    }
    range_map = {
        "LINE_OF_SIGHT": "LOS",
        "LINE_OF_SIGHT_AREA": "LOS (A)",
        "TOUCH": "T",
        "SELF": "Special",
        "SPECIAL": "Special",
    }
    dur_map = {
        "INSTANTANEOUS": "Instant",
        "INSTANT": "Instant",
        "SUSTAINED": "Sustained",
        "PERMANENT": "Permanent",
        "LIMITED": "Limited",
        "SPECIAL": "Special",
    }

    try:
        conn = sqlite3.connect(str(db_path))
        rules_desc: Dict[str, Tuple[str, str]] = {}
        for topic, content in conn.execute(
            "SELECT topic, content FROM rules "
            "WHERE lower(chapter) LIKE '%spell%' OR lower(chapter) IN ('combat','detection','health','illusion','manipulation') "
            "ORDER BY authority_level DESC"
        ):
            tkey = str(topic or "").strip().lower()
            if not tkey or tkey in rules_desc:
                continue
            body = re.sub(r"^---.*?---\s*", "", str(content or ""), flags=re.DOTALL).strip()
            m_tag = re.search(r"\(([^)\n]{3,40})\)", body[:160])
            tag_hint = m_tag.group(1).strip() if m_tag else ""
            lines = []
            for ln in body.splitlines():
                ls = ln.strip()
                if not ls or ls.startswith("#") or ls.startswith(">"):
                    continue
                if re.match(r"^\(?((?:Direct|Indirect)\s+Combat|Single-Sense|Multi-Sense|Area|Elemental)", ls, re.IGNORECASE) and len(ls) < 45:
                    continue
                if re.match(r"^\**(?:Type|Range|Duration|Drain|Damage)\**[:\s]", ls, re.IGNORECASE):
                    continue
                lines.append(ls)
            desc = " ".join(lines)
            desc = re.sub(r"([a-z])-\s+([a-z])", r"\1\2", desc)
            desc = re.sub(r"\s+", " ", desc).strip()
            if len(desc) > 420:
                cut = desc[:420].rsplit(".", 1)[0]
                desc = (cut + ".") if len(cut) > 120 else (desc[:417].rstrip() + "...")
            rules_desc[tkey] = (tag_hint, desc)

        for name, cat, drain, rng, dur, raw_xml in conn.execute(
            "SELECT name, category, drain, range, duration, raw_xml FROM ref_spells"
        ):
            nkey = str(name or "").strip().lower()
            xml_s = str(raw_xml or "")
            m_cat = re.search(r'\bcat="([^"]+)"', xml_s)
            m_type = re.search(r'\btype="([^"]+)"', xml_s)
            m_rng = re.search(r'\brange="([^"]+)"', xml_s)
            m_dur = re.search(r'\bdur="([^"]+)"', xml_s)
            m_drn = re.search(r'\bdrain="([^"]+)"', xml_s)
            m_dmg = re.search(r'\bdamage="([^"]+)"', xml_s)

            cat_val = cat_map.get((m_cat.group(1) if m_cat else str(cat or "")).upper(), "Manipulation")
            type_val = "M" if (m_type and m_type.group(1).upper() == "MANA") else "P"
            rng_val = range_map.get((m_rng.group(1) if m_rng else str(rng or "")).upper(), "LOS")
            dur_val = dur_map.get((m_dur.group(1) if m_dur else str(dur or "")).upper(), "Instant")
            drain_raw = m_drn.group(1) if m_drn else str(drain or "4")
            m_dnum = re.search(r"\d+", drain_raw)
            drain_val = m_dnum.group(0) if m_dnum else "4"

            tag_hint, desc = rules_desc.get(nkey, ("", ""))
            low_hint = f"{tag_hint} {xml_s} {desc[:120]}".lower()
            effect_type = ""
            if "direct combat" in low_hint or 'ref="direct"' in low_hint:
                effect_type = "Direct Combat, Area" if rng_val == "LOS (A)" else "Direct Combat"
            elif "indirect combat" in low_hint or 'ref="indirect"' in low_hint:
                effect_type = "Indirect Combat, Area" if rng_val == "LOS (A)" else "Indirect Combat"
            elif "multi-sense" in low_hint:
                effect_type = "Multi-Sense"
            elif "single-sense" in low_hint:
                effect_type = "Single-Sense"

            damage_val = ""
            if cat_val == "Combat":
                if m_dmg and "STUN" in m_dmg.group(1).upper():
                    damage_val = "Stun"
                elif "stun" in nkey or "clout" in nkey or "stun damage" in low_hint:
                    damage_val = "Stun"
                else:
                    damage_val = "Physical"

            curated_desc = _SR6_SPELL_SUMMARIES.get(nkey)
            clean_desc = curated_desc or f"{cat_val} spell (Type {type_val}, Range {rng_val}, Duration {dur_val}, Drain {drain_val})."
            cache[nkey] = {
                "category": cat_val,
                "type": type_val,
                "range": rng_val,
                "duration": dur_val,
                "drain": drain_val,
                "effect_type": effect_type,
                "damage": damage_val,
                "notes": clean_desc,
            }
        conn.close()
    except Exception:
        pass

    _SPELL_DB_CACHE = cache
    return cache


def _resolve_spell_detail(spell_display_name: str) -> Dict[str, str]:
    """Resolve a spell's Drain, Category, Type, Range, Duration, Damage, and Description from ~/.sr6/rules_index.db."""
    cache = _load_spell_db_cache()
    base = re.sub(r"\s*\([^)]*\)\s*$", "", spell_display_name).strip().lower()
    lookup_key = _SPELL_NAME_ALIASES.get(base, base)
    info = cache.get(lookup_key)
    if info is None:
        first_word = lookup_key.split()[0] if lookup_key else ""
        for k, v in cache.items():
            if k.startswith(lookup_key) or (first_word and len(first_word) >= 5 and k.startswith(first_word)):
                info = v
                break
    if info is None:
        info = {
            "category": "Manipulation",
            "type": "M",
            "range": "LOS",
            "duration": "Instant",
            "drain": "4",
            "effect_type": "",
            "damage": "",
            "notes": _SR6_SPELL_SUMMARIES.get(lookup_key) or f"SR6 spell: {spell_display_name}.",
        }
    elif lookup_key in _SR6_SPELL_SUMMARIES:
        info = {**info, "notes": _SR6_SPELL_SUMMARIES[lookup_key]}
    return {"name": spell_display_name, **info}


_CANONICAL_SR6_IC_DEFENSE: Dict[str, Tuple[str, str, str]] = {
    "acid": ("Willpower", "Firewall", "Reduces target Firewall by 1 per net hit (else Matrix damage)."),
    "binder": ("Willpower", "Firewall", "Reduces target Data Processing by 1 per net hit (else Matrix damage)."),
    "black": ("Willpower", "Firewall", "Link-locks target and deals Physical biofeedback + Matrix damage."),
    "blaster": ("Willpower", "Firewall", "Link-locks target and deals Stun biofeedback + Matrix damage."),
    "crash": ("Intuition", "Firewall", "Crashes 1 running program on the target per net hit."),
    "jammer": ("Willpower", "Firewall", "Reduces target Attack by 1 per net hit (else Matrix damage)."),
    "killer": ("Willpower", "Firewall", "Deals net hits in Matrix damage."),
    "marker": ("Willpower", "Firewall", "Reduces target Sleaze by 1 per net hit (else Matrix damage)."),
    "patrol": ("Logic", "Sleaze", "Scans the Host via Matrix Perception and shares Overwatch alerts."),
    "probe": ("Willpower", "Firewall", "Gains +1 Overwatch / mark advantage for subsequent Host IC attacks."),
    "scramble": ("Willpower", "Firewall", "Forces reboot on 3+ net hits or if target has Admin access."),
    "sparky": ("Willpower", "Firewall", "Deals Stun biofeedback + Matrix damage (no link-lock)."),
    "tar baby": ("Logic", "Firewall", "Link-locks target on 1+ net hits."),
    "track": ("Willpower", "Sleaze", "Traces physical location of target on 2+ net hits."),
}


def _extract_vehicle_stats(data: Dict[str, Any], eff_rea: int = 1) -> Dict[str, Any]:
    """Merge `alternate_modes['VehicleStats']` with any autosofts listed in `programs` or `gear`."""
    vstats = dict((data.get("alternate_modes") or {}).get("VehicleStats") or {})
    soft_blob = " ; ".join([*(str(p) for p in (data.get("programs") or [])), *(str(g) for g in (data.get("gear") or []))])
    soft_patterns = {
        "clearsight": r"\bclearsight\s*(\d+)",
        "electronicwarfare": r"\belectronic\s*warfare\s*(\d+)",
        "evasion": r"\bevasion\s*(\d+)",
        "maneuvering": r"\bmaneuvering\s*(\d+)",
        "stealth": r"\bstealth\s*(\d+)",
    }
    for key, pat in soft_patterns.items():
        if _parse_int(vstats.get(key), 0) <= 0:
            m = re.search(pat, soft_blob, re.IGNORECASE)
            if m:
                vstats[key] = m.group(1)

    tgt_specs = [
        (m.group(1).strip(), int(m.group(2)))
        for m in re.finditer(r"\btargeting\s*\(([^)]+)\)\s*(\d+)", soft_blob, re.IGNORECASE)
    ]
    if tgt_specs:
        vstats["_targeting_specs"] = tgt_specs
        if _parse_int(vstats.get("targeting"), 0) <= 0:
            vstats["targeting"] = str(tgt_specs[0][1])
    elif _parse_int(vstats.get("targeting"), 0) <= 0:
        m_t = re.search(r"\btargeting\s*(\d+)", soft_blob, re.IGNORECASE)
        if m_t:
            vstats["targeting"] = m_t.group(1)

    vstats.setdefault("pilot", str(max(1, eff_rea)))
    vstats.setdefault("sensor", str(vstats["pilot"]))
    return vstats


def build_npc_grunt_overrides(npc: Any) -> Dict[str, Any]:
    """
    Build the exact upstream `Shadowrun6thEdition.html` (`<div class="npc">`) Direct-Attribute
    dictionary across all 6 non-PC `sheet_type` modes (`grunt`, `vehicle`, `spirit`, `host`,
    `sprite`, `gm_helper`), including sheetworker-proof modifiers and native NPC sections.
    """
    data = npc.model_dump() if hasattr(npc, "model_dump") else dict(npc)
    attrs = data.get("attributes") or {}
    aug = data.get("augmented_attributes") or {}
    eff_body = _parse_int(aug.get("body", attrs.get("body")), 1)
    eff_rea = _parse_int(aug.get("reaction", attrs.get("reaction")), 1)
    eff_int = _parse_int(aug.get("intuition", attrs.get("intuition")), 1)
    eff_wil = _parse_int(aug.get("willpower", attrs.get("willpower")), 1)
    eff_log = _parse_int(aug.get("logic", attrs.get("logic")), 1)
    eff_cha = _parse_int(aug.get("charisma", attrs.get("charisma")), 1)

    kind = str(data.get("entity_kind") or "adversary").lower()
    if kind in ("vehicle_drone", "vehicle", "drone"):
        sheet_type = "vehicle"
    elif kind == "spirit":
        sheet_type = "spirit"
    elif kind == "host":
        sheet_type = "host"
    elif kind == "sprite":
        sheet_type = "sprite"
    elif kind == "gm_helper":
        sheet_type = "gm_helper"
    else:
        sheet_type = "grunt"

    # Native Matrix Host sheet (`sheet_type: "host"`, `Shadowrun6thEdition.html` L4171, L5322, L9554)
    if sheet_type == "host":
        hstats = dict((data.get("alternate_modes") or {}).get("HostStats") or {})
        hr = _parse_int(hstats.get("host_rating"), _parse_int(data.get("professional_rating"), 4))
        atk = _parse_int(hstats.get("attack"), hr)
        slz = _parse_int(hstats.get("sleaze"), hr + 1)
        dp = _parse_int(hstats.get("data_processing"), hr + 2)
        fw = _parse_int(hstats.get("firewall"), hr + 3)
        m_cm = 8 + math.ceil(hr / 2)
        ic_rows: List[Dict[str, str]] = []
        for idx_ic, raw_ic in enumerate(hstats.get("ic") or []):
            ic_obj = raw_ic if isinstance(raw_ic, dict) else {"name": str(raw_ic)}
            ic_name = str(ic_obj.get("name") or "Patrol IC").strip()
            base_ic_key = re.sub(r"\s+ic\s*$", "", ic_name.lower()).strip()
            def_attr, def_mat, def_note = _CANONICAL_SR6_IC_DEFENSE.get(
                base_ic_key, ("Willpower", "Firewall", "")
            )
            attr_1 = str(ic_obj.get("attribute") or def_attr)
            attr_2 = str(ic_obj.get("matrix") or def_mat)
            ic_rows.append(
                {
                    "name": ic_name,
                    "dice": str(_parse_int(ic_obj.get("dice"), hr * 2)),
                    "ar": str(_parse_int(ic_obj.get("ar"), atk + slz)),
                    "cm": str(_parse_int(ic_obj.get("cm"), m_cm)),
                    "init": str(_parse_int(ic_obj.get("init"), dp * 2)),
                    "initdice": str(_parse_int(ic_obj.get("initdice"), 4)),
                    "attribute": attr_1,
                    "matrix": attr_2,
                    "defense": "None" if (attr_1 == "None" and attr_2 == "None") else f"{attr_1} + {attr_2}",
                    "notes": str(ic_obj.get("notes") or def_note),
                    "powered_on_IC": "1" if ic_obj.get("powered_on", idx_ic == 0 or "patrol" in ic_name.lower()) else "0",
                }
            )
        note_parts_h = [str(x) for x in (data.get("bio"), data.get("notes")) if x]
        if data.get("source_ref"):
            note_parts_h.append(f"Source: {data['source_ref']}")
        return {
            "sheet_type": "host",
            "stats_toggle": "0",
            "host_rating": str(hr),
            "attack": str(atk),
            "sleaze": str(slz),
            "data_processing": str(dp),
            "firewall": str(fw),
            "matrix_attack_rating": str(atk + slz),
            "matrix_defense_rating": str(dp + fw),
            "matrix_defense_rating_modifier": "0",
            "matrix_defense_rating_mod": "0",
            "major_actions": "1",
            "minor_actions": "4",
            "hot_sim_initiative_base": str(dp * 2),
            "hot_sim_initiative_dice": "4",
            "cold_sim_initiative_base": str(dp * 2),
            "cold_sim_initiative_dice": "2",
            "matrix_initiative_base": str(dp * 2),
            "matrix_initiative_dice": "1",
            "matrix": str(m_cm),
            "matrix_max": str(m_cm),
            "matrix_hex": str(m_cm),
            "ic_attack": str(hr * 2),
            "ic_list": ic_rows,
            "slaved_devices": f"Slaved Devices: {hstats['slaved_devices']}" if hstats.get("slaved_devices") and not str(hstats["slaved_devices"]).startswith("Slaved Devices:") else str(hstats.get("slaved_devices") or ""),
            "sculpting": f"Sculpting: {hstats['sculpting']}" if hstats.get("sculpting") and not str(hstats["sculpting"]).startswith("Sculpting:") else str(hstats.get("sculpting") or ""),
            "security_procedures": f"Security Procedures: {hstats['security_procedures']}" if hstats.get("security_procedures") and not str(hstats["security_procedures"]).startswith("Security Procedures:") else str(hstats.get("security_procedures") or ""),
            "pay_data": f"Pay Data: {hstats['pay_data']}" if hstats.get("pay_data") and not str(hstats["pay_data"]).startswith("Pay Data:") else str(hstats.get("pay_data") or ""),
            "notes": "\n".join(note_parts_h),
        }

    # Native Sprite sheet (`sheet_type: "sprite"`, `Shadowrun6thEdition.html` L4239, L10451)
    if sheet_type == "sprite":
        smeta = dict((data.get("alternate_modes") or {}).get("SpriteMeta") or {})
        lvl = _parse_int(smeta.get("level"), _parse_int(data.get("resonance") or data.get("professional_rating"), 4))
        stype = str(smeta.get("sprite_type") or "Crack")
        atk = _parse_int(smeta.get("attack"), lvl)
        slz = _parse_int(smeta.get("sleaze"), lvl + 3 if stype in ("Crack", "Courier") else lvl)
        dp = _parse_int(smeta.get("data_processing"), lvl + 2)
        fw = _parse_int(smeta.get("firewall"), lvl + 1)
        m_cm = 8 + math.ceil(lvl / 2)
        powers_raw = [*(smeta.get("powers") or []), *(data.get("critter_powers") or []), *(data.get("programs") or [])]
        note_parts_s = [str(x) for x in (data.get("bio"), data.get("notes")) if x]
        return {
            "sheet_type": "sprite",
            "stats_toggle": "0",
            "sprite_type": stype,
            "level": str(lvl),
            "tasks": str(smeta.get("tasks", 1)),
            "attack": str(atk),
            "sleaze": str(slz),
            "data_processing": str(dp),
            "firewall": str(fw),
            "resonance": str(lvl),
            "matrix_attack_rating": str(atk + slz),
            "matrix_defense_rating": str(dp + fw),
            "matrix_defense_rating_modifier": "0",
            "major_actions": "1",
            "minor_actions": "5",
            "hot_sim_initiative_base": str(_parse_int(smeta.get("hot_base"), dp + lvl)),
            "hot_sim_initiative_dice": "4",
            "matrix": str(m_cm),
            "matrix_max": str(m_cm),
            "matrix_hex": str(m_cm),
            "powers_list": [{"name": str(p), "notes": ""} for p in powers_raw],
            "notes": "\n".join(note_parts_s),
        }

    # Initiative base & dice
    vstats_early = _extract_vehicle_stats(data, eff_rea=eff_rea) if sheet_type == "vehicle" else {}
    default_init = (
        f"{_parse_int(vstats_early.get('pilot'), eff_rea) * 2} + 4D6"
        if sheet_type == "vehicle"
        else f"{eff_rea + eff_int} + 1D6"
    )
    raw_init_val = data.get("initiative")
    init_str = str(raw_init_val if (raw_init_val and raw_init_val != "6 + 1D6") else (raw_init_val or default_init))
    if sheet_type == "vehicle" and raw_init_val == "6 + 1D6":
        init_str = default_init
    m_init = re.match(r"^\s*(\d+)\s*(?:\+|/)\s*(\d+)", init_str)
    init_base = int(m_init.group(1)) if m_init else (eff_rea + eff_int)
    init_dice = int(m_init.group(2)) if m_init else (4 if sheet_type == "vehicle" else 1)

    # Actions: 'A1,I4' or 'A1, I3' -> major=1, minor=4 (vehicles/drones default to A1, I5 on Autopilot)
    default_act = "A1,I5" if sheet_type == "vehicle" else f"A1,I{1 + init_dice}"
    act_str = str(data.get("actions") or default_act)
    m_maj = re.search(r"A\s*(\d+)", act_str, re.IGNORECASE)
    m_min = re.search(r"I\s*(\d+)", act_str, re.IGNORECASE)
    major_actions = int(m_maj.group(1)) if m_maj else 1
    minor_actions = 5 if sheet_type == "vehicle" else (int(m_min.group(1)) if m_min else (1 + init_dice))

    # Movement: '10/15/+1'
    move_speed, sprint_speed, sprint_mod = "10", "15", "1"
    m_mov = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*/\s*\+?(\d+)", str(data.get("movement") or ""))
    if m_mov:
        move_speed, sprint_speed, sprint_mod = m_mov.group(1), m_mov.group(2), m_mov.group(3)

    # Condition monitors & Edge (stun == 0 denotes single combined Grunt CM)
    cm = data.get("condition_monitor") or {}
    default_phys = 8 + math.ceil(eff_body / 2)
    default_stun = 8 + math.ceil(eff_wil / 2)
    phys_cm = _parse_int(cm.get("physical"), default_phys)
    stun_cm = 0 if (cm.get("stun") == 0 or sheet_type in ("vehicle", "spirit")) else _parse_int(cm.get("stun"), default_stun)
    phys_mod = phys_cm - default_phys
    stun_mod = (stun_cm - default_stun) if stun_cm > 0 else 0
    show_stun = "show_stun" if (sheet_type == "grunt" and stun_cm > 0) else "0"

    edge_val = _parse_int(data.get("edge") if data.get("edge") is not None else attrs.get("edge"), 1)
    dr = _parse_int(data.get("defense_rating"), eff_body)
    ess = data.get("essence") if data.get("essence") is not None else attrs.get("essence")
    ess_str = f"{float(ess):.2f}" if ess is not None else "6.00"

    # Separate native `<div class="npc">` sections cleanly (`quality`, `augmentations`, `gear`, `powers`, `weaknesses`, `initiate`, `metamagic`)
    clean_quals: List[str] = []
    extracted_metamagics: List[str] = [str(m) for m in (data.get("metamagics") or []) if str(m).strip()]
    extracted_weaknesses: List[str] = [str(w) for w in (data.get("weaknesses") or []) if str(w).strip()]
    initiate_val: Optional[int] = data.get("initiate_grade")
    pain_tolerance = "0"

    for raw_q in (data.get("qualities") or []):
        qs = str(raw_q).strip()
        if not qs:
            continue
        m_ig = re.match(r"^Initiat(?:e|ion)\s+(?:Grade|Level)\s*:?\s*(\d+)$", qs, re.IGNORECASE)
        if m_ig:
            if initiate_val is None:
                initiate_val = int(m_ig.group(1))
            continue
        m_mm = re.match(r"^Metamagics?\s*:\s*(.+)$", qs, re.IGNORECASE)
        if m_mm:
            for part in m_mm.group(1).split(","):
                if part.strip() and part.strip() not in extracted_metamagics:
                    extracted_metamagics.append(part.strip())
            continue
        m_wk = re.match(r"^Weakness(?:es)?\s*:\s*(.+)$", qs, re.IGNORECASE)
        if m_wk:
            extracted_weaknesses.append(m_wk.group(1).strip())
            continue
        if "high pain tolerance" in qs.lower():
            pain_tolerance = "+1"
        elif "low pain tolerance" in qs.lower():
            pain_tolerance = "-1"
        clean_quals.append(qs)

    powers_parts: List[str] = [
        *(str(p).strip() for p in (data.get("critter_powers") or []) if str(p).strip()),
        *(str(p).strip() for p in (data.get("adept_powers") or []) if str(p).strip()),
    ]
    aug_parts: List[str] = [str(a).strip() for a in (data.get("augmentations") or []) if str(a).strip()]
    prog_parts: List[str] = [str(p).strip() for p in (data.get("programs") or []) if str(p).strip()]
    mod_parts: List[str] = [str(m).strip() for m in (data.get("modifications") or []) if str(m).strip()]

    gear_parts: List[str] = []
    if data.get("armor"):
        gear_parts.append(str(data["armor"]))
    gear_parts.extend(str(g) for g in (data.get("gear") or []))
    if sheet_type == "grunt" and prog_parts:
        gear_parts.append("Programs: " + ", ".join(prog_parts))

    spells_str = ", ".join(str(s) for s in (data.get("spells") or []))
    note_parts: List[str] = []
    if data.get("bio"):
        note_parts.append(str(data["bio"]))
    if data.get("notes"):
        note_parts.append(str(data["notes"]))
    if data.get("source_ref"):
        note_parts.append(f"Source: {data['source_ref']}")

    magic_val = _parse_int(data.get("magic") if data.get("magic") is not None else attrs.get("magic"), 0)
    res_val = _parse_int(data.get("resonance") if data.get("resonance") is not None else attrs.get("resonance"), 0)
    flag_special = "magic" if (magic_val > 0 or sheet_type == "spirit") else ("resonance" if res_val > 0 else "mundane")

    # Calculate armor rating from armor/gear so defense_rating_mod makes Roll20 compute exact DR
    armor_val = 0
    if data.get("armor"):
        m_ar = re.search(r"\+(\d+)", str(data["armor"]))
        if m_ar:
            armor_val += int(m_ar.group(1))
    for g in (data.get("gear") or []):
        gs = str(g)
        if re.search(r"\(\+\d+", gs) and any(kw in gs.lower() for kw in ("armor", "vest", "jacket", "coat", "clothes", "helmet", "shield", "suit", "mil-spec")):
            m_ga = re.search(r"\+(\d+)", gs)
            if m_ga:
                armor_val += int(m_ga.group(1))
    dr_mod = dr - eff_body - armor_val

    # Astral Initiative & Drain for Awakened Grunts/Contacts/Spirits
    astral_mode = (data.get("alternate_modes") or {}).get("Astral") or {}
    astral_init_base: Optional[str] = None
    astral_init_dice: Optional[str] = None
    drain_attr_2: Optional[str] = None
    magic_ar_val: Optional[int] = None
    if magic_val > 0 or sheet_type == "spirit":
        raw_ai_str = astral_mode.get("Initiative") or astral_mode.get("initiative")
        if raw_ai_str:
            m_ai = re.match(r"^\s*(\d+)\s*(?:\+|/)\s*(\d+)", str(raw_ai_str))
            astral_init_base = m_ai.group(1) if m_ai else str(eff_int * 2)
            astral_init_dice = m_ai.group(2) if m_ai else "3"
        else:
            astral_init_base = str(eff_int * 2)
            astral_init_dice = "3"
        low_blob = f"{data.get('name','')} {data.get('bio','')} {data.get('notes','')}".lower()
        if any(k in low_blob for k in ("voodoo", "priest", "shaman", "wicca", "seducer", "bayou", "loa", "cedar", "jolene", "trubble", "whiskey", "naga")):
            drain_attr_2 = "@{charisma}"
            magic_ar_val = magic_val + eff_cha
        elif any(k in low_blob for k in ("hermetic", "corp", "htr", "security", "combat mage", "interrogator")):
            drain_attr_2 = "@{logic}"
            magic_ar_val = magic_val + eff_log
        else:
            drain_attr_2 = "@{charisma}" if eff_cha >= eff_log else "@{logic}"
            magic_ar_val = magic_val + (eff_cha if drain_attr_2 == "@{charisma}" else eff_log)

    pr_val = (
        _parse_int(data.get("connection"), _parse_int(data.get("professional_rating"), 1))
        if data.get("entity_kind") == "contact" and data.get("connection") is not None
        else _parse_int(data.get("professional_rating"), 1)
    )

    # Hidden top-level skill ratings (`Shadowrun6thEdition.html` L9819) so `act_npcspell` (`@{sorcery}`)
    # and `act_matrix_*` (`@{cracking}`, `@{electronics}`) resolve natively on Direct-Attribute sheets
    r20_payload = build_npc_roll20_payload(data)
    hidden_skills: Dict[str, str] = {
        "astral": "-1", "athletics": "-1", "biotech": "-1", "closecombat": "-1",
        "con": "-1", "conjuring": "-1", "cracking": "-1", "electronics": "-1",
        "enchanting": "-1", "engineering": "-1", "exoticweapons": "-1", "firearms": "-1",
        "influence": "-1", "outdoors": "-1", "patterncraft": "-1", "perception": "-1",
        "piloting": "-1", "sorcery": "-1", "stealth": "-1", "tasking": "-1",
    }
    spell_spec_bonus = "0"
    spell_exp_bonus = "0"
    for sk_item in (r20_payload.get("skills") or []):
        simp = re.sub(r"\s+", "", str(sk_item.get("name") or "").lower())
        if simp:
            hidden_skills[simp] = str(_parse_int(sk_item.get("rating"), 0))
        if simp == "sorcery":
            for sp_s in (sk_item.get("specializations") or []):
                if "spellcasting" in str(sp_s.get("name") or "").lower():
                    if sp_s.get("expertise"):
                        spell_exp_bonus = "3"
                    else:
                        spell_spec_bonus = "2"

    init_base_mod = (
        init_base - (_parse_int(vstats_early.get("pilot"), eff_rea) * 2)
        if sheet_type == "vehicle"
        else init_base - (eff_rea + eff_int)
    )
    init_dice_mod = (init_dice - 4) if sheet_type == "vehicle" else max(0, init_dice - 1)

    overrides: Dict[str, Any] = {
        "sheet_type": sheet_type,
        "stats_toggle": "0",
        "pr": str(pr_val),
        "metatype": str(data.get("metatype") or "Human"),
        "flag_special": flag_special,
        "pain_tolerance": pain_tolerance,
        "show_stun": show_stun,
        "essence": ess_str,
        "aug_essence_cost": f"{max(0.0, 6.0 - float(ess_str)):.2f}",
        "defense_rating": str(dr),
        "defense_rating_mod": str(dr_mod),
        "initiative_base": str(init_base),
        "display_initiative_base": str(init_base),
        "initiative_mod": str(init_base_mod),
        "initiative_dice": str(init_dice),
        "initiative_dice_mod": str(init_dice_mod),
        "major_actions": str(major_actions),
        "minor_actions": str(minor_actions),
        "move_speed": move_speed,
        "sprint_speed": sprint_speed,
        "sprint_modifier": sprint_mod,
        "physical": str(phys_cm),
        "physical_max": str(phys_cm),
        "physical_damage": "0",
        "physical_modifier": str(phys_mod),
        "stun": str(stun_cm),
        "stun_max": str(stun_cm),
        "stun_damage": "0",
        "stun_modifier": str(stun_mod),
        "edge": str(edge_val),
        "edge_hex": str(edge_val),
        "quality": ", ".join(clean_quals),
        "augmentations": ", ".join(aug_parts),
        "powers": ", ".join(powers_parts),
        "weaknesses": ", ".join(extracted_weaknesses),
        "gear": "; ".join(gear_parts),
        "spells": spells_str,
        "spells_list": _clean_spell_list(data.get("spells") or []),
        "notes": "\n".join(note_parts),
        "hidden_skills": hidden_skills,
    }
    if magic_val > 0 or sheet_type == "spirit":
        overrides["magic"] = str(magic_val)
        overrides["magic_base"] = str(magic_val)
        overrides["display_magic"] = str(magic_val)
        if magic_ar_val is not None:
            overrides["magic_ar"] = str(magic_ar_val)
    if initiate_val is not None and initiate_val > 0:
        overrides["initiate"] = str(initiate_val)
    if extracted_metamagics:
        overrides["metamagic"] = ", ".join(extracted_metamagics)
    if res_val > 0:
        overrides["resonance"] = str(res_val)
        overrides["resonance_base"] = str(res_val)
        overrides["display_resonance"] = str(res_val)
    if data.get("submersion_grade"):
        overrides["submersion"] = str(data["submersion_grade"])
    if data.get("echoes"):
        overrides["echos"] = ", ".join(str(e) for e in data["echoes"])

    if astral_init_base is not None:
        overrides["astral_initiative_base"] = astral_init_base
        overrides["astral_initiative_dice"] = astral_init_dice or "3"
        overrides["astral_initiative_mod"] = str(int(astral_init_base) - (eff_int + eff_log))
        overrides["astral_initiative_dice_mod"] = str(int(astral_init_dice or "3") - 2)
    if drain_attr_2 is not None:
        overrides["spell_drain_attribute_1"] = "@{willpower}"
        overrides["spell_drain_attribute_2"] = drain_attr_2
        overrides["spell_drain_modifier"] = "0"
    if overrides.get("spells_list"):
        sorc_r = _parse_int(hidden_skills.get("sorcery"), 0)
        if sorc_r < 0:
            sorc_r = 0
        mag_v = _parse_int(data.get("magic"), max(1, magic_val))
        overrides["spell_pool"] = str(max(1, sorc_r + mag_v + int(spell_spec_bonus) + int(spell_exp_bonus)))
        overrides["spellcasting_specialist"] = spell_spec_bonus
        overrides["spellcasting_expert"] = spell_exp_bonus
        overrides["spells_details"] = [_resolve_spell_detail(sp) for sp in overrides["spells_list"]]

    # Explicit base + modifier + display_attr for every core attribute
    for attr_key in ("body", "agility", "reaction", "strength", "willpower", "logic", "intuition", "charisma"):
        base_v = _parse_int(attrs.get(attr_key), 1)
        aug_v = _parse_int(aug.get(attr_key), base_v)
        mod_v = aug_v - base_v
        overrides[f"{attr_key}_base"] = str(base_v)
        overrides[f"{attr_key}_modifier"] = str(mod_v) if mod_v != 0 else ""
        overrides[attr_key] = str(aug_v)
        overrides[f"display_{attr_key}"] = f"{base_v} ({aug_v})" if mod_v != 0 else str(base_v)

    # Native Roll20 Vehicle / Drone sheet attributes (`sheet_type: "vehicle"`)
    if sheet_type == "vehicle":
        vstats = vstats_early
        pilot_v = _parse_int(vstats.get("pilot"), max(1, eff_rea))
        sensor_v = _parse_int(vstats.get("sensor"), pilot_v)
        armor_v = _parse_int(vstats.get("armor"), 4)
        dev_r = _parse_int(vstats.get("device_rating"), sensor_v or pilot_v)
        matrix_cm = _parse_int(vstats.get("matrix_cm"), 8 + math.ceil(dev_r / 2))
        seating_s = str(vstats.get("seating", "0"))
        is_drone_flag = "" if (seating_s not in ("0", "", "-") or vstats.get("is_drone") == "false") else ("drone" if vstats.get("is_drone", "true") == "true" else "")
        tgt_specs_list: List[Tuple[str, int]] = vstats.get("_targeting_specs") or []
        tgt_1 = _parse_int(vstats.get("targeting"), 0)
        tgt_1_weap = tgt_specs_list[0][0] if len(tgt_specs_list) >= 1 else ""
        if not tgt_1_weap and tgt_1 > 0:
            first_rw = (r20_payload.get("longRangeWeapons") or [{}])[0] if (r20_payload.get("longRangeWeapons")) else {}
            tgt_1_weap = str(first_rw.get("name") or "")

        veh_updates: Dict[str, Any] = {
            "flag_drone": is_drone_flag,
            "handling": str(vstats.get("handling", "3")),
            "handling_offroad": str(vstats.get("handling_offroad", "0")),
            "acceleration": str(vstats.get("acceleration", "15")),
            "interval": str(vstats.get("interval", "20")),
            "speed": str(vstats.get("top_speed", "120")),
            "speed_max": str(vstats.get("top_speed", "120")),
            "seating": seating_s,
            "armor": str(armor_v),
            "pilot": str(pilot_v),
            "sensor": str(sensor_v),
            "device_rating": str(dev_r),
            "clearsight": str(vstats.get("clearsight", "0")),
            "electronicwarfare": str(vstats.get("electronicwarfare", "0")),
            "evasion": str(vstats.get("evasion", "0")),
            "maneuvering": str(vstats.get("maneuvering", "0")),
            "stealth": str(vstats.get("stealth", "0")),
            "targeting": str(tgt_1),
            "targeting_weapon": tgt_1_weap,
            "powered_on_clearsight": "1" if _parse_int(vstats.get("clearsight"), 0) > 0 else "0",
            "powered_on_electronicwarfare": "1" if _parse_int(vstats.get("electronicwarfare"), 0) > 0 else "0",
            "powered_on_evasion": "1" if _parse_int(vstats.get("evasion"), 0) > 0 else "0",
            "powered_on_maneuvering": "1" if _parse_int(vstats.get("maneuvering"), 0) > 0 else "0",
            "powered_on_stealth": "1" if _parse_int(vstats.get("stealth"), 0) > 0 else "0",
            "powered_on_targeting_0": "1" if tgt_1 > 0 else "0",
            "powered_on_targeting_1": "1" if tgt_1 > 0 else "0",
            "autopilot_weapon_pool": str(sensor_v + tgt_1),
            "soak": str(eff_body + armor_v),
            "programs": ", ".join(prog_parts),
            "modifications": ", ".join(mod_parts),
            "matrix": str(matrix_cm),
            "matrix_max": str(matrix_cm),
            "matrix_hex": str(matrix_cm),
            "flag_matrix": "matrix",
            "powered_on": "1",
            "device_name": "Autopilot",
            "matrix_device_rating": str(dev_r),
            "attack": "0",
            "sleaze": "0",
            "data_processing": str(dev_r),
            "firewall": str(dev_r),
            "matrix_attack_rating": "0",
            "matrix_defense_rating": str(dev_r * 2),
            "matrix_defense_rating_modifier": "0",
            "matrix_defense_rating_mod": "0",
            "hot_sim_initiative_base": str(pilot_v * 2),
            "hot_sim_initiative_dice": "4",
            "matrix_initiative_base": str(pilot_v * 2),
            "matrix_initiative_dice": "4",
        }
        if len(tgt_specs_list) >= 2:
            veh_updates["targeting2"] = str(tgt_specs_list[1][1])
            veh_updates["targeting2_weapon"] = tgt_specs_list[1][0]
            veh_updates["powered_on_targeting_2"] = "1"
        if len(tgt_specs_list) >= 3:
            veh_updates["targeting3"] = str(tgt_specs_list[2][1])
            veh_updates["targeting3_weapon"] = tgt_specs_list[2][0]
            veh_updates["powered_on_targeting_3"] = "1"
        overrides.update(veh_updates)

    # Native Roll20 Spirit sheet attributes (`sheet_type: "spirit"`)
    if sheet_type == "spirit":
        smeta = (data.get("alternate_modes") or {}).get("SpiritMeta") or {}
        astral = (data.get("alternate_modes") or {}).get("Astral") or {}
        m_ai = re.match(r"^\s*(\d+)\s*(?:\+|/)\s*(\d+)", str(astral.get("Initiative", "8 + 3D6")))
        a_base = m_ai.group(1) if m_ai else "8"
        a_dice = m_ai.group(2) if m_ai else "3"
        force_v = _parse_int(smeta.get("force"), magic_val or 4)
        overrides.update(
            {
                "spirit_type": str(smeta.get("spirit_type", "Air")),
                "spirit_reset_toggle": "0",
                "force": str(force_v),
                "magic": str(force_v),
                "tasks": "3",
                "tasks_base": "3",
                "display_tasks": "3",
                "flag_special": "magic",
                "astral_initiative_base": a_base,
                "astral_initiative_dice": a_dice,
                "weaknesses": str(smeta.get("weaknesses") or ", ".join(extracted_weaknesses)),
                "powers_list": [{"name": p, "notes": ""} for p in powers_parts],
            }
        )

    # Exact weapon pools map (for post-worker pinning so Roll20 never double-adds agility_modifier)
    weapon_pools: Dict[str, str] = {}
    if sheet_type == "vehicle":
        vstats = vstats_early
        sensor_v = _parse_int(vstats.get("sensor"), _parse_int(vstats.get("pilot"), 2))
        default_tgt = _parse_int(vstats.get("targeting"), 0)
        tgt_specs = [(n.lower(), r) for n, r in (vstats.get("_targeting_specs") or [])]
        for w in [*(r20_payload.get("longRangeWeapons") or []), *(r20_payload.get("closeCombatWeapons") or [])]:
            wn = str(w.get("name") or "").strip().lower()
            if not wn:
                continue
            explicit_p = _parse_int(w.get("pool"), 0)
            if tgt_specs:
                norm_w = re.sub(r"[^a-z0-9]", "", wn)
                matched_r = next(
                    (
                        r
                        for tname, r in tgt_specs
                        if (re.sub(r"[^a-z0-9]", "", tname) in norm_w) or (norm_w in re.sub(r"[^a-z0-9]", "", tname))
                    ),
                    0,
                )
                weapon_pools[wn] = str(sensor_v + matched_r)
            elif default_tgt > 0:
                weapon_pools[wn] = str(sensor_v + default_tgt)
            elif explicit_p > 0:
                weapon_pools[wn] = str(explicit_p)
            else:
                weapon_pools[wn] = str(sensor_v)
    else:
        for w in [*(r20_payload.get("longRangeWeapons") or []), *(r20_payload.get("closeCombatWeapons") or [])]:
            wn = str(w.get("name") or "").strip().lower()
            if wn:
                weapon_pools[wn] = str(_parse_int(w.get("pool"), 1))
    if weapon_pools:
        overrides["weapon_pools"] = weapon_pools

    # Matrix-enabled Grunt/Contact detection (Cyberdeck, RCC, Cyberjack, or Hot/Matrix alternate mode)
    if sheet_type == "grunt":
        alt_modes = data.get("alternate_modes") or {}
        hot_mode = alt_modes.get("Hot") or alt_modes.get("Matrix") or {}
        gear_aug_blob = " ; ".join([*(str(g) for g in (data.get("gear") or [])), *(str(a) for a in (data.get("augmentations") or []))])
        is_ai = bool(
            alt_modes.get("AIStats")
            or "artificial intelligence" in str(data.get("metatype") or "").lower()
            or "agent-ai" in " ".join(str(q) for q in (data.get("qualities") or [])).lower()
        )
        has_deck_or_rcc = bool(
            is_ai
            or hot_mode
            or re.search(r"\b(cyberdeck|rcc|control\s*rig|cyberjack|living\s*persona)\b", gear_aug_blob, re.IGNORECASE)
        )
        if has_deck_or_rcc:
            atk, slz, dp, fw, m_dr_dev = 0, 0, 0, 0, 2
            dev_name = "Matrix Device"
            if is_ai:
                ai_s = alt_modes.get("AIStats") or {}
                dev_name = "Living Persona"
                atk = _parse_int(ai_s.get("attack"), _parse_int(aug.get("strength", attrs.get("strength")), 1))
                slz = _parse_int(ai_s.get("sleaze"), _parse_int(aug.get("agility", attrs.get("agility")), 1))
                dp = _parse_int(ai_s.get("data_processing"), eff_rea)
                fw = _parse_int(ai_s.get("firewall"), eff_body)
                m_dr_dev = max(1, _parse_int(ai_s.get("rating"), max(atk, slz, dp, fw)))
            else:
                m_as = re.search(
                    r"([^;,]+?(?:cyberdeck|deck)[^;,]*?)\([^)]*?(?:(?:Rating|DR)\s*(\d+))?[^)]*?A/S\s*(\d+)(?:\((\d+)\))?\s*/\s*(\d+)(?:\((\d+)\))?",
                    gear_aug_blob,
                    re.IGNORECASE,
                )
                if m_as:
                    dev_name = m_as.group(1).strip()
                    if m_as.group(2):
                        m_dr_dev = int(m_as.group(2))
                    atk = int(m_as.group(4) or m_as.group(3))
                    slz = int(m_as.group(6) or m_as.group(5))
                else:
                    m_as2 = re.search(r"A/S\s*(\d+)(?:\((\d+)\))?\s*/\s*(\d+)(?:\((\d+)\))?", gear_aug_blob, re.IGNORECASE)
                    if m_as2:
                        atk = int(m_as2.group(2) or m_as2.group(1))
                        slz = int(m_as2.group(4) or m_as2.group(3))

                all_df = [
                    (int(m.group(2) or m.group(1)), int(m.group(4) or m.group(3)))
                    for m in re.finditer(r"D/F\s*(\d+)(?:\((\d+)\))?\s*/\s*(\d+)(?:\((\d+)\))?", gear_aug_blob, re.IGNORECASE)
                ]
                if all_df:
                    dp, fw = max(all_df, key=lambda pair: pair[0] + pair[1])
                m_df_name = re.search(
                    r"([^;,]+?(?:rcc|cyberjack|poseidon|maersk|vulcan|proteus|shiawase|fuchi|novatech)[^;,]*?)\([^)]*?(?:(?:Rating|DR)\s*(\d+))?[^)]*?D/F",
                    gear_aug_blob,
                    re.IGNORECASE,
                )
                if m_df_name:
                    if dev_name == "Matrix Device":
                        dev_name = m_df_name.group(1).strip()
                    if m_df_name.group(2) and m_dr_dev <= 2:
                        m_dr_dev = int(m_df_name.group(2))

                if res_val > 0 and atk == 0 and slz == 0:
                    dev_name = "Living Persona"
                    m_dr_dev = res_val
                    atk = eff_cha
                    slz = eff_int
                    dp = eff_log
                    fw = eff_wil

            m_ar = atk + slz
            m_hot_dr = _parse_int(hot_mode.get("DR"), dp + fw) if hot_mode.get("DR") else (dp + fw)
            m_hot_dr_mod = m_hot_dr - (dp + fw)
            m_cm = _parse_int(hot_mode.get("CM"), 8 + math.ceil(m_dr_dev / 2)) if hot_mode.get("CM") else (8 + math.ceil(m_dr_dev / 2))
            m_init_str = str(hot_mode.get("Initiative") or f"{eff_int + dp} + 4D6")
            m_mi = re.match(r"^\s*(\d+)\s*(?:\+|/)\s*(\d+)", m_init_str)
            m_init_b = m_mi.group(1) if m_mi else str(eff_int + dp)
            raw_md = int(m_mi.group(2)) if m_mi else 4
            m_init_d = str(raw_md if 1 <= raw_md <= 5 else 4)

            overrides.update(
                {
                    "flag_matrix": "matrix",
                    "powered_on": "1",
                    "device_name": dev_name,
                    "matrix_device_rating": str(m_dr_dev),
                    "attack": str(atk),
                    "sleaze": str(slz),
                    "data_processing": str(dp),
                    "firewall": str(fw),
                    "matrix_attack_rating": str(m_ar),
                    "matrix_defense_rating": str(m_hot_dr),
                    "matrix_defense_rating_modifier": str(m_hot_dr_mod),
                    "matrix_defense_rating_mod": str(m_hot_dr_mod),
                    "hot_sim_initiative_base": str(m_init_b),
                    "hot_sim_initiative_dice": str(m_init_d),
                    "matrix_initiative_base": str(m_init_b),
                    "matrix_initiative_dice": str(m_init_d),
                    "matrix": str(m_cm),
                    "matrix_max": str(m_cm),
                    "matrix_hex": str(m_cm),
                }
            )

    # Preserve alternate mode rows (Hot / Cold / Matrix / Astral) for the 2nd stat table in Bio & Info GM Notes
    alt_table = {
        k: v
        for k, v in (data.get("alternate_modes") or {}).items()
        if k not in ("VehicleStats", "SpiritMeta", "HostStats", "SpriteMeta") and isinstance(v, dict)
    }
    if alt_table:
        overrides["alternate_modes_table"] = alt_table

    return overrides


_UDL_VISION_PRESETS: Dict[str, Dict[str, Any]] = {
    "normal": {
        "has_bright_light_vision": True,
        "has_night_vision": False,
        "night_vision_distance": 0,
        "night_vision_tint": "transparent",
    },
    "lowlight": {
        "has_bright_light_vision": True,
        "has_night_vision": True,
        "night_vision_distance": 60,
        "night_vision_tint": "#1a2b4c",
    },
    "thermo": {
        "has_bright_light_vision": True,
        "has_night_vision": True,
        "night_vision_distance": 90,
        "night_vision_tint": "#4c1a1a",
    },
    "astral": {
        "has_bright_light_vision": True,
        "has_night_vision": True,
        "night_vision_distance": 120,
        "night_vision_tint": "#2e1a4c",
    },
}


def build_npc_token_spec(npc: Any, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Build a first-class Roll20 VTT Token Specification (`roll20_token_spec`) for an `NPCStatBlock`:
    - `is_unique` & `link_bars`: Unique Named NPCs / Contacts / Hero Vehicles link token bars directly
      to character attributes (`bar1_link`..`bar3_link`), whereas multi-instance Mooks / Patrol Drones /
      Critter Swarms keep `represents` linked for Token Action macros while leaving HP bars UNLINKED so
      damaging Guard 1 never drains Guard 2..N.
    - `footprint_meters`: Metric `[width_m, height_m]` footprint auto-derived from metatype/vehicle class
      for dynamic scaling against each Roll20 page's `scale_number` (`1m` interiors vs `2m` compounds).
    - `bars`: Archetype-specific `bar1`, `bar2`, `bar3` attribute names, initial values, maxes, and link flags.
    - `vision_mode` & `udl`: Automatic Roll20 Updated Dynamic Lighting vision derived from SR6 qualities,
      metatype, cybereyes/goggles, and critter powers (`normal`, `lowlight`, `thermo`, `astral`).
    """
    data = npc.model_dump() if hasattr(npc, "model_dump") else dict(npc)
    ov = overrides if overrides is not None else build_npc_grunt_overrides(data)
    sheet_type = str(ov.get("sheet_type") or "grunt")
    kind = str(data.get("entity_kind") or "adversary").lower()
    name = str(data.get("name") or "NPC")
    low_name = name.lower()
    metatype_low = str(data.get("metatype") or "human").lower()

    # 1. Unique vs. Multi-Instance Mook policy
    explicit_unique = data.get("is_unique")
    if explicit_unique is not None:
        is_unique = bool(explicit_unique)
    elif kind == "contact" or sheet_type == "host":
        is_unique = True
    elif kind in ("critter", "spirit", "sprite", "drone"):
        is_unique = False
    elif sheet_type == "vehicle":
        is_unique = bool(
            data.get("source_type") in ("mission", "cast_of_shadows")
            and ov.get("flag_drone") != "drone"
        )
    else:
        # Named Cast-of-Shadows individuals (e.g. "Mokara Jones [PR 6]", "Dixie El-Aminar", "Doctor Lu Tiang")
        # vs generic squad templates ("Wuxing Security Guard [PR 4]", "Recon Operative [PR 4]", "AA Corp Sec")
        mook_keywords = (
            "guard", "operative", "trooper", "sec ", "security", "soldier", "ganger",
            "thug", "patrol", "mage [pr", "shaman [pr", "decker [pr", "rigger [pr",
            "adept [pr", "bystander", "civilian", "mercenary", "cultist", "goon",
            "grunt", "enforcer", "pirate", "smuggler", "scout", "sniper", "heavy [pr",
        )
        is_generic_mook = any(k in low_name for k in mook_keywords) or data.get("source_type") == "bestiary"
        is_unique = not is_generic_mook

    link_bars = is_unique

    # 2. Metric Footprint `[width_m, height_m]`
    fp = data.get("footprint_meters")
    if fp and len(fp) == 2:
        w_m, h_m = float(fp[0]), float(fp[1])
    elif sheet_type == "vehicle":
        if ov.get("flag_drone") == "drone":
            if any(k in low_name for k in ("micro", "mini", "fly-spy", "kanmushi", "optic-x2", "quadrotor", "pelican")):
                w_m, h_m = 0.6, 0.6
            elif any(k in low_name for k in ("large", "steel lynx", "roto-drone", "hk 68", "matilda", "dalmatian", "paladin")):
                w_m, h_m = 1.5, 1.5
            else:
                w_m, h_m = 1.0, 1.0
        elif any(k in low_name for k in ("bike", "dodge scoot", "harley", "suzuki", "atv", "artemis")):
            w_m, h_m = 1.0, 2.0
        elif any(k in low_name for k in ("tank", "saladin", "apc", "lav", "banshee", "devil rat", "bulldog")):
            w_m, h_m = 3.2, 5.2
        elif any(k in low_name for k in ("helicopter", "rotorcraft", "vtol", "flyer", "osprey", "submarine", "patrol boat", "yacht")):
            w_m, h_m = 4.0, 8.0
        else:
            w_m, h_m = 2.4, 4.8
    elif any(k in metatype_low for k in ("troll", "minotaur", "fomorian", "giant", "centaur", "naga", "sasquatch", "dragon")):
        w_m, h_m = 1.5, 1.5
    elif kind == "critter" and any(k in low_name for k in ("barghest", "hellhound", "gator", "alligator", "bear", "wendigo", "swarm", "jugger")):
        w_m, h_m = 1.4, 1.4
    else:
        w_m, h_m = 1.0, 1.0

    # 3. Vision Mode & UDL settings
    explicit_vision = str(data.get("token_vision") or "").lower().strip()
    senses_blob = " ; ".join(
        [
            metatype_low,
            *(str(q) for q in (data.get("qualities") or [])),
            *(str(a) for a in (data.get("augmentations") or [])),
            *(str(g) for g in (data.get("gear") or [])),
            *(str(p) for p in (data.get("critter_powers") or [])),
        ]
    ).lower()
    if explicit_vision in _UDL_VISION_PRESETS:
        vision_mode = explicit_vision
    elif sheet_type == "spirit" or "dual natured" in senses_blob or "dual-natured" in senses_blob or "astral form" in senses_blob:
        vision_mode = "astral"
    elif "thermographic" in senses_blob or any(m in metatype_low for m in ("dwarf", "troll", "koborokuru", "fomorian", "minotaur")):
        vision_mode = "thermo"
    elif "low-light" in senses_blob or "low light" in senses_blob or any(m in metatype_low for m in ("elf", "ork", "nocturna", "oni", "naga")):
        vision_mode = "lowlight"
    else:
        vision_mode = "normal"

    # 4. Archetype-specific Token Bars (`bar1`, `bar2`, `bar3`)
    if sheet_type == "vehicle":
        bars = {
            "bar1": {"attr": "physical", "value": str(ov.get("physical", "10")), "max": str(ov.get("physical", "10")), "link": link_bars},
            "bar2": {"attr": "matrix", "value": str(ov.get("matrix", "10")), "max": str(ov.get("matrix", "10")), "link": link_bars},
            "bar3": {"attr": "speed", "value": "0", "max": str(ov.get("speed_max") or ov.get("speed") or "120"), "link": link_bars},
        }
    elif sheet_type == "host":
        bars = {
            "bar1": {"attr": "matrix", "value": str(ov.get("matrix", "10")), "max": str(ov.get("matrix", "10")), "link": True},
            "bar2": {"attr": "host_rating", "value": str(ov.get("host_rating", "4")), "max": str(ov.get("host_rating", "4")), "link": True},
            "bar3": {"attr": "", "value": "", "max": "", "link": False},
        }
    elif sheet_type == "sprite":
        bars = {
            "bar1": {"attr": "matrix", "value": str(ov.get("matrix", "10")), "max": str(ov.get("matrix", "10")), "link": link_bars},
            "bar2": {"attr": "tasks", "value": str(ov.get("tasks", "1")), "max": str(ov.get("tasks", "1")), "link": link_bars},
            "bar3": {"attr": "", "value": "", "max": "", "link": False},
        }
    else:
        has_stun = str(ov.get("show_stun") or "0") == "show_stun" and _parse_int(ov.get("stun"), 0) > 0
        has_matrix = ov.get("flag_matrix") == "matrix" and _parse_int(ov.get("matrix"), 0) > 0
        bar2_spec = (
            {"attr": "stun", "value": str(ov.get("stun", "10")), "max": str(ov.get("stun", "10")), "link": link_bars}
            if has_stun
            else (
                {"attr": "matrix", "value": str(ov.get("matrix", "10")), "max": str(ov.get("matrix", "10")), "link": link_bars}
                if has_matrix
                else {"attr": "", "value": "", "max": "", "link": False}
            )
        )
        bars = {
            "bar1": {"attr": "physical", "value": str(ov.get("physical", "10")), "max": str(ov.get("physical", "10")), "link": link_bars},
            "bar2": bar2_spec,
            "bar3": {"attr": "edge_hex", "value": str(ov.get("edge_hex", "1")), "max": "7", "link": link_bars},
        }

    return {
        "short_name": re.sub(r"\s*\[PR\s*\d+\]\s*(?:-\s*[A-Za-z ]+)?$", "", name).strip() or name,
        "sheet_type": sheet_type,
        "is_unique": is_unique,
        "link_bars": link_bars,
        "footprint_meters": [round(w_m, 2), round(h_m, 2)],
        "vision_mode": vision_mode,
        "udl": dict(_UDL_VISION_PRESETS[vision_mode]),
        "bars": bars,
        "showname": True,
        "showplayers_name": bool(kind == "contact"),
        "showplayers_bar1": False,
        "showplayers_bar2": False,
        "showplayers_bar3": False,
    }
