/**
 * sr6_table_reset.js — Roll20 Mod Script (API) for Post-Mission Table Resets
 *
 * Provides both Snapshot-and-Restore (exact pre-mission baseline) and
 * Stateless Reset (works anytime without a prior snapshot), plus an
 * interactive GM chat menu.
 *
 * Commands (GM-only):
 *   !table-reset [menu|help]
 *   !table-reset run [--page|--all] [--dry-run] [--skip-pcs|--include-pcs] [--only=...]
 *   !table-reset scope <all|page>
 *   !table-reset pcs <include|skip>
 *   !table-reset set-landing | clear-landing
 *   !table-reset allowlist list | add <pattern> | remove <pattern>
 *   !table-reset snapshots | delete-snapshot <name>
 *
 *   !table-snapshot [name] [--page]
 *   !table-restore [name] [--dry-run] [--prune-extra|--hide-extra] [--skip-pcs|--include-pcs] [--only=...]
 */
(function (root) {
    'use strict';

    var STATE_KEY = 'SR6TableReset';
    var CHAT_SENDER = 'SR6-TableReset';

    var CONDITION_ATTRS = [
        'physical', 'stun', 'matrix', 'overflow', 'edge', 'edge_current', 'speed'
    ];

    var ZERO_RESET_ATTRS = {
        overflow: true,
        speed: true
    };

    var TOKEN_SNAPSHOT_FIELDS = [
        '_pageid', 'name', 'represents', 'layer', 'left', 'top', 'width', 'height',
        'rotation', 'flipv', 'fliph', 'statusmarkers', 'tint_color',
        'bar1_value', 'bar1_max', 'bar1_link',
        'bar2_value', 'bar2_max', 'bar2_link',
        'bar3_value', 'bar3_max', 'bar3_link',
        'aura1_radius', 'aura1_color', 'aura2_radius', 'aura2_color',
        'has_bright_light_vision', 'has_low_light_vision', 'has_night_vision',
        'night_vision_distance', 'night_vision_tint', 'night_vision_effect',
        'has_directional_bright_light', 'has_directional_dim_light',
        'emits_bright_light', 'bright_light_distance',
        'emits_low_light', 'low_light_distance', 'light_angle',
        'has_limit_field_of_vision', 'limit_field_of_vision_center', 'limit_field_of_vision_total',
        'has_limit_field_of_night_vision', 'limit_field_of_night_vision_center', 'limit_field_of_night_vision_total',
        'light_color'
    ];

    var PAGE_LIGHTING_FIELDS = [
        'dynamic_lighting_enabled', 'explorer_mode', 'daylight_mode_enabled',
        'daylightModeOpacity', 'showlighting', 'showdarkness'
    ];

    function ensureState() {
        if (typeof state === 'undefined') { return null; }
        if (!state[STATE_KEY] || typeof state[STATE_KEY] !== 'object') {
            state[STATE_KEY] = {};
        }
        var st = state[STATE_KEY];
        if (!st.version) { st.version = 1; }
        if (!st.snapshots || typeof st.snapshots !== 'object') { st.snapshots = {}; }
        if (!st.config || typeof st.config !== 'object') { st.config = {}; }
        if (!_.isArray(st.config.handoutAllowlist)) {
            st.config.handoutAllowlist = ['SR6-Sync'];
        }
        if (typeof st.config.landingPageId !== 'string') {
            st.config.landingPageId = '';
        }
        if (st.config.defaultScope !== 'page' && st.config.defaultScope !== 'all') {
            st.config.defaultScope = 'all';
        }
        if (typeof st.config.skipPCs !== 'boolean') {
            st.config.skipPCs = false;
        }
        return st;
    }

    function isAuthorized(msg) {
        if (!msg) { return false; }
        if (msg.playerid === 'API') { return true; }
        if (typeof playerIsGM === 'function') {
            return Boolean(playerIsGM(msg.playerid));
        }
        return false;
    }

    function whisperGM(html) {
        if (typeof sendChat === 'function') {
            sendChat(CHAT_SENDER, '/w gm ' + html);
        }
    }

    function escapeHtml(str) {
        return String(str || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function globToRegExp(pattern) {
        var escaped = String(pattern || '').replace(/[.+?^${}()|[\]\\]/g, '\\$&');
        var regexStr = '^' + escaped.replace(/\*/g, '.*') + '$';
        return new RegExp(regexStr, 'i');
    }

    function isHandoutAllowlisted(name, allowlist) {
        var target = String(name || '').trim();
        for (var i = 0; i < allowlist.length; i++) {
            var pat = String(allowlist[i] || '').trim();
            if (!pat) { continue; }
            if (globToRegExp(pat).test(target)) {
                return true;
            }
        }
        return false;
    }

    function isPlayerControlled(charId) {
        if (!charId || typeof getObj !== 'function') { return false; }
        var charObj = getObj('character', charId);
        if (!charObj) { return false; }
        var cb = String(charObj.get('controlledby') || '').trim();
        if (!cb) { return false; }
        var parts = cb.split(',');
        for (var i = 0; i < parts.length; i++) {
            var p = parts[i].trim().toLowerCase();
            if (p && p !== 'all') {
                return true;
            }
        }
        return false;
    }

    function getCurrentPageId() {
        if (typeof Campaign !== 'function') { return ''; }
        var camp = Campaign();
        return camp ? String(camp.get('playerpageid') || '') : '';
    }

    function getPageName(pageId) {
        if (!pageId || typeof getObj !== 'function') { return pageId || 'Unknown'; }
        var p = getObj('page', pageId);
        return p ? (p.get('name') || pageId) : pageId;
    }

    function findTokensInScope(pageId) {
        var all = findObjs({ _type: 'graphic', _subtype: 'token' });
        if (!pageId) { return all; }
        return _.filter(all, function (t) { return t.get('_pageid') === pageId; });
    }

    function findDoorsAndWindowsInScope(pageId) {
        var doors = findObjs({ _type: 'door' });
        var windows = findObjs({ _type: 'window' });
        if (pageId) {
            doors = _.filter(doors, function (d) { return d.get('_pageid') === pageId; });
            windows = _.filter(windows, function (w) { return w.get('_pageid') === pageId; });
        }
        return { doors: doors, windows: windows };
    }

    function findObjectsLayerDrawingsInScope(pageId) {
        var types = ['path', 'pathv2', 'text'];
        var result = [];
        _.each(types, function (tp) {
            var objs = findObjs({ _type: tp });
            _.each(objs, function (o) {
                if (o.get('layer') !== 'objects') { return; }
                if (pageId && o.get('_pageid') !== pageId) { return; }
                result.push(o);
            });
        });
        return result;
    }

    function findPagesInScope(pageId) {
        var pages = findObjs({ _type: 'page' });
        if (!pageId) { return pages; }
        return _.filter(pages, function (p) { return p.id === pageId; });
    }

    function getExplorerModePages(pageId) {
        var pages = findPagesInScope(pageId);
        var names = [];
        _.each(pages, function (p) {
            if (p.get('explorer_mode') === true || p.get('explorer_mode') === 'true') {
                names.push(p.get('name') || p.id);
            }
        });
        return names;
    }

    function setAttrValue(attrObj, value, useWorker) {
        var strVal = String(value);
        if (useWorker && typeof attrObj.setWithWorker === 'function') {
            attrObj.setWithWorker({ current: strVal });
        } else {
            attrObj.set('current', strVal);
        }
    }

    function parseFlags(args) {
        var opts = {
            dryRun: false,
            scope: null,
            skipPCs: null,
            pruneExtra: false,
            hideExtra: false,
            only: null,
            positional: []
        };
        for (var i = 0; i < args.length; i++) {
            var tok = args[i];
            if (!tok) { continue; }
            if (tok === '--dry-run') { opts.dryRun = true; }
            else if (tok === '--page') { opts.scope = 'page'; }
            else if (tok === '--all') { opts.scope = 'all'; }
            else if (tok === '--skip-pcs') { opts.skipPCs = true; }
            else if (tok === '--include-pcs') { opts.skipPCs = false; }
            else if (tok === '--prune-extra') { opts.pruneExtra = true; }
            else if (tok === '--hide-extra') { opts.hideExtra = true; }
            else if (tok.indexOf('--only=') === 0) {
                var raw = tok.slice(7).toLowerCase();
                opts.only = {};
                _.each(raw.split(','), function (s) {
                    var k = s.trim();
                    if (k) { opts.only[k] = true; }
                });
            } else {
                opts.positional.push(tok);
            }
        }
        return opts;
    }

    function sectionEnabled(opts, name) {
        if (!opts.only) { return true; }
        return Boolean(opts.only[name]);
    }

    // -------------------------------------------------------------------------
    // Snapshot Capture & Restore
    // -------------------------------------------------------------------------

    function captureSnapshot(name, opts) {
        var st = ensureState();
        var snapName = (name || 'default').trim();
        var scope = opts.scope || st.config.defaultScope || 'all';
        var pageId = scope === 'page' ? getCurrentPageId() : '';

        var handouts = _.map(findObjs({ _type: 'handout' }), function (h) {
            return {
                id: h.id,
                name: h.get('name') || '',
                inplayerjournals: h.get('inplayerjournals') || '',
                controlledby: h.get('controlledby') || '',
                archived: Boolean(h.get('archived'))
            };
        });

        var tokenObjs = findTokensInScope(pageId);
        var tokens = [];
        var charIdsSeen = {};
        var linkedAttrIds = {};

        _.each(tokenObjs, function (t) {
            var rec = { id: t.id };
            _.each(TOKEN_SNAPSHOT_FIELDS, function (f) {
                rec[f] = t.get(f);
            });
            tokens.push(rec);

            var rep = t.get('represents');
            if (rep) { charIdsSeen[rep] = true; }
            _.each(['bar1_link', 'bar2_link', 'bar3_link'], function (lf) {
                var aid = t.get(lf);
                if (aid) { linkedAttrIds[aid] = true; }
            });
        });

        var characterAttrs = {};
        _.each(_.keys(charIdsSeen), function (cid) {
            var attrs = findObjs({ _type: 'attribute', _characterid: cid });
            var captured = {};
            _.each(attrs, function (a) {
                var aname = String(a.get('name') || '').toLowerCase();
                if (_.indexOf(CONDITION_ATTRS, aname) !== -1 || linkedAttrIds[a.id]) {
                    captured[a.id] = {
                        id: a.id,
                        name: a.get('name'),
                        current: a.get('current'),
                        max: a.get('max')
                    };
                }
            });
            if (_.size(captured) > 0) {
                characterAttrs[cid] = captured;
            }
        });

        var dw = findDoorsAndWindowsInScope(pageId);
        var doors = _.map(dw.doors, function (d) {
            return {
                id: d.id,
                _pageid: d.get('_pageid'),
                isOpen: Boolean(d.get('isOpen')),
                isLocked: Boolean(d.get('isLocked')),
                isSecret: Boolean(d.get('isSecret'))
            };
        });
        var windows = _.map(dw.windows, function (w) {
            return {
                id: w.id,
                _pageid: w.get('_pageid'),
                isOpen: Boolean(w.get('isOpen')),
                isLocked: Boolean(w.get('isLocked'))
            };
        });

        var pages = _.map(findPagesInScope(pageId), function (p) {
            var prec = { id: p.id, name: p.get('name') || '' };
            _.each(PAGE_LIGHTING_FIELDS, function (f) {
                prec[f] = p.get(f);
            });
            return prec;
        });

        var drawingIds = _.map(findObjectsLayerDrawingsInScope(pageId), function (d) {
            return d.id;
        });

        var camp = typeof Campaign === 'function' ? Campaign() : null;
        var snap = {
            name: snapName,
            createdAt: new Date().toISOString(),
            scope: scope,
            pageId: pageId,
            handouts: handouts,
            tokens: tokens,
            characterAttrs: characterAttrs,
            doors: doors,
            windows: windows,
            pages: pages,
            drawingIds: drawingIds,
            campaign: {
                playerpageid: camp ? camp.get('playerpageid') : ''
            }
        };

        st.snapshots[snapName] = snap;
        return snap;
    }

    function restoreSnapshot(name, opts) {
        var st = ensureState();
        var snapName = (name || 'default').trim();
        var snap = st.snapshots[snapName];
        if (!snap) {
            return { error: 'Snapshot "' + snapName + '" not found.' };
        }

        var skipPCs = opts.skipPCs !== null ? opts.skipPCs : st.config.skipPCs;
        var dryRun = Boolean(opts.dryRun);
        var counts = {
            handouts: 0,
            tokens: 0,
            tokensSkippedPC: 0,
            extraTokens: 0,
            extraHandled: 0,
            attrs: 0,
            doors: 0,
            windows: 0,
            pages: 0,
            drawingsRemoved: 0,
            jukeboxStopped: 0,
            turnorderCleared: false
        };

        // 1. Handouts
        if (sectionEnabled(opts, 'handouts')) {
            _.each(snap.handouts || [], function (hSpec) {
                var hObj = getObj('handout', hSpec.id);
                if (!hObj) { return; }
                counts.handouts += 1;
                if (!dryRun) {
                    hObj.set({
                        inplayerjournals: hSpec.inplayerjournals,
                        controlledby: hSpec.controlledby,
                        archived: hSpec.archived
                    });
                }
            });
        }

        // 2. Tokens & linked character attributes
        if (sectionEnabled(opts, 'tokens')) {
            var snapTokenIds = {};
            _.each(snap.tokens || [], function (tSpec) {
                snapTokenIds[tSpec.id] = true;
                var tObj = getObj('graphic', tSpec.id);
                if (!tObj) { return; }
                if (skipPCs && isPlayerControlled(tSpec.represents)) {
                    counts.tokensSkippedPC += 1;
                    return;
                }
                counts.tokens += 1;
                if (!dryRun) {
                    var patch = {};
                    _.each(TOKEN_SNAPSHOT_FIELDS, function (f) {
                        if (tSpec[f] !== undefined) {
                            patch[f] = tSpec[f];
                        }
                    });
                    tObj.set(patch);
                }
            });

            // Restore character attributes
            _.each(_.keys(snap.characterAttrs || {}), function (cid) {
                if (skipPCs && isPlayerControlled(cid)) { return; }
                var attrMap = snap.characterAttrs[cid];
                _.each(_.keys(attrMap), function (aid) {
                    var aSpec = attrMap[aid];
                    var aObj = getObj('attribute', aid);
                    if (!aObj) { return; }
                    counts.attrs += 1;
                    if (!dryRun) {
                        setAttrValue(aObj, aSpec.current, true);
                        if (aSpec.max !== undefined) {
                            aObj.set('max', aSpec.max);
                        }
                    }
                });
            });

            // Handle post-snapshot tokens in scope
            var liveTokens = findTokensInScope(snap.pageId || '');
            _.each(liveTokens, function (lt) {
                if (snapTokenIds[lt.id]) { return; }
                if (skipPCs && isPlayerControlled(lt.get('represents'))) { return; }
                counts.extraTokens += 1;
                if (opts.pruneExtra) {
                    counts.extraHandled += 1;
                    if (!dryRun) { lt.remove(); }
                } else if (opts.hideExtra) {
                    counts.extraHandled += 1;
                    if (!dryRun) { lt.set('layer', 'gmlayer'); }
                }
            });
        }

        // 3. Doors & Windows
        if (sectionEnabled(opts, 'doors')) {
            _.each(snap.doors || [], function (dSpec) {
                var dObj = getObj('door', dSpec.id);
                if (!dObj) { return; }
                counts.doors += 1;
                if (!dryRun) {
                    dObj.set({
                        isOpen: dSpec.isOpen,
                        isLocked: dSpec.isLocked,
                        isSecret: dSpec.isSecret
                    });
                }
            });
            _.each(snap.windows || [], function (wSpec) {
                var wObj = getObj('window', wSpec.id);
                if (!wObj) { return; }
                counts.windows += 1;
                if (!dryRun) {
                    wObj.set({
                        isOpen: wSpec.isOpen,
                        isLocked: wSpec.isLocked
                    });
                }
            });
        }

        // 4. Page UDL & Lighting
        if (sectionEnabled(opts, 'pages')) {
            _.each(snap.pages || [], function (pSpec) {
                var pObj = getObj('page', pSpec.id);
                if (!pObj) { return; }
                counts.pages += 1;
                if (!dryRun) {
                    var pPatch = {};
                    _.each(PAGE_LIGHTING_FIELDS, function (f) {
                        if (pSpec[f] !== undefined) {
                            pPatch[f] = pSpec[f];
                        }
                    });
                    pObj.set(pPatch);
                }
            });
        }

        // 5. Post-snapshot objects-layer drawings (never walls or map)
        if (sectionEnabled(opts, 'drawings')) {
            var baselineDrawings = {};
            _.each(snap.drawingIds || [], function (id) { baselineDrawings[id] = true; });
            var liveDrawings = findObjectsLayerDrawingsInScope(snap.pageId || '');
            _.each(liveDrawings, function (d) {
                if (!baselineDrawings[d.id]) {
                    counts.drawingsRemoved += 1;
                    if (!dryRun) { d.remove(); }
                }
            });
        }

        // 6. Campaign Turn Order, Ribbons & Player Page
        if (sectionEnabled(opts, 'campaign')) {
            var camp = typeof Campaign === 'function' ? Campaign() : null;
            if (camp) {
                counts.turnorderCleared = true;
                if (!dryRun) {
                    var targetPage = st.config.landingPageId || (snap.campaign && snap.campaign.playerpageid) || camp.get('playerpageid');
                    camp.set({
                        turnorder: '[]',
                        initiativepage: false,
                        playerspecificpages: false,
                        playerpageid: targetPage
                    });
                }
            }
        }

        // 7. Jukebox
        if (sectionEnabled(opts, 'jukebox')) {
            var tracks = findObjs({ _type: 'jukeboxtrack' });
            _.each(tracks, function (tr) {
                if (tr.get('playing')) {
                    counts.jukeboxStopped += 1;
                    if (!dryRun) { tr.set('playing', false); }
                }
            });
        }

        return {
            snapshot: snap,
            dryRun: dryRun,
            counts: counts,
            explorerPages: getExplorerModePages(snap.pageId || '')
        };
    }

    // -------------------------------------------------------------------------
    // Stateless Reset
    // -------------------------------------------------------------------------

    function runStatelessReset(opts) {
        var st = ensureState();
        var scope = opts.scope || st.config.defaultScope || 'all';
        var pageId = scope === 'page' ? getCurrentPageId() : '';
        var skipPCs = opts.skipPCs !== null ? opts.skipPCs : st.config.skipPCs;
        var dryRun = Boolean(opts.dryRun);

        var counts = {
            handoutsUnshared: 0,
            handoutsPreserved: 0,
            tokensReset: 0,
            tokensSkippedPC: 0,
            attrsReset: 0,
            visionReset: 0,
            doorsClosed: 0,
            windowsClosed: 0,
            drawingsRemoved: 0,
            jukeboxStopped: 0,
            turnorderCleared: false
        };

        // 1. Handouts
        if (sectionEnabled(opts, 'handouts')) {
            var handouts = findObjs({ _type: 'handout' });
            _.each(handouts, function (h) {
                var hName = h.get('name') || '';
                if (isHandoutAllowlisted(hName, st.config.handoutAllowlist)) {
                    counts.handoutsPreserved += 1;
                    return;
                }
                if (String(h.get('inplayerjournals') || '').trim() !== '') {
                    counts.handoutsUnshared += 1;
                    if (!dryRun) { h.set('inplayerjournals', ''); }
                }
            });
        }

        var tokens = findTokensInScope(pageId);

        // 2. Tokens (statusmarkers, tint, bars, linked sheet condition monitors)
        if (sectionEnabled(opts, 'tokens')) {
            var resetCharIds = {};
            _.each(tokens, function (t) {
                var charId = t.get('represents');
                if (skipPCs && isPlayerControlled(charId)) {
                    counts.tokensSkippedPC += 1;
                    return;
                }
                counts.tokensReset += 1;

                var patch = {
                    statusmarkers: '',
                    tint_color: 'transparent'
                };

                _.each([1, 2, 3], function (n) {
                    var valKey = 'bar' + n + '_value';
                    var maxKey = 'bar' + n + '_max';
                    var linkKey = 'bar' + n + '_link';
                    var bMax = String(t.get(maxKey) || '').trim();
                    var bLinkId = t.get(linkKey);
                    var linkAttrName = '';
                    if (bLinkId && typeof getObj === 'function') {
                        var la = getObj('attribute', bLinkId);
                        if (la) { linkAttrName = String(la.get('name') || '').toLowerCase(); }
                    }
                    if (ZERO_RESET_ATTRS[linkAttrName]) {
                        patch[valKey] = '0';
                    } else if (bMax !== '' && !isNaN(Number(bMax))) {
                        patch[valKey] = bMax;
                    }
                });

                if (!dryRun) {
                    t.set(patch);
                }

                if (charId && !resetCharIds[charId]) {
                    resetCharIds[charId] = true;
                    var attrs = findObjs({ _type: 'attribute', _characterid: charId });
                    _.each(attrs, function (a) {
                        var aname = String(a.get('name') || '').toLowerCase();
                        if (_.indexOf(CONDITION_ATTRS, aname) === -1) { return; }
                        var targetVal = '0';
                        if (!ZERO_RESET_ATTRS[aname]) {
                            var maxNum = Number(a.get('max'));
                            if (String(a.get('max') || '').trim() !== '' && !isNaN(maxNum) && maxNum > 0) {
                                targetVal = String(a.get('max'));
                            }
                        }
                        counts.attrsReset += 1;
                        if (!dryRun) {
                            setAttrValue(a, targetVal, true);
                        }
                    });
                }
            });
        }

        // 3. Vision & Light Emitters
        if (sectionEnabled(opts, 'vision')) {
            _.each(tokens, function (t) {
                var charId = t.get('represents');
                if (skipPCs && isPlayerControlled(charId)) { return; }
                counts.visionReset += 1;
                if (!dryRun) {
                    t.set({
                        emits_bright_light: false,
                        emits_low_light: false,
                        bright_light_distance: 0,
                        low_light_distance: 0,
                        has_bright_light_vision: true,
                        has_night_vision: false,
                        night_vision_distance: 0,
                        night_vision_tint: 'transparent',
                        has_limit_field_of_vision: false,
                        has_limit_field_of_night_vision: false
                    });
                }
            });
        }

        // 4. Doors & Windows
        if (sectionEnabled(opts, 'doors')) {
            var dw = findDoorsAndWindowsInScope(pageId);
            _.each(dw.doors, function (d) {
                if (d.get('isOpen')) {
                    counts.doorsClosed += 1;
                    if (!dryRun) { d.set('isOpen', false); }
                }
            });
            _.each(dw.windows, function (w) {
                if (w.get('isOpen')) {
                    counts.windowsClosed += 1;
                    if (!dryRun) { w.set('isOpen', false); }
                }
            });
        }

        // 5. Drawings on objects layer only (never walls or map)
        if (sectionEnabled(opts, 'drawings')) {
            var drawings = findObjectsLayerDrawingsInScope(pageId);
            _.each(drawings, function (d) {
                counts.drawingsRemoved += 1;
                if (!dryRun) { d.remove(); }
            });
        }

        // 6. Turn Order, Split-Party Ribbons & Landing Page
        if (sectionEnabled(opts, 'turnorder')) {
            var camp = typeof Campaign === 'function' ? Campaign() : null;
            if (camp) {
                counts.turnorderCleared = true;
                if (!dryRun) {
                    var cPatch = {
                        turnorder: '[]',
                        initiativepage: false,
                        playerspecificpages: false
                    };
                    if (st.config.landingPageId) {
                        cPatch.playerpageid = st.config.landingPageId;
                    }
                    camp.set(cPatch);
                }
            }
        }

        // 7. Jukebox
        if (sectionEnabled(opts, 'jukebox')) {
            var tracks = findObjs({ _type: 'jukeboxtrack' });
            _.each(tracks, function (tr) {
                if (tr.get('playing')) {
                    counts.jukeboxStopped += 1;
                    if (!dryRun) { tr.set('playing', false); }
                }
            });
        }

        return {
            scope: scope,
            pageId: pageId,
            dryRun: dryRun,
            skipPCs: skipPCs,
            counts: counts,
            explorerPages: getExplorerModePages(pageId)
        };
    }

    // -------------------------------------------------------------------------
    // GM Chat Menu & Formatting
    // -------------------------------------------------------------------------

    function btn(label, cmd, bg) {
        var color = bg || '#2b3240';
        return '<a style="display:inline-block;margin:2px 3px 2px 0;padding:3px 7px;background:' + color +
            ';color:#f0f4f8;border:1px solid #4a5568;border-radius:3px;text-decoration:none;font-size:11px;" href="' +
            cmd + '">' + escapeHtml(label) + '</a>';
    }

    function sendMenu() {
        var st = ensureState();
        var snapCount = _.size(st.snapshots);
        var landingLabel = st.config.landingPageId ? getPageName(st.config.landingPageId) : 'None';
        var html = '' +
            '<div style="background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:10px;font-family:sans-serif;font-size:12px;">' +
            '<div style="font-weight:bold;font-size:13px;color:#58a6ff;margin-bottom:6px;">SR6 Table Reset</div>' +
            '<div style="margin-bottom:6px;color:#8b949e;font-size:11px;">' +
            'Scope: <b>' + escapeHtml(st.config.defaultScope) + '</b> | ' +
            'PCs: <b>' + (st.config.skipPCs ? 'Skipped' : 'Included') + '</b> | ' +
            'Landing: <b>' + escapeHtml(landingLabel) + '</b> | ' +
            'Snapshots: <b>' + snapCount + '</b>' +
            '</div>' +
            '<div style="margin-bottom:4px;"><b>Snapshots</b></div>' +
            '<div style="margin-bottom:8px;">' +
            btn('Take Snapshot', '!table-snapshot ?{Snapshot Name|mission}', '#1f6feb') +
            btn('Restore Snapshot', '!table-restore ?{Snapshot Name|mission}', '#238636') +
            btn('Restore (Dry Run)', '!table-restore ?{Snapshot Name|mission} --dry-run', '#30363d') +
            btn('List Snapshots', '!table-reset snapshots', '#30363d') +
            '</div>' +
            '<div style="margin-bottom:4px;"><b>Stateless Reset</b></div>' +
            '<div style="margin-bottom:8px;">' +
            btn('Dry Run', '!table-reset run --dry-run', '#30363d') +
            btn('Reset All', '!table-reset run', '#da3633') +
            btn('Handouts', '!table-reset run --only=handouts') +
            btn('Tokens', '!table-reset run --only=tokens') +
            btn('Vision & Lights', '!table-reset run --only=vision') +
            btn('Doors & Windows', '!table-reset run --only=doors') +
            btn('Drawings', '!table-reset run --only=drawings') +
            btn('Turn Order', '!table-reset run --only=turnorder') +
            btn('Jukebox', '!table-reset run --only=jukebox') +
            '</div>' +
            '<div style="margin-bottom:4px;"><b>Config</b></div>' +
            '<div>' +
            btn('Scope: All', '!table-reset scope all') +
            btn('Scope: Page', '!table-reset scope page') +
            btn('Include PCs', '!table-reset pcs include') +
            btn('Skip PCs', '!table-reset pcs skip') +
            btn('Set Landing Page', '!table-reset set-landing') +
            btn('Allowlist', '!table-reset allowlist list') +
            '</div>' +
            '</div>';
        whisperGM(html);
    }

    function formatExplorerNote(explorerPages) {
        if (!explorerPages || !explorerPages.length) { return ''; }
        return '<div style="margin-top:6px;padding:5px;background:#2d2208;border:1px solid #9e6a03;border-radius:4px;color:#e3b341;font-size:11px;">' +
            '<b>Explorer Mode Reminder:</b> Roll20\'s Mod API cannot clear UDL Explorer Mode fog geometry. ' +
            'Click <b>Reset Fog</b> in the toolbar for: ' + escapeHtml(explorerPages.join(', ')) + '.' +
            '</div>';
    }

    function formatStatelessSummary(res) {
        var c = res.counts;
        var prefix = res.dryRun ? '[DRY RUN] ' : '';
        var lines = [
            'Handouts unshared: <b>' + c.handoutsUnshared + '</b> (preserved: ' + c.handoutsPreserved + ')',
            'Tokens reset: <b>' + c.tokensReset + '</b> (PCs skipped: ' + c.tokensSkippedPC + ', sheet attrs: ' + c.attrsReset + ')',
            'Vision/light reset: <b>' + c.visionReset + '</b>',
            'Doors/windows closed: <b>' + c.doorsClosed + '/' + c.windowsClosed + '</b>',
            'Objects-layer drawings removed: <b>' + c.drawingsRemoved + '</b>',
            'Turn order & ribbons cleared: <b>' + (c.turnorderCleared ? 'Yes' : 'No') + '</b>',
            'Jukebox tracks stopped: <b>' + c.jukeboxStopped + '</b>'
        ];
        whisperGM(
            '<div style="background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:8px;font-family:sans-serif;font-size:12px;">' +
            '<div style="font-weight:bold;color:#58a6ff;margin-bottom:4px;">' + prefix + 'Table Reset (' + escapeHtml(res.scope) + ')</div>' +
            '<div>' + lines.join('<br>') + '</div>' +
            formatExplorerNote(res.explorerPages) +
            '</div>'
        );
    }

    function formatRestoreSummary(res) {
        var c = res.counts;
        var prefix = res.dryRun ? '[DRY RUN] ' : '';
        var extraNote = c.extraTokens > 0
            ? 'Post-snapshot tokens in scope: <b>' + c.extraTokens + '</b> (handled: ' + c.extraHandled + ')'
            : 'Post-snapshot tokens in scope: <b>0</b>';
        var lines = [
            'Handouts restored: <b>' + c.handouts + '</b>',
            'Tokens restored: <b>' + c.tokens + '</b> (PCs skipped: ' + c.tokensSkippedPC + ', sheet attrs: ' + c.attrs + ')',
            extraNote,
            'Doors/windows restored: <b>' + c.doors + '/' + c.windows + '</b>',
            'Pages restored: <b>' + c.pages + '</b>',
            'Post-snapshot drawings removed: <b>' + c.drawingsRemoved + '</b>',
            'Jukebox tracks stopped: <b>' + c.jukeboxStopped + '</b>'
        ];
        whisperGM(
            '<div style="background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:8px;font-family:sans-serif;font-size:12px;">' +
            '<div style="font-weight:bold;color:#3fb950;margin-bottom:4px;">' + prefix + 'Restored Snapshot "' + escapeHtml(res.snapshot.name) + '"</div>' +
            '<div>' + lines.join('<br>') + '</div>' +
            formatExplorerNote(res.explorerPages) +
            '</div>'
        );
    }

    // -------------------------------------------------------------------------
    // Chat Command Router
    // -------------------------------------------------------------------------

    function handleChatMessage(msg) {
        if (!msg || msg.type !== 'api') { return; }
        var content = String(msg.content || '').trim();
        var isResetCmd = /^!table-reset(\s|$)/i.test(content);
        var isSnapCmd = /^!table-snapshot(\s|$)/i.test(content);
        var isRestoreCmd = /^!table-restore(\s|$)/i.test(content);

        if (!isResetCmd && !isSnapCmd && !isRestoreCmd) { return; }

        if (!isAuthorized(msg)) {
            if (typeof sendChat === 'function') {
                sendChat(CHAT_SENDER, '/w "' + (msg.who || 'player') + '" Only the GM can run table reset commands.');
            }
            return;
        }

        var st = ensureState();
        var tokens = content.split(/\s+/);
        var cmd = tokens[0].toLowerCase();
        var args = tokens.slice(1);
        var opts = parseFlags(args);

        if (cmd === '!table-snapshot') {
            var snapName = opts.positional.join(' ') || 'default';
            var snap = captureSnapshot(snapName, opts);
            whisperGM('Saved snapshot <b>"' + escapeHtml(snap.name) + '"</b> (' + snap.scope + '): ' +
                snap.handouts.length + ' handouts, ' +
                snap.tokens.length + ' tokens, ' +
                snap.doors.length + ' doors, ' +
                snap.windows.length + ' windows.');
            return;
        }

        if (cmd === '!table-restore') {
            var rName = opts.positional.join(' ') || 'default';
            var rRes = restoreSnapshot(rName, opts);
            if (rRes.error) {
                whisperGM('<span style="color:#f85149;">' + escapeHtml(rRes.error) + '</span>');
                return;
            }
            formatRestoreSummary(rRes);
            return;
        }

        // !table-reset subcommands
        var sub = (opts.positional[0] || 'menu').toLowerCase();
        if (sub === 'menu' || sub === 'help') {
            sendMenu();
            return;
        }

        if (sub === 'run') {
            var res = runStatelessReset(opts);
            formatStatelessSummary(res);
            return;
        }

        if (sub === 'scope') {
            var sc = (opts.positional[1] || '').toLowerCase();
            if (sc !== 'all' && sc !== 'page') {
                whisperGM('Usage: !table-reset scope &lt;all|page&gt;');
                return;
            }
            st.config.defaultScope = sc;
            whisperGM('Default reset scope set to <b>' + sc + '</b>.');
            return;
        }

        if (sub === 'pcs') {
            var pcMode = (opts.positional[1] || '').toLowerCase();
            if (pcMode === 'skip') { st.config.skipPCs = true; }
            else if (pcMode === 'include') { st.config.skipPCs = false; }
            else {
                whisperGM('Usage: !table-reset pcs &lt;include|skip&gt;');
                return;
            }
            whisperGM('PC tokens/sheets will be <b>' + (st.config.skipPCs ? 'skipped' : 'included') + '</b>.');
            return;
        }

        if (sub === 'set-landing') {
            var pid = getCurrentPageId();
            st.config.landingPageId = pid;
            whisperGM('Landing page set to <b>' + escapeHtml(getPageName(pid)) + '</b>.');
            return;
        }

        if (sub === 'clear-landing') {
            st.config.landingPageId = '';
            whisperGM('Landing page cleared.');
            return;
        }

        if (sub === 'allowlist') {
            var action = (opts.positional[1] || 'list').toLowerCase();
            var pat = opts.positional.slice(2).join(' ').trim();
            if (action === 'list') {
                whisperGM('Handout allowlist: <code>' + escapeHtml(st.config.handoutAllowlist.join(', ') || '(empty)') + '</code>');
                return;
            }
            if (action === 'add' && pat) {
                if (_.indexOf(st.config.handoutAllowlist, pat) === -1) {
                    st.config.handoutAllowlist.push(pat);
                }
                whisperGM('Added <code>' + escapeHtml(pat) + '</code> to handout allowlist.');
                return;
            }
            if (action === 'remove' && pat) {
                st.config.handoutAllowlist = _.filter(st.config.handoutAllowlist, function (item) {
                    return item.toLowerCase() !== pat.toLowerCase();
                });
                whisperGM('Removed <code>' + escapeHtml(pat) + '</code> from handout allowlist.');
                return;
            }
            whisperGM('Usage: !table-reset allowlist list | add &lt;pattern&gt; | remove &lt;pattern&gt;');
            return;
        }

        if (sub === 'snapshots') {
            var names = _.keys(st.snapshots);
            if (!names.length) {
                whisperGM('No snapshots saved.');
                return;
            }
            var listHtml = _.map(names, function (n) {
                var s = st.snapshots[n];
                return '<b>' + escapeHtml(n) + '</b> (' + escapeHtml(s.scope) + ', ' + s.tokens.length + ' tokens, ' + escapeHtml(s.createdAt) + ')';
            }).join('<br>');
            whisperGM('<div><b>Saved Snapshots:</b><br>' + listHtml + '</div>');
            return;
        }

        if (sub === 'delete-snapshot') {
            var delName = opts.positional.slice(1).join(' ').trim();
            if (!delName || !st.snapshots[delName]) {
                whisperGM('Snapshot not found: ' + escapeHtml(delName));
                return;
            }
            delete st.snapshots[delName];
            whisperGM('Deleted snapshot <b>"' + escapeHtml(delName) + '"</b>.');
            return;
        }

        sendMenu();
    }

    if (typeof on === 'function') {
        on('ready', function () {
            ensureState();
        });
        on('chat:message', handleChatMessage);
    }

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = {
            ensureState: ensureState,
            isAuthorized: isAuthorized,
            isHandoutAllowlisted: isHandoutAllowlisted,
            captureSnapshot: captureSnapshot,
            restoreSnapshot: restoreSnapshot,
            runStatelessReset: runStatelessReset,
            handleChatMessage: handleChatMessage
        };
    }
}(typeof globalThis !== 'undefined' ? globalThis : this));
