/**
 * sr6-sync.js — Roll20 Mod Script (API) for Shadowrun 6e
 *
 * Commands:
 *   !sr6-sync [HandoutName]   (default: "SR6-Sync")
 *     Reads JSON from the named Handout and atomically syncs Token Action
 *     Abilities, `repeating_effects`, sheet settings (`enable_modifiers`,
 *     `matrix_overclock`), and vehicle Pilot/Sensor modifiers using `setWithWorker`
 *     so Roll20 sheetworkers recalculate ASDF immediately.
 *
 *   !attrib <hits|off> [CharacterName]   (default: "Étaín")
 *     Updates the `Attack + Sleaze Attribution` Effect row live at the table
 *     (`+(hits - 1)` ATK/SLZ) or toggles it off (`!attrib off`).
 */
on('ready', function () {
    'use strict';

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

    function setAttrWithWorker(charId, attrName, value) {
        var existing = findObjs({ _type: 'attribute', _characterid: charId, name: attrName });
        if (existing.length > 0) {
            existing[0].setWithWorker({ current: String(value) });
        } else {
            var attr = createObj('attribute', {
                _characterid: charId,
                name: attrName,
                current: String(value)
            });
            if (attr && typeof attr.setWithWorker === 'function') {
                attr.setWithWorker({ current: String(value) });
            }
        }
    }

    function syncCharacter(entry) {
        var charObj = findCharacter(entry.character_name);
        if (!charObj) {
            return 'Character not found: ' + entry.character_name;
        }
        var charId = charObj.id;

        // 1. Replace Token Action Abilities
        var oldAbilities = findObjs({ _type: 'ability', _characterid: charId });
        _.each(oldAbilities, function (ab) { ab.remove(); });
        var abilities = entry.abilities || [];
        _.each(abilities, function (ab) {
            createObj('ability', {
                _characterid: charId,
                name: ab.name,
                action: ab.action,
                istokenaction: ab.istokenaction !== false
            });
        });

        // 2. Replace repeating_effects
        var allAttrs = findObjs({ _type: 'attribute', _characterid: charId });
        _.each(allAttrs, function (attr) {
            if (/^repeating_effects_/i.test(attr.get('name'))) {
                attr.remove();
            }
        });
        var effects = entry.effects || [];
        _.each(effects, function (eff) {
            var rowId = generateRowId();
            var prefix = 'repeating_effects_' + rowId + '_';
            createObj('attribute', { _characterid: charId, name: prefix + 'name', current: eff.name || '' });
            createObj('attribute', { _characterid: charId, name: prefix + 'duration', current: eff.duration || '' });
            createObj('attribute', { _characterid: charId, name: prefix + 'source', current: eff.source || '' });
            createObj('attribute', { _characterid: charId, name: prefix + 'modifications', current: eff.modifications || '' });
            var activeVal = eff.active === false ? '0' : '1';
            var activeAttr = createObj('attribute', { _characterid: charId, name: prefix + 'active', current: activeVal });
            if (activeAttr && typeof activeAttr.setWithWorker === 'function') {
                activeAttr.setWithWorker({ current: activeVal });
            }
        });

        // 3. Apply sheet_settings & vehicle modifiers
        var settings = entry.sheet_settings || {};
        if (settings.enable_modifiers !== undefined) {
            setAttrWithWorker(charId, 'enable_modifiers', settings.enable_modifiers);
        }
        if (settings.matrix_overclock !== undefined) {
            setAttrWithWorker(charId, 'matrix_overclock', settings.matrix_overclock);
        }
        var vehRowIds = {};
        _.each(findObjs({ _type: 'attribute', _characterid: charId }), function (attr) {
            var m = attr.get('name').match(/^repeating_vehicle_([^_]+)_/i);
            if (m) { vehRowIds[m[1]] = true; }
        });
        _.each(_.keys(vehRowIds), function (rid) {
            if (settings.vehicle_pilot_mod !== undefined) {
                setAttrWithWorker(charId, 'repeating_vehicle_' + rid + '_pilot_modifier', settings.vehicle_pilot_mod);
            }
            if (settings.vehicle_sensor_mod !== undefined) {
                setAttrWithWorker(charId, 'repeating_vehicle_' + rid + '_sensor_modifier', settings.vehicle_sensor_mod);
            }
        });

        return 'Synced ' + charObj.get('name') + ': ' + effects.length + ' Effects, ' + abilities.length + ' Abilities';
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
                setAttrWithWorker(charObj.id, prefix + 'active', '0');
                sendChat('SR6-Sync', '/w gm ' + charObj.get('name') + ': Attribution OFF -> 2/2/9/9');
                return;
            }
            var hits = parseInt(arg, 10);
            if (isNaN(hits) || hits < 1) {
                sendChat('SR6-Sync', '/w gm Usage: !attrib <hits|off> [CharacterName]');
                return;
            }
            var delta = Math.max(0, hits - 1);
            setAttrWithWorker(charObj.id, prefix + 'modifications', 'attack_modifier: +' + delta + ', sleaze_modifier: +' + delta);
            setAttrWithWorker(charObj.id, prefix + 'active', '1');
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
