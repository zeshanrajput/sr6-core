/**
 * sr6_sync.js — Roll20 Mod Script (API) for Shadowrun 6e (`Shadowrun6thEdition.html`)
 *
 * Designed strictly against the upstream contract of Chuz's official Roll20
 * Shadowrun Sixth World character sheet (`Shadowrun6thEdition.html`) to eliminate
 * all manual post-import adjustments after `Options -> Import` (`doImport`).
 *
 * Commands:
 *   !sr6-sync [HandoutName]   (default: "SR6-Sync")
 *     Reads `sr6_sync_bundle.json` from the named Handout and atomically syncs:
 *       1. Token Action Abilities
 *       2. Clean reset of stale top-level `*_modifier` / `*_temp` attributes & toggles
 *          (`enable_modifiers = "1"`, `matrix_overclock = "0"`, `wild_die = "0"`)
 *       3. Hidden top-level skill attributes (`@{electronics}`, `@{firearms}`, etc.)
 *       4. `repeating_effects` (`active = "on"`, `flag = "display"`) + deterministic
 *          summed modifier application via `setWithWorker` (no multi-row async race)
 *       5. `repeating_grenade` (omitted by `doImport` & `clean()`)
 *       6. `repeating_range` & `repeating_melee` weapon pool calibration, `@{weapon}`
 *          header fix, and Primary weapon selection for Core -> Arms
 *       7. `repeating_vehicle` Pilot/Sensor modifiers and powered-on Autosofts
 *       8. `repeating_forms` Complex Form / Sprite Power roll skills and settings
 *          drawer collapse across Matrix repeating sections (`forms`, `echoes`,
 *          `devices`, `programs`)
 *
 *   !attrib <hits|off> [CharacterName]   (default: "Étaín")
 *     Updates the `Attack + Sleaze Attribution` Effect row live at the table
 *     (`+(hits - 1)` ATK/SLZ) or toggles it off (`!attrib off`) using `active = "on"`/`"0"`.
 */
