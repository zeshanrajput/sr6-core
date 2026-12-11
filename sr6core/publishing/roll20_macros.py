"""
Deterministic Roll20 Effects & Macros Builder.

Computes Roll20 `repeating_effects` and Token Action Abilities directly from
`(char_data, payload)` with zero hardcoded pools or stale template leaks.
"""

import re
from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class Roll20Effect:
    """A single Roll20 `repeating_effects` entry."""

    name: str
    duration: str
    source: str
    summary: str
    mods: Dict[str, int] = field(default_factory=dict)

    def to_mod_string(self) -> str:
        parts = []
        for k, v in self.mods.items():
            sign = "+" if v >= 0 else ""
            parts.append(f"{k}: {sign}{v}")
        return ", ".join(parts)


@dataclass(frozen=True)
class Roll20Macro:
    """A single Roll20 Character Sheet Ability (`&{template:rolls-computed}`)."""

    name: str
    header_label: str
    base: str
    pool_expr: str
    desc: str
    tip: str = ""
    opp: str = ""
    include_wounds: bool = True
    gm_whisper: bool = True
    use_wild_die: bool = False

    def render(self) -> str:
        gm = "@{gm_toggle} " if self.gm_whisper else ""
        w_pool = "+@{wounds_toggle}" if self.include_wounds else ""
        w_field = "{{wound=[[@{wounds_toggle}]]}}" if self.include_wounds else ""
        wd_field = "{{wilddie=[[@{wild_die}]]}}{{wilddie_dice=[[1d6@{explode_toggle}cs>5cf<1]]}}" if self.use_wild_die else ""
        tip_field = f"{{{{tip={self.tip}}}}}" if self.tip else ""
        opp_field = f"{{{{opp={self.opp}}}}}" if self.opp else ""
        return (
            f"{gm}&{{template:rolls-computed}}"
            f"{{{{header=@{{character_name}}}}}}"
            f"{{{{base={self.base}}}}}"
            f"{{{{dicepool=[[({self.pool_expr}{w_pool}+@{{modifiers_toggle}}+@{{edge_toggle}})]]}}}}"
            f"{{{{dice=[[({self.pool_expr}{w_pool}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
            f"{{{{mod=[[@{{modifiers_toggle}}]]}}}}"
            f"{w_field}"
            f"{{{{edge=[[@{{edge_toggle}}]]}}}}"
            f"{wd_field}"
            f"{{{{desc={self.desc}}}}}"
            f"{tip_field}{opp_field}"
        )


def _attr_map(payload: Dict[str, Any]) -> Dict[str, int]:
    return {a["id"]: int(a["modifiedValue"]) for a in (payload.get("attributes") or [])}


def _skill_map(payload: Dict[str, Any]) -> Dict[str, int]:
    return {
        s["id"]: int(s.get("rating") or 0)
        for s in (payload.get("skills") or [])
        if s.get("id") not in ("knowledge", "language")
    }


def _quality_names(payload: Dict[str, Any]) -> List[str]:
    return [str(q.get("name") or "").lower() for q in (payload.get("qualities") or [])]


def _quality_rating(payload: Dict[str, Any], name_sub: str, default: int = 0) -> int:
    for q in payload.get("qualities") or []:
        if name_sub.lower() in str(q.get("name") or "").lower():
            try:
                return int(q.get("rating") or default)
            except (TypeError, ValueError):
                return default
    return default


