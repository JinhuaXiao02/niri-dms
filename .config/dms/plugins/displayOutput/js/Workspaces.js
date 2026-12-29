.pragma library

// Workspace bookkeeping, so a monitor never comes back empty.
//
// While the setup is "normal" (every connected output on, none mirroring) the
// service records each workspace's home output. When outputs go off or start
// mirroring, workspaces with windows are moved to a lit output (evacuate).
// When the setup is normal again they are moved back home (restore), and each
// output shows the workspace it showed before.
//
// Shared shape: { workspaces: [{ key, output, hasWindows, idx }],
//                 active: { output: key }, focused: key }

// ------------------------------------------------------------------ Hyprland

var hyprland = {
    listCommand: function () {
        // One process, two documents separated by a marker line.
        return ["sh", "-c", "hyprctl workspaces -j; echo '\n--8<--'; hyprctl monitors -j"];
    },

    parse: function (text) {
        var parts = String(text).split("--8<--");
        var ws = JSON.parse(parts[0]);
        var mons = JSON.parse(parts[1]);
        // keepShown: a workspace an output shows counts as living there even
        // when empty. Hyprland moves it along when its output starts mirroring
        // or goes off, and would otherwise leave it in front on the other one.
        var state = { workspaces: [], active: {}, focused: "", keepShown: true };
        for (var i = 0; i < ws.length; i++) {
            if (ws[i].id < 0)
                continue; // special workspaces follow their monitor's focus
            state.workspaces.push({ key: String(ws[i].id), output: ws[i].monitor, hasWindows: ws[i].windows > 0, idx: ws[i].id });
        }
        for (var j = 0; j < mons.length; j++) {
            var aw = mons[j].activeWorkspace;
            if (aw && aw.id > 0) {
                state.active[mons[j].name] = String(aw.id);
                if (mons[j].focused)
                    state.focused = String(aw.id);
            }
        }
        return state;
    },

    // moves: [{ key, to }]; then show `active` per output, then focus `focus`.
    steps: function (moves, active, focus) {
        var lines = [];
        moves.forEach(function (m) {
            lines.push("hl.dispatch(hl.dsp.workspace.move({ workspace = " + JSON.stringify(m.key) + ", monitor = " + JSON.stringify(m.to) + " }))");
        });
        for (var out in active)
            lines.push("hl.dispatch(hl.dsp.focus({ workspace = " + JSON.stringify(active[out]) + " }))");
        if (focus)
            lines.push("hl.dispatch(hl.dsp.focus({ workspace = " + JSON.stringify(focus) + " }))");
        if (lines.length === 0)
            return [];
        return [{ exec: ["hyprctl", "eval", lines.join("\n")], expectOk: true }];
    }
};

// ------------------------------------------------------------------ niri

var niri = {
    listCommand: function () {
        return ["niri", "msg", "--json", "workspaces"];
    },

    parse: function (text) {
        var ws = JSON.parse(text);
        var state = { workspaces: [], active: {}, focused: "" };
        for (var i = 0; i < ws.length; i++) {
            var w = ws[i];
            if (!w.output)
                continue;
            var key = String(w.id);
            state.workspaces.push({ key: key, output: w.output, hasWindows: w.active_window_id !== null && w.active_window_id !== undefined, idx: w.idx });
            if (w.is_active)
                state.active[w.output] = key;
            if (w.is_focused)
                state.focused = key;
        }
        return state;
    },

    // niri addresses workspaces by index on the focused output, so moves are
    // planned per source output from the highest index down (lower indices do
    // not shift while higher ones leave).
    steps: function (moves, active, focus, state) {
        var byKey = {};
        state.workspaces.forEach(function (w) { byKey[w.key] = w; });
        var bySource = {};
        moves.forEach(function (m) {
            var w = byKey[m.key];
            if (!w)
                return;
            (bySource[w.output] = bySource[w.output] || []).push({ idx: w.idx, to: m.to });
        });
        var steps = [];
        for (var src in bySource) {
            steps.push({ exec: ["niri", "msg", "action", "focus-monitor", src] });
            bySource[src].sort(function (a, b) { return b.idx - a.idx; }).forEach(function (m) {
                steps.push({ exec: ["niri", "msg", "action", "move-workspace-to-monitor", "--reference", String(m.idx), m.to] });
            });
        }
        var focusOutput = "";
        if (focus && byKey[focus])
            focusOutput = byKey[focus].output;
        if (steps.length && focusOutput)
            steps.push({ exec: ["niri", "msg", "action", "focus-monitor", focusOutput] });
        return steps;
    }
};

