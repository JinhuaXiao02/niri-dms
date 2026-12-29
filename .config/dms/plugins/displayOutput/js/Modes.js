.pragma library

// Helpers over the normalised monitor shape shared by every backend:
// { name, label, make, model, serial, enabled, width, height, refresh, scale,
//   transform, x, y, mirrorOf, modes: [{ width, height, refresh }], internal, ddcBus }

function resolutions(mon) {
    var seen = {};
    var out = [];
    for (var i = 0; i < mon.modes.length; i++) {
        var m = mon.modes[i];
        var key = m.width + "x" + m.height;
        if (!seen[key]) {
            seen[key] = true;
            out.push({ text: key, width: m.width, height: m.height });
        }
    }
    out.sort(function (a, b) { return b.width * b.height - a.width * a.height; });
    return out;
}

// Distinct refresh rates for one resolution, highest first.
function rates(mon, width, height) {
    var list = [];
    for (var i = 0; i < mon.modes.length; i++) {
        var m = mon.modes[i];
        if (m.width === width && m.height === height)
            list.push(m.refresh);
    }
    list.sort(function (a, b) { return b - a; });
    return list.filter(function (r, i) { return i === 0 || Math.abs(list[i - 1] - r) >= 0.01; });
}

function rateText(r) {
    return r.toFixed(2) + " Hz";
}

function closest(list, value) {
    var best = list.length ? list[0] : undefined;
    for (var i = 0; i < list.length; i++)
        if (Math.abs(list[i] - value) < Math.abs(best - value))
            best = list[i];
    return best;
}

// Pick the refresh rate to use after switching resolution: keep the current
// one when the new resolution offers it, otherwise take the highest.
function rateForResolution(mon, width, height) {
    var list = rates(mon, width, height);
    for (var i = 0; i < list.length; i++)
        if (Math.abs(list[i] - mon.refresh) < 0.5)
            return list[i];
    return list[0];
}

function label(make, model, name, internal, builtInText) {
    var parts = [make, model].filter(function (s) {
        return s && String(s).trim() !== "" && String(s).indexOf("0x") !== 0;
    });
    if (parts.length)
        return parts.join(" ");
    return internal ? builtInText : name;
}

// One-line status under a monitor's name, e.g. "HDMI-A-1 · 1920×1080 · 60 Hz · 1×".
function summary(mon, text) {
    if (!mon.enabled)
        return mon.name + " · " + text.off;
    if (mon.mirrorOf)
        return mon.name + " · " + text.mirroring(mon.mirrorOf);
    var hz = Math.abs(mon.refresh - Math.round(mon.refresh)) < 0.01 ? Math.round(mon.refresh) : mon.refresh.toFixed(2);
    return [mon.name, mon.width + "×" + mon.height, hz + " Hz", scaleText(mon.scale)].join(" · ");
}

function scaleText(s) {
    return (Math.round(s * 100) / 100) + "×";
}

function sortByName(list) {
    return list.sort(function (a, b) {
        return a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" });
    });
}

// Size of an output in layout coordinates (what positions are measured in).
function logicalWidth(pixelWidth, pixelHeight, scale, transform) {
    var w = transform % 2 === 1 ? pixelHeight : pixelWidth;
    return Math.round(w / (scale || 1));
}

// Re-pack outputs that sit in one row so they touch, left to right, keeping the
// leftmost x. entries: [{ name, x, y, width }]. Returns { name: newX } or null
// when the outputs are not in a single row (those layouts are left alone).
function packRow(entries) {
    if (entries.length < 2)
        return null;
    for (var i = 1; i < entries.length; i++)
        if (entries[i].y !== entries[0].y)
            return null;
    var sorted = entries.slice().sort(function (a, b) { return a.x - b.x; });
    var out = {};
    var x = sorted[0].x;
    for (var j = 0; j < sorted.length; j++) {
        out[sorted[j].name] = x;
        x += sorted[j].width;
    }
    return out;
}
