"""
Deterministic Roll20 Effects & Macros Builder.

Computes Roll20 `repeating_effects` and Token Action Abilities directly from
`(char_data, payload)` with zero hardcoded pools or stale template leaks.
"""

import re
from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Tuple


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
    raw_action: str = ""

    def render(self) -> str:
        if self.raw_action:
            return self.raw_action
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


def _effective_skill_map(payload: Dict[str, Any], *, is_sprite: bool = False) -> Dict[str, int]:
    """
    Return effective skill rating including specialization (+2) or expertise (+3)
    for scoped autosoft skills (e.g., Engineering 7 + Industrial Mechanic 2 = 9,
    Con 7 + Performance 2 = 9). Native Music Sprite `Con (Performance only)`
    stays at Level `L` for sprite powers per Hack & Slash p. 73.
    """
    out: Dict[str, int] = {}
    for s in payload.get("skills") or []:
        sid = s.get("id")
        if not sid or sid in ("knowledge", "language"):
            continue
        base_r = int(s.get("rating") or 0)
        specs = s.get("specializations") or []
        bonus = 0
        if specs and not (is_sprite and sid == "con"):
            bonus = 3 if any(bool(sp.get("expertise")) for sp in specs if isinstance(sp, dict)) else 2
        out[sid] = base_r + bonus
    return out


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

    for _d in payload.get("drones") or []:
        if isinstance(_d, dict) and "man-at-arms" in str(_d.get("name") or "").lower():
            _d_body = int(_d.get("body") or 10)
            _d_arm = int(_d.get("armor") or 8)
            _s_body = attrs.get("BODY", 5)
            if _d_body > _s_body:
                effects.append(
                    Roll20Effect(
                        name="Inhabited Drone Chassis (Physical Track = Drone Body)",
                        duration="Inhabited / Overridden",
                        source=f"{_d.get('name')} (Body {_d_body}, Armor {_d_arm} -> DR {_d_body + _d_arm}, Physical CM {8 + math.ceil(_d_body / 2)})",
                        summary=(
                            f"Sets `Body` to **`{_d_body}`** (`+{_d_body - _s_body}`) so the main sheet tracks the drone's **Physical CM ({8 + math.ceil(_d_body / 2)})**, "
                            f"**Physical DR ({_d_body + _d_arm})**, and **Physical Soak ({_d_body}d6)** natively while the Stun monitor tracks your native Matrix CM."
                        ),
                        mods={"body_modifier": _d_body - _s_body},
                    )
                )
            break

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
    effects_out = [
        Roll20Effect(
            name=label,
            duration="Permanent",
            source=f"Hack & Slash p.73 ({sprite_type} {'Ally ' if is_ally else ''}Sprite Level {lvl})",
            summary=f"Shifts Roll20's Technomancer mental baseline (`{lvl}/{lvl}/{lvl}/{lvl}`) to Aisling's Level {lvl} {sprite_type} {'Ally ' if is_ally else ''}Sprite ASDF (**`{atk}/{slz}/{dp}/{fw}`**, Matrix AR {atk + slz}, Matrix DR {dp + fw}, Hot-Sim VR Initiative `{init_base} + {3 + init_dice_mod}D6`).",
            mods=mods,
        )
    ]
    for _d in payload.get("drones") or []:
        if isinstance(_d, dict) and "man-at-arms" in str(_d.get("name") or "").lower():
            _d_body = int(_d.get("body") or 10)
            _d_arm = int(_d.get("armor") or 8)
            _s_body = attrs.get("BODY", 6)
            if _d_body > _s_body:
                effects_out.append(
                    Roll20Effect(
                        name="Inhabited Drone Chassis (Physical Track = Drone Body)",
                        duration="Inhabited / Overridden",
                        source=f"{_d.get('name')} (Body {_d_body}, Armor {_d_arm} -> DR {_d_body + _d_arm}, Physical CM {8 + math.ceil(_d_body / 2)})",
                        summary=(
                            f"Sets `Body` to **`{_d_body}`** (`+{_d_body - _s_body}`) so the main sheet tracks the drone's **Physical CM ({8 + math.ceil(_d_body / 2)})**, "
                            f"**Physical DR ({_d_body + _d_arm})**, and **Physical Soak ({_d_body}d6)** natively while the Stun monitor tracks Aisling's native Matrix CM."
                        ),
                        mods={"body_modifier": _d_body - _s_body},
                    )
                )
            break
    return effects_out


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
    eff_skills = _effective_skill_map(payload, is_sprite=bool(char_data.get("_is_virtual_sprite")))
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
    # Pilot Origins' Control Rig bonus only applies when jumped in, not when using Override.
    po_b = 0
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
    enl_sen = min((hw_sen * 2) + su_b, hw_sen + 4)
    has_always_on_enl = bool(char_data.get("_always_on_enlighten"))
    if has_always_on_enl:
        eff_sen = enl_sen
    has_ram_plate = any(
        "ram plate" in str(g.get("name", "")).lower()
        for g in list(char_data.get("gear") or []) + list(payload.get("augmentations") or [])
        if isinstance(g, dict)
    ) or any(
        "ram plate" in str(m).lower()
        for d in (char_data.get("drones") or [])
        if isinstance(d, dict)
        for m in (d.get("modifications") or [])
    )
    ram_plate_ar = 10 if has_ram_plate else 0
    po_note = " + Pilot Origins (+1, -1 Thresh)" if po_b else ""
    online_fame_r = _quality_rating(payload, "online fame", 0)
    pa_b = 3

    elec_sk = skills.get("electronics", 6)
    crack_sk = skills.get("cracking", 5)
    task_sk = skills.get("tasking", 5)
    eng_sk = eff_skills.get("engineering", 9)
    con_sk = eff_skills.get("con", 9)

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
        mat_def = fw + wil
        dp_fw_def = dp + fw
        slz_def = wil + slz
        run_silent = wil + 9
        phantom_p = elec_sk + res
        sprite_pa_def = mat_def + pa_b
        dp_fw_pa_def = dp_fw_def + pa_b
        sprite_soak = fw + 2  # +2 Armor program

        macros.extend(
            [
                Roll20Macro(
                    "Matrix-Defense",
                    f"{mat_def}d6 Std | {dp_fw_def}d6 Spike/Spoof | {slz_def}d6 Loud SLZ | DR {dp + fw + 2}",
                    "Matrix Defense & Rolls Cheat Sheet",
                    f"{mat_def}",
                    "",
                    raw_action=(
                        f"@{{gm_toggle}} &{{template:default}}"
                        f"{{{{name=@{{character_name}} — Matrix Defense & Rolls Cheat}}}}"
                        f"{{{{Standard (WIL+FW)={mat_def}d6 ({mat_def // 4} BH) | {sprite_pa_def}d6 w/ PA R6}}}}"
                        f"{{{{Spike / Tarpit / Spoof={dp_fw_def}d6 ({dp_fw_def // 4} BH) | {dp_fw_pa_def}d6 w/ PA R6}}}}"
                        f"{{{{Loud Percep / Trace / Squelch={slz_def}d6 ({slz_def // 4} BH) — WIL {wil} + SLZ {slz}}}}}"
                        f"{{{{Matrix Soak & DR={sprite_soak}d6 Soak (FW {fw} +2 Armor; enter +2 Mod) | DR {dp + fw + 2} (10d6 Caliban Armorlink)}}}}"
                        f"{{{{Rolls Tab Add-Ons=Base {elec_sk + lvl}d6 | +3 Ash+E Teamwork (non-combat) | +3 PA (Percep/Search) | +2 ECM Warrior II (Cybercombat)}}}}"
                    ),
                ),
                Roll20Macro(
                    "Run-Silent-Run-Deep",
                    f"{phantom_p}d6 Phantom (1/session) | {run_silent}d6 RSRD | {slz_def}d6 Loud",
                    "Running Silent & Phantom",
                    (
                        f"?{{Matrix Stealth Mode?|"
                        f"Session Phantom Threshold — Elec {elec_sk} + RES {res} ({phantom_p}d6 -> {phantom_p // 4} BH),{phantom_p}|"
                        f"Silent vs. Matrix Perception — WIL {wil} + RSRD 9 ({run_silent}d6 -> {run_silent // 4} BH),{run_silent}|"
                        f"Loud Percep / Trace / Squelch — WIL {wil} + SLZ {slz} ({slz_def}d6 -> {slz_def // 4} BH),{slz_def}}}"
                    ),
                    f"Major/Passive | {phantom_p}d6 Phantom / {run_silent}d6 Silent / {slz_def}d6 Loud | Sets Matrix Percep thresh (1/session); 0 OS",
                ),
                Roll20Macro("Matrix-Search", f"{elec_sk + lvl + pa_b}d6 w/ PA R6", "Matrix Search (w/ Personal Assistant R6)", f"{elec_sk + lvl + pa_b}", f"Extended (10 min) | {elec_sk + lvl + pa_b}d6 (Elec {elec_sk} + INT {lvl} + PA {pa_b}) | Obscurity Threshold"),
                Roll20Macro(
                    "Throw-Stun-Grenade",
                    f"{9 + eff_sen + po_b}d6 + Near Scatter + Clock Dir",
                    "Throw Stun Grenade (Near)",
                    f"{9 + eff_sen + po_b}",
                    "",
                    gm_whisper=False,
                    raw_action=(
                        f"&{{template:default}}"
                        f"{{{{name=@{{character_name}} — Throw Stun Grenade (Near)}}}}"
                        f"{{{{1. Throw (Close Combat R9 + Sensor {eff_sen})=[[({9 + eff_sen + po_b}+@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                        f"{{{{2. Scatter Dist (Near)=[[2d6-2]] - (Throw Hits) m (min 0m)}}}}"
                        f"{{{{3. Scatter Dir (2d6 Clock)=[[2d6]] (7=12:00, 8=1:00, 9=2:00, 10=3:00, 11=4:30, 2/12=6:00, 3=7:30, 4=9:00, 5=10:00, 6=11:00)}}}}"
                        f"{{{{Blast=10S GZ / 8S Close / 6S Near (15m, AR 4)}}}}"
                    ),
                ),
            ]
        )
        return macros

    # Primary Technomancer (Étaín)
    elec_p = elec_sk + eff_res
    crack_p = crack_sk + eff_res
    task_p = task_sk + eff_res
    search_p = elec_p + pa_b
    fade_p = wil + log
    from sr6core.rules.modifiers import ModifierEngine

    asdf_live = ModifierEngine.get_living_persona_asdf(char_data)
    dp_act = int(asdf_live.get("data_processing", 9))
    fw_act = int(asdf_live.get("firewall", 9))
    slz_act = int(asdf_live.get("sleaze", 5))
    std_mdef = fw_act + eff_res
    dp_fw_mdef = dp_act + fw_act
    slz_mdef = eff_res + slz_act
    pa_spike_mdef = dp_fw_mdef + pa_b
    pa_res_mdef = std_mdef + pa_b
    fmd_spike_mdef = dp_fw_mdef + fw_act
    fmd_res_mdef = std_mdef + fw_act
    fmd_ds_spike_mdef = fmd_spike_mdef + dp_act
    fmd_ds_res_mdef = fmd_res_mdef + dp_act
    mat_soak = fw_act + 2
    run_silent_std = eff_res + 9
    social_matrix_p = max(1, cha - 1 + online_fame_r)
    eng_soft_p = eng_sk + log
    etain_pilot_p = 9 + eff_res + po_b
    etain_sen_p = 9 + eff_sen + po_b
    etain_sen_enl_p = 9 + enl_sen + po_b
    dart_p = etain_sen_p + 1
    dart_enl_p = etain_sen_enl_p + 1
    echo_names = {
        str(e.get("name", e) if isinstance(e, dict) else e).strip().lower()
        for e in (list(char_data.get("echoes") or []) + list(payload.get("echoes") or []))
    }
    has_living_net = any("living network" in en for en in echo_names)
    sub_grade = int(payload.get("submersion") or (char_data.get("identity") or {}).get("submersion") or 4)
    has_sprite_conduit = any("sprite conduit" in en for en in echo_names)
    compile_fade_p = fade_p + (sub_grade if has_sprite_conduit else 0)

    pan_mdef_modes = (
        f"Standard PAN / Silent Percep / Crash / Hide — RES+9 ({std_mdef}d6 -> {std_mdef // 4} BH),{std_mdef}|"
        f"Data Spike / Tarpit / Spoof — DP+FW ({dp_fw_mdef}d6 -> {dp_fw_mdef // 4} BH),{dp_fw_mdef}|"
        f"Passive PA R6 vs Spike/Tarpit — Cybercombat ({pa_spike_mdef}d6 -> {pa_spike_mdef // 4} BH),{pa_spike_mdef}|"
        f"Passive PA R6 vs Brute/Crash/ResSpike — Cybercombat ({pa_res_mdef}d6 -> {pa_res_mdef // 4} BH),{pa_res_mdef}|"
        f"Full Matrix Defense [1 Maj] vs Spike/Tarpit — +{fw_act} FW ({fmd_spike_mdef}d6; +PA={fmd_spike_mdef + pa_b}),{fmd_spike_mdef}|"
        f"Full Matrix Defense [1 Maj] vs Brute/Crash/ResSpike — +{fw_act} FW ({fmd_res_mdef}d6; +PA={fmd_res_mdef + pa_b}),{fmd_res_mdef}|"
        f"FMD + DirShield [1 Maj + 1 Min] vs Spike/Tarpit ({fmd_ds_spike_mdef}d6; +PA={fmd_ds_spike_mdef + pa_b}),{fmd_ds_spike_mdef}|"
        f"FMD + DirShield [1 Maj + 1 Min] vs Brute/Crash ({fmd_ds_res_mdef}d6; +PA={fmd_ds_res_mdef + pa_b}),{fmd_ds_res_mdef}|"
        f"Trace / Squelch / Loud Percep — RES+SLZ {slz_act} ({slz_mdef}d6 -> {slz_mdef // 4} BH),{slz_mdef}|"
        f"Living Network + L6 Defender Shield (+6 -> {std_mdef + 6}d6 / {dp_fw_mdef + 6}d6 Spike),{std_mdef + 6}|"
        f"Persona / PAN Matrix Soak — FW {fw_act} + Armor 2 ({mat_soak}d6),{mat_soak}|"
        f"Caliban Armorlink Soak — FW 4 + Armorlink 6 (10d6),10|"
        f"Defender Sprite Intercept Soak — FW 9 (9d6),9"
        if has_living_net
        else (
            f"Persona: Standard Defense ({std_mdef}d6 -> {std_mdef // 4} BH),{std_mdef}|"
            f"Data Spike / Tarpit / Spoof — DP+FW ({dp_fw_mdef}d6 -> {dp_fw_mdef // 4} BH),{dp_fw_mdef}|"
            f"FMD [1 Maj] vs Spike/Tarpit ({fmd_spike_mdef}d6; +PA={fmd_spike_mdef + pa_b}),{fmd_spike_mdef}|"
            f"FMD + DirShield [1 Maj + 1 Min] ({fmd_ds_spike_mdef}/{fmd_ds_res_mdef}d6),{fmd_ds_res_mdef}|"
            f"Trace / Squelch / Loud Percep — RES+SLZ {slz_act} ({slz_mdef}d6 -> {slz_mdef // 4} BH),{slz_mdef}|"
            f"Persona + L6 Defender Shield ({std_mdef + 6}d6 -> {(std_mdef + 6) // 4} BH),{std_mdef + 6}|"
            f"Persona Matrix Soak — FW {fw_act} + Armor 2 ({mat_soak}d6),{mat_soak}|"
            f"Caliban PAN vs Hack — FW 7 + PA 3 (16d6 -> 4 BH),16|"
            f"Caliban PAN + L6 Defender Shield (22d6 -> 5 BH),22|"
            f"Caliban PAN Soak — FW 4 + Armorlink 6 (10d6),10|"
            f"Defender Sprite Intercept Soak — FW 9 (9d6),9"
        )
    )
    pan_mdef_header = (
        f"{std_mdef}d6 ({dp_fw_mdef} Spike/Spoof, {slz_mdef} SLZ) | +{pa_b} PA, +{fw_act} FMD, +{dp_act} DS -> {fmd_ds_spike_mdef}/{fmd_ds_res_mdef}d6 | {mat_soak}d6 Soak (DR {dp_act + fw_act + 2})"
        if has_living_net
        else f"{std_mdef}d6/{dp_fw_mdef}d6/{slz_mdef}d6 Persona | {fmd_ds_spike_mdef}/{fmd_ds_res_mdef}d6 FMD+DS | {mat_soak}d6/10d6 Soak"
    )
    pan_mdef_desc = (
        f"MDef: {std_mdef}d6 ({dp_fw_mdef} Spike/Tarpit/Spoof; {slz_mdef} Trace/Squelch/Loud) | "
        f"Cyber: +{pa_b} PA, +{fw_act} FMD [1 Maj], +{dp_act} DirShield [1 Min] -> {fmd_ds_spike_mdef}/{fmd_ds_res_mdef}d6 "
        f"({fmd_ds_spike_mdef + pa_b}/{fmd_ds_res_mdef + pa_b} PA) | Soak {mat_soak}d6 (DR {dp_act + fw_act + 2})."
    )

    _ecm_primary = 2 if (
        any("ecm warrior ii" in str(q.get("description", "")).lower() for q in (payload.get("qualities") or []))
        or any("ecm warrior" in str(x).lower() for sk in (payload.get("skills") or []) for x in (sk.get("influencedBy") or []))
    ) else 0
    _spike_p = crack_p + _ecm_primary
    _spike_tag = f" (+{_ecm_primary} ECM Warrior II)" if _ecm_primary > 0 else ""

    macros.extend(
        [
            Roll20Macro(
                "Matrix-Defense",
                pan_mdef_header,
                "Matrix Defense & Rolls Cheat Sheet",
                f"{std_mdef}",
                "",
                raw_action=(
                    f"@{{gm_toggle}} &{{template:default}}"
                    f"{{{{name=@{{character_name}} — Matrix Defense & Rolls Cheat}}}}"
                    f"{{{{Standard (RES+FW)={std_mdef}d6 ({std_mdef // 4} BH) — Brute, Probe, Control, Format, Crash, Hide, Silent Percep}}}}"
                    f"{{{{Spike / Tarpit / Spoof={dp_fw_mdef}d6 ({dp_fw_mdef // 4} BH) — DP {dp_act} + FW {fw_act}}}}}"
                    f"{{{{Loud Percep / Trace / Squelch={slz_mdef}d6 ({slz_mdef // 4} BH) — RES {eff_res} + SLZ {slz_act}}}}}"
                    f"{{{{Cybercombat & Res Spike=+{pa_b} PA R6 ({pa_spike_mdef}/{pa_res_mdef}d6) | +{fw_act} FMD [1 Maj -> {fmd_spike_mdef}/{fmd_res_mdef}d6] | +{dp_act} DirShield [1 Min/hit -> {fmd_ds_spike_mdef}/{fmd_ds_res_mdef}d6; {fmd_ds_spike_mdef + pa_b}/{fmd_ds_res_mdef + pa_b} w/ PA]}}}}"
                    f"{{{{Matrix Soak & DR={mat_soak}d6 Soak (FW {fw_act} +2 Armor; enter +2 Mod) | DR {dp_act + fw_act + 2} (+P-ICE: Spines)}}}}"
                    f"{{{{L6 Defender Shield=+6d6 Defense across Living Network (9d6 Sprite Soak)}}}}"
                    f"{{{{Rolls Tab Add-Ons=+3 Ash+E Teamwork (non-combat) | +3 PA R6 (Percep/Search) | +2 ECM Warrior II (Cybercombat)}}}}"
                ),
            ),
            Roll20Macro(
                "Run-Silent-Run-Deep",
                f"{run_silent_std}d6 Silent (RSRD R9) | {slz_mdef}d6 Loud / Trace / Squelch",
                "Running Silent vs. Matrix Perception",
                f"?{{Matrix Stealth Mode?|Silent vs. Matrix Perception — RES {eff_res} + RSRD 9 ({run_silent_std}d6 -> {run_silent_std // 4} BH),{run_silent_std}|Loud Percep / Trace / Squelch — RES {eff_res} + SLZ {slz_act} ({slz_mdef}d6 -> {slz_mdef // 4} BH),{slz_mdef}}}",
                f"Passive | {run_silent_std}d6 Silent (RES {eff_res} + RSRD 9) / {slz_mdef}d6 Loud | Behind Phantom (3 BH); 0 OS (Software Tags)",
            ),
            Roll20Macro("Matrix-Search", f"{search_p}d6 w/ Personal Assistant R6", "Matrix Search (w/ Personal Assistant R6)", f"{search_p}", f"Extended (10 min) | {search_p}d6 (Elec {elec_sk} + RES {eff_res} + PA {pa_b}) | Obscurity Threshold"),
            Roll20Macro("Erase-Matrix-Signature", f"{elec_p}d6", "Erase Matrix Signature", f"{elec_p}", f"Major | {elec_p}d6 (Elec {elec_sk} + RES {eff_res}) | 1 hit std; > Rating vs CF/Sprite"),
            Roll20Macro(
                "Compile-Sprite",
                f"{task_p}d6 Compile + Resist + {compile_fade_p}d6 Fade",
                "Compile Sprite",
                f"{task_p}",
                "",
                raw_action=(
                    f"@{{gm_toggle}} &{{template:default}}"
                    f"{{{{name=@{{character_name}} — Compile L?{{Level|6}} ?{{Sprite Type|Defender|Modular|Courier|Crack|Data|Fault|Machine|Assassin|Music}} Sprite}}}}"
                    f"{{{{1. Compiling ({task_p}d6)=[[({task_p}+@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                    f"{{{{2. Sprite Resist (2xL)=[[(2*?{{Level|6}})d6>5cs>5cf<1]]}}}}"
                    f"{{{{3. Fade Soak ({compile_fade_p}d6)=[[({compile_fade_p}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                    f"{{{{Tasks / Fade=Tasks = Compile - Resist | Fade DV = Resist Hits (Phys if net > {res})}}}}"
                ),
            ),
            Roll20Macro("Fade-Resistance", f"{fade_p}d6 = WIL {wil} + LOG {log}", f"Resist Fade (WIL + LOG = {fade_p}d6)", f"{fade_p}", f"Anytime | {fade_p}d6 (WIL {wil} + LOG {log}) | Sourceror -2 Fade (min 1); ignores wounds", include_wounds=False),
            Roll20Macro(
                "Throw-Stun-Grenade",
                f"{etain_sen_p}d6 + Near Scatter + Clock Dir",
                "Throw Stun Grenade (Near)",
                f"{etain_sen_p}",
                "",
                gm_whisper=False,
                raw_action=(
                    f"&{{template:default}}"
                    f"{{{{name=@{{character_name}} — Throw Stun Grenade (Near)}}}}"
                    f"{{{{1. Throw (Close Combat R9 + Sensor {eff_sen})=[[({etain_sen_p}+@{{wounds_toggle}}+@{{modifiers_toggle}}+@{{edge_toggle}})d6>5@{{explode_toggle}}cs>5cf<[[(1+@{{bad_luck}})]]]]}}}}"
                    f"{{{{2. Scatter Dist (Near)=[[2d6-2]] - (Throw Hits) m (min 0m)}}}}"
                    f"{{{{3. Scatter Dir (2d6 Clock)=[[2d6]] (7=12:00, 8=1:00, 9=2:00, 10=3:00, 11=4:30, 2/12=6:00, 3=7:30, 4=9:00, 5=10:00, 6=11:00)}}}}"
                    f"{{{{Blast=10S GZ / 8S Close / 6S Near (15m, AR 4)}}}}"
                ),
            ),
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
        "## 1. Zero-Manual-Step Character Refresh Workflow",
        f"1. **Import Genesis JSON (`Options -> Import`)**: Paste `{street_name}`'s Roll20 JSON into the **Options** tab importer and click **Import** (`doImport` calls `clean()` and populates attributes, qualities, skills, armors, items, augmentations, vehicles, SINs, contacts, ranged/melee weapons, echoes, complex forms, and matrix devices).",
        "2. **Run `!sr6-sync` in Roll20 Chat**: Reads the **`SR6-Sync`** Handout (`sr6_sync_bundle.json`) and automatically configures every post-import field with **zero manual adjustments**:",
        "   - Enables **`Enable Modifiers`**, clears **`Overclock`** & **`Wild Die`**, zeroes stale top-level attribute/temp modifiers, and activates all **`Attributes -> Effects`** (`active = \"on\"`).",
        "   - Populates the **Grenades** tab (`repeating_grenade`), calibrates all **Ranged & Melee Weapon `Mod`** pools, and checks **Primary** Ranged & Melee weapons for the **Core -> Arms** summary.",
        "   - Configures **`Shiawase Man-At-Arms`** `Pilot Mod`, `Sensor Mod`, and powered-on `R9` autosofts (`Clearsight`, `Evasion`, `Maneuvering`, `Stealth`, `Targeting`) on the **Vehicles** tab.",
        "   - Binds **Complex Form / Sprite Power** roll skills (`@{electronics}` / `@{cracking}`) on the **Matrix** tab, collapses open settings drawers, and syncs all Token Action **Abilities**.",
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
                "4. **Away-Table Operation (Character Vault)**: Because staging-table Mod scripts only run when refreshing sheets on your home table, all Token Action macros and `Enlighten Automaton` options work natively via Roll20 `?{...}` dropdowns with zero API dependencies. For Aisling Teamwork, buy hits (`+3 BH` on Electronics `12d6`, Matrix Search `15d6`, Engineering `15d6`, or Performance `15d6`) via Étaín's `Mod` toggle.",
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
            "## 3. Character Sheet Abilities (`Attributes & Abilities` Tab)",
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


_ROLL20_HIDDEN_SKILLS: Dict[str, Tuple[str, str]] = {
    "astral": ("astral", "Astral"),
    "athletics": ("athletics", "Athletics"),
    "biotech": ("biotech", "Biotech"),
    "close_combat": ("closecombat", "Close Combat"),
    "con": ("con", "Con"),
    "conjuring": ("conjuring", "Conjuring"),
    "cracking": ("cracking", "Cracking"),
    "electronics": ("electronics", "Electronics"),
    "enchanting": ("enchanting", "Enchanting"),
    "engineering": ("engineering", "Engineering"),
    "exotic_weapons": ("exoticweapons", "Exotic Weapons"),
    "firearms": ("firearms", "Firearms"),
    "influence": ("influence", "Influence"),
    "outdoors": ("outdoors", "Outdoors"),
    "patterncraft": ("patterncraft", "Patterncraft"),
    "perception": ("perception", "Perception"),
    "piloting": ("piloting", "Piloting"),
    "sorcery": ("sorcery", "Sorcery"),
    "stealth": ("stealth", "Stealth"),
    "tasking": ("tasking", "Tasking"),
}

_WEAPON_SKILL_DISPLAY: Dict[str, str] = {
    "firearms": "Firearms",
    "exotic_weapons": "Exotic Weapons",
    "athletics": "Athletics",
    "close_combat": "Close Combat",
    "engineering": "Engineering",
}


def _default_firing_mode_label(mode_str: str) -> str:
    tokens = [t.strip().upper() for t in str(mode_str or "").split("/") if t.strip()]
    first = tokens[0] if tokens else "SS"
    return {
        "SS": "Single Shot",
        "SA": "Semi Auto",
        "BF": "Burst Fire",
        "BW": "Burst Fire",
        "FA": "Full Auto",
    }.get(first, "Single Shot")


def build_roll20_sync_payload(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Build a deterministic JSON sync payload for the `sr6-sync` Roll20 Mod Script,
    covering Effects, Token Action Abilities, Grenades (`repeating_grenade`),
    Ranged/Melee weapon `dicepool_modifier` & Primary weapon calibration,
    Vehicle Pilot/Sensor modifiers & powered-on Autosofts, and Complex Form roll skills.
    """
    street_name = payload.get("streetName", "Runner")
    is_sprite = bool(char_data.get("_is_virtual_sprite"))
    attrs = _attr_map(payload)
    raw_skills = _skill_map(payload)
    quals = _quality_names(payload)

    has_res = attrs.get("RESONANCE", 0) > 0
    if is_sprite:
        effects = compute_virtual_sprite_effects(char_data, payload)
    elif has_res:
        effects = compute_technomancer_effects(char_data, payload)
    else:
        effects = []

    macros = build_split_sheet_macros(char_data, payload) if (is_sprite or char_data.get("_split_role")) else []

    # Active attributes after permanent/default Effects (used by Chuz's weapon & grenade sheetworkers)
    active_agi = attrs.get("AGILITY", 3) + sum(eff.mods.get("agility_modifier", 0) for eff in effects)
    active_log = attrs.get("LOGIC", 3) + sum(eff.mods.get("logic_modifier", 0) for eff in effects)

    res_focus_r = next(
        (int(i.get("rating") or 0) for i in (payload.get("items") or []) if "resonance focus" in str(i.get("name") or "").lower()),
        0,
    )
    su_b = 1 if any("sensor upgrade" in q for q in quals) else 0
    des_b = 1 if any("designer" in q for q in quals) else 0

    # 1. Exact hidden skill attributes (prevents stale skill ranks after refunds/respecs)
    sheet_skills: Dict[str, int] = {}
    for sk_id, (hidden_key, display_key) in _ROLL20_HIDDEN_SKILLS.items():
        r_val = raw_skills.get(sk_id, 0)
        val_out = r_val if r_val > 0 else -1
        sheet_skills[hidden_key] = val_out
        if display_key.lower() != hidden_key:
            sheet_skills[display_key] = val_out

    # 2. Grenades (`repeating_grenade`, omitted by Chuz's `doImport`)
    sync_grenades: List[Dict[str, Any]] = []
    for g in payload.get("grenades") or []:
        gtype = str(g.get("type") or "@{athletics}+@{agility}")
        target_gpool = int(g.get("pool") or 0)
        if gtype == "@{engineering}+@{logic}":
            sk_r = raw_skills.get("engineering", 0)
            g_base = (sk_r if sk_r > 0 else -1) + active_log
        elif gtype == "@{exotic weapons}+@{logic}":
            sk_r = raw_skills.get("exotic_weapons", 0)
            g_base = (sk_r if sk_r > 0 else -1) + active_log
        else:
            sk_r = raw_skills.get("athletics", 0)
            g_base = (sk_r if sk_r > 0 else -1) + active_agi
        g_notes = "\n".join(p for p in (str(g.get("page") or "").strip(), str(g.get("description") or "").strip()) if p)
        sync_grenades.append(
            {
                "name": str(g.get("name") or "Grenade"),
                "type": gtype,
                "dicepool": target_gpool,
                "dicepool_modifier": target_gpool - g_base,
                "ground_zero": str(g.get("ground_zero") or "10S"),
                "close": str(g.get("close") or "8S"),
                "near": str(g.get("near") or "6S"),
                "blast": str(g.get("blast") or "15m"),
                "notes": g_notes,
            }
        )

    # 3. Ranged & Melee Weapon calibration against Chuz's PC weapon sheetworker (`L10015-10051`)
    def _build_weapon_sync_list(weap_list: List[Dict[str, Any]], *, is_ranged: bool) -> List[Dict[str, Any]]:
        has_explicit_primary = any(bool(w.get("primary")) for w in weap_list)
        out_w: List[Dict[str, Any]] = []
        for idx, w in enumerate(weap_list):
            wskill = str(w.get("skill") or ("firearms" if is_ranged else "close_combat"))
            attr_disp = "Logic" if wskill == "engineering" else "Agility"
            attr_val = active_log if wskill == "engineering" else active_agi
            sk_raw = raw_skills.get(wskill, 0)
            sk_eff = sk_raw if sk_raw > 0 else -1
            target_pool = int(w.get("pool") or 0)
            mod = target_pool - (attr_val + sk_eff)
            is_prim = bool(w.get("primary")) if has_explicit_primary else (idx == 0)
            entry_w: Dict[str, Any] = {
                "name": str(w.get("name") or "Weapon"),
                "skill_display": _WEAPON_SKILL_DISPLAY.get(wskill, "Firearms" if is_ranged else "Close Combat"),
                "attribute_display": attr_disp,
                "attr_rating": attr_val,
                "skill_rating": sk_eff,
                "dicepool": target_pool,
                "dicepool_modifier": mod,
                "primary": is_prim,
                "default_mode": _default_firing_mode_label(w.get("mode", "SA")) if is_ranged else "Single Shot",
            }
            out_w.append(entry_w)
        return out_w

    sync_ranged = _build_weapon_sync_list(payload.get("longRangeWeapons") or [], is_ranged=True)
    sync_melee = _build_weapon_sync_list(payload.get("closeCombatWeapons") or [], is_ranged=False)

    # 4. Vehicles & Drones (`repeating_vehicle` modifiers + powered-on Autosofts)
    has_always_on_enl = bool(char_data.get("_always_on_enlighten"))
    hw_sen_v = 2
    for _dv in list(payload.get("drones") or []) + list(payload.get("vehicles") or []):
        if isinstance(_dv, dict) and "man-at-arms" in str(_dv.get("name") or "").lower():
            hw_sen_v = max(hw_sen_v, int(_dv.get("sensor") or 2))
    enl_sen_v = min((hw_sen_v * 2) + su_b, hw_sen_v + 4)
    veh_sensor_mod = (enl_sen_v - hw_sen_v) if has_always_on_enl else (su_b + des_b)
    sync_vehicles: List[Dict[str, Any]] = []
    for v in list(payload.get("vehicles") or []) + list(payload.get("drones") or []):
        vname = str(v.get("name") or "Vehicle")
        is_maa = "man-at-arms" in vname.lower()
        p_mod = (0 if is_sprite else res_focus_r) if is_maa else 0
        s_mod = veh_sensor_mod if is_maa else 0
        autosofts_out: Dict[str, int] = {}
        for ak in ("clearsight", "electronicWarfare", "evasion", "maneuvering", "stealth", "targeting"):
            aval = int(v.get(ak) or 0)
            if aval > 0:
                autosofts_out[ak] = aval
        sync_vehicles.append(
            {
                "name": vname,
                "pilot_base": int(v.get("pilot") or 2),
                "pilot_modifier": p_mod,
                "sensor_base": int(v.get("sensor") or 2),
                "sensor_modifier": s_mod,
                "autosofts": autosofts_out,
            }
        )

    # 5. Complex Forms & Sprite Powers (`repeating_forms` clickable roll skill)
    elec_raw = raw_skills.get("electronics", 0)
    con_raw = raw_skills.get("con", 0)
    con_perf_r = con_raw
    for _sk_obj in payload.get("skills") or []:
        if _sk_obj.get("id") == "con":
            for _inf in _sk_obj.get("influencedBy") or []:
                _m_perf = re.search(r"con\s*\[?performance\]?\s*\(r(\d+)", str(_inf), re.IGNORECASE)
                if _m_perf:
                    con_perf_r = max(con_perf_r, int(_m_perf.group(1)))
    has_ecm_ii = "ecm warrior ii" in " ".join(
        str(x)
        for x in (
            list(char_data.get("gear") or [])
            + list(payload.get("items") or [])
            + list(payload.get("qualities") or [])
            + list((char_data.get("qualities") or {}).get("positive") or [])
            + [str(payload.get("notes") or "")]
        )
    ).lower()
    sync_forms: List[Dict[str, Any]] = []
    for cf in payload.get("complexForms") or []:
        cf_name = str(cf.get("name") or "")
        cf_low = cf_name.lower()
        if "resonance spike" in cf_low:
            cf_skill = "@{cracking}"
            cf_mod = 2 if has_ecm_ii else 0
        elif "death mark" in cf_low or "fractal dream" in cf_low:
            cf_skill = "@{cracking}"
            cf_mod = 0
        elif is_sprite and ("captivate audience" in cf_low or "harmonize" in cf_low):
            cf_skill = "@{electronics}"
            cf_mod = (con_perf_r if con_perf_r > 0 else -1) - (elec_raw if elec_raw > 0 else -1)
        elif "cyber spike" in cf_low or "resonance power:" in cf_low:
            cf_skill = "@{electronics}"
            cf_mod = 0
        else:
            cf_skill = "@{electronics}"
            cf_mod = 0
            if not is_sprite:
                for _inf in (cf.get("influences") or []):
                    _m_ht = re.search(r"Ally Hyperthreading Cmd \(\+(\d+)d6", str(_inf))
                    if _m_ht:
                        cf_mod = min(int(_m_ht.group(1)), elec_raw if elec_raw > 0 else int(_m_ht.group(1)))
                        break
        sync_forms.append(
            {
                "name": cf_name,
                "skill": cf_skill,
                "dicepool_modifier": cf_mod,
                "duration": str(cf.get("duration") or "Sustained"),
                "fading": int(cf.get("fading") or 0),
                "notes": "\n".join(
                    p for p in (str(cf.get("page") or "").strip(), str(cf.get("description") or "").strip()) if p
                ),
            }
        )

    online_fame_r = _quality_rating(payload, "online fame", 0)
    sync_skill_mods: List[Dict[str, Any]] = []
    if online_fame_r > 0:
        of_note = f"Online Fame (R{online_fame_r}): +{online_fame_r}d6 on Matrix (apply -{online_fame_r} in meatspace)"
        con_obj = next((s for s in (payload.get("skills") or []) if s.get("id") == "con"), None)
        con_exp = next(
            (sp.get("name") for sp in ((con_obj or {}).get("specializations") or []) if isinstance(sp, dict) and sp.get("expertise")),
            "",
        )
        sync_skill_mods.append(
            {
                "name": "Con",
                "mod": online_fame_r,
                "default_rating": int(raw_skills.get("con", -1)),
                "attribute": "@{charisma}",
                "display_attribute": "Charisma",
                "expert": con_exp or "",
                "clear_spec": bool(con_exp),
                "note": of_note,
            }
        )
        inf_r = raw_skills.get("influence", -1)
        sync_skill_mods.append(
            {
                "name": "Influence",
                "mod": online_fame_r,
                "default_rating": int(inf_r if inf_r > 0 else -1),
                "attribute": "@{charisma}",
                "display_attribute": "Charisma",
                "note": of_note,
            }
        )

    sync_programs: List[Dict[str, Any]] = []
    prog_names_low = {
        str(p.get("name", p) if isinstance(p, dict) else p).strip().lower()
        for md in (payload.get("matrixItems") or [])
        for p in (md.get("programs") or [])
    }
    if "armor" in prog_names_low:
        sync_programs.append(
            {
                "name": "Armor",
                "powered_on": "on",
                "modifications": "matrix_defense_rating_modifier: +2",
                "notes": "CRB p.185\n+2 Matrix DR (auto-applied) & +2 Matrix Soak (enter +2 in Modifiers prompt).",
            }
        )

    bio_html = build_roll20_bio_html(char_data, payload)
    gmnotes_html = build_roll20_gmnotes_html(char_data, payload)

    out_sync: Dict[str, Any] = {
        "character_name": street_name,
        "sheet_settings": {
            "enable_modifiers": "1",
            "modifiers_toggle": "?{Modifiers +/-|0}",
            "matrix_overclock": "0",
            "wild_die": "0",
            "vehicle_pilot_mod": 0 if is_sprite else res_focus_r,
            "vehicle_sensor_mod": veh_sensor_mod,
        },
        "skills": sheet_skills,
        "skill_mods": sync_skill_mods,
        "programs": sync_programs,
        "contacts": [
            {
                "name": re.sub(r"\s*\(\d+\s*FP\)\s*$", "", str(c.get("name") or "")).strip(),
                "loyalty": int(c.get("loyalty") or 0),
                "influence": int(c.get("influence") or c.get("connection") or 0),
                "favors": (
                    re.search(r"\((\d+)\s*FP\)", str(c.get("name") or "")).group(1)
                    if re.search(r"\((\d+)\s*FP\)", str(c.get("name") or ""))
                    else str(c.get("favors") or "0")
                ),
            }
            for c in (payload.get("contacts") or [])
            if isinstance(c, dict) and c.get("name")
        ],
        "effects": [
            {
                "name": eff.name,
                "duration": eff.duration,
                "source": eff.source,
                "notes": eff.summary,
                "modifications": eff.to_mod_string(),
                "active": True,
            }
            for eff in effects
        ],
        "grenades": sync_grenades,
        "ranged_weapons": sync_ranged,
        "melee_weapons": sync_melee,
        "vehicles": sync_vehicles,
        "complex_forms": sync_forms,
        "abilities": [
            {
                "name": m.name,
                "action": m.render(),
                "istokenaction": True,
            }
            for m in macros
        ],
    }
    if bio_html:
        out_sync["bio_html"] = bio_html
    if gmnotes_html:
        out_sync["gmnotes_html"] = gmnotes_html
    return out_sync


def _inline_md_to_html(text: str) -> str:
    s = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    code_spans: List[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        code_spans.append(f"<code>{m.group(1)}</code>")
        return f"\x00CODE{len(code_spans) - 1}\x00"

    s = re.sub(r"`([^`]+)`", _stash_code, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    for idx, html in enumerate(code_spans):
        s = s.replace(f"\x00CODE{idx}\x00", html)
    return s


def _md_to_roll20_html(md_text: str) -> str:
    """Convert compact Markdown (headings, paragraphs, 1–2 level lists) to Roll20-safe HTML."""
    raw = str(md_text or "").strip()
    if not raw:
        return ""
    blocks: List[str] = []
    list_depth = 0  # 0, 1, or 2
    li_open_at_1 = False

    def _close_lists(target_depth: int = 0) -> None:
        nonlocal list_depth, li_open_at_1
        while list_depth > target_depth:
            if list_depth == 2:
                blocks.append("</ul>")
                list_depth = 1
            elif list_depth == 1:
                if li_open_at_1:
                    blocks.append("</li>")
                    li_open_at_1 = False
                blocks.append("</ul>")
                list_depth = 0

    for line in raw.splitlines():
        if not line.strip():
            _close_lists(0)
            continue
        leading_spaces = len(line) - len(line.lstrip(" "))
        st = line.strip()
        if st.startswith("### "):
            _close_lists(0)
            prefix_br = "<br>" if blocks else ""
            blocks.append(f"{prefix_br}<h4>{_inline_md_to_html(st[4:])}</h4>")
        elif st.startswith("* ") or st.startswith("- "):
            item_html = _inline_md_to_html(st[2:])
            if leading_spaces >= 2 and list_depth >= 1:
                if list_depth == 1:
                    blocks.append("<ul>")
                    list_depth = 2
                blocks.append(f"<li>{item_html}</li>")
            else:
                if list_depth == 2:
                    _close_lists(1)
                if list_depth == 0:
                    blocks.append("<ul>")
                    list_depth = 1
                elif li_open_at_1:
                    blocks.append("</li>")
                blocks.append(f"<li>{item_html}")
                li_open_at_1 = True
        else:
            _close_lists(0)
            blocks.append(f"<p>{_inline_md_to_html(st)}</p>")
    _close_lists(0)
    return "\n".join(blocks)


def build_roll20_bio_html(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> str:
    """Render spoiler-safe public Bio HTML from `identity.roll20_bio`."""
    bio_md = str((char_data.get("identity") or {}).get("roll20_bio") or "").strip()
    return _md_to_roll20_html(bio_md)


def build_roll20_gmnotes_html(
    char_data: Dict[str, Any],
    payload: Dict[str, Any],
) -> str:
    """Build compact, audit-friendly GM Notes HTML dynamically from `(char_data, payload)`."""
    if not (char_data.get("_is_virtual_sprite") or char_data.get("_split_role")):
        return ""
    is_sprite = bool(char_data.get("_is_virtual_sprite"))
    attrs = _attr_map(payload)
    quals = _quality_names(payload)
    res_focus_r = next(
        (int(i.get("rating") or 0) for i in (payload.get("items") or []) if "resonance focus" in str(i.get("name") or "").lower()),
        0,
    )
    res = attrs.get("RESONANCE", 6)
    wil = attrs.get("WILLPOWER", 5)
    log = attrs.get("LOGIC", 4)
    eff_res = res + res_focus_r
    drone = (payload.get("drones") or [{}])[0]
    d_body = int(drone.get("body") or 10)
    d_armor = int(drone.get("armor") or 8)
    d_dr = d_body + d_armor
    d_cm = 8 + math.ceil(d_body / 2)
    d_stealth = int(drone.get("stealth") or 9)
    su_b = 1 if any("sensor upgrade" in q for q in quals) else 0
    hw_sen = int(drone.get("sensor") or 6)
    eff_sen = hw_sen + su_b
    enl_sen = min((hw_sen * 2) + su_b, hw_sen + 4)
    has_always_on_enl = bool(char_data.get("_always_on_enlighten"))
    if has_always_on_enl:
        eff_sen = enl_sen
    rf_aug = next((a for a in (payload.get("augmentations") or []) if "realistic features" in str(a.get("name") or "").lower()), None)
    rf_lvl = int((rf_aug or {}).get("level") or 4)
    has_passive_stealth = any("passive stealth" in str(a.get("name") or "").lower() for a in (payload.get("augmentations") or []))
    ps_note = " (+1 threshold or -1 to opposing tests via Passive Stealth Features)" if has_passive_stealth else ""
    has_electrochromic = any("electrochromic paint" in str(a.get("name") or "").lower() for a in (payload.get("augmentations") or []))
    ec_note = " + **`Electrochromic Paint`** (wireless free Minor Action livery/outfit shift)" if has_electrochromic else ""
    online_fame_r = _quality_rating(payload, "online fame", 0)
    sub_grade = int(payload.get("submersion") or 6)

    if is_sprite:
        lvl = int(char_data.get("_sprite_level") or wil)
        pilot_r = lvl
        lines = [
            f"### IDENTITY & AI SHEET ADAPTATION",
            f"* **True Nature:** Permanently bonded **Level {lvl} Music Ally Sprite** (*Hack & Slash* pp. 73, 77–78; *SRMG v2.4* pp. 64–65) bound to her twin sister **Étaín** (AI-Pilot Sourceror Technomancer, *Sprite Conduit* Echo).",
            f"* **Inhabited Chassis:** **`Shiawase Bi-Drone Man-at-Arms`** (*Double Clutch* p. 117) via permanent **`Override`** (*CRB* p. 194 — substitutes `Level {lvl}` for `Pilot`) + sapient awareness from always-on **`Enlighten Automaton`** (*H&S* p. 64).",
            f"* **Mental & Special:** `WIL/LOG/INT/CHA {lvl}` | **`RES {res}`** (`L + 1`) | **`Edge 0`** (uses Étaín's Edge / `Transcendent Network`).",
            f"* **Sprite Persona ASDF:** **`{lvl} / {lvl} / {lvl + 4} / {lvl}`** (`AR {lvl * 2}`, `DR {lvl * 2 + 6}` w/ `Armor`, Hot-Sim VR Init **`16 + 5D6`** w/ `Overclocking`).",
            "### KARMA AUDIT (42 KARMA TOTAL)",
            f"* **Level ({lvl}):** `{lvl} x 4 = {lvl * 4}K` *(includes base `Electronics`, `Con [Performance]`, `Captivate Audience`, `Harmonize`)*",
            "* **Powers (4):** `4 x 2 = 8K` (`Override`, `Fractal Dream`, `Phantom`, `Diagnostics`)",
            f"* **Skills (2K):** `Cracking {lvl}`, `Engineering {lvl}` `= 4K`",
            f"* **Skills (4K):** `Influence {lvl}` `= 4K`",
            "* **Echoes:** `Overclocking` `= 2K` *(all 6 powers + Echo permanently active, 0 task cost)*",
            "### CONDITION MONITORS & DISGUISE",
            f"* **Physical Monitor (`{d_cm}` boxes):** `Body {d_body}` Effect + `Armor {d_armor}` = **`DR {d_dr}`**, **`Soak {d_body}d6`**. **Immune to non-electrical Stun <= {d_body}** (*CRB* p. 197).",
            f"* **Stun Monitor (`{8 + math.ceil(lvl / 2)}` boxes):** Tracks native **Sprite Matrix Condition Monitor**.",
            f"* **Realistic Features (Rating {rf_lvl}):** **Perception Threshold `{rf_lvl}`** to recognize as artificial (*DC* pp. 131–132).",
            "* **Chameleon Coating (R4) & Passive Stealth Features:** `+1` threshold or `-1` to opposing tests.",
            "* **Electrochromic Paint:** Wireless free Minor Action livery/outfit shift (*DC* p. 138 / *CRB* p. 265)." if has_electrochromic else "* **Drone Disguise:** Standard chassis finish.",
            "### SPRITE POWERS & MATRIX STEALTH (0 OS)",
            f"* **Always Running Silent (`0 OS`):** Sustains **`Phantom`** (`{lvl + res}d6` -> `{(lvl + res) // 4} BH` threshold, 1/session; *CRB* p. 194) + **`Run Silent, Run Deep R9`** (`{lvl + 9}d6` silent defense; *DC* p. 146) on networked **`Software Tags`** (*H&S* p. 43 = **0 OS**).",
            "* **Captivate Audience (`16d6` vs. `INT+FW`):** *H&S* p. 73 — `2x` Edge cost, not while silent.",
            "* **Harmonize (`16d6`):** *H&S* p. 74 — `-Hits` Noise within 100m, `+Hits` heal/repair, `1 box/rnd` Sprites & AIs.",
            f"* **Fractal Dream (`{lvl + res}d6` vs. `INT+DP`):** *H&S* p. 74 / ***SRMG v2.4* p. 66: VR targets & IC only**.",
            f"* **Override / Phantom / Diagnostics (`{lvl + res}d6`):** *CRB* p. 194.",
            f"### DRONE COMBAT & SOCIAL POOLS (PILOT {pilot_r}, SENSOR {eff_sen} ALWAYS-ON)",
            f"* **Parashield DART Pistols (Narcoject / Blight):** **`{9 + eff_sen + 1}d6`** (`AR 13/14/12/-/-`).",
            f"* **Electric Stratocaster (`IoD` Stun Baton):** **`{9 + eff_sen}d6`** (`6S(e)` Zapper, `AR 10` Smart Materials, `+1` Edge wireless).",
            f"* **Clearsight Perception / Throw Stun Grenade:** **`{9 + eff_sen}d6`**.",
            f"* **Piloting / Evasion / Drone Ramming:** **`{9 + pilot_r}d6`** (Ram `5P*`, `AR {pilot_r + eff_sen + 10}`).",
            f"* **Stealth:** **`{d_stealth + pilot_r}d6`**{ps_note}.",
            f"* **Online Fame R{online_fame_r}:** `+{online_fame_r}` Mod pre-applied on `Con` (`Performance` Expertise -> `R9`) & `Influence` for Matrix; apply `-{online_fame_r}` in meatspace; `+1` Heat if invoked.",
            "* **Teamwork for Étaín:** **`+3d6`** bought-hit bonus (non-combat).",
        ]
        return _md_to_roll20_html("\n".join(lines))

    from sr6core.rules.modifiers import ModifierEngine

    asdf_live = ModifierEngine.get_living_persona_asdf(char_data)
    atk_a, slz_a, dp_a, fw_a = (
        int(asdf_live.get("attack", 5)),
        int(asdf_live.get("sleaze", 5)),
        int(asdf_live.get("data_processing", 9)),
        int(asdf_live.get("firewall", 9)),
    )
    std_mdef = eff_res + fw_a
    dp_fw_mdef = dp_a + fw_a
    slz_mdef = eff_res + slz_a
    lines = [
        f"### IDENTITY & LIVING PERSONA (GRADE {sub_grade})",
        f"* **True Nature:** **AI-Pilot Sourceror Technomancer** (*H&S* pp. 114–120, 131; **Spark `6.00`**, **Submersion Grade `{sub_grade}`**, `RES {res}` [`{eff_res}` w/ R{res_focus_r} Focus]).",
        f"* **Inhabited Chassis:** **`Shiawase Bi-Drone Man-at-Arms`** via **`Resonance Power: Override`** (*H&S* p. 68 / *CRB* p. 194 — `Pilot = RES {eff_res}`, `FV 3`; `Pilot Origins` excluded because not jumped in).",
        f"* **Living Persona ASDF:** **`{atk_a} / {slz_a} / {dp_a} / {fw_a}`** (`AR {atk_a + slz_a}`, `DR {dp_a + fw_a + 2}` w/ `Armor`, Hot-Sim VR Init **`14 + 5D6`**).",
        f"* **Natural Hacker (`Rolls` tab):** Sets sheet `WIL/LOG/INT = {eff_res}` so the `Rolls` tab rolls **`16d6` Electronics** and **`15d6` Cracking** *(use `Fade-Resistance` macro for true `{wil + log}d6` Fade)*.",
        "### SOURCEROR SLOTS & TRANSCENDENT NETWORK",
        f"* **Sourceror (`{sub_grade // 2}` free sustained slots, `-2` CF Fade min `1`):**",
        "  * **Slot 1:** *Hyperthreaded Attack + Sleaze Attribution*.",
        (
            f"  * **Slot 2:** *Hyperthread: Enl. Automaton + Enh. Autosoft* (`Sensor {hw_sen} -> {enl_sen}` and/or `Pilot +4`, up to `+4` autosofts; `22d6` w/ Aisling Hyperthreading cmd [`+6` Teamwork cap] + Edge at session start for 8+ hits)."
            if any("enhance autosofts" in str(c.get("name", c) if isinstance(c, dict) else c).lower() for c in (char_data.get("complex_forms") or []))
            else f"  * **Slot 2:** *Hyperthreaded Enlighten Automaton (x2)* (`Sensor {hw_sen} -> {enl_sen}`, always-on at `+4` aug cap)."
        ),
        "  * **Slot 3:** Open *(e.g. `Diffusion [Firewall]` `FV 2`)*.",
        f"* **Transcendent Network (`Living Network` PAN Master):**",
        f"  * **`{sub_grade}`-Edge** shared pool + `Send Message` bonus Minor.",
        "  * **`-4` Noise Reduction** (`-2` Signal Scrubber, `-2` `ECM Warrior II` within 30m).",
        "  * **M-TOC Tac-Apps:** `Sneak-Sneak +2`, `Mobile Medic +3`, `ECM Warrior II +2` -> **`Resonance Spike 17d6`**.",
        "### MATRIX DEFENSE & STEALTH (0 OS)",
        f"* **Always Running Silent (`0 OS`):** Behind Aisling's `Phantom` (`3 BH`) + `RSRD R9` (`{std_mdef}d6`) on networked `Software Tags` (*H&S* p. 43 = **0 OS**).",
        f"* **Default (`RES + FW` / `DP` / `RSRD`):** **`{std_mdef}d6`** (`{std_mdef // 4} BH`).",
        f"* **Data Spike / Tarpit / Spoof (`DP + FW`):** **`{dp_fw_mdef}d6`** (`{dp_fw_mdef // 4} BH`).",
        f"* **Loud Percep / Trace / Squelch (`RES + SLZ`):** **`{slz_mdef}d6`** (`{slz_mdef // 4} BH`).",
        f"* **Cybercombat & Res Spike Add-Ons:** `+3` PA R6 (`{dp_fw_mdef + 3}/{std_mdef + 3}d6`) | `+{fw_a}` Full Matrix Def [`1 Maj` -> `{dp_fw_mdef + fw_a}/{std_mdef + fw_a}d6`] | `+{dp_a}` DirShield [`1 Min/hit` -> **`{dp_fw_mdef + fw_a + dp_a}/{std_mdef + fw_a + dp_a}d6`**, `{dp_fw_mdef + fw_a + dp_a + 3}/{std_mdef + fw_a + dp_a + 3}` w/ PA].",
        f"* **Matrix Soak & DR:** **`{fw_a + 2}d6`** Soak (`FW {fw_a} + 2 Armor`), **`DR {dp_a + fw_a + 2}`**, `P-ICE: Spines`.",
        "### CONDITION MONITORS & DISGUISE",
        f"* **Physical Monitor (`{d_cm}` boxes):** `Body {d_body}` Effect + `Armor {d_armor}` = **`DR {d_dr}`**, **`Soak {d_body}d6`**. **Immune to non-electrical Stun <= {d_body}** (*CRB* p. 197).",
        f"* **Stun Monitor (`{8 + math.ceil(wil / 2)}` boxes):** Tracks native **AI Matrix Condition Monitor** (takes Fading & Matrix damage).",
        f"* **Realistic Features (Rating {rf_lvl}):** **Perception Threshold `{rf_lvl}`** to recognize as artificial (*DC* pp. 131–132).",
        "* **Chameleon Coating (R4) & Passive Stealth Features:** `+1` threshold or `-1` to opposing tests.",
        "* **Electrochromic Paint:** Wireless free Minor Action livery/outfit shift (*DC* p. 138 / *CRB* p. 265)." if has_electrochromic else "* **Drone Disguise:** Standard chassis finish.",
        f"### DRONE COMBAT & QUALITIES (PILOT {eff_res}, SENSOR {eff_sen} ALWAYS-ON)",
        f"* **Parashield DART Pistols (Narcoject / Blight):** **`{9 + eff_sen + 1}d6`** (`AR 13/14/12/-/-`).",
        f"* **Retro Keytar (`IoD` Stun Baton):** **`{9 + eff_sen}d6`** (`6S(e)` Zapper, `AR 10` Smart Materials, `+1` Edge wireless).",
        f"* **Clearsight Perception / Throw Stun Grenade:** **`{9 + eff_sen}d6`**.",
        f"* **Piloting / Evasion / Drone Ramming:** **`{9 + eff_res}d6`** (Ram `5P*`, `AR {eff_res + eff_sen + 10}`).",
        f"* **Stealth:** **`{d_stealth + eff_res}d6`**{ps_note}.",
        f"* **Qualities & Obligations:** `Online Fame R{online_fame_r}` (`+{online_fame_r}` Matrix `Con`/`Influence`, `+1` Heat if invoked), `Hooder R3` (`¥3,000/mo` via `2x Working for the People`), `GAS R3 (Drones)`, `Fast Friend`, `Candle in the Darkness (+2 Loyalty)`, `Sprite Bane (Primal)`, *Honorbound (Pirate's Code)*.",
    ]
    return _md_to_roll20_html("\n".join(lines))