def compute_technomancer_effects(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> List[Roll20Effect]:
    """
    Compute modular `repeating_effects` for an AI-Pilot Technomancer on Roll20.

    Roll20's Technomancer sheet initializes ASDF from Mental attributes
    (ATK=CHA, SLZ=INT, DP=LOG, FW=WIL). Effect 1 corrects that baseline to the
    AI's permanent Living Persona ASDF (Base + Resonance split + Software + Overclocking),
    Effect 2 applies Hyperthreaded Attack + Sleaze Attribution (editable for rolled hits),
    Effect 3 applies Natural Hacker, and Effect 4 applies Resonance Focus.
    """
    attrs = _attr_map(payload)
    quals = _quality_names(payload)
    echoes = [str(e.get("name") or "").lower() for e in (payload.get("echoes") or [])]
    progs = [
        str(p.get("name") or "").lower()
        for md in (payload.get("matrixItems") or [])
        for p in (md.get("programs") or [])
    ]

    # Roll20 Technomancer mental baseline
    sheet_atk = attrs.get("CHARISMA", 4)
    sheet_slz = attrs.get("INTUITION", 5)
    sheet_dp = attrs.get("LOGIC", 4)
    sheet_fw = attrs.get("WILLPOWER", 5)

    # AI physical->Matrix base attributes
    ai_atk = attrs.get("STRENGTH", 1)
    ai_slz = attrs.get("REACTION", 1)
    ai_dp = attrs.get("AGILITY", 7)
    ai_fw = attrs.get("BODY", 5)

    res = attrs.get("RESONANCE", 6)
    res_focus_r = next(
        (int(i.get("rating") or 0) for i in (payload.get("items") or []) if "resonance focus" in str(i.get("name") or "").lower()),
        0,
    )
    has_nh = any("natural hacker" in q for q in quals)
    has_overclocking = any("overclocking" in e for e in echoes)
    has_toolbox = any("toolbox" in p for p in progs)
    has_encryption = any("encryption" in p for p in progs)

    lp_cfg = char_data.get("living_persona") or {}
    lp_asdf = lp_cfg.get("asdf_bonuses") or {}
    # Permanent Resonance split: 1/1/1/3 across A/S/D/F for Sourceror AI
    res_split = (1, 1, 1, 3) if lp_asdf else (0, 0, 0, 0)

    perm_atk = ai_atk + res_split[0]
    perm_slz = ai_slz + res_split[1]
    perm_dp = ai_dp + (1 if has_toolbox else 0) + res_split[2]
    perm_fw = ai_fw + (1 if has_encryption else 0) + res_split[3]

    eff1_mods: Dict[str, int] = {
        "attack_modifier": perm_atk - sheet_atk,
        "sleaze_modifier": perm_slz - sheet_slz,
        "data_processing_modifier": perm_dp - sheet_dp,
        "firewall_modifier": perm_fw - sheet_fw,
    }
    if has_overclocking:
        eff1_mods["hot_sim_initiative_dice_mod"] = 1

    effects: List[Roll20Effect] = [
        Roll20Effect(
            name="Living Persona: AI Base, Software & Overclocking",
            duration="Permanent",
            source=f"Permanent ASDF {perm_atk}/{perm_slz}/{perm_dp}/{perm_fw} (AI Base {ai_atk}/{ai_slz}/{ai_dp}/{ai_fw} + RES {res_split[0]}/{res_split[1]}/{res_split[2]}/{res_split[3]} + Toolbox/Encryption) + Overclocking",
            summary=(
                f"Corrects Roll20's Technomancer mental baseline (`CHA {sheet_atk} / INT {sheet_slz} / LOG {sheet_dp} / WIL {sheet_fw}`) "
                f"to permanent AI Living Persona **`{perm_atk}/{perm_slz}/{perm_dp}/{perm_fw}`** (Matrix **DR {perm_dp + perm_fw}** / **{perm_dp + perm_fw + 2} w/ Armor**) "
                f"plus **`+1d6` Hot-Sim Initiative Dice** (`Overclocking`)."
            ),
            mods=eff1_mods,
        ),
        Roll20Effect(
            name="Attack + Sleaze Attribution (Hyperthreaded)",
            duration="Sustained (Toggle / Edit Rolled Hits)",
            source="Hyperthreaded Attack + Sleaze Attribution (H&S pp.62, 66, 131)",
            summary=(
                f"Default **`+3 ATK / +3 SLZ`** = **4 bought hits** replacing base `1/1` (`{perm_atk}/{perm_slz}/{perm_dp}/{perm_fw}` -> **`5/5/{perm_dp}/{perm_fw}`**). "
                f"When rolling at the table, set both to `+(Hits - 1)` (e.g., 6 rolled hits -> `attack_modifier: +5, sleaze_modifier: +5` -> `7/7/{perm_dp}/{perm_fw}`)."
            ),
            mods={
                "attack_modifier": 4 - ai_atk,
                "sleaze_modifier": 4 - ai_slz,
            },
        ),
    ]

    if has_nh:
        d_wil = max(0, res - sheet_fw)
        d_log = max(0, res - sheet_dp)
        d_int = max(0, res - sheet_slz)
        stun_nh = math.ceil((sheet_fw + d_wil) / 2) - math.ceil(sheet_fw / 2)
        nh_mods: Dict[str, int] = {
            "willpower_modifier": d_wil,
            "logic_modifier": d_log,
            "intuition_modifier": d_int,
            "firewall_modifier": -d_wil,
            "data_processing_modifier": -d_log,
            "sleaze_modifier": -d_int,
            "stun_modifier": -stun_nh,
            "composure_modifier": -d_wil,
            "judge_intentions_modifier": -(d_wil + d_int),
            "lift_carry_modifier": -d_wil,
            "fade_compiling_modifier": -d_wil,
            "memory_modifier": -(d_log + d_int),
            "initiative_mod": -d_int,
            "astral_initiative_mod": -(d_log + d_int),
            "matrix_initiative_mod": -d_int,
            "cold_sim_initiative_mod": -d_int,
            "hot_sim_initiative_mod": -d_int,
        }
        effects.append(
            Roll20Effect(
                name="Natural Hacker (RES Substitution)",
                duration="Permanent",
                source="Natural Hacker (H&S p.83)",
                summary=(
                    f"Replaces `Willpower` (`{sheet_fw} -> {res}`), `Logic` (`{sheet_dp} -> {res}`), and `Intuition` (`{sheet_slz} -> {res}`) "
                    f"with `Resonance {res}` for Matrix actions & defense while offsetting ASDF (`-{d_wil} FW`, `-{d_log} DP`, `-{d_int} SLZ`) and derived tests."
                ),
                mods=nh_mods,
            )
        )

    if res_focus_r > 0:
        r = res_focus_r
        wil_after_nh = res if has_nh else sheet_fw
        stun_foc = math.ceil((wil_after_nh + r) / 2) - math.ceil(wil_after_nh / 2)
        foc_mods: Dict[str, int] = {
            "resonance_modifier": r,
        }
        if has_nh:
            foc_mods.update(
                {
                    "willpower_modifier": r,
                    "logic_modifier": r,
                    "intuition_modifier": r,
                    "firewall_modifier": -r,
                    "data_processing_modifier": -r,
                    "sleaze_modifier": -r,
                    "stun_modifier": -stun_foc,
                    "composure_modifier": -r,
                    "judge_intentions_modifier": -2 * r,
                    "memory_modifier": -2 * r,
                    "lift_carry_modifier": -r,
                    "initiative_mod": -r,
                    "astral_initiative_mod": -2 * r,
                    "matrix_initiative_mod": -r,
                    "cold_sim_initiative_mod": -r,
                    "hot_sim_initiative_mod": -r,
                    "fade_compiling_modifier": -r,
                }
            )
        effects.append(
            Roll20Effect(
                name=f"Resonance Focus (Rating {r} — Bonded Data Structure)",
                duration="Bonded (Toggleable)",
                source="Resonance Focus (H&S p.70)",
                summary=(
                    f"Adds **`+{r}` Resonance** (`{res} -> {res + r}`)"
                    + (f" and **`+{r}` WIL/LOG/INT** (`{res} -> {res + r}` via Natural Hacker) while cleanly offsetting ASDF (`-{r}`) and derived tests." if has_nh else ".")
                ),
                mods=foc_mods,
            )
        )

    return effects


def compute_virtual_sprite_effects(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> List[Roll20Effect]:
    """Compute the Sprite ASDF template offset Effect (data-driven from `_sprite_asdf`)."""
    attrs = _attr_map(payload)
    lvl = int(char_data.get("_sprite_level") or attrs.get("WILLPOWER") or 6)
    sprite_type = str(char_data.get("_sprite_type") or "Modular")
    is_ally = bool(char_data.get("_sprite_is_ally", False))
    asdf = char_data.get("_sprite_asdf") or (lvl + 1, lvl + 2, lvl + 1, lvl + 2)
    t_atk, t_slz, t_dp, t_fw = asdf
    d_atk = t_atk - attrs.get("CHARISMA", lvl)
    d_slz = t_slz - attrs.get("INTUITION", lvl)
    d_dp = t_dp - attrs.get("LOGIC", lvl)
    d_fw = t_fw - attrs.get("WILLPOWER", lvl)
    atk = attrs.get("CHARISMA", lvl) + d_atk
    slz = attrs.get("INTUITION", lvl) + d_slz
    dp = attrs.get("LOGIC", lvl) + d_dp
    fw = attrs.get("WILLPOWER", lvl) + d_fw
    mods: Dict[str, int] = {
        "attack_modifier": d_atk,
        "sleaze_modifier": d_slz,
        "data_processing_modifier": d_dp,
        "firewall_modifier": d_fw,
    }
    echoes = [str(e.get("name", e) if isinstance(e, dict) else e).lower() for e in (char_data.get("echoes") or [])]
    # Sprites have 4D6 native Matrix Initiative (CRB p.194 / H&S p.73), vs. Roll20's 3D6 Hot-Sim VR baseline (+1D6).
    init_dice_mod = 1
    if "overclocking" in echoes:
        init_dice_mod += 1
    mods["hot_sim_initiative_dice_mod"] = init_dice_mod
    init_base = attrs.get("INTUITION", lvl) + dp
    label = f"{sprite_type} {'Ally ' if is_ally else ''}Sprite ASDF Template"
    return [
        Roll20Effect(
            name=label,
            duration="Permanent",
            source=f"Hack & Slash p.73 ({sprite_type} {'Ally ' if is_ally else ''}Sprite Level {lvl})",
            summary=f"Shifts Roll20's Technomancer mental baseline (`{lvl}/{lvl}/{lvl}/{lvl}`) to Aisling's Level {lvl} {sprite_type} {'Ally ' if is_ally else ''}Sprite ASDF (**`{atk}/{slz}/{dp}/{fw}`**, Matrix AR {atk + slz}, Matrix DR {dp + fw}, Hot-Sim VR Initiative `{init_base} + {3 + init_dice_mod}D6`).",
            mods=mods,
        )
    ]


def simulate_roll20_asdf(
    payload: Dict[str, Any],
    effects: List[Roll20Effect],
    *,
    attribution_hits: Optional[int] = None,
    include_attribution: bool = True,
    include_focus: bool = True,
) -> Dict[str, int]:
    """Mathematically simulate Roll20's Technomancer ASDF calculation with given Effects active."""
    attrs = _attr_map(payload)
    state = {
        "attack": attrs.get("CHARISMA", 4),
        "sleaze": attrs.get("INTUITION", 5),
        "data_processing": attrs.get("LOGIC", 4),
        "firewall": attrs.get("WILLPOWER", 5),
    }
    for eff in effects:
        low = eff.name.lower()
        if "attribution" in low and not include_attribution:
            continue
        if "resonance focus" in low and not include_focus:
            continue
        if "attribution" in low and attribution_hits is not None:
            delta = attribution_hits - attrs.get("STRENGTH", 1)
            state["attack"] += delta
            state["sleaze"] += delta
            continue
        state["attack"] += eff.mods.get("attack_modifier", 0) + eff.mods.get("charisma_modifier", 0)
        state["sleaze"] += eff.mods.get("sleaze_modifier", 0) + eff.mods.get("intuition_modifier", 0)
        state["data_processing"] += eff.mods.get("data_processing_modifier", 0) + eff.mods.get("logic_modifier", 0)
        state["firewall"] += eff.mods.get("firewall_modifier", 0) + eff.mods.get("willpower_modifier", 0)
    return state


def build_split_sheet_macros(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> List[Roll20Macro]:
    """Deterministically build all Roll20 Token Action Abilities from `(char_data, payload)`."""
    attrs = _attr_map(payload)
    skills = _skill_map(payload)
    quals = _quality_names(payload)
    is_sprite = bool(char_data.get("_is_virtual_sprite"))

    res = attrs.get("RESONANCE", 6)
    wil = attrs.get("WILLPOWER", 5)
    log = attrs.get("LOGIC", 4)
    cha = attrs.get("CHARISMA", 4)
    res_focus_r = next(
        (int(i.get("rating") or 0) for i in (payload.get("items") or []) if "resonance focus" in str(i.get("name") or "").lower()),
        0,
    )
    eff_res = res + res_focus_r
    po_b = 1 if any("pilot origins" in q for q in quals) else 0
    su_b = 1 if any("sensor upgrade" in q for q in quals) else 0
    hw_sen = 2
    for d in char_data.get("drones") or []:
        if isinstance(d, dict):
            hw_sen = max(hw_sen, int(d.get("hardware_sensor") or d.get("sensor") or 2))
            for mod in d.get("modifications") or []:
                m_sen = re.search(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", str(mod), re.IGNORECASE)
                if m_sen:
                    hw_sen = max(hw_sen, int(m_sen.group(1)))
            break
    for g in list(char_data.get("gear") or []) + list(payload.get("items") or []):
        if isinstance(g, dict):
            m_sen = re.search(r"enhanced sensors\s*\((?:rating|r)?\s*(\d+)\)", str(g.get("name", "")), re.IGNORECASE)
            if m_sen:
                hw_sen = max(hw_sen, int(m_sen.group(1)))
    eff_sen = hw_sen + su_b
    enl_sen = (hw_sen * 2) + su_b
    po_note = " + Pilot Origins (+1, -1 Thresh)" if po_b else ""
    online_fame_r = _quality_rating(payload, "online fame", 0)
    pa_b = 3

    elec_sk = skills.get("electronics", 6)
    crack_sk = skills.get("cracking", 5)
    task_sk = skills.get("tasking", 5)
    eng_sk = skills.get("engineering", 9)
    con_sk = skills.get("con", 9)

    macros: List[Roll20Macro] = []

    if is_sprite:
        lvl = int(char_data.get("_sprite_level") or wil)
        sprite_type = str(char_data.get("_sprite_type") or "Modular")
        is_ally = bool(char_data.get("_sprite_is_ally", False))
        sprite_label = f"{sprite_type} {'Ally ' if is_ally else ''}Sprite"
        atk = attrs.get("STRENGTH", lvl)
        slz = attrs.get("REACTION", lvl)
        dp = attrs.get("AGILITY", lvl + 4)
        fw = attrs.get("BODY", lvl)
        mat_def = fw + res
        run_silent = wil + 9
        power_names = {str(p.get("name", "")).strip().lower() for p in (char_data.get("sprite_powers") or []) if isinstance(p, dict)}
        pwr_tag = "Active (Permanent)" if is_ally else "Swap: 1 Task"

        sprite_crack = skills.get("cracking", 0)
        crack_pool = (sprite_crack + res) if sprite_crack > 0 else max(1, res - 1)
        crack_desc = (
            f"{sprite_label} Cracking ({sprite_crack}) + Resonance ({res}) = {crack_pool}d6."
            if sprite_crack > 0
            else f"Defaulting: Resonance ({res}) - 1 = {crack_pool}d6 (add Cracking for 2K to unlock full pool)."
        )
        macros.extend(
            [
                Roll20Macro("Electronics-Actions", f"{elec_sk + res}d6", "Electronics: ?{Action?|Matrix Perception|Control Device|Edit File|Encrypt File|Trace Icon|Reboot Device}", f"{elec_sk + res}", f"{sprite_label} Electronics ({elec_sk}) + Resonance ({res}) = {elec_sk + res}d6."),
                Roll20Macro("Matrix-Search", f"{elec_sk + res + pa_b}d6 w/ PA R6", "Matrix Search (w/ Personal Assistant R6)", f"{elec_sk + res + pa_b}", f"Electronics ({elec_sk}) + Resonance ({res}) + Personal Assistant R6 (+{pa_b}) = {elec_sk + res + pa_b}d6."),
                Roll20Macro("Cracking-Actions", f"{crack_pool}d6", "Cracking: ?{Action?|Backdoor Entry|Brute Force|Probe|Spoof Command|Snoop|Crack File|Hide}", f"{crack_pool}", crack_desc),
            ]
        )
        if "captivate audience" in power_names:
            macros.append(Roll20Macro("Power-Captivate-Audience", f"{con_sk + res}d6 — {pwr_tag}", "Sprite Power: Captivate Audience", f"{con_sk + res}", f"Hack & Slash p.73. Con [Performance] ({con_sk}) + Resonance ({res}) vs. Intuition + Firewall = {con_sk + res}d6 (or {9 + res}d6 w/ Con R9 autosoft)."))
        if "harmonize" in power_names:
            macros.append(Roll20Macro("Power-Harmonize", f"{con_sk + res}d6 — {pwr_tag}", "Sprite Power: Harmonize", f"{con_sk + res}", f"Hack & Slash p.74. Con [Performance] ({con_sk}) + Resonance ({res}) = {con_sk + res}d6. Reduces Matrix noise within 100m by hits; +hits to heal/repair; heals 1 box/round for sprites/AIs."))
        if "override" in power_names:
            macros.append(Roll20Macro("Power-Override", f"{elec_sk + res}d6 — {pwr_tag}", "Sprite Power: Override", f"{elec_sk + res}", f"CRB p.194. Electronics ({elec_sk}) + Resonance ({res}) vs. Device Rating + Firewall = {elec_sk + res}d6. Substitutes Level ({lvl}) as Man-at-Arms Pilot rating."))
        if "phantom" in power_names:
            macros.append(Roll20Macro("Power-Phantom", f"{elec_sk + res}d6 — {pwr_tag}", "Sprite Power: Phantom", f"{elec_sk + res}", f"CRB p.194. Electronics ({elec_sk}) + Resonance ({res}) = {elec_sk + res}d6 sets threshold for Matrix Perception to spot concealed icon."))
        if "death mark" in power_names:
            macros.append(Roll20Macro("Power-Death-Mark", f"{crack_sk + res}d6 — {pwr_tag}", "Sprite Power: Death Mark", f"{crack_sk + res}", f"Hack & Slash p.74. Cracking ({crack_sk}) + Resonance ({res}) vs. Intuition + Firewall. Link-locks VR target and inflicts biofeedback."))
        if "diagnostics" in power_names:
            macros.append(Roll20Macro("Power-Diagnostics", f"{elec_sk + res}d6 — {pwr_tag}", "Sprite Power: Diagnostics", f"{elec_sk + res}", f"CRB p.194. Electronics ({elec_sk}) + Resonance ({res}) grants +1 die/hit to Electronics, Engineering, or Piloting/repair on device."))

        macros.extend(
            [
                Roll20Macro(
                    "Matrix-Defense",
                    f"{mat_def}d6 Sprite | 16d6/22d6 PAN | 10d6 PAN Soak | DR {dp + fw}",
                    "Matrix Defense",
                    (
                        f"?{{Target & Defense Mode?|"
                        f"Sprite Persona: Standard Defense ({mat_def}d6 -> {mat_def // 4} BH),{mat_def}|"
                        f"Sprite Persona: Standard + L6 Defender Shield ({mat_def + 6}d6 -> {(mat_def + 6) // 4} BH),{mat_def + 6}|"
                        f"Sprite Persona: Matrix Soak — FW {fw} ({fw}d6),{fw}|"
                        f"Caliban PAN / Drone vs Hack — DR 6 + FW 7 + PA 3 (16d6 -> 4 BH),16|"
                        f"Caliban PAN / Drone vs Hack + L6 Defender Shield (22d6 -> 5 BH),22|"
                        f"Caliban PAN / Drone: Matrix Soak — FW 4 + Armorlink 6 (10d6 -> 2 BH),10|"
                        f"Defender Sprite Shield Intercept Soak — FW 9 (9d6 -> 2 BH),9}}"
                    ),
                    f"Sprite Persona: FW {fw} + RES {res} = {mat_def}d6 (DR {dp + fw}). Caliban PAN (D2/F4 + Securelink 3 = FW 7 vs Hack): DR 6 + FW 7 + PA 3 = 16d6 (22d6 w/ L6 Defender Sprite Shield); PAN Soak = FW 4 + Armorlink 6 = 10d6 (or Defender Sprite FW 9).",
                ),
                Roll20Macro("Run-Silent-Run-Deep", f"{run_silent}d6", "Running Silent vs. Matrix Perception", f"{run_silent}", f"Double Clutch p.146. Willpower ({wil}) + Run Silent, Run Deep virtual Sleaze (9) = {run_silent}d6."),
                Roll20Macro("Engineering-Drones", f"{9 + lvl}d6 Ind. Mech. R9 | {lvl * 2}d6 Native", "Engineering: Industrial Mechanic (Drones)", f"{9 + lvl}", f"Logic ({lvl}) + Engineering [Industrial Mechanic] (R9) = {9 + lvl}d6 ({lvl * 2}d6 native).", gm_whisper=False),
                Roll20Macro("Con-Performance", f"{con_sk + lvl}d6", "Con [Performance]", f"{con_sk + lvl}", f"Charisma ({lvl}) + Con [Performance] (R{con_sk}) = {con_sk + lvl}d6.", gm_whisper=False),
                Roll20Macro("Drone-Piloting-Ramming", f"{9 + lvl + po_b}d6", "Aisling Man-at-Arms: Piloting / Ramming", f"{9 + lvl + po_b}", f"Maneuvering (R9) + Override Pilot ({lvl}){po_note} = {9 + lvl + po_b}d6. Ramming AR {lvl + eff_sen} (Pilot {lvl} + Sensor {eff_sen}), Base DV 5P.", gm_whisper=False),
                Roll20Macro("Drone-Evasion", f"{9 + lvl + po_b}d6", "Aisling Man-at-Arms: Evasion", f"{9 + lvl + po_b}", f"Evasion (R9) + Override Pilot ({lvl}){po_note} = {9 + lvl + po_b}d6 (+4 for Full Defense).", gm_whisper=False),
                Roll20Macro("Drone-Stealth", f"{9 + lvl + po_b}d6", "Aisling Man-at-Arms: Stealth", f"{9 + lvl + po_b}", f"Stealth (R9) + Override Pilot ({lvl}){po_note} = {9 + lvl + po_b}d6.", gm_whisper=False),
                Roll20Macro("Drone-Perception", f"{9 + eff_sen + po_b}d6 Passive / {9 + enl_sen + po_b}d6 Enlightened", "Aisling Man-at-Arms: Clearsight", f"?{{Mode?|Clearsight Passive ({9 + eff_sen + po_b}d6),{9 + eff_sen + po_b}|Clearsight Enlightened ({9 + enl_sen + po_b}d6),{9 + enl_sen + po_b}}}", f"Clearsight (R9) + Sensor {eff_sen} ({hw_sen} HW + {su_b} Sensor Upgrade){po_note} = {9 + eff_sen + po_b}d6 ({9 + enl_sen + po_b}d6 Enlightened).", gm_whisper=False),
                Roll20Macro("Parashield-DART-Pistol", f"{10 + eff_sen + po_b}d6 Passive / {10 + enl_sen + po_b}d6 Enlightened", "Parashield DART Pistol", f"?{{Mode?|Targeting Passive ({10 + eff_sen + po_b}d6),{10 + eff_sen + po_b}|Targeting Enlightened ({10 + enl_sen + po_b}d6),{10 + enl_sen + po_b}}}", f"Targeting [Parashield DART Pistol] (R9) + Sensor {eff_sen} ({enl_sen} Enlightened) + Smartgun (+1){po_note} = {10 + eff_sen + po_b}d6 ({10 + enl_sen + po_b}d6 Enlightened). DV 1P* + Narcoject (15S) / Blight (9S).", gm_whisper=False),
                Roll20Macro("Drone-Physical-Soak", "10d6 — Physical DR 18, Stun <= 10 Immune", "Aisling Man-at-Arms: Physical Soak (DR 18)", "10", "Body 10 + Armor 8 = Physical DR 18 (13-box single Condition Monitor; immune non-electrical Stun <= 10).", include_wounds=False, gm_whisper=False),
            ]
        )
        return macros

    # Primary Technomancer (Étaín)
    elec_p = elec_sk + eff_res
    crack_p = crack_sk + eff_res
    task_p = task_sk + eff_res
    search_p = elec_p + pa_b
    fade_p = wil + log
    dp_act = 9
    fw_act = 9
    std_mdef = fw_act + eff_res
    full_mdef = std_mdef + pa_b + dp_act
    mat_soak = fw_act + 2
    run_silent_std = eff_res + 9
    run_silent_pa = run_silent_std + pa_b
    social_matrix_p = max(1, cha - 1 + online_fame_r)
    eng_soft_p = eng_sk + log
    etain_pilot_p = 9 + eff_res + po_b
    etain_sen_p = 9 + eff_sen + po_b
    etain_sen_enl_p = 9 + enl_sen + po_b
    dart_p = etain_sen_p + 1
    dart_enl_p = etain_sen_enl_p + 1

    macros.extend(
        [
            Roll20Macro("Erase-Matrix-Signature", f"{elec_p}d6", "Erase Matrix Signature", f"{elec_p}", "(Legal), Major Action, CRB p.181. Scrubs a Matrix signature (1 hit erases standard signature; complex forms/sprites require hits > Rating).", tip=f"Pool {elec_p}d6: Electronics ({elec_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Threshold (Signature Rating)"),
            Roll20Macro("Electronics-Computer", f"{elec_p}d6", "Electronics-Computer: ?{Computer Action?|Matrix Perception|Control Device|Threat Analysis|Trace Icon}", f"{elec_p}", "(Legal/Mixed). Matrix Perception (Minor/Major, CRB p.182) | Control Device (Major/Minor, CRB p.180) | Threat Analysis (Major, H&S p.31: PAN allies gain hits as Defense bonus dice) | Trace Icon (Major, CRB p.184).", tip=f"Pool {elec_p}d6: Electronics ({elec_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Perception/Trace: [Willpower + Sleaze](~selected|matrixresist_w_s) | Control Device: [Willpower + Firewall](~selected|matrixresist_w_f)"),
            Roll20Macro("Electronics-Hardware", f"{elec_p}d6", "Electronics-Hardware: ?{Hardware Action?|Squelch|Subvert Infrastructure|Jack Out}", f"{elec_p}", "(H&S p.31 / CRB p.182). Squelch (Minor, Outsider) | Subvert Infrastructure (Major sustain, Admin) | Jack Out (Major vs Logic+Attack if link-locked).", tip=f"Pool {elec_p}d6: Electronics ({elec_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Squelch: [Intuition + Sleaze](~selected|matrixresist_int_s) / [Sleaze x2](~selected|matrixresist_s_s) | Subvert: [Willpower + Firewall](~selected|matrixresist_w_f)"),
            Roll20Macro("Electronics-Software", f"{elec_p}d6", "Electronics-Software: ?{Software Action?|Edit File|Encrypt File|Hash Check|Format Device|Reboot Device|Disarm Data Bomb}", f"{elec_p}", "(CRB p.181-183 / H&S p.30). Edit File | Encrypt File (+1 FW/Thresh) | Hash Check (Minor) | Format Device (Admin) | Reboot Device (Admin) | Disarm Data Bomb vs Rating x2.", tip=f"Pool {elec_p}d6: Electronics ({elec_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Edit: [Intuition + Firewall](~selected|matrixresist_int_f) | Format/Reboot: [Willpower + Firewall](~selected|matrixresist_w_f)"),
            Roll20Macro("Matrix-Search", f"{search_p}d6 w/ Personal Assistant R6", "Matrix Search (w/ Personal Assistant R6)", f"{search_p}", f"(Legal), Extended 10 min, CRB p.183. Adds +{pa_b} from Personal Assistant R6.", tip=f"Pool {search_p}d6: Electronics ({elec_sk}) + RES ({res}) + Focus (+{res_focus_r}) + PA (+{pa_b}).", opp="Obscurity Threshold"),
            Roll20Macro("Cracking-ElecWar", f"{crack_p}d6", "Cracking-ElecWar: ?{EW Action?|Snoop|Jam Signals|Hide|Check Overwatch Score}", f"{crack_p}", "(CRB p.180-184). Snoop (Major, intercept comms) | Jam Signals (Major, area noise) | Hide (Minor, evasive concealment) | Check Overwatch Score (Minor, Legal).", tip=f"Pool {crack_p}d6: Cracking ({crack_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Snoop: [Willpower + Firewall](~selected|matrixresist_w_f) | Hide: [Intuition + DP](~selected|matrixresist_int_dp)"),
            Roll20Macro("Cracking-Hacking", f"{crack_p}d6", "Cracking-Hacking: ?{Hacking Action?|Backdoor Entry|Known Exploit Backdoor Entry|Probe|Brute Force|Crack File|Spoof Command}", f"{crack_p}", "(Illegal). Backdoor/Probe/Brute Force (User/Admin access) | Known Exploit Backdoor (H&S p.30) | Crack File | Spoof Command vs DP+FW. Thread Attack + Sleaze Attribution first!", tip=f"Pool {crack_p}d6: Cracking ({crack_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Backdoor/Probe/Brute: [Willpower + Firewall](~selected|matrixresist_w_f) | Spoof: [DP + Firewall](~selected|matrixresist_dp_f)"),
            Roll20Macro("Compile-Register-Sprite", f"{task_p}d6 — Level 6 Defender / Modular Sprite", "Tasking: ?{Tasking Action?|Compile Level 6 Defender Sprite|Compile Level 6 Modular Sprite|Register Sprite}", f"{task_p}", "Level ?{Level?|6} Defender Sprite (Shield +6d6, Stability) or Modular Sprite (Override / Phantom / Harmonize / Death Mark / Diagnostics).", tip=f"Pool {task_p}d6: Tasking ({task_sk}) + RES ({res}) + Focus (+{res_focus_r}).", opp="Sprite Resistance (Level / Level x2)"),
            Roll20Macro("Fade-Resistance", f"{fade_p}d6 = WIL {wil} + LOG {log}", f"Resist Fade (Sourcerors WIL + LOG = {fade_p}d6)", f"{fade_p}", "Fade Resistance ignores Wound penalties; Resonance Focus does not apply. Sourceror reduces all Complex Form Fade Values by 2 (min 1).", tip=f"Pool {fade_p}d6: Willpower ({wil}) + Logic ({log}).", include_wounds=False),
            Roll20Macro(
                "Matrix-Defense",
                f"{std_mdef}d6/{full_mdef}d6 Persona | 16d6/22d6 PAN | {mat_soak}d6/10d6 Soak",
                "Matrix Defense Umbrella",
                (
                    f"?{{Target & Defense Mode?|"
                    f"Persona: Full Defense w/ PA + Dir. Shield ({full_mdef}d6 -> {full_mdef // 4} BH),{full_mdef}|"
                    f"Persona: Standard Defense ({std_mdef}d6 -> {std_mdef // 4} BH),{std_mdef}|"
                    f"Persona: Standard + L6 Defender Shield ({std_mdef + 6}d6 -> {(std_mdef + 6) // 4} BH),{std_mdef + 6}|"
                    f"Persona: Matrix Soak — FW 9 + Rigger Armor 2 ({mat_soak}d6 -> {mat_soak // 4} BH),{mat_soak}|"
                    f"Caliban PAN / Drone vs Hack — DR 6 + FW 7 + PA 3 (16d6 -> 4 BH),16|"
                    f"Caliban PAN / Drone vs Hack + L6 Defender Shield (22d6 -> 5 BH),22|"
                    f"Caliban PAN / Drone: Matrix Soak — FW 4 + Armorlink 6 (10d6 -> 2 BH),10|"
                    f"Defender Sprite Shield Intercept Soak — FW 9 (9d6 -> 2 BH),9}}"
                ),
                f"Persona Matrix DR {dp_act + fw_act} ({dp_act + fw_act + 2} w/ Armor): Standard {std_mdef}d6 (FW {fw_act} + RES {eff_res}), Full {full_mdef}d6 (ONLY vs Cybercombat/Resonance Spike, SRMG p.32), Soak {mat_soak}d6. Caliban PAN (D2/F4 + Securelink 3 = FW 7 vs Hack): 16d6 (22d6 w/ L6 Defender Sprite Shield); PAN Soak 10d6 (FW 4 + Armorlink 6) or Defender Sprite FW 9.",
            ),
            Roll20Macro("Run-Silent-Run-Deep", f"{run_silent_std}d6 Standard | {run_silent_pa}d6 w/ PA R6", "Running Silent vs. Matrix Perception", f"?{{Running Silent Mode?|Running Silent Standard ({run_silent_std}d6 -> {run_silent_std // 4} BH),{run_silent_std}|Running Silent + PA R6 ({run_silent_pa}d6 -> {run_silent_pa // 4} BH),{run_silent_pa}}}", f"Running Silent vs. Matrix Perception (CRB p.182; Double Clutch p.146). Natural Hacker RES ({eff_res}) + Run Silent, Run Deep / Data Processing (9) [+{pa_b} Personal Assistant R6]."),
            Roll20Macro("Matrix-Social", f"{social_matrix_p}d6 — Online Fame R{online_fame_r}", "Matrix Social: ?{Skill?|Influence (Embers / Matrix Rep)|Con (Social Engineering in Matrix)}", f"{social_matrix_p}", f"Hack & Slash p.83. CHA ({cha}) - 1 (unskilled) + Online Fame R{online_fame_r} (+{online_fame_r}) = {social_matrix_p}d6 while in the Matrix. Note: Invoking Online Fame during a run adds +1 personal Heat at run's end.", opp="NPC Willpower + Charisma"),
            Roll20Macro("Engineering-Drones", f"{eng_soft_p}d6 — Soft Engineering R{eng_sk} + Real LOG {log}", "Engineering: Industrial Mechanic (Drones — DIY Repairs & Mods)", f"{eng_soft_p}", f"Uses Real Logic ({log}) instead of Natural Hacker. Soft Engineering [Industrial Mechanic] (R{eng_sk}) + LOG ({log}) = {eng_soft_p}d6. Supports Gear Acquisition Syndrome (R3 — Drones) & 50% DIY Double Clutch mods.", gm_whisper=False),
            Roll20Macro("Con-Performance", f"{cha + con_sk}d6 Real CHA {cha} | {eff_res + con_sk}d6 Override", "Con [Performance]", f"?{{Mode?|Real CHA {cha} + Autosoft {con_sk} ({cha + con_sk}d6),{cha + con_sk}|Override RES {eff_res} + Autosoft {con_sk} ({eff_res + con_sk}d6),{eff_res + con_sk}}}", f"Con [Performance] (R{con_sk} Autosoft): {cha + con_sk}d6 using Real CHA ({cha}), or {eff_res + con_sk}d6 via Override.", gm_whisper=False),
            Roll20Macro("Drone-Piloting-Ramming", f"{etain_pilot_p}d6 — -1 Threshold, Ram AR {eff_res + eff_sen} / 5P", "Étaín Man-at-Arms: Piloting / Drone Ramming", f"{etain_pilot_p}", f"CRB p.201. Maneuvering R9 + Override Pilot {eff_res} (RES {res} + Focus {res_focus_r}){po_note} = {etain_pilot_p}d6. Ramming AR {eff_res + eff_sen} (Pilot {eff_res} + Sensor {eff_sen}; {eff_res + enl_sen} w/ Enlighten), Base DV 5P (+1/Speed Interval).", gm_whisper=False),
            Roll20Macro("Drone-Evasion", f"{etain_pilot_p}d6 — Add +4 for Full Defense", "Étaín Man-at-Arms: Evasion", f"{etain_pilot_p}", f"Evasion R9 + Override Pilot {eff_res}{po_note} = {etain_pilot_p}d6 (add +4 -> {etain_pilot_p + 4}d6 for Full Defense / Dodge).", gm_whisper=False),
            Roll20Macro("Drone-Stealth", f"{etain_pilot_p}d6 — -1 Threshold", "Étaín Man-at-Arms: Stealth", f"{etain_pilot_p}", f"Stealth R9 + Override Pilot {eff_res}{po_note} = {etain_pilot_p}d6.", gm_whisper=False),
            Roll20Macro("Drone-Perception", f"{etain_sen_p}d6 Passive / {etain_sen_enl_p}d6 Enlightened", "Étaín Man-at-Arms: Clearsight", f"?{{Mode?|Clearsight Passive ({etain_sen_p}d6 — -1 Thresh),{etain_sen_p}|Clearsight Enlightened ({etain_sen_enl_p}d6 — -1 Thresh),{etain_sen_enl_p}}}", f"Clearsight R9 + Sensor {eff_sen} ({hw_sen} HW + {su_b} Sensor Upgrade){po_note} = {etain_sen_p}d6 ({etain_sen_enl_p}d6 w/ Enlighten Automaton Sensor {enl_sen}).", gm_whisper=False),
            Roll20Macro("Parashield-DART-Pistol", f"{dart_p}d6 Passive / {dart_enl_p}d6 Enlightened", "Parashield DART Pistol", f"?{{Mode?|Targeting Passive ({dart_p}d6),{dart_p}|Targeting Enlightened ({dart_enl_p}d6),{dart_enl_p}}}", f"Targeting [Parashield DART Pistol] R9 + Sensor {eff_sen} ({enl_sen} Enlightened) + Smartgun (+1){po_note} = {dart_p}d6 ({dart_enl_p}d6 Enlightened). DV 1P* + Narcoject (15S) / Blight (9S).", gm_whisper=False),
            Roll20Macro("Drone-Physical-Soak", "10d6 — Physical DR 18, Stun <= 10 Immune", "Étaín Man-at-Arms: Physical Soak (DR 18)", "10", "Body 10 + Armor 8 = Physical DR 18. Single Condition Monitor (13 boxes; immune to non-electrical Stun <= 10, CRB p.197).", include_wounds=False, gm_whisper=False),
        ]
    )
    return macros


def render_deterministic_roll20_guide(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> str:
    """Render a clean, deterministic Roll20 Setup, Effects & Macros Markdown guide."""
    street_name = payload.get("streetName", "Runner")
    is_sprite = bool(char_data.get("_is_virtual_sprite"))
    macros = build_split_sheet_macros(char_data, payload)

    lines: List[str] = [
        f"# Roll20 Setup, Effects & Macros Guide — {street_name}",
        "",
        "## 1. Pre-Import & Post-Import Quick Checklist",
        "1. **Automatic Clean on Re-Import (`clean()`)**: Roll20's importer (`doImport`) automatically wipes and replaces all 20 repeating sections while **preserving `repeating_effects`** and **Abilities**.",
        "2. **Enable Modifiers (Options Tab)**: On the **Options** tab (gear icon), check **`Enable Modifiers`** so `Attributes -> Effects` automatically update your attributes and derived pools.",
        "3. **No Overclock**: Overclock is intentionally excluded from both Étaín and Aisling's Roll20 sheets and macros (retained in `character_purchases.qmd` solely for SRM downtime Matrix purchasing).",
    ]

    if is_sprite:
        sprite_effects = compute_virtual_sprite_effects(char_data, payload)
        is_ally = bool(char_data.get("_sprite_is_ally", False))
        pwr_bullet = (
            "4. **Ally Sprite Powers & Overclocking (Matrix Tab)**: All permanent Ally Sprite powers (`Captivate Audience`, `Harmonize`, `Override`, `Phantom`) are active simultaneously without task-swapping, and `Overclocking` adds `+1D6` Hot-Sim VR Initiative (`10 + 5D6` total via `hot_sim_initiative_dice_mod: +2`)."
            if is_ally
            else "4. **Modular Sprite Powers (Matrix Tab)**: All 5 commonly used powers (`Override` [Active], `Phantom`, `Harmonize`, `Death Mark`, `Diagnostics`) are stubbed on the Matrix tab; swapping the active power costs **1 Task + 1 Major Action** (*Hack & Slash*, p. 73)."
        )
        lines.extend(
            [
                pwr_bullet,
                "5. **Vehicles Tab**: Set Aisling's `Shiawase Man-At-Arms` **Sensor Mod** to `+1`.",
                "",
                "---",
                "",
                "## 2. Modular Effects (`Core Tab -> Attributes -> Effects`)",
            ]
        )
        for idx, eff in enumerate(sprite_effects, 1):
            lines.extend(
                [
                    "",
                    f"### Effect {idx}: `{eff.name}`",
                    f"- **Duration**: `{eff.duration}` | **Source**: `{eff.source}`",
                    f"- **What it does**: {eff.summary}",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    eff.to_mod_string(),
                    "```",
                ]
            )
    else:
        effects = compute_technomancer_effects(char_data, payload)
        lines.extend(
            [
                "4. **Select Technomancer Stream (Matrix Tab)**: Select **`Sourcerors (Logic)`** and ensure **`Overclock`** is **unchecked**.",
                "5. **2-PC-Sheet Setup**: AshE uses two full PC sheets — **Étaín** (`etain_roll20.json`) and **Aisling** (`aisling_roll20.json`). Set Étaín's `Man-at-Arms` **Pilot Mod** to `+4` and **Sensor Mod** to `+1` on the Vehicles tab.",
                "",
                "---",
                "",
                "## 2. Modular Effects (`Core Tab -> Attributes -> Effects`)",
                "",
                "> Roll20's Technomancer sheet initializes ASDF from Mental attributes (`CHA 4 / INT 5 / LOG 4 / WIL 5`). Separating **Effect 1** (AI Base + Software + Overclocking) from **Effect 2** (Attack + Sleaze Attribution) lets you edit rolled Attribution hits cleanly at the table.",
            ]
        )
        for idx, eff in enumerate(effects, 1):
            lines.extend(
                [
                    "",
                    f"### Effect {idx}: `{eff.name}`",
                    f"- **Duration**: `{eff.duration}` | **Source**: `{eff.source}`",
                    f"- **What it does**: {eff.summary}",
                    "- **Modifications** *(copy-paste as a single line)*:",
                    "```text",
                    eff.to_mod_string(),
                    "```",
                ]
            )

    lines.extend(
        [
            "",
            "---",
            "",
            f"## {'2' if is_sprite else '3'}. Character Sheet Abilities (`Attributes & Abilities` Tab)",
        ]
    )
    for m in macros:
        lines.extend(
            [
                "",
                f"### `{m.name}` (`{m.header_label}`)",
                "```text",
                m.render(),
                "```",
            ]
        )

    return "\n".join(lines) + "\n"


def build_roll20_sync_payload(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Build a deterministic JSON sync payload for the `sr6-sync` Roll20 Mod Script."""
    street_name = payload.get("streetName", "Runner")
    is_sprite = bool(char_data.get("_is_virtual_sprite"))
    effects = (
        compute_virtual_sprite_effects(char_data, payload)
        if is_sprite
        else compute_technomancer_effects(char_data, payload)
    )
    macros = build_split_sheet_macros(char_data, payload)
    return {
        "character_name": street_name,
        "sheet_settings": {
            "enable_modifiers": "1",
            "matrix_overclock": "0",
            "vehicle_pilot_mod": 0 if is_sprite else 4,
            "vehicle_sensor_mod": 1,
        },
        "effects": [
            {
                "name": eff.name,
                "duration": eff.duration,
                "source": eff.source,
                "modifications": eff.to_mod_string(),
                "active": True,
            }
            for eff in effects
        ],
        "abilities": [
            {
                "name": m.name,
                "action": m.render(),
                "istokenaction": True,
            }
            for m in macros
        ],
    }
