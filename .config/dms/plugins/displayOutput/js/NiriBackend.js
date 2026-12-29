.pragma library
.import "Modes.js" as Modes
.import "Config.js" as Config

// niri. Pure functions returning steps for DisplayOutputService:
//   { exec: argv }                       run a command
//   { mirrorStart: { target, source } }  show `source` fullscreen on `target` (wl-mirror)
//   { mirrorStop: name }                 stop mirrors whose target or source is `name`
//
// niri has no output mirroring of its own, so mirrors are wl-mirror windows the
// service owns; `externalMirror` tells the service to track them itself.
// `niri msg output` changes are runtime only, like typing them in a terminal.

var id = "niri";
var externalMirror = true;

function listCommand() {
    return ["niri", "msg", "--json", "outputs"];
}

var transforms = ["Normal", "90", "180", "270", "Flipped", "Flipped90", "Flipped180", "Flipped270"];

function parse(text) {
    var data = JSON.parse(text);
    var list = [];
    for (var name in data) {
        var o = data[name];
        var modes = (o.modes || []).map(function (md) {
            return { width: md.width, height: md.height, refresh: md.refresh_rate / 1000.0 };
        });
        var cur = o.current_mode !== null && o.current_mode !== undefined ? modes[o.current_mode] : null;
        var logical = o.logical || null;
        var internal = Config.isInternal(name);
        list.push({
            name: name,
            label: Modes.label(o.make, o.model, name, internal, Config.text.builtIn),
            make: o.make || "",
            model: o.model || "",
            serial: o.serial || "",
            internal: internal,
            enabled: cur !== null && logical !== null,
            width: cur ? cur.width : 0,
            height: cur ? cur.height : 0,
            refresh: cur ? cur.refresh : 0,
            scale: logical ? logical.scale : 1,
            transform: logical ? Math.max(0, transforms.indexOf(String(logical.transform).replace(/^_/, ""))) : 0,
            x: logical ? logical.x : 0,
            y: logical ? logical.y : 0,
            mirrorOf: "",
            modes: modes,
            ddcBus: -1
        });
    }
    return list;
}

function output(name, args) {
    return { exec: ["niri", "msg", "output", name].concat(args) };
}

function setEnabled(monitors, name, on) {
    return on ? [output(name, ["on"])] : [{ mirrorStop: name }, output(name, ["off"])];
}

// niri keeps explicit positions as they are, so after a size change the row is
// re-packed here (same rule as the Hyprland backend) to avoid gaps/overlaps.
function repackAfter(monitors, name, change) {
    var entries = monitors.filter(function (m) { return m.enabled; }).map(function (m) {
        var w = m.name === name && change.width ? change.width : m.width;
        var h = m.name === name && change.height ? change.height : m.height;
        var s = m.name === name && change.scale ? change.scale : m.scale;
        return { name: m.name, x: m.x, y: m.y, width: Modes.logicalWidth(w, h, s, m.transform) };
    });
    var xs = Modes.packRow(entries);
    var steps = [];
    if (!xs)
        return steps;
    for (var i = 0; i < entries.length; i++) {
        var e = entries[i];
        if (xs[e.name] !== e.x)
            steps.push(output(e.name, ["position", "set", String(xs[e.name]), String(e.y)]));
    }
    return steps;
}

function setMode(monitors, name, width, height, refresh) {
    return [output(name, ["mode", width + "x" + height + "@" + refresh.toFixed(3)])]
        .concat(repackAfter(monitors, name, { width: width, height: height }));
}

function setScale(monitors, name, scale) {
    return [output(name, ["scale", String(scale)])]
        .concat(repackAfter(monitors, name, { scale: scale }));
}

function setMirror(monitors, target, source) {
    var steps = [{ mirrorStop: target }];
    if (source)
        steps.push({ mirrorStart: { target: target, source: source } });
    return steps;
}

var transformArgs = ["normal", "90", "180", "270", "flipped", "flipped-90", "flipped-180", "flipped-270"];

function setTransform(monitors, name, transform) {
    var m = monitors.filter(function (o) { return o.name === name; })[0];
    var rotated = (transform % 2) !== (m.transform % 2);
    return [output(name, ["transform", transformArgs[transform]])]
        .concat(repackAfter(monitors, name, rotated ? { width: m.height, height: m.width } : {}));
}

// Whole-setup change (presets, arrangement, revert). See Layout.js for `spec`.
// Order keeps at least one output lit: turn on, adjust, mirror, then turn off.
function applyLayout(monitors, spec) {
    var on = [], adjust = [], mirror = [], off = [];
    monitors.forEach(function (m) {
        var s = spec[m.name];
        if (!s)
            return;
        if (s.enabled === false) {
            if (m.enabled)
                off.push({ mirrorStop: m.name }, output(m.name, ["off"]));
            return;
        }
        if (!m.enabled)
            on.push(output(m.name, ["on"]));
        if (s.width && s.height && (s.width !== m.width || s.height !== m.height || Math.abs((s.refresh || 0) - m.refresh) >= 0.01))
            adjust.push(output(m.name, ["mode", s.width + "x" + s.height + "@" + (s.refresh || m.refresh).toFixed(3)]));
        if (s.scale && Math.abs(s.scale - m.scale) >= 0.001)
            adjust.push(output(m.name, ["scale", String(s.scale)]));
        if (s.transform !== undefined && s.transform !== m.transform)
            adjust.push(output(m.name, ["transform", transformArgs[s.transform]]));
        var wantMirror = s.mirror || "";
        if (!wantMirror && s.x !== undefined && (!m.enabled || s.x !== m.x || (s.y || 0) !== m.y))
            adjust.push(output(m.name, ["position", "set", String(s.x), String(s.y || 0)]));
        if (wantMirror !== (m.mirrorOf || "")) {
            mirror.push({ mirrorStop: m.name });
            if (wantMirror)
                mirror.push({ mirrorStart: { target: m.name, source: wantMirror } });
        }
    });
    return on.concat(adjust, mirror, off);
}

function reassert(monitors, names) {
    return names.map(function (n) { return output(n, ["on"]); });
}

function wake(monitors, name) {
    return [output(name, ["on"])];
}

function accepted(exitCode, output) {
    return exitCode === 0;
}