// ------------------------------------------------------------------ planning

// Every connected output on and none mirroring.
function isNormal(monitors) {
    return monitors.length > 0 && monitors.every(function (m) { return m.enabled && !m.mirrorOf; });
}

// key -> output for workspaces that hold windows (Hyprland: and the ones
// shown, see keepShown).
function snapshot(state) {
    var home = {};
    var shown = {};
    if (state.keepShown)
        for (var o in state.active)
            shown[state.active[o]] = true;
    state.workspaces.forEach(function (w) {
        if (w.hasWindows || shown[w.key])
            home[w.key] = w.output;
    });
    return { home: home, active: Object.assign({}, state.active) };
}

// Outputs that can show workspaces right now.
function litOutputs(monitors) {
    return monitors.filter(function (m) { return m.enabled && !m.mirrorOf; }).map(function (m) { return m.name; });
}

// Workspaces with windows sitting on an output that is off or mirroring go to
// that mirror's source, else to the first lit output (internal panel first).
//
// `fixView` (once, right after leaving the normal setup): the compositor may
// also have switched a lit output to a workspace that just arrived (Hyprland
// shows the mirrored output's focused workspace on the source). Each lit
// output goes back to the workspace it showed in the normal setup, and focus
// stays on what that output shows rather than following the moved workspace.
//
// Returns { moves: [{ key, to }], active: { output: key }, focus: key }.
function planEvacuate(state, monitors, snap, fixView) {
    var lit = litOutputs(monitors);
    var out = { moves: [], active: {}, focus: "" };
    if (lit.length === 0)
        return out;
    var byName = {};
    monitors.forEach(function (m) { byName[m.name] = m; });
    var preferred = monitors.filter(function (m) { return m.internal && lit.indexOf(m.name) >= 0; })[0];
    var fallback = preferred ? preferred.name : lit[0];
    var where = {};
    state.workspaces.forEach(function (w) {
        where[w.key] = w.output;
        if (!w.hasWindows || lit.indexOf(w.output) >= 0)
            return;
        var m = byName[w.output];
        var to = m && m.mirrorOf && lit.indexOf(m.mirrorOf) >= 0 ? m.mirrorOf : fallback;
        if (to !== w.output) {
            out.moves.push({ key: w.key, to: to });
            where[w.key] = to;
        }
    });
    if (!fixView)
        return out;
    var home = (snap && snap.home) || {};
    var prev = (snap && snap.active) || {};
    lit.forEach(function (o) {
        var want = prev[o];
        if (want && where[want] === o && state.active[o] !== want)
            out.active[o] = want;
    });
    // Focus: keep it if the focused workspace belongs where it is now; else the
    // workspace its output should show.
    var f = state.focused;
    if (f && where[f] && home[f] && home[f] !== where[f]) {
        var o2 = where[f];
        out.focus = out.active[o2] || prev[o2] || "";
    }
    if (!out.focus && Object.keys(out.active).length)
        out.focus = f;
    return out;
}

// Workspaces not on their recorded home output go back, when home is lit.
function planRestore(state, snap, monitors) {
    if (!snap || !snap.home)
        return { moves: [], active: {} };
    var lit = litOutputs(monitors);
    var moves = [];
    state.workspaces.forEach(function (w) {
        var home = snap.home[w.key];
        if (home && home !== w.output && lit.indexOf(home) >= 0)
            moves.push({ key: w.key, to: home });
    });
    // Show again what each output showed, if that workspace still exists and
    // will be there. Also without moves: a workspace that came along while
    // its output mirrored may be in front of the one the output showed.
    var exists = {};
    var at = {};
    state.workspaces.forEach(function (w) {
        exists[w.key] = true;
        at[w.key] = w.output;
    });
    moves.forEach(function (m) { at[m.key] = m.to; });
    var active = {};
    for (var out in snap.active || {}) {
        var want = snap.active[out];
        if (lit.indexOf(out) >= 0 && exists[want] && at[want] === out && (moves.length || state.active[out] !== want))
            active[out] = want;
    }
    return { moves: moves, active: active };
}