on('ready', function () {
    'use strict';

    var ALLOWED_MODIFIERS = [
        'body_modifier', 'agility_modifier', 'reaction_modifier', 'strength_modifier',
        'willpower_modifier', 'logic_modifier', 'intuition_modifier', 'charisma_modifier',
        'magic_modifier', 'resonance_modifier',
        'overflow_modifier', 'physical_modifier', 'stun_modifier',
        'initiative_mod', 'initiative_dice_mod',
        'astral_initiative_mod', 'astral_initiative_dice_mod',
        'matrix_initiative_mod', 'matrix_initiative_dice_mod',
        'cold_sim_initiative_mod', 'cold_sim_initiative_dice_mod',
        'hot_sim_initiative_mod', 'hot_sim_initiative_dice_mod',
        'composure_modifier', 'judge_intentions_modifier', 'memory_modifier',
        'lift_carry_modifier', 'move_speed', 'sprint_speed', 'sprint_modifier',
        'attack_modifier', 'sleaze_modifier', 'data_processing_modifier',
        'firewall_modifier', 'matrix_defense_rating_modifier',
        'combat_paralysis', 'fade_compiling_modifier', 'sprite_resist_dv_modifier'
    ];

    var CORE_RECALC_MODIFIERS = [
        'body_modifier', 'agility_modifier', 'reaction_modifier', 'strength_modifier',
        'willpower_modifier', 'logic_modifier', 'intuition_modifier', 'charisma_modifier',
        'magic_modifier', 'resonance_modifier',
        'attack_modifier', 'sleaze_modifier', 'data_processing_modifier', 'firewall_modifier',
        'hot_sim_initiative_mod', 'hot_sim_initiative_dice_mod', 'stun_modifier'
    ];

    var TEMP_ATTRS = [
        'defense_temp', 'soak_temp',
        'body_temp', 'agility_temp', 'reaction_temp', 'strength_temp',
        'willpower_temp', 'logic_temp', 'intuition_temp', 'charisma_temp',
        'magic_temp', 'resonance_temp',
        'initiative_temp', 'initiative_dice_temp',
        'astral_initiative_temp', 'astral_initiative_dice_temp',
        'matrix_initiative_temp', 'matrix_initiative_dice_temp',
        'cold_sim_initiative_temp', 'cold_sim_initiative_dice_temp',
        'hot_sim_initiative_temp', 'hot_sim_initiative_dice_temp'
    ];

    var VEHICLE_AUTOSOFT_FIELDS = [
        { jsonKey: 'clearsight', attrKey: 'clearsight', powerKey: 'powered_on_clearsight' },
        { jsonKey: 'electronicWarfare', attrKey: 'electronicwarfare', powerKey: 'powered_on_electronicwarfare' },
        { jsonKey: 'evasion', attrKey: 'evasion', powerKey: 'powered_on_evasion' },
        { jsonKey: 'maneuvering', attrKey: 'maneuvering', powerKey: 'powered_on_maneuvering' },
        { jsonKey: 'stealth', attrKey: 'stealth', powerKey: 'powered_on_stealth' },
        { jsonKey: 'targeting', attrKey: 'targeting', powerKey: 'powered_on_targeting_0' }
    ];

    function normName(s) {
        return String(s || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    function decodeHtmlEntities(str) {
        return String(str || '')
            .replace(/<[^>]+>/g, '')
            .replace(/&quot;/g, '"')
            .replace(/&apos;|&#39;/g, "'")
            .replace(/&lt;/g, '<')
            .replace(/&gt;/g, '>')
            .replace(/&amp;/g, '&')
            .replace(/&nbsp;/g, ' ')
            .trim();
    }

    function generateRowId() {
        var chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
        var id = '-';
        for (var i = 0; i < 19; i++) {
            id += chars.charAt(Math.floor(Math.random() * chars.length));
        }
        return id;
    }

    function findCharacter(name) {
        var target = normName(name);
        var chars = findObjs({ _type: 'character' });
        for (var i = 0; i < chars.length; i++) {
            if (normName(chars[i].get('name')) === target) {
                return chars[i];
            }
        }
        return null;
    }

    function buildAttrIndex(charId) {
        var idx = {};
        _.each(findObjs({ _type: 'attribute', _characterid: charId }), function (a) {
            idx[a.get('name').toLowerCase()] = a;
        });
        return idx;
    }

    function setPlainAttr(charId, attrIdx, attrName, value) {
        var key = String(attrName).toLowerCase();
        var strVal = String(value);
        if (attrIdx[key]) {
            attrIdx[key].set('current', strVal);
            return attrIdx[key];
        }
        var created = createObj('attribute', {
            _characterid: charId,
            name: attrName,
            current: strVal
        });
        if (created) {
            attrIdx[key] = created;
        }
        return created;
    }

    function setAttrWithWorker(charId, attrIdx, attrName, value) {
        var key = String(attrName).toLowerCase();
        var strVal = String(value);
        var target = attrIdx ? attrIdx[key] : null;
        if (!target) {
            var found = findObjs({ _type: 'attribute', _characterid: charId, name: attrName });
            if (found.length > 0) {
                target = found[0];
            }
        }
        if (target) {
            target.setWithWorker({ current: strVal });
            if (attrIdx) { attrIdx[key] = target; }
            return target;
        }
        var created = createObj('attribute', {
            _characterid: charId,
            name: attrName,
            current: strVal
        });
        if (created) {
            if (attrIdx) { attrIdx[key] = created; }
            if (typeof created.setWithWorker === 'function') {
                created.setWithWorker({ current: strVal });
            }
        }
        return created;
    }

    function collectSectionRows(charId, sectionName) {
        var rows = {};
        var re = new RegExp('^repeating_' + sectionName + '_([^_]+)_(.+)$', 'i');
        _.each(findObjs({ _type: 'attribute', _characterid: charId }), function (attr) {
            var m = attr.get('name').match(re);
            if (m) {
                var rid = m[1];
                var field = m[2].toLowerCase();
                if (!rows[rid]) {
                    rows[rid] = { id: rid, fields: {} };
                }
                rows[rid].fields[field] = attr.get('current');
            }
        });
        return rows;
    }

    function parseModificationString(modStr, totals) {
        if (!modStr) { return; }
        var parts = String(modStr).split(/\s*,\s*/);
        _.each(parts, function (part) {
            if (!part) { return; }
            var kv = part.split(/\s*:\s*/);
            if (kv.length < 2) { return; }
            var k = kv[0].trim();
            var v = parseInt(kv[1], 10);
            if (!k || isNaN(v)) { return; }
            totals[k] = (totals[k] || 0) + v;
        });
    }

    function syncCharacter(entry) {
        var charObj = findCharacter(entry.character_name);
        if (!charObj) {
            return 'Character not found: ' + entry.character_name;
        }
        var charId = charObj.id;

        // 1. Replace Token Action Abilities
        _.each(findObjs({ _type: 'ability', _characterid: charId }), function (ab) {
            ab.remove();
        });
        var abilities = entry.abilities || [];
        _.each(abilities, function (ab) {
            createObj('ability', {
                _characterid: charId,
                name: ab.name,
                action: ab.action,
                istokenaction: ab.istokenaction !== false
            });
        });

        // 2. Wipe old `repeating_effects` & `repeating_grenade` rows before indexing
        _.each(findObjs({ _type: 'attribute', _characterid: charId }), function (attr) {
            var aname = attr.get('name');
            if (/^repeating_effects_/i.test(aname) || /^repeating_grenade_/i.test(aname)) {
                attr.remove();
            }
        });

        var attrIdx = buildAttrIndex(charId);

        // 3. Reset stale top-level modifiers, temporary modifiers & sheet toggles
        _.each(ALLOWED_MODIFIERS, function (modKey) {
            if (attrIdx[modKey]) {
                attrIdx[modKey].set('current', '0');
            }
        });
        _.each(TEMP_ATTRS, function (tempKey) {
            if (attrIdx[tempKey]) {
                attrIdx[tempKey].set('current', '0');
            }
        });

        var settings = entry.sheet_settings || {};
        // Hold `enable_modifiers = "0"` while creating `repeating_effects` rows so open
        // browser clients do not double-apply `on("change:repeating_effects")` on top
        // of our deterministic `modTotals` application below; flip to target `"1"` after 1.5s.
        var targetEnableModifiers = settings.enable_modifiers !== undefined ? String(settings.enable_modifiers) : '1';
        setPlainAttr(charId, attrIdx, 'enable_modifiers', '0');
        setPlainAttr(charId, attrIdx, 'matrix_overclock', settings.matrix_overclock !== undefined ? settings.matrix_overclock : '0');
        setPlainAttr(charId, attrIdx, 'wild_die', settings.wild_die !== undefined ? settings.wild_die : '0');

        // 4. Sync hidden top-level skill ratings (`@{electronics}`, `@{firearms}`, etc.)
        if (entry.skills) {
            _.each(_.keys(entry.skills), function (skKey) {
                setPlainAttr(charId, attrIdx, skKey, entry.skills[skKey]);
            });
        }

        // 5. Create `repeating_effects` rows (`active = "on"`) and deterministically apply summed modifiers
        var effects = entry.effects || [];
        var modTotals = {};
        _.each(effects, function (eff) {
            var rowId = generateRowId();
            var prefix = 'repeating_effects_' + rowId + '_';
            var isActive = eff.active !== false;
            setPlainAttr(charId, attrIdx, prefix + 'name', eff.name || '');
            setPlainAttr(charId, attrIdx, prefix + 'duration', eff.duration || '');
            setPlainAttr(charId, attrIdx, prefix + 'source', eff.source || '');
            setPlainAttr(charId, attrIdx, prefix + 'notes', eff.notes || '');
            setPlainAttr(charId, attrIdx, prefix + 'modifications', eff.modifications || '');
            setPlainAttr(charId, attrIdx, prefix + 'active', isActive ? 'on' : '0');
            setPlainAttr(charId, attrIdx, prefix + 'flag', 'display');
            if (isActive) {
                parseModificationString(eff.modifications, modTotals);
            }
        });

        var touchedModKeys = {};
        _.each(_.keys(modTotals), function (k) {
            touchedModKeys[k] = true;
            setAttrWithWorker(charId, attrIdx, k, modTotals[k]);
        });
        _.each(CORE_RECALC_MODIFIERS, function (coreKey) {
            if (!touchedModKeys[coreKey]) {
                setAttrWithWorker(charId, attrIdx, coreKey, 0);
            }
        });

        // 6. Populate `repeating_grenade` (omitted by `doImport`)
        var grenades = entry.grenades || [];
        _.each(grenades, function (g) {
            var rowId = generateRowId();
            var prefix = 'repeating_grenade_' + rowId + '_';
            setPlainAttr(charId, attrIdx, prefix + 'name', g.name || 'Grenade');
            setPlainAttr(charId, attrIdx, prefix + 'type', g.type || '@{athletics}+@{agility}');
            setPlainAttr(charId, attrIdx, prefix + 'dicepool', g.dicepool !== undefined ? g.dicepool : 0);
            setPlainAttr(charId, attrIdx, prefix + 'dicepool_modifier', g.dicepool_modifier !== undefined ? g.dicepool_modifier : 0);
            setPlainAttr(charId, attrIdx, prefix + 'spec', '0');
            setPlainAttr(charId, attrIdx, prefix + 'expert', '0');
            setPlainAttr(charId, attrIdx, prefix + 'ground_zero', g.ground_zero || '');
            setPlainAttr(charId, attrIdx, prefix + 'close', g.close || '');
            setPlainAttr(charId, attrIdx, prefix + 'near', g.near || '');
            setPlainAttr(charId, attrIdx, prefix + 'blast', g.blast || '');
            setPlainAttr(charId, attrIdx, prefix + 'notes', g.notes || '');
            setPlainAttr(charId, attrIdx, prefix + 'flag', 'display');
        });

        // 7. Calibrate `repeating_range` & `repeating_melee` weapon pools and Primary weapons
        function syncWeaponSection(sectionName, syncList, isRanged) {
            if (!syncList || !syncList.length) { return 0; }
            var rows = collectSectionRows(charId, sectionName);
            var matched = 0;
            _.each(_.values(rows), function (row) {
                var rName = normName(row.fields.name || '');
                var spec = _.find(syncList, function (w) { return normName(w.name) === rName; });
                if (!spec) { return; }
                matched += 1;
                var prefix = 'repeating_' + sectionName + '_' + row.id + '_';
                if (isRanged) {
                    setPlainAttr(charId, attrIdx, prefix + 'weapon', spec.name);
                    setPlainAttr(charId, attrIdx, prefix + 'default_mode', spec.default_mode || 'Semi Auto');
                    setPlainAttr(charId, attrIdx, prefix + 'mode', spec.default_mode || 'Semi Auto');
                } else {
                    setPlainAttr(charId, attrIdx, prefix + 'default_mode', 'Single Shot');
                }
                setPlainAttr(charId, attrIdx, prefix + 'skill', spec.skill_display);
                setPlainAttr(charId, attrIdx, prefix + 'attribute', spec.attribute_display);
                setPlainAttr(charId, attrIdx, prefix + 'attr_rating', spec.attr_rating);
                setPlainAttr(charId, attrIdx, prefix + 'rating', spec.skill_rating);
                setPlainAttr(charId, attrIdx, prefix + 'spec', '0');
                setPlainAttr(charId, attrIdx, prefix + 'expert', '0');
                setPlainAttr(charId, attrIdx, prefix + 'dicepool_modifier', spec.dicepool_modifier);
                setPlainAttr(charId, attrIdx, prefix + 'dicepool', spec.dicepool);
                setPlainAttr(charId, attrIdx, prefix + 'dicepool_base', spec.dicepool);
                setPlainAttr(charId, attrIdx, prefix + 'flag', 'display');
                if (spec.primary) {
                    setAttrWithWorker(charId, attrIdx, prefix + 'primary', 'primary');
                } else {
                    setPlainAttr(charId, attrIdx, prefix + 'primary', '0');
                }
            });
            return matched;
        }

        var rangedCount = syncWeaponSection('range', entry.ranged_weapons, true);
        var meleeCount = syncWeaponSection('melee', entry.melee_weapons, false);

        // 8. Configure `repeating_vehicle` modifiers & powered-on Autosofts
        var vehRows = collectSectionRows(charId, 'vehicle');
        var vehSpecs = entry.vehicles || [];
        _.each(_.values(vehRows), function (row) {
            var rName = normName(row.fields.name || '');
            var vSpec = _.find(vehSpecs, function (vs) { return normName(vs.name) === rName; });
            if (!vSpec && vehSpecs.length === 1 && _.size(vehRows) === 1) {
                vSpec = vehSpecs[0];
            }
            var prefix = 'repeating_vehicle_' + row.id + '_';
            setPlainAttr(charId, attrIdx, prefix + 'flag', 'display');
            if (vSpec) {
                if (vSpec.pilot_base !== undefined) {
                    setPlainAttr(charId, attrIdx, prefix + 'pilot_base', vSpec.pilot_base);
                }
                if (vSpec.sensor_base !== undefined) {
                    setPlainAttr(charId, attrIdx, prefix + 'sensor_base', vSpec.sensor_base);
                }
                var softs = vSpec.autosofts || {};
                _.each(VEHICLE_AUTOSOFT_FIELDS, function (af) {
                    var sVal = parseInt(softs[af.jsonKey] || 0, 10) || 0;
                    setPlainAttr(charId, attrIdx, prefix + af.attrKey, sVal);
                    setPlainAttr(charId, attrIdx, prefix + af.powerKey, sVal > 0 ? '1' : '0');
                });
                setAttrWithWorker(charId, attrIdx, prefix + 'pilot_modifier', vSpec.pilot_modifier || 0);
                setAttrWithWorker(charId, attrIdx, prefix + 'sensor_modifier', vSpec.sensor_modifier || 0);
            } else {
                if (settings.vehicle_pilot_mod !== undefined) {
                    setAttrWithWorker(charId, attrIdx, prefix + 'pilot_modifier', settings.vehicle_pilot_mod);
                }
                if (settings.vehicle_sensor_mod !== undefined) {
                    setAttrWithWorker(charId, attrIdx, prefix + 'sensor_modifier', settings.vehicle_sensor_mod);
                }
            }
        });

        // 9. Configure `repeating_forms` roll skills & collapse open Matrix settings drawers
        var formRows = collectSectionRows(charId, 'forms');
        var formSpecs = entry.complex_forms || [];
        _.each(_.values(formRows), function (row) {
            var rName = normName(row.fields.name || '');
            var fSpec = _.find(formSpecs, function (fs) { return normName(fs.name) === rName; });
            var prefix = 'repeating_forms_' + row.id + '_';
            setPlainAttr(charId, attrIdx, prefix + 'flag', 'display');
            setPlainAttr(charId, attrIdx, prefix + 'spec', '0');
            setPlainAttr(charId, attrIdx, prefix + 'expert', '0');
            if (fSpec) {
                setPlainAttr(charId, attrIdx, prefix + 'skill', fSpec.skill || '@{electronics}');
                setPlainAttr(charId, attrIdx, prefix + 'dicepool_modifier', fSpec.dicepool_modifier || 0);
            }
        });

        _.each(['echoes', 'devices', 'programs'], function (sec) {
            var secRows = collectSectionRows(charId, sec);
            _.each(_.values(secRows), function (row) {
                setPlainAttr(charId, attrIdx, 'repeating_' + sec + '_' + row.id + '_flag', 'display');
            });
        });

        if (targetEnableModifiers === '1') {
            setTimeout(function () {
                var liveEnable = findObjs({ _type: 'attribute', _characterid: charId, name: 'enable_modifiers' });
                if (liveEnable.length > 0) {
                    liveEnable[0].set('current', '1');
                } else {
                    createObj('attribute', { _characterid: charId, name: 'enable_modifiers', current: '1' });
                }
            }, 1500);
        }

        return (
            'Synced ' + charObj.get('name') + ': ' +
            effects.length + ' Effects, ' +
            grenades.length + ' Grenades, ' +
            (rangedCount + meleeCount) + ' Weapons, ' +
            _.size(vehRows) + ' Vehicles, ' +
            abilities.length + ' Abilities'
        );
    }

    on('chat:message', function (msg) {
        if (msg.type !== 'api') { return; }
        var content = msg.content.trim();

        if (content.indexOf('!sr6-sync-json') === 0) {
            var inlineRaw = content.replace(/^!sr6-sync-json\s*/i, '').trim();
            processSyncJson(inlineRaw);
            return;
        }

        if (content.indexOf('!sr6-sync') === 0) {
            var handoutName = content.replace(/^!sr6-sync\s*/i, '').trim() || 'SR6-Sync';
            var handouts = findObjs({ _type: 'handout', name: handoutName });
            if (!handouts.length) {
                sendChat('SR6-Sync', '/w gm Handout "' + handoutName + '" not found.');
                return;
            }
            handouts[0].get('notes', function (notes) {
                var raw = decodeHtmlEntities(notes);
                if (!raw) {
                    handouts[0].get('gmnotes', function (gmnotes) {
                        processSyncJson(decodeHtmlEntities(gmnotes));
                    });
                } else {
                    processSyncJson(raw);
                }
            });
            return;
        }

        if (content.indexOf('!attrib') === 0) {
            var parts = content.replace(/^!attrib\s*/i, '').trim().split(/\s+/);
            var arg = (parts[0] || '').toLowerCase();
            var charName = parts.slice(1).join(' ') || 'Étaín';
            var charObj = findCharacter(charName);
            if (!charObj) {
                sendChat('SR6-Sync', '/w gm Character not found: ' + charName);
                return;
            }
            var attrs = findObjs({ _type: 'attribute', _characterid: charObj.id });
            var targetRow = null;
            _.each(attrs, function (a) {
                var m = a.get('name').match(/^repeating_effects_([^_]+)_name$/i);
                if (m && String(a.get('current')).toLowerCase().indexOf('attribution') !== -1) {
                    targetRow = m[1];
                }
            });
            if (!targetRow) {
                sendChat('SR6-Sync', '/w gm No Attribution effect row found on ' + charObj.get('name'));
                return;
            }
            var prefix = 'repeating_effects_' + targetRow + '_';
            if (arg === 'off' || arg === '0') {
                setAttrWithWorker(charObj.id, null, prefix + 'active', '0');
                sendChat('SR6-Sync', '/w gm ' + charObj.get('name') + ': Attribution OFF -> 2/2/9/9');
                return;
            }
            var hits = parseInt(arg, 10);
            if (isNaN(hits) || hits < 1) {
                sendChat('SR6-Sync', '/w gm Usage: !attrib <hits|off> [CharacterName]');
                return;
            }
            var delta = Math.max(0, hits - 1);
            setAttrWithWorker(charObj.id, null, prefix + 'modifications', 'attack_modifier: +' + delta + ', sleaze_modifier: +' + delta);
            setAttrWithWorker(charObj.id, null, prefix + 'active', 'on');
            sendChat('SR6-Sync', '/w gm ' + charObj.get('name') + ': Attribution (' + hits + ' hits -> +' + delta + '/+' + delta + ') -> ' + (2 + delta) + '/' + (2 + delta) + '/9/9');
        }
    });

    function processSyncJson(raw) {
        try {
            var data = JSON.parse(raw);
            var list = _.isArray(data.characters) ? data.characters : [data];
            var results = _.map(list, syncCharacter);
            sendChat('SR6-Sync', '/w gm [SR6-Sync] ' + results.join(' | '));
        } catch (err) {
            sendChat('SR6-Sync', '/w gm [SR6-Sync] JSON parse error: ' + err.message);
        }
    }
});
