.pragma library

// ddcutil helpers. Monitors are matched to their I2C bus by DRM connector name,
// which is the same name niri and Hyprland use (e.g. "HDMI-A-1").

// Continuous features shown as sliders (key -> VCP code).
var features = {
    brightness: "10",
    contrast: "12"
};

function detectCommand() {
    return ["ddcutil", "detect", "--terse"];
}

// -> { "HDMI-A-1": 2, ... }   ("Invalid display" blocks are skipped)
function parseDetect(text) {
    var buses = {};
    var blocks = (text || "").split(/\n\s*\n/);
    for (var i = 0; i < blocks.length; i++) {
        var b = blocks[i];
        if (!/^\s*Display \d+/m.test(b))
            continue;
        var bus = /I2C bus:\s*\/dev\/i2c-(\d+)/.exec(b);
        var conn = /DRM connector:\s*card\d+-(\S+)/.exec(b);
        if (bus && conn)
            buses[conn[1]] = +bus[1];
    }
    return buses;
}

function capabilitiesCommand(bus) {
    return ["ddcutil", "--bus", String(bus), "capabilities"];
}

// -> { codes: { "10": true, ... } }
function parseCapabilities(text) {
    var caps = { codes: {} };
    var lines = (text || "").split("\n");
    for (var i = 0; i < lines.length; i++) {
        var f = /^\s*Feature:\s*([0-9A-Fa-f]{2})\b/.exec(lines[i]);
        if (f)
            caps.codes[f[1].toUpperCase()] = true;
    }
    return caps;
}

// Reads every supported slider in one call.
function readCommand(bus, caps) {
    var codes = [];
    for (var k in features)
        if (!caps || caps.codes[features[k]])
            codes.push(features[k]);
    return ["ddcutil", "--bus", String(bus), "getvcp"].concat(codes).concat(["--brief"]);
}

// -> { brightness: 0-100, contrast: 0-100 }
// Continuous values are a share of the feature's maximum.
function parseRead(text) {
    var out = {};
    var lines = (text || "").split("\n");
    for (var i = 0; i < lines.length; i++) {
        var line = lines[i].trim();
        var c = /^VCP\s+([0-9A-Fa-f]{2})\s+C\s+(\d+)\s+(\d+)/.exec(line);
        if (c) {
            var pct = Math.round(+c[2] * 100 / Math.max(1, +c[3]));
            for (var key in features)
                if (features[key] === c[1].toUpperCase())
                    out[key] = pct;
            continue;
        }
        // Some features answer in hex bytes: "VCP 62 CNC x00 x64 x00 x32" (max hi/lo, cur hi/lo).
        var h = /^VCP\s+([0-9A-Fa-f]{2})\s+CNC\s+x([0-9A-Fa-f]+)\s+x([0-9A-Fa-f]+)\s+x([0-9A-Fa-f]+)\s+x([0-9A-Fa-f]+)/.exec(line);
        if (h) {
            var max = parseInt(h[2], 16) * 256 + parseInt(h[3], 16);
            var cur = parseInt(h[4], 16) * 256 + parseInt(h[5], 16);
            for (var key2 in features)
                if (features[key2] === h[1].toUpperCase())
                    out[key2] = Math.round(cur * 100 / Math.max(1, max));
        }
    }
    return out;
}

function writeCommand(bus, key, value) {
    return ["ddcutil", "--bus", String(bus), "--noverify", "setvcp", features[key], String(Math.round(value))];
}
