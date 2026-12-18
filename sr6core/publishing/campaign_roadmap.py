"""
Campaign Roadmap & Missions Visualizer for SR6 Character Portfolios.

Provides:
- `build_campaign_roadmap_data(char_id)`: Structured telemetry dictionary for Astro & CLI:
  - Career mission progress, SRM Major-Action vs. CMP/PM Minor-Action runway KPIs
  - GM Credit vs. Table Play run distinction
  - Auto-discovered `sessions/<mission_folder>/` artifact links (Transcript, Roll20 Log, Coaching Report)
  - Cross-roster active runner eligibility (e.g., whether Velvet or AshE can also play an unplayed mission)
- `render_campaign_roadmap(char_id)`: Responsive HTML dashboard for Quarto / static embeds.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List, Optional

from sr6core.character.manager import CharacterManager
from sr6core.character.mission_registry import get_mission_record
from sr6core.character.mission_match import (
    get_available_missions,
    calculate_runway,
    parse_character_missions_log,
    _get_character_log_path,
)

CORE_CAMPAIGNS = ["Seattle 2081", "New Orleans 2083"]
CMP_PACKS = [
    "Neo-Tokyo Twilight",
    "Blood Diamonds",
    "Big Easy Blues",
    "Kentucky Fried Shadows 2",
    "Bad Blood",
    "The Price of Flesh",
    "K-Pocalypse",
    "Desert Wars",
    "Chasing Fortune",
]


def _discover_session_artifacts(repo_dir: Path, norm_code: str) -> List[Dict[str, str]]:
    """
    Locate session review artifacts (`transcript.md`, `roll20_chat_log.md`, `coaching_report.md`)
    under `<repo_dir>/sessions/<FOLDER>/` matching `norm_code` (e.g. `SRM.2081.22` -> `SRM_2081-22`).
    """
    sessions_dir = repo_dir / "sessions"
    if not sessions_dir.is_dir():
        return []

    parts = norm_code.split(".")
    candidates = [norm_code, norm_code.replace(".", "_"), norm_code.replace(".", "-")]
    if len(parts) == 3:
        candidates.insert(0, f"{parts[0]}_{parts[1]}-{parts[2]}")

    matched_dir: Optional[Path] = None
    for cand in candidates:
        p = sessions_dir / cand
        if p.is_dir():
            matched_dir = p
            break

    if not matched_dir:
        return []

    rel_folder = matched_dir.name
    out: List[Dict[str, str]] = []
    for fname, label in (
        ("coaching_report.md", "Coaching Report"),
        ("roll20_chat_log.md", "Roll20 Log"),
        ("transcript.md", "Transcript"),
    ):
        if (matched_dir / fname).is_file():
            out.append({"label": label, "file": fname, "rel_path": f"sessions/{rel_folder}/{fname}", "folder": rel_folder})
    return out


def build_campaign_roadmap_data(char_id: str) -> Dict[str, Any]:
    """Compile complete structured campaign roadmap, session archive, and cross-roster eligibility."""
    cm = CharacterManager()
    all_chars = cm.discover_characters()
    resolved_key = next((k for k in all_chars if k.lower() == char_id.lower()), None)
    if not resolved_key:
        raise ValueError(f"Character '{char_id}' not found in portfolio.")

    cinfo = all_chars[resolved_key]
    repo_dir = Path(cinfo.get("repo_dir") or Path(cinfo["path"]).parent)
    name = cinfo.get("name", resolved_key)
    is_retired = cinfo.get("config", {}).get("status") == "retired"
    avail = get_available_missions(resolved_key)
    runway = calculate_runway(resolved_key)

    log_path = _get_character_log_path(cinfo)
    runs_by_code: Dict[str, Dict[str, Any]] = {}
    if log_path:
        log_data = parse_character_missions_log(log_path)
        for m in log_data["missions"]:
            runs_by_code[m["norm_code"]] = m

    # Cross-roster active peers (e.g. Velvet when viewing AshE, AshE when viewing Velvet)
    peer_played: Dict[str, set] = {}
    peer_names: Dict[str, str] = {}
    for pid, pinfo in all_chars.items():
        if pid == resolved_key:
            continue
        if pinfo.get("config", {}).get("status") != "active":
            continue
        p_log = _get_character_log_path(pinfo)
        peer_names[pid] = str(pinfo.get("config", {}).get("handle") or pinfo.get("name") or pid).split(" (")[0]
        if p_log:
            pdata = parse_character_missions_log(p_log)
            peer_played[pid] = {m["norm_code"] for m in pdata["missions"]}
        else:
            peer_played[pid] = set()

    def _enrich_mission_list(m_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        enriched: List[Dict[str, Any]] = []
        for m in m_list:
            mid = m["id"]
            mtype = m.get("type", "SRM")
            run_info = runs_by_code.get(mid)
            full_rec = get_mission_record(mid) or {}
            gm_str = str((run_info or {}).get("gm") or "")
            is_gm_credit = bool(run_info and ("(gm" in gm_str.lower() or "gm credit" in gm_str.lower()))
            action_grant = "1 Major + 1 Minor" if mtype == "SRM" else "2 Minor"
            artifacts = _discover_session_artifacts(repo_dir, mid)
            also_open_peers = [peer_names[pid] for pid, pset in peer_played.items() if mid not in pset]

            enriched.append(
                {
                    "id": mid,
                    "code": m["code"],
                    "title": m["title"],
                    "season": m.get("season", "GEN"),
                    "type": mtype,
                    "action_grant": action_grant,
                    "played": bool(m["played"]),
                    "is_gm_credit": is_gm_credit,
                    "run_info": run_info,
                    "synopsis": str(full_rec.get("synopsis") or ""),
                    "artifacts": artifacts,
                    "also_open_peers": also_open_peers,
                }
            )
        return enriched

    sections: List[Dict[str, Any]] = []

    core_arcs = []
    for cname in CORE_CAMPAIGNS:
        if cname in avail["arcs"]:
            srm_missions = _enrich_mission_list([m for m in avail["arcs"][cname] if m["type"] == "SRM"])
            played_n = sum(1 for m in srm_missions if m["played"])
            core_arcs.append(
                {
                    "name": f"{cname} Core Story Arc",
                    "accent": "#00f0ff" if cname == "Seattle 2081" else "#a855f7",
                    "total": len(srm_missions),
                    "played": played_n,
                    "pct": round((played_n / len(srm_missions)) * 100, 1) if srm_missions else 0.0,
                    "missions": srm_missions,
                }
            )
    sections.append({"id": "core", "title": "01 // CORE SANCTIONED CAMPAIGNS", "arcs": core_arcs})

    cmp_arcs = []
    for p_name in CMP_PACKS:
        if p_name in avail["arcs"]:
            p_missions = _enrich_mission_list(avail["arcs"][p_name])
            played_n = sum(1 for m in p_missions if m["played"])
            cmp_arcs.append(
                {
                    "name": p_name,
                    "accent": "#38bdf8",
                    "total": len(p_missions),
                    "played": played_n,
                    "pct": round((played_n / len(p_missions)) * 100, 1) if p_missions else 0.0,
                    "missions": p_missions,
                }
            )
    sections.append({"id": "cmp", "title": "02 // THEMED CONVENTION MISSION PACKS (CMPs)", "arcs": cmp_arcs})

    raw_specials = []
    for arc_name, m_list in avail["arcs"].items():
        for m in m_list:
            if m["type"] in ["PM", "SMH", "LOTS", "Special"] or "Prime" in m.get("arc", ""):
                raw_specials.append(m)
    special_missions = _enrich_mission_list(raw_specials)
    if special_missions:
        played_n = sum(1 for m in special_missions if m["played"])
        sections.append(
            {
                "id": "special",
                "title": "03 // PRIME MISSIONS & SPECIAL OPERATIONS",
                "arcs": [
                    {
                        "name": "Prime Missions & Holiday Operations",
                        "accent": "#ec4899",
                        "total": len(special_missions),
                        "played": played_n,
                        "pct": round((played_n / len(special_missions)) * 100, 1),
                        "missions": special_missions,
                    }
                ],
            }
        )

    gm_credit_count = sum(
        1
        for sec in sections
        for arc in sec["arcs"]
        for m in arc["missions"]
        if m["is_gm_credit"]
    )

    return {
        "char_id": resolved_key,
        "name": name,
        "is_retired": is_retired,
        "total_missions": avail["total_missions"],
        "played_count": avail["played_count"],
        "table_played_count": avail["played_count"] - gm_credit_count,
        "gm_credit_count": gm_credit_count,
        "completion_pct": avail["completion_pct"],
        "runway": runway,
        "sections": sections,
    }


def render_campaign_roadmap(char_id: str) -> str:
    """Generates a Quarto-compatible HTML dashboard showing campaign and mission pack progress."""
    try:
        data = build_campaign_roadmap_data(char_id)
    except ValueError:
        return f"<div class='alert alert-warning'>Character '{html.escape(char_id)}' not found in portfolio.</div>"

    name = data["name"]
    is_retired = data["is_retired"]
    runway = data["runway"]
    total_missions = data["total_missions"]
    played_count = data["played_count"]
    gm_count = data["gm_credit_count"]
    pct = data["completion_pct"]
    mp = runway["mechanical_plan"]

    h: List[str] = ["<div class='campaign-roadmap-container my-4'>"]

    retired_badge = (
        "<span class='badge me-2' style='background: rgba(167, 139, 250, 0.14); color: #a78bfa; border: 1px solid rgba(167, 139, 250, 0.45); font-size: 0.85rem; padding: 0.45rem 0.7rem;'>RETIRED // ARCHIVED</span>"
        if is_retired
        else ""
    )
    gm_sub = f" ({data['table_played_count']} Table • {gm_count} GM)" if gm_count else ""
    core_k = mp.get("core_karma_queued") or mp.get("total_karma_queued", 0)
    full_k = mp.get("total_karma_queued", 0)
    pipe_val = f"{core_k}K Core / {full_k}K Full" if core_k != full_k and core_k > 0 else f"{full_k} Karma"
    pipe_sub = (
        f"Core: {mp.get('core_completion_pct', 0)}% done ({mp.get('core_runway_consumption_pct', 0)}% runway)"
        if mp.get("core_completion_pct")
        else ("Consumes " + str(mp["runway_consumption_pct"]) + "% runway" if mp["achievable"] else "Exceeds runway")
    )

    h.append(f"""
    <div class='card mb-4' style='background: #0b0e14; border: 1px solid #1e293b; border-top: 3px solid #00f0ff; box-shadow: 0 4px 20px rgba(0, 240, 255, 0.08);'>
      <div class='card-body p-4'>
        <div class='row align-items-center mb-3'>
          <div class='col-md-7'>
            <h3 class='m-0' style='color: #00f0ff; font-family: "Orbitron", monospace; letter-spacing: 0.05em;'>
              CAMPAIGN ROADMAP // {html.escape(name.upper())}
            </h3>
            <p class='text-muted small mb-0 mt-1'>
              Sanctioned Shadowrun Missions (SRM) Organized Play Portfolio Tracker • 2081 &amp; 2083 Arcs{html.escape(gm_sub)}
            </p>
          </div>
          <div class='col-md-5 text-md-end mt-3 mt-md-0'>
            {retired_badge}<span class='badge' style='background: rgba(0, 240, 255, 0.15); color: #00f0ff; border: 1px solid #00f0ff; font-size: 0.95rem; padding: 0.5rem 0.8rem;'>
              {played_count} / {total_missions} MISSIONS COMPLETED ({pct}%)
            </span>
          </div>
        </div>

        <div class='progress mb-4' style='height: 12px; background-color: #1e293b; border-radius: 6px; overflow: hidden;'>
          <div class='progress-bar' role='progressbar' style='width: {pct}%; background: linear-gradient(90deg, #00f0ff, #38bdf8);' aria-valuenow='{pct}' aria-valuemin='0' aria-valuemax='100'></div>
        </div>

        <div class='row g-3 text-center'>
          <div class='col-6 col-lg-3'>
            <div class='p-3 rounded' style='background: rgba(255,255,255,0.02); border: 1px solid #1e293b;'>
              <div class='text-muted small'>REMAINING RUNWAY</div>
              <div class='h4 m-0 mt-1' style='color: #ffb700; font-family: "Share Tech Mono", monospace;'>
                {runway['remaining_missions']} Missions
              </div>
              <div class='small text-muted mt-1'>{runway['remaining_srms']} Major SRMs • {runway['remaining_cmps']} CMPs • {runway['remaining_pms']} PM</div>
            </div>
          </div>
          <div class='col-6 col-lg-3'>
            <div class='p-3 rounded' style='background: rgba(255,255,255,0.02); border: 1px solid #1e293b;'>
              <div class='text-muted small'>PROJECTED KARMA</div>
              <div class='h4 m-0 mt-1' style='color: #00f0ff; font-family: "Share Tech Mono", monospace;'>
                ~{runway['projected_karma']['expected_veteran']} Karma
              </div>
              <div class='small text-muted mt-1'>{runway['projected_karma']['conservative']} base – {runway['projected_karma']['max_with_work_for_people']} max</div>
            </div>
          </div>
          <div class='col-6 col-lg-3'>
            <div class='p-3 rounded' style='background: rgba(255,255,255,0.02); border: 1px solid #1e293b;'>
              <div class='text-muted small'>PROJECTED NET NUYEN</div>
              <div class='h4 m-0 mt-1' style='color: #10b981; font-family: "Share Tech Mono", monospace;'>
                ¥{runway['projected_nuyen']['net_veteran']:,}
              </div>
              <div class='small text-muted mt-1'>After -¥{runway['projected_nuyen']['rent_drag']:,} rent drag</div>
            </div>
          </div>
          <div class='col-6 col-lg-3'>
            <div class='p-3 rounded' style='background: rgba(255,255,255,0.02); border: 1px solid #1e293b;'>
              <div class='text-muted small'>MECHANICAL PIPELINE</div>
              <div class='h5 m-0 mt-1' style='color: {"#00f0ff" if mp["achievable"] else "#f87171"}; font-family: "Share Tech Mono", monospace;'>
                {html.escape(pipe_val)}
              </div>
              <div class='small text-muted mt-1'>{html.escape(pipe_sub)}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
    """)

    for sec in data["sections"]:
        h.append(f"""
        <div class='mt-4 mb-3 d-flex align-items-center'>
          <h4 class='m-0' style='color: #ffb700; font-family: "Orbitron", monospace; letter-spacing: 0.05em;'>
            {html.escape(sec['title'])}
          </h4>
          <div class='ms-3 flex-grow-1' style='height: 1px; background: rgba(255, 183, 0, 0.2);'></div>
        </div>
        <div class='row'>
        """)

        for arc in sec["arcs"]:
            arc_pct = arc["pct"]
            p_count = arc["played"]
            t_count = arc["total"]
            border_color = arc["accent"]
            badge_color = "#00f0ff" if arc_pct == 100 else ("#ffb700" if arc_pct > 0 else "#64748b")
            badge_bg = f"rgba({0 if arc_pct==100 else (255 if arc_pct>0 else 100)}, {240 if arc_pct==100 else (183 if arc_pct>0 else 116)}, {255 if arc_pct==100 else 0}, 0.12)"
            status_label = "100% COMPLETE" if arc_pct == 100 else (f"{p_count}/{t_count} IN PROGRESS" if arc_pct > 0 else "AVAILABLE")

            h.append(f"""
            <div class='col-12 mb-4'>
              <div class='card h-100' style='background: #0b0e14; border: 1px solid #1e293b; border-left: 4px solid {border_color};'>
                <div class='card-header d-flex justify-content-between align-items-center py-3' style='background: rgba(255,255,255,0.015); border-bottom: 1px solid #1e293b;'>
                  <div>
                    <h5 class='m-0' style='color: #e2e8f0; font-family: "Orbitron", monospace; letter-spacing: 0.04em;'>
                      {html.escape(arc['name'].upper())}
                    </h5>
                    <span class='small text-muted'>{t_count} Missions in Campaign</span>
                  </div>
                  <span class='badge' style='background: {badge_bg}; color: {badge_color}; border: 1px solid {badge_color}; font-size: 0.85rem; padding: 0.35rem 0.65rem;'>
                    {status_label} ({arc_pct}%)
                  </span>
                </div>
                <div class='card-body p-3'>
                  <div class='progress mb-3' style='height: 6px; background-color: #1e293b; border-radius: 3px;'>
                    <div class='progress-bar' style='width: {arc_pct}%; background-color: {badge_color};'></div>
                  </div>
                  <div class='row g-2'>
            """)

            for m in arc["missions"]:
                code = m["code"]
                title = m["title"]
                run_info = m["run_info"]
                synopsis = m["synopsis"]
                if m["played"]:
                    if m["is_gm_credit"]:
                        card_style = "border-left: 3px solid #a855f7; background: rgba(168, 85, 247, 0.06);"
                        badge_html = "<span class='badge' style='background: rgba(168,85,247,0.22); color: #d8b4fe;'>✓ GM CREDIT</span>"
                    else:
                        card_style = "border-left: 3px solid #00f0ff; background: rgba(0, 240, 255, 0.04);"
                        badge_html = "<span class='badge' style='background: rgba(0,240,255,0.2); color: #00f0ff;'>✓ PLAYED</span>"
                    details_text = ""
                    if run_info:
                        r_date = run_info.get("date") or "Logged"
                        r_k = run_info.get("karma", 0)
                        r_n = run_info.get("nuyen", 0)
                        r_gm = f" • GM: {html.escape(run_info['gm'])}" if run_info.get("gm") else ""
                        details_text = f"<div class='small text-muted mt-1'>{r_date} • +{r_k}K • +¥{r_n:,}{r_gm}</div>"
                else:
                    card_style = "border-left: 3px solid #334155; background: rgba(255, 255, 255, 0.015); opacity: 0.88;"
                    badge_html = "<span class='badge' style='background: rgba(100,116,139,0.2); color: #94a3b8;'>AVAILABLE</span>"
                    peer_s = f" • Also Open: {', '.join(m['also_open_peers'])}" if m["also_open_peers"] and not is_retired else ""
                    details_text = f"<div class='small text-muted mt-1'>{html.escape(m['action_grant'])}{html.escape(peer_s)}</div>"

                art_html = ""
                if m["artifacts"]:
                    links = [
                        f"<a href='../{html.escape(a['rel_path'])}' class='badge text-decoration-none me-1' style='background: rgba(56,189,248,0.14); color: #7dd3fc; border: 1px solid rgba(56,189,248,0.35);'>{html.escape(a['label'])}</a>"
                        for a in m["artifacts"]
                    ]
                    art_html = f"<div class='mt-2'>{''.join(links)}</div>"

                syn_html = ""
                if synopsis:
                    syn_snip = html.escape(synopsis[:220].strip()) + ("..." if len(synopsis) > 220 else "")
                    syn_html = f"""
                    <details class='mt-2'>
                      <summary class='small text-info' style='cursor: pointer;'>Briefing / Hook Preview</summary>
                      <p class='small text-muted mt-1 mb-0' style='font-style: italic;'>{syn_snip}</p>
                    </details>
                    """

                h.append(f"""
                <div class='col-md-6 col-lg-4 mb-2'>
                  <div class='p-2 rounded h-100 d-flex flex-column justify-content-between' style='{card_style} border: 1px solid #1e293b;'>
                    <div>
                      <div class='d-flex justify-content-between align-items-center'>
                        <span class='small fw-bold' style='color: #00f0ff; font-family: "Share Tech Mono", monospace;'>{html.escape(code)}</span>
                        {badge_html}
                      </div>
                      <div class='fw-semibold text-truncate mt-1' title='{html.escape(title)}' style='color: #e2e8f0; font-size: 0.95rem;'>
                        {html.escape(title)}
                      </div>
                      {details_text}
                      {art_html}
                    </div>
                    {syn_html}
                  </div>
                </div>
                """)

            h.append("""
                  </div>
                </div>
              </div>
            </div>
            """)

        h.append("</div>")

    h.append("</div>")
    return "".join(h)
