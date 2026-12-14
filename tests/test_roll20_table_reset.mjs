import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT_PATH = path.resolve(__dirname, '../scripts/roll20/sr6_table_reset.js');
const SCRIPT_SRC = fs.readFileSync(SCRIPT_PATH, 'utf8');

function createObj(type, props) {
    const data = { _type: type, ...props };
    return {
        id: data.id,
        get(k) { return data[k]; },
        set(k, v) {
            if (typeof k === 'object' && k !== null) {
                Object.assign(data, k);
            } else {
                data[k] = v;
            }
        },
        setWithWorker(obj) {
            Object.assign(data, obj);
            data._workerCalled = (data._workerCalled || 0) + 1;
        },
        remove() {
            data._removed = true;
        },
        _raw: data
    };
}

function createSandbox() {
    const objects = [];
    const handlers = {};
    const chatLog = [];
    const state = {};
    const campaignObj = createObj('campaign', {
        id: 'camp1',
        playerpageid: 'page1',
        turnorder: '[{"id":"tok_pc","pr":12}]',
        initiativepage: true,
        playerspecificpages: '{"p1":"page2"}'
    });

    const _ = {
        isArray: Array.isArray,
        each(col, fn) {
            if (Array.isArray(col)) { col.forEach(fn); }
            else if (col && typeof col === 'object') {
                Object.keys(col).forEach((k) => fn(col[k], k));
            }
        },
        map(col, fn) {
            if (Array.isArray(col)) { return col.map(fn); }
            return Object.keys(col || {}).map((k) => fn(col[k], k));
        },
        filter(col, fn) {
            return (col || []).filter(fn);
        },
        keys(obj) {
            return Object.keys(obj || {});
        },
        size(col) {
            if (Array.isArray(col)) { return col.length; }
            return Object.keys(col || {}).length;
        },
        indexOf(arr, item) {
            return (arr || []).indexOf(item);
        }
    };

    const sandbox = {
        state,
        _,
        Campaign: () => campaignObj,
        playerIsGM: (pid) => pid === 'gm1',
        sendChat: (who, msg) => { chatLog.push({ who, msg }); },
        on: (evt, fn) => {
            handlers[evt] = handlers[evt] || [];
            handlers[evt].push(fn);
        },
        findObjs: (query) => {
            return objects.filter((o) => {
                if (o._raw._removed) { return false; }
                for (const k of Object.keys(query)) {
                    if (o.get(k) !== query[k]) { return false; }
                }
                return true;
            });
        },
        getObj: (type, id) => {
            return objects.find((o) => !o._raw._removed && o.get('_type') === type && o.id === id) || null;
        },
        module: { exports: {} }
    };

    vm.runInNewContext(SCRIPT_SRC, sandbox, { filename: 'sr6_table_reset.js' });
    (handlers.ready || []).forEach((fn) => fn());

    function emitChat(content, playerid = 'gm1', who = 'GM') {
        const msg = { type: 'api', content, playerid, who };
        (handlers['chat:message'] || []).forEach((fn) => fn(msg));
    }

    return {
        sandbox,
        objects,
        chatLog,
        state,
        campaignObj,
        emitChat,
        add(type, props) {
            const obj = createObj(type, props);
            objects.push(obj);
            return obj;
        }
    };
}

