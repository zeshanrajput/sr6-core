"""
Single canonical sourcebook registry for SR6 Core.

Consolidates sourcebook filename metadata (`FILE_MAP`, used by vault atomization)
and short CLI lookup aliases (`BOOK_ALIASES`, used by `sr6 source`) so every new
rulebook only needs to be registered once.
"""

from typing import Any, Dict, List, Tuple

FILE_MAP: Dict[str, Dict[str, Any]] = {
    '391504-Missions_SR6_Guide_v2_4.md': {'abbrev': 'SRMG', 'level': 1, 'name': 'Shadowrun Missions Guide v2.4'},
    'SR6-Core-Rulebook-Errata-Feb-2020.md': {'abbrev': 'ERRATA', 'level': 1, 'name': 'Shadowrun Sixth World Errata (Feb 2020)'},
    'Shadowrun_Sixth_World_FAQ.md': {'abbrev': 'SSWFAQ', 'level': 2, 'name': 'Shadowrun Sixth World FAQ'},
    'CAT26062S_Adversary.md': {'abbrev': 'ADV', 'level': 2, 'name': 'Adversary'},
    'E-CAT27002S_Krime Katalog.md': {'abbrev': 'KK', 'level': 2, 'name': 'Krime Katalog'},
    'CAT27453_No Future 6E.md': {'abbrev': 'NF', 'level': 2, 'name': 'No Future 6E'},
    'CAT28002_Firing Squad.md': {'abbrev': 'FS', 'level': 2, 'name': 'Firing Squad'},
    'CAT28003_Street Wyrd.md': {'abbrev': 'SW', 'level': 2, 'name': 'Street Wyrd'},
    'CAT28004_Double Clutch.md': {'abbrev': 'DC', 'level': 2, 'name': 'Double Clutch'},
    'CAT28005_Sixth_World_Companion.md': {'abbrev': '6WC', 'level': 2, 'name': 'Sixth World Companion'},
    'CAT28006_Hack_and_Slash.md': {'abbrev': 'HnS', 'level': 2, 'name': 'Hack and Slash'},
    'CAT28007_Body_Shop.md': {'abbrev': 'BS', 'level': 2, 'name': 'Body Shop'},
    'CAT28008_Wild_Life.md': {'abbrev': 'WL', 'level': 2, 'name': 'Wild Life'},
    'CAT28009_Smooth_Operations.md': {'abbrev': 'SO', 'level': 2, 'name': 'Smooth Operations'},
    'CAT28011_Shadowrun_Deadly_Arts.md': {'abbrev': 'DA', 'level': 2, 'name': 'Deadly Arts'},
    'CAT28100_Emerald_City.md': {'abbrev': 'EC', 'level': 2, 'name': 'Emerald City'},
    'CAT28101_Astral_Ways.md': {'abbrev': 'AW', 'level': 2, 'name': 'Astral Ways'},
    'CAT28301_Slip Streams.md': {'abbrev': 'SS', 'level': 2, 'name': 'Slip Streams'},
    'CAT28302_The Kechibi Code.md': {'abbrev': 'KC', 'level': 2, 'name': 'The Kechibi Code'},
    'CAT28303_Scotophobia.md': {'abbrev': 'SP', 'level': 2, 'name': 'Scotophobia'},
    'CAT28305_Lethal_Harvest.md': {'abbrev': 'LH', 'level': 2, 'name': 'Lethal Harvest'},
    'CAT28404_Whisper_Nets.md': {'abbrev': 'WN', 'level': 2, 'name': 'Whisper Nets'},
    'CAT28450_Collapsing Now.md': {'abbrev': 'CN', 'level': 2, 'name': 'Collapsing Now'},
    'CAT28451_Power Plays.md': {'abbrev': 'PP', 'level': 2, 'name': 'Power Plays'},
    'CAT28452_Null_Value.md': {'abbrev': 'NV', 'level': 2, 'name': 'Null Value'},
    'CAT28453_Falling_Point.md': {'abbrev': 'FP', 'level': 2, 'name': 'Falling Point'},
    'CAT28455_Asphalt Jungles.md': {'abbrev': 'AJ', 'level': 2, 'name': 'Asphalt Jungles'},
    'Shadowrun_6e_Catalyst_Game_Labs_Risks_&_Rewards_CAT28454OEF2025.md': {'abbrev': 'RR', 'level': 2, 'name': 'Risks and Rewards'},
    'Shadowrun_6e_Catalyst_Game_labs_Desert_Wars_01_Para_Bellum_E_CAT28807SOEF2026.md': {'abbrev': 'DW1', 'level': 2, 'name': 'Desert Wars 1: Para Bellum'},
    'SR6E - Desert Wars 02 Cry Havoc.md': {'abbrev': 'DW2', 'level': 2, 'name': 'Desert Wars 2: Cry Havoc'},
    'SHadowrun 6E - Margin Calls.md': {'abbrev': 'MC', 'level': 2, 'name': 'Margin Calls'},
    'Shadowrun - Seoul Survivor (Republic of Korea Data Download).md': {'abbrev': 'SEOUL', 'level': 2, 'name': 'Seoul Survivor'},
    'CAT28510_Shadow_Cast.md': {'abbrev': 'SC', 'level': 2, 'name': 'Shadow Cast'},
    'CAT28513_Shoot_Straight.md': {'abbrev': 'SSt', 'level': 2, 'name': 'Shoot Straight'},
    'CAT28516_Tarnished_Star.md': {'abbrev': 'TS', 'level': 2, 'name': 'Tarnished Star'},
    'E-CAT28800S_Lifestyles_of_the_Shadowy_and_Infamous.md': {'abbrev': 'LSI', 'level': 2, 'name': 'Lifestyles of the Shadowy and Infamous'},
    'E-CAT28801S_Bestial_Nature.md': {'abbrev': 'BN', 'level': 2, 'name': 'Bestial Nature'},
    'E-CAT28802S_Easy_Come_Easy_Go.md': {'abbrev': 'ECEG', 'level': 2, 'name': 'Easy Come Easy Go'},
    'E-CAT28803S_That_Old_Voodoo.md': {'abbrev': 'TOV', 'level': 2, 'name': 'That Old Voodoo'},
    'E-CAT28805S_Dealers_of_Death.md': {'abbrev': 'DD', 'level': 2, 'name': 'Dealers of Death'},
    'E-CAT28840S_Age of Rust.md': {'abbrev': 'AR', 'level': 2, 'name': 'Age of Rust'},
    'E-CAT28880S_Lofwyrs_Legions.md': {'abbrev': 'LL', 'level': 2, 'name': 'Lofwyr\'s Legions'},
    'E-CAT28881S_Ingentis Athletes.md': {'abbrev': 'IA', 'level': 2, 'name': 'Ingentis Athletes'},
    'CAT28000B_SR6 Berlin Edition.md': {'abbrev': '6WB', 'level': 3, 'name': 'Berlin Edition'},
    'CAT28000S_SR6 Core City Edition Seattle.md': {'abbrev': '6WS', 'level': 3, 'name': 'City Edition: Seattle'},
    'Shadowrun_CGL_Sixth_Edition_Shadowrun_Sixth_World_Core_Rulebook.md': {'abbrev': 'SR6H', 'level': 3, 'name': 'City Edition: Hong Kong'},
    'Shadowrun_CGL_Sixth_Edition_Québec_The_Northern_Lily_OEF,_2026_06.md': {'abbrev': 'QNL', 'level': 2, 'name': 'Québec: The Northern Lily'},
    'Shadowrun_CGL_Sixth_Edition_Quebec_The_Northern_Lily_OEF,_2026_06.md': {'abbrev': 'QNL', 'level': 2, 'name': 'Québec: The Northern Lily'},
    'CAT28012_State_of_the_Art_2084.md': {'abbrev': 'SOTA84', 'level': 2, 'name': 'State of the Art 2084'},
    'SR6E - State of the Art 2084.md': {'abbrev': 'SOTA84', 'level': 2, 'name': 'State of the Art 2084'},
    '6we Matrix FAQ.md': {'abbrev': 'MFAQ', 'level': 4, 'name': '6we Matrix FAQ'},
    'Shadowrun Missions Gamemaster Primer.md': {'abbrev': 'GMP', 'level': 4, 'name': 'Shadowrun Missions Gamemaster Primer'},
    'SR6-Character-Conversion-Guide-v1.md': {'abbrev': 'CCG', 'level': 4, 'name': 'Character Conversion Guide v1'},
    'Final Edit - Character Conversion Guide.md': {'abbrev': 'CCG2', 'level': 4, 'name': 'Character Conversion Guide (Final Edit)'},
    'CAT27454_NeoA Streetpedia.md': {'abbrev': 'NAS', 'level': 2, 'name': 'Neo-Anarchist Streetpedia'},
    'CAT28300_Cutting Black.md': {'abbrev': 'CB', 'level': 2, 'name': 'Cutting Black'},
    'CAT28304_The_Needles_Eye.md': {'abbrev': 'NE', 'level': 2, 'name': "The Needle's Eye"},
    'CAT28400_30 Nights.md': {'abbrev': '30N', 'level': 2, 'name': '30 Nights'},
    'CAT28401_Free_Seattle_Adventure.md': {'abbrev': 'FSA', 'level': 2, 'name': 'Free Seattle'},
    'CAT28402_Assassins Night.md': {'abbrev': 'AN', 'level': 2, 'name': "Assassin's Night"},
    'CAT28403_The Third Parallel.md': {'abbrev': 'TTP', 'level': 2, 'name': 'The Third Parallel'},
    'CAT28405_Final_Bets.md': {'abbrev': 'FB', 'level': 2, 'name': 'Final Bets'},
    'CAT28517_Mean_Streets.md': {'abbrev': 'MS', 'level': 2, 'name': 'Mean Streets'},
    'E-CAT28819S_Running_a_la_Carte.md': {'abbrev': 'RAC', 'level': 2, 'name': 'Running à la Carte'},
    'Shadowrun_CGL_Sixth_Edition_Explosive_Decompression_OEF,_2026_02.md': {'abbrev': 'ED', 'level': 2, 'name': 'Explosive Decompression'},
    'Shadowrun_CGL_Sixth_Edition_Los_Alamos_The_Secret_City_OEF,_2026.md': {'abbrev': 'LASC', 'level': 2, 'name': 'Los Alamos: The Secret City'},
    'Shadowrun_Los_Alamos_Cicada_Whisper.md': {'abbrev': 'LACW', 'level': 2, 'name': 'Los Alamos: Cicada Whisper'},
    'CAT28456_Dirtier.md': {'abbrev': 'DIRT', 'level': 2, 'name': 'Dirtier'},
    'Shadowrrun - Deus ex Arcana [Core Advanced Magical Rulebook].md': {'abbrev': 'DEA', 'level': 2, 'name': 'Deus ex Arcana'},
    'SR6_First_Taste_-_Top_Chef_New_Orleans.docx.md': {'abbrev': 'TCNO', 'level': 2, 'name': 'First Taste: Top Chef New Orleans'}
}

