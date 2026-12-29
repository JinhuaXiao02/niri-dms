.pragma library
.import "Modes.js" as Modes

// Whole-setup layouts. A spec describes the wanted state of every output:
//   { name: { enabled, mirror, x, y, width, height, refresh, scale, transform } }
// Fields left out keep their current value. Backends turn a spec into steps
// (applyLayout), so presets, the arrangement editor and "revert" share one path.

// Current state as a spec (what "revert" goes back to).
function fromMonitors(monitors) {
    var spec = {};
    monitors.forEach(function (m) {
        spec[m.name] = {
            enabled: m.enabled,
            mirror: m.mirrorOf || "",
            x: m.x,
            y: m.y,
            width: m.width,
            height: m.height,
            refresh: m.refresh,
            scale: m.scale,
            transform: m.transform
        };
    });
    return spec;
}

// Size in layout coordinates, falling back to the first offered mode for an
// output that is off and reports no size (niri).
function size(m) {
    var w = m.width, h = m.height;
    if ((!w || !h) && m.modes && m.modes.length) {
        w = m.modes[0].width;
        h = m.modes[0].height;
    }
    var s = m.scale || 1;
    var rot = m.transform % 2 === 1;
    return { w: Math.round((rot ? h : w) / s) || 1920, h: Math.round((rot ? w : h) / s) || 1080 };
}

// Left-to-right row starting at x=0. Order: remembered x, then internal first.
function row(list, remembered) {
    var sorted = list.slice().sort(function (a, b) {
        var ra = remembered && remembered[a.name], rb = remembered && remembered[b.name];
        if (ra && rb && ra.x !== rb.x)
            return ra.x - rb.x;
        if (a.internal !== b.internal)
            return a.internal ? -1 : 1;
        return a.name.localeCompare(b.name);
    });
    var out = {}, x = 0;
    sorted.forEach(function (m) {
        out[m.name] = { x: x, y: 0 };
        x += size(m).w;
    });
    return out;
}

// True when the remembered positions cover `list` without overlaps.
function usable(list, remembered) {
    if (!remembered)
        return false;
    var rects = [];
    for (var i = 0; i < list.length; i++) {
        var r = remembered[list[i].name];
        if (!r)
            return false;
        var s = size(list[i]);
        rects.push({ x: r.x, y: r.y, w: s.w, h: s.h });
    }
    for (var a = 0; a < rects.length; a++)
        for (var b = a + 1; b < rects.length; b++)
            if (overlap(rects[a], rects[b]))
                return false;
    return true;
}

function overlap(a, b) {
    return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

var presetIds = ["internal", "extend", "mirror", "external"];

// Returns { spec } or { error }. `remembered`: { name: { x, y } } from the last
// normal setup, so "extend" puts monitors back where the user had them.
function preset(id, monitors, remembered) {
    var internal = monitors.filter(function (m) { return m.internal; });
    var external = monitors.filter(function (m) { return !m.internal; });
    var spec = {};
    var place;
    if (id === "internal") {
        if (!internal.length)
            return { error: "未检测到内屏" };
        place = row(internal, remembered);
        monitors.forEach(function (m) {
            spec[m.name] = m.internal ? { enabled: true, mirror: "", x: place[m.name].x, y: 0 } : { enabled: false };
        });
    } else if (id === "external") {
        if (!external.length)
            return { error: "未连接外接显示器" };
        place = row(external, remembered);
        monitors.forEach(function (m) {
            spec[m.name] = m.internal ? { enabled: false } : { enabled: true, mirror: "", x: place[m.name].x, y: 0 };
        });
    } else if (id === "extend") {
        place = usable(monitors, remembered) ? remembered : row(monitors, remembered);
        monitors.forEach(function (m) {
            spec[m.name] = { enabled: true, mirror: "", x: place[m.name].x, y: place[m.name].y };
        });
    } else if (id === "mirror") {
        if (monitors.length < 2)
            return { error: "镜像模式至少需要两块屏幕" };
        var source = internal[0] || monitors[0];
        monitors.forEach(function (m) {
            spec[m.name] = m.name === source.name ? { enabled: true, mirror: "", x: 0, y: 0 } : { enabled: true, mirror: source.name };
        });
    } else {
        return { error: "未知布局 " + id + "（可用布局为 " + presetIds.join("、") + "）" };
    }
    return { spec: spec };
}

// Which preset the current state matches ("" if none).
function currentPreset(monitors) {
    if (monitors.length < 2)
        return "";
    var on = monitors.filter(function (m) { return m.enabled; });
    var mirrors = on.filter(function (m) { return m.mirrorOf; });
    if (on.length === monitors.length && mirrors.length === on.length - 1 && mirrors.length > 0)
        return "mirror";
    if (mirrors.length)
        return "";
    if (on.length === monitors.length)
        return "extend";
    if (on.length && on.every(function (m) { return m.internal; }))
        return "internal";
    if (on.length && on.every(function (m) { return !m.internal; }))
        return "external";
    return "";
}

// ------------------------------------------------------------------ arrangement

// After a drag, glue `name` to the nearest edge of another output (aligned to
// its top or left edge), then shift everything so the layout starts at 0,0.
// rects: { name: { x, y, w, h } } in layout coordinates. Returns { name: { x, y } }.
function snap(rects, name, x, y) {
    var me = rects[name];
    var best = null;
    for (var other in rects) {
        if (other === name)
            continue;
        var o = rects[other];
        var cands = [
            { x: o.x + o.w, y: o.y },          // right of
            { x: o.x - me.w, y: o.y },         // left of
            { x: o.x, y: o.y + o.h },          // below
            { x: o.x, y: o.y - me.h },         // above
            { x: o.x + o.w, y: o.y + o.h - me.h }, // right, bottoms aligned
            { x: o.x - me.w, y: o.y + o.h - me.h }  // left, bottoms aligned
        ];
        cands.forEach(function (c) {
            var free = true;
            for (var n in rects)
                if (n !== name && overlap({ x: c.x, y: c.y, w: me.w, h: me.h }, rects[n]))
                    free = false;
            var d = Math.hypot(c.x - x, c.y - y);
            if (free && (!best || d < best.d))
                best = { x: c.x, y: c.y, d: d };
        });
    }
    var out = {};
    for (var k in rects)
        out[k] = { x: rects[k].x, y: rects[k].y };
    if (best)
        out[name] = { x: best.x, y: best.y };
    var minX = Infinity, minY = Infinity;
    for (var n2 in out) {
        minX = Math.min(minX, out[n2].x);
        minY = Math.min(minY, out[n2].y);
    }
    for (var n3 in out) {
        out[n3].x -= minX;
        out[n3].y -= minY;
    }
    return out;
}

// True when the live state already satisfies `spec` (enabled, mirror, x, y).
function matches(monitors, spec) {
    return monitors.every(function (m) {
        var s = spec[m.name];
        if (!s)
            return true;
        if (s.enabled !== undefined && s.enabled !== m.enabled)
            return false;
        if (!m.enabled)
            return true;
        if (s.mirror !== undefined && s.mirror !== (m.mirrorOf || ""))
            return false;
        if (!s.mirror && s.x !== undefined && (s.x !== m.x || (s.y || 0) !== m.y))
            return false;
        return true;
    });
}

// Positions of lit, non-mirrored outputs (what the normal setup remembers).
function positions(monitors) {
    var out = {};
    monitors.forEach(function (m) {
        if (m.enabled && !m.mirrorOf)
            out[m.name] = { x: m.x, y: m.y };
    });
    return out;
}