function seedWorld(sb) {
    sb.add('page', { id: 'page1', name: 'Downtown', dynamic_lighting_enabled: true, explorer_mode: true });
    sb.add('page', { id: 'page2', name: 'Safehouse', dynamic_lighting_enabled: false, explorer_mode: false });

    sb.add('handout', { id: 'h_sync', name: 'SR6-Sync', inplayerjournals: 'all', controlledby: '' });
    sb.add('handout', { id: 'h_lore', name: 'Lore: Seattle', inplayerjournals: 'all', controlledby: '' });
    sb.add('handout', { id: 'h_clue', name: 'Corp Floorplan', inplayerjournals: 'p1,p2', controlledby: '' });

    sb.add('character', { id: 'c_pc', name: 'Étaín', controlledby: 'p1' });
    sb.add('character', { id: 'c_npc', name: 'Wuxing Guard', controlledby: '' });

    sb.add('attribute', { id: 'a_pc_phys', _characterid: 'c_pc', name: 'physical', current: '6', max: '10' });
    sb.add('attribute', { id: 'a_pc_ovf', _characterid: 'c_pc', name: 'overflow', current: '2', max: '6' });
    sb.add('attribute', { id: 'a_npc_phys', _characterid: 'c_npc', name: 'physical', current: '3', max: '10' });
    sb.add('attribute', { id: 'a_npc_stun', _characterid: 'c_npc', name: 'stun', current: '4', max: '10' });

    sb.add('graphic', {
        id: 'tok_pc', _subtype: 'token', _pageid: 'page1', name: 'Étaín', represents: 'c_pc',
        layer: 'objects', left: 140, top: 140, statusmarkers: 'red,bleeding', tint_color: '#ff0000',
        bar1_value: '6', bar1_max: '10', bar1_link: 'a_pc_phys',
        bar2_value: '2', bar2_max: '6', bar2_link: 'a_pc_ovf',
        emits_bright_light: true, bright_light_distance: 30,
        has_bright_light_vision: true, has_night_vision: true, night_vision_distance: 60
    });

    sb.add('graphic', {
        id: 'tok_npc', _subtype: 'token', _pageid: 'page1', name: 'Guard 1', represents: 'c_npc',
        layer: 'objects', left: 280, top: 280, statusmarkers: 'dead', tint_color: '#333333',
        bar1_value: '3', bar1_max: '10', bar1_link: '',
        bar2_value: '4', bar2_max: '10', bar2_link: '',
        emits_bright_light: false, bright_light_distance: 0,
        has_bright_light_vision: true, has_night_vision: false, night_vision_distance: 0
    });

    sb.add('graphic', {
        id: 'tok_p2', _subtype: 'token', _pageid: 'page2', name: 'Drone P2', represents: '',
        layer: 'objects', left: 70, top: 70, statusmarkers: 'blue', tint_color: 'transparent',
        bar1_value: '2', bar1_max: '8', bar1_link: ''
    });

    sb.add('door', { id: 'd1', _pageid: 'page1', isOpen: true, isLocked: false, isSecret: false });
    sb.add('window', { id: 'w1', _pageid: 'page1', isOpen: true, isLocked: false });

    sb.add('path', { id: 'wall1', _pageid: 'page1', layer: 'walls' });
    sb.add('path', { id: 'map1', _pageid: 'page1', layer: 'map' });
    sb.add('pathv2', { id: 'draw1', _pageid: 'page1', layer: 'objects' });
    sb.add('text', { id: 'txt1', _pageid: 'page1', layer: 'objects' });

    sb.add('jukeboxtrack', { id: 'jb1', title: 'Combat Synth', playing: true });
}

test('GM authorization blocks non-GM players', () => {
    const sb = createSandbox();
    seedWorld(sb);

    sb.emitChat('!table-reset run', 'player1', 'PlayerOne');
    assert.equal(sb.chatLog.length, 1);
    assert.match(sb.chatLog[0].msg, /Only the GM/);
    assert.equal(sb.getObj ? undefined : sb.objects.find((o) => o.id === 'h_clue').get('inplayerjournals'), 'p1,p2');
});

test('Stateless reset unshares non-allowlisted handouts, resets tokens/sheets, closes doors, preserves walls', () => {
    const sb = createSandbox();
    seedWorld(sb);

    sb.emitChat('!table-reset allowlist add Lore:*');
    sb.emitChat('!table-reset run');

    const get = (id) => sb.objects.find((o) => o.id === id);

    // Handouts
    assert.equal(get('h_sync').get('inplayerjournals'), 'all');
    assert.equal(get('h_lore').get('inplayerjournals'), 'all');
    assert.equal(get('h_clue').get('inplayerjournals'), '');

    // Tokens & linked sheet attrs
    assert.equal(get('tok_pc').get('statusmarkers'), '');
    assert.equal(get('tok_pc').get('tint_color'), 'transparent');
    assert.equal(get('tok_pc').get('bar1_value'), '10');
    assert.equal(get('tok_pc').get('bar2_value'), '0');
    assert.equal(get('tok_pc').get('emits_bright_light'), false);
    assert.equal(get('tok_pc').get('has_night_vision'), false);
    assert.equal(get('a_pc_phys').get('current'), '10');
    assert.equal(get('a_pc_phys')._raw._workerCalled, 1);
    assert.equal(get('a_pc_ovf').get('current'), '0');
    assert.equal(get('a_npc_phys').get('current'), '10');
    assert.equal(get('a_npc_stun').get('current'), '10');

    // Doors & Windows
    assert.equal(get('d1').get('isOpen'), false);
    assert.equal(get('w1').get('isOpen'), false);

    // Drawings: objects layer removed, walls & map preserved
    assert.equal(Boolean(get('draw1')._raw._removed), true);
    assert.equal(Boolean(get('txt1')._raw._removed), true);
    assert.equal(Boolean(get('wall1')._raw._removed), false);
    assert.equal(Boolean(get('map1')._raw._removed), false);

    // Campaign & Jukebox
    assert.equal(sb.campaignObj.get('turnorder'), '[]');
    assert.equal(sb.campaignObj.get('initiativepage'), false);
    assert.equal(sb.campaignObj.get('playerspecificpages'), false);
    assert.equal(get('jb1').get('playing'), false);

    // Explorer mode reminder
    const lastMsg = sb.chatLog[sb.chatLog.length - 1].msg;
    assert.match(lastMsg, /Explorer Mode Reminder/);
    assert.match(lastMsg, /Downtown/);
});