# Human-friendly CLI lookup aliases beyond each FILE_MAP entry's canonical `abbrev`.
BOOK_ALIASES: Dict[str, str] = {
    "companion": "CAT28005_Sixth_World_Companion.md",
    "bodyshop": "CAT28007_Body_Shop.md",
    "crb": "CAT28000S_SR6 Core City Edition Seattle.md",
    "core": "CAT28000S_SR6 Core City Edition Seattle.md",
    "seattle": "CAT28000S_SR6 Core City Edition Seattle.md",
    "berlin": "CAT28000B_SR6 Berlin Edition.md",
    "hack": "CAT28006_Hack_and_Slash.md",
    "doubleclutch": "CAT28004_Double Clutch.md",
    "firingsquad": "CAT28002_Firing Squad.md",
    "streetwyrd": "CAT28003_Street Wyrd.md",
    "collapsingnow": "CAT28450_Collapsing Now.md",
    "powerplays": "CAT28451_Power Plays.md",
    "nullvalue": "CAT28452_Null_Value.md",
    "fallingpoint": "CAT28453_Falling_Point.md",
    "whispernets": "CAT28404_Whisper_Nets.md",
    "smoothoperations": "CAT28009_Smooth_Operations.md",
    "deadlyarts": "CAT28011_Shadowrun_Deadly_Arts.md",
    "wildlife": "CAT28008_Wild_Life.md",
    "emeraldcity": "CAT28100_Emerald_City.md",
    "astralways": "CAT28101_Astral_Ways.md",
    "srm": "391504-Missions_SR6_Guide_v2_4.md",
    "missions": "391504-Missions_SR6_Guide_v2_4.md",
    "missionsguide": "391504-Missions_SR6_Guide_v2_4.md",
    "faq": "Shadowrun_Sixth_World_FAQ.md",
    "nofuture": "CAT27453_No Future 6E.md",
    "streetpedia": "CAT27454_NeoA Streetpedia.md",
    "krime": "E-CAT27002S_Krime Katalog.md",
    "dirtier": "CAT28456_Dirtier.md",
    "cicadawhisper": "Shadowrun_Los_Alamos_Cicada_Whisper.md",
}


def build_book_acronyms() -> Tuple[Dict[str, str], Dict[str, List[str]]]:
    """
    Derive primary acronym -> filename and acronym -> candidate filenames mappings
    from `FILE_MAP` plus `BOOK_ALIASES`.
    """
    acronyms: Dict[str, str] = {}
    candidates: Dict[str, List[str]] = {}

    for filename, meta in FILE_MAP.items():
        code = str(meta["abbrev"]).strip().lower().replace(" ", "").replace("_", "").replace("-", "")
        if not code:
            continue
        acronyms.setdefault(code, filename)
        bucket = candidates.setdefault(code, [])
        if filename not in bucket:
            bucket.append(filename)

    for alias, filename in BOOK_ALIASES.items():
        code = alias.strip().lower().replace(" ", "").replace("_", "").replace("-", "")
        if code in acronyms and filename not in candidates.get(code, []):
            raise ValueError(
                f"Sourcebook alias '{alias}' -> '{filename}' conflicts with canonical mapping '{acronyms[code]}'"
            )
        acronyms.setdefault(code, filename)
        bucket = candidates.setdefault(code, [])
        if filename not in bucket:
            bucket.append(filename)

    return acronyms, candidates