test('Stateless reset --skip-pcs and --dry-run and --page behave accurately', () => {
    const sb = createSandbox();
    seedWorld(sb);

    // Dry run should mutate nothing
    sb.emitChat('!table-reset run --dry-run');
    const get = (id) => sb.objects.find((o) => o.id === id);
    assert.equal(get('h_clue').get('inplayerjournals'), 'p1,p2');
    assert.equal(get('tok_pc').get('statusmarkers'), 'red,bleeding');
    assert.match(sb.chatLog[sb.chatLog.length - 1].msg, /\[DRY RUN\]/);

    // Page + skip-pcs: tok_pc untouched, tok_p2 (on page2) untouched, tok_npc reset
    sb.emitChat('!table-reset run --page --skip-pcs');
    assert.equal(get('tok_pc').get('statusmarkers'), 'red,bleeding');
    assert.equal(get('a_pc_phys').get('current'), '6');
    assert.equal(get('tok_p2').get('statusmarkers'), 'blue');
    assert.equal(get('tok_npc').get('statusmarkers'), '');
    assert.equal(get('tok_npc').get('bar1_value'), '10');
});

test('Snapshot and restore exact pre-mission state and handle extra tokens', () => {
    const sb = createSandbox();
    seedWorld(sb);
    const get = (id) => sb.objects.find((o) => o.id === id);

    // Set clean baseline before snapshot
    get('h_clue').set('inplayerjournals', '');
    get('tok_pc').set({ statusmarkers: '', tint_color: 'transparent', bar1_value: '10', left: 140, top: 140 });
    get('a_pc_phys').set('current', '10');
    get('d1').set('isOpen', false);

    sb.emitChat('!table-snapshot run1');

    // Mutate table during mission
    get('h_clue').set('inplayerjournals', 'all');
    get('tok_pc').set({ statusmarkers: 'skull', left: 500, top: 600, bar1_value: '2' });
    get('a_pc_phys').set('current', '2');
    get('d1').set('isOpen', true);
    const extraTok = sb.add('graphic', {
        id: 'tok_extra', _subtype: 'token', _pageid: 'page1', name: 'Reinforcement', layer: 'objects'
    });
    const extraDraw = sb.add('path', {
        id: 'draw_extra', _pageid: 'page1', layer: 'objects'
    });

    // Restore with --hide-extra
    sb.emitChat('!table-restore run1 --hide-extra');
    assert.equal(get('h_clue').get('inplayerjournals'), '');
    assert.equal(get('tok_pc').get('statusmarkers'), '');
    assert.equal(get('tok_pc').get('left'), 140);
    assert.equal(get('tok_pc').get('top'), 140);
    assert.equal(get('a_pc_phys').get('current'), '10');
    assert.equal(get('d1').get('isOpen'), false);
    assert.equal(extraTok.get('layer'), 'gmlayer');
    assert.equal(Boolean(extraDraw._raw._removed), true);
    assert.equal(Boolean(get('draw1')._raw._removed), false);

    // Restore with --prune-extra
    sb.emitChat('!table-restore run1 --prune-extra');
    assert.equal(Boolean(extraTok._raw._removed), true);
});

test('Config commands and GM chat menu work', () => {
    const sb = createSandbox();
    seedWorld(sb);

    sb.emitChat('!table-reset scope page');
    assert.equal(sb.state.SR6TableReset.config.defaultScope, 'page');

    sb.emitChat('!table-reset pcs skip');
    assert.equal(sb.state.SR6TableReset.config.skipPCs, true);

    sb.emitChat('!table-reset set-landing');
    assert.equal(sb.state.SR6TableReset.config.landingPageId, 'page1');

    sb.emitChat('!table-reset');
    const menuMsg = sb.chatLog[sb.chatLog.length - 1].msg;
    assert.match(menuMsg, /SR6 Table Reset/);
    assert.match(menuMsg, /!table-snapshot/);
    assert.match(menuMsg, /!table-reset run/);
});
