.pragma library
.import "Modes.js" as Modes
.import "Config.js" as Config

// Hyprland (0.57+, Lua config). Pure functions: they turn a request into steps,
// and DisplayOutputService runs the steps. A step is { exec: argv, expectOk: bool }.
//
// Hyprland behaviour the rules rely on:
//  - rules sent with `hyprctl eval 'hl.monitor{...}'` merge into earlier ones,
//    so `disabled`, `mirror` and `transform` are always written out;
//  - changing one output re-runs auto placement for the others, so every
//    output gets an explicit position;
//  - `mirrorOf` in `hyprctl monitors -j` is the source's numeric id.

var id = "hyprland";
var externalMirror = false;

function listCommand() {
    return ["hyprctl", "monitors", "all", "-j"];
}

// name -> "desc:Make Model Serial" (as DMS writes it in Name format: Model).
// Hyprland prefers desc: rules over connector-name rules, so a change sent by
// name alone would be overridden by such a rule from the config (see ruleFor).
var descOf = {};

function descKey(m) {
    if (!m.make || !m.model)
        return "";
    return ("desc:" + [m.make, m.model, m.serial].filter(function (p) { return p; }).join(" ")).replace(/,/g, "");
}

function parse(text) {
    var data = JSON.parse(text);
    descOf = {};
    data.forEach(function (m) { descOf[m.name] = descKey(m); });
    var byId = {};
    for (var i = 0; i < data.length; i++)
        byId[String(data[i].id)] = data[i].name;

    return data.map(function (m) {
        var modes = (m.availableModes || []).map(function (s) {
            var r = /^(\d+)x(\d+)@([\d.]+)Hz$/.exec(s);
            return r ? { width: +r[1], height: +r[2], refresh: +r[3] } : null;
        }).filter(function (x) { return x; });
        var mirror = m.mirrorOf && m.mirrorOf !== "none" ? (byId[String(m.mirrorOf)] || String(m.mirrorOf)) : "";
        var internal = Config.isInternal(m.name);
        return {
            name: m.name,
            label: Modes.label(m.make, m.model, m.name, internal, Config.text.builtIn),
            make: m.make || "",
            model: m.model || "",
            serial: m.serial || "",
            internal: internal,
            enabled: !m.disabled,
            width: m.width,
            height: m.height,
            refresh: m.refreshRate,
            scale: m.scale || 1,
            transform: m.transform || 0,
            x: m.x,
            y: m.y,
            mirrorOf: mirror,
            modes: modes,
            ddcBus: -1
        };
    });
}

// ------------------------------------------------------------------ planning

// A plan maps every output to the rule it should get. Starting from the live
// state keeps untouched outputs exactly where they are.
function currentPlan(monitors) {
    var plan = {};
    for (var i = 0; i < monitors.length; i++) {
        var m = monitors[i];
        plan[m.name] = m.enabled ? {
            enabled: true,
            mode: m.width + "x" + m.height + "@" + m.refresh.toFixed(2),
            pixelWidth: m.width,
            pixelHeight: m.height,
            position: m.x + "x" + m.y,
            x: m.x,
            y: m.y,
            scale: m.scale,
            transform: m.transform,
            mirror: m.mirrorOf
        } : { enabled: false };
    }
    return plan;
}

// Outputs placed in one row are re-packed left to right after a size change,
// so nothing overlaps or leaves a gap. Other arrangements are left alone.
function repackRow(plan) {
    var entries = Object.keys(plan).filter(function (n) {
        var p = plan[n];
        return p.enabled && p.x !== undefined && !p.mirror;
    }).map(function (n) {
        var p = plan[n];
        return { name: n, x: p.x, y: p.y, width: Modes.logicalWidth(p.pixelWidth, p.pixelHeight, p.scale, p.transform) };
    });
    var xs = Modes.packRow(entries);
    if (!xs)
        return;
    for (var n in xs)
        plan[n].position = xs[n] + "x" + plan[n].y;
}

function luaStr(s) {
    return JSON.stringify(String(s));
}

// One rule per output (Hyprland wiki: "a portname or a description, but not
// both"), keyed by description when known: DMS writes its rules that way, so
// this rule replaces DMS's one instead of losing to it.
// A disabled output only comes back for a port-name rule, so an output being
// switched on is addressed by port name first and by description once lit
// (emit, phase 3).
function ruleFor(name, p) {
    if (p.enabled && p.wasOff)
        return ruleForKey(name, p);
    return ruleForKey(descOf[name] || name, p);
}

function ruleForKey(name, p) {
    if (!p.enabled)
        return "hl.monitor({ output = " + luaStr(name) + ", disabled = true })";
    var f = [
        "output = " + luaStr(name),
        "disabled = false",
        "mode = " + luaStr(p.mode),
        "position = " + luaStr(p.position),
        "scale = " + (typeof p.scale === "number" ? p.scale : luaStr(p.scale)),
        "mirror = " + luaStr(p.mirror || ""),
        // Always written: rules merge, so a rotated output would stay rotated.
        "transform = " + (p.transform || 0)
    ];
    return "hl.monitor({ " + f.join(", ") + " })";
}

// Shift the layout so the lit, unmirrored outputs start at 0,0 (Hyprland
// accepts any origin, but an offset layout gets remembered as "normal").
// Skipped while anything mirrors: the mirror keeps its own spot reserved in the
// remembered layout, and shifting the rest would take it.
function normalize(plan) {
    for (var m in plan)
        if (plan[m].enabled && plan[m].mirror)
            return;
    var minX = Infinity, minY = Infinity, pos = {};
    for (var n in plan) {
        var p = plan[n];
        var r = p.enabled && !p.mirror ? /^(-?\d+)x(-?\d+)$/.exec(p.position || "") : null;
        if (!r)
            continue;
        pos[n] = { x: +r[1], y: +r[2] };
        minX = Math.min(minX, +r[1]);
        minY = Math.min(minY, +r[2]);
    }
    if (minX === Infinity || (minX === 0 && minY === 0))
        return;
    for (var k in pos)
        plan[k].position = (pos[k].x - minX) + "x" + (pos[k].y - minY);
}

// ------------------------------------------------------------------ ordering
//
// Hyprland applies the rules of one eval in order and does not register an
// output that overlaps another ("Your monitor layout is set up incorrectly").
// Rules are therefore ordered so every output only moves into free space;
// outputs that swap places use a parking spot right of everything.

function logicalRect(x, y, w, h, scale, transform) {
    var rot = (transform || 0) % 2 === 1;
    var s = scale || 1;
    return { x: x, y: y, w: Math.round((rot ? h : w) / s), h: Math.round((rot ? w : h) / s) };
}

function liveRect(m) {
    if (!m.enabled || m.mirrorOf || !m.width || !m.height)
        return null;
    return logicalRect(m.x, m.y, m.width, m.height, m.scale, m.transform);
}

// The rectangle a planned lit, unmirrored output will cover, or null.
function planRect(name, p, monitors) {
    if (!p.enabled || p.mirror)
        return null;
    var pos = /^(-?\d+)x(-?\d+)$/.exec(p.position || "");
    if (!pos)
        return null;
    var m = monitors.filter(function (o) { return o.name === name; })[0] || {};
    var mm = /^(\d+)x(\d+)/.exec(p.mode || "");
    var first = (m.modes && m.modes[0]) || {};
    var w = mm ? +mm[1] : (m.width || first.width || 0);
    var h = mm ? +mm[2] : (m.height || first.height || 0);
    var scale = typeof p.scale === "number" ? p.scale : (m.scale || 1);
    if (!w || !h)
        return null;
    return logicalRect(+pos[1], +pos[2], w, h, scale, p.transform);
}

function overlaps(a, b) {
    return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

function blocked(name, rect, cur) {
    return Object.keys(cur).some(function (k) { return k !== name && overlaps(rect, cur[k]); });
}

// Orders the rules for `names` (outputs staying or becoming lit) against the
// occupied space `cur` (name -> rect, updated in place). Returns
// { rules: [{ name, p }], parked: [names] }: parked outputs either got a spot
// right of everything (`far.x`, advanced in place) or no rule yet (lit outputs
// only blocked by outputs in `leaving`, which go off next); both still need
// their final rule.
function sequence(names, plan, monitors, cur, far, canPark, leaving) {
    var rules = [], parked = [];
    var pending = [];
    // Mirrors leave the layout, so they go first and free their space.
    names.forEach(function (n) {
        var r = planRect(n, plan[n], monitors);
        if (r) {
            pending.push({ name: n, rect: r });
        } else {
            rules.push({ name: n, p: plan[n] });
            delete cur[n];
        }
    });
    while (pending.length) {
        var i = 0;
        while (i < pending.length && blocked(pending[i].name, pending[i].rect, cur))
            i++;
        if (i < pending.length) {
            var e = pending.splice(i, 1)[0];
            rules.push({ name: e.name, p: plan[e.name] });
            cur[e.name] = e.rect;
            continue;
        }
        if (!canPark) {
            // Nothing can be freed now (blocked by an output that is not part
            // of this batch): send the rest as planned.
            pending.forEach(function (e) {
                rules.push({ name: e.name, p: plan[e.name] });
                cur[e.name] = e.rect;
            });
            break;
        }
        // A lit output in the way of outputs going off only has to wait.
        var waiting = pending.filter(function (e) {
            return cur[e.name] && Object.keys(cur).every(function (k) {
                return k === e.name || !overlaps(e.rect, cur[k]) || (leaving || []).indexOf(k) >= 0;
            });
        });
        if (waiting.length) {
            waiting.forEach(function (e) {
                pending.splice(pending.indexOf(e), 1);
                parked.push(e.name);
            });
            continue;
        }
        // Park one: an output that is not lit yet first (it costs nothing),
        // else one that is lit (breaks a swap).
        var k = 0;
        for (var j = 0; j < pending.length; j++) {
            if (!cur[pending[j].name]) {
                k = j;
                break;
            }
        }
        var q = pending.splice(k, 1)[0];
        var p = Object.assign({}, plan[q.name]);
        p.position = far.x + "x0";
        rules.push({ name: q.name, p: p });
        cur[q.name] = { x: far.x, y: 0, w: q.rect.w, h: q.rect.h };
        far.x += q.rect.w;
        parked.push(q.name);
    }
    return { rules: rules, parked: parked };
}

function evalStep(rules) {
    return rules.length ? { exec: ["hyprctl", "eval", rules.join("\n")], expectOk: true } : null;
}

// The state a plan ends in, for the DMS display profile: name ->
// { enabled, x, y } (x/y only for lit, unmirrored outputs).
function finalOf(plan, monitors) {
    var out = {};
    Object.keys(plan).forEach(function (n) {
        var p = plan[n];
        var r = planRect(n, p, monitors);
        out[n] = { enabled: !!p.enabled, mirror: p.mirror || "" };
        if (r) {
            out[n].x = r.x;
            out[n].y = r.y;
        }
    });
    return out;
}

function emit(plan, repack, monitors) {
    monitors = monitors || [];
    if (repack)
        repackRow(plan);
    normalize(plan);
    var names = Object.keys(plan);
    var lit = names.filter(function (n) { return plan[n].enabled; });
    var off = names.filter(function (n) { return !plan[n].enabled; });
    var woke = lit.filter(function (n) { return plan[n].wasOff; });
    var waitFor = woke.filter(function (n) { return !plan[n].mirror; });

    // Occupied space now, and a parking spot right of anything that is or
    // will be placed, with room for every output in a row (DMS may apply its
    // profile, with its own positions, while outputs are parked).
    var cur = {};
    var right = 0, total = 0;
    monitors.forEach(function (m) {
        var r = liveRect(m);
        if (r) {
            cur[m.name] = r;
            right = Math.max(right, r.x + r.w);
        }
    });
    names.forEach(function (n) {
        var r = planRect(n, plan[n], monitors);
        if (r) {
            right = Math.max(right, r.x + r.w);
            total += r.w;
        }
    });
    monitors.forEach(function (m) {
        var r = liveRect(m);
        if (r && !plan[m.name])
            total += r.w;
    });
    var far = { x: right + total };

    // Phase 1: outputs that stay or become lit. Outputs going off are still
    // lit here, so the screen never goes dark. One that sits where a new
    // output goes is moved aside first, next to the new layout, and the new
    // output comes on at its final spot (e.g. "external only" from "built-in
    // only": panel moves right, external output on at 0,0, panel off).
    var live = currentPlan(monitors);
    var phase = Object.assign({}, plan);
    var aside = [];
    var edge = 0;
    lit.forEach(function (n) {
        var t = planRect(n, plan[n], monitors);
        if (t)
            edge = Math.max(edge, t.x + t.w);
    });
    off.forEach(function (n) {
        var r = cur[n];
        if (!r || !live[n] || !live[n].enabled)
            return;
        // Only new outputs need the space before this one goes off; an output
        // that is lit already just waits (see sequence).
        var inWay = woke.some(function (k) {
            var t = planRect(k, plan[k], monitors);
            return t && overlaps(t, r);
        });
        if (!inWay)
            return;
        Object.keys(cur).forEach(function (k) {
            if (k !== n && off.indexOf(k) < 0)
                edge = Math.max(edge, cur[k].x + cur[k].w);
        });
        var p = Object.assign({}, live[n]);
        p.position = edge + "x0";
        p.x = edge;
        p.y = 0;
        p.mirror = "";
        phase[n] = p;
        aside.push(n);
        edge += r.w;
    });
    var first = sequence(aside.concat(lit), phase, monitors, cur, far, true, off);
    var steps = [];
    var one = evalStep(first.rules.map(function (r) { return ruleFor(r.name, r.p); }));
    if (one)
        steps.push(one);
    // `eval` answers before a newly enabled output is up (~1 s): wait for it
    // before anything goes off. `kick`: what to re-send if it stays dark.
    if (waitFor.length && (off.length || woke.length))
        steps.push({ waitLit: waitFor, kick: [one] });
    // Phase 2: outputs going off.
    if (off.length)
        steps.push(evalStep(off.map(function (n) { return ruleFor(n, plan[n]); })));
    off.forEach(function (n) { delete cur[n]; });
    // Phase 3: parked outputs to their final spots, and every newly lit
    // output's rule again by description (a disabled output only comes back
    // for a port-name rule; DMS's rule for it is by description).
    var again = first.parked.slice();
    woke.forEach(function (n) {
        if (again.indexOf(n) < 0 && descOf[n])
            again.push(n);
    });
    if (again.length) {
        var last = sequence(again, plan, monitors, cur, far, false, []);
        var step = evalStep(last.rules.map(function (r) {
            var p = Object.assign({}, r.p);
            p.wasOff = false;
            return ruleFor(r.name, p);
        }));
        if (step)
            steps.push(step);
    }
    steps.final = finalOf(plan, monitors);
    return steps;
}

// Right edge of the lit, non-mirrored outputs other than `name`, and their row's y.
function rightEdge(monitors, name) {
    var others = monitors.filter(function (o) { return o.enabled && o.name !== name && !o.mirrorOf; });
    var right = 0;
    for (var i = 0; i < others.length; i++)
        right = Math.max(right, others[i].x + Modes.logicalWidth(others[i].width, others[i].height, others[i].scale, others[i].transform));
    return { x: right, y: others.length ? others[0].y : 0 };
}

// An output that stops mirroring goes back to its remembered spot, else flush
// right of the row (explicit, see placeFor).
function unmirror(plan, name, monitors, remembered) {
    var m = monitors.filter(function (o) { return o.name === name; })[0];
    var pos = placeFor(monitors, m, remembered, true);
    var p = plan[name];
    p.mirror = "";
    p.position = pos.x + "x" + pos.y;
    p.x = pos.x;
    p.y = pos.y;
}

// ------------------------------------------------------------------ requests

// Where a re-enabled output goes: its spot in `remembered` ({ name: { x, y } }
// from the last normal setup) when free, then its last reported position (not
// for a former mirror, whose position is the source's), else flush right of
// the row. Always explicit: "auto" placement would move the other outputs too.
function placeFor(monitors, m, remembered, wasMirror) {
    // An output that was off for a while reports 0x0; size it by its first mode.
    var mw = m.width, mh = m.height;
    if ((!mw || !mh) && m.modes && m.modes.length) {
        mw = m.modes[0].width;
        mh = m.modes[0].height;
    }
    var w = Modes.logicalWidth(mw, mh, m.scale || 1, m.transform);
    var h = Math.round((m.transform % 2 === 1 ? mw : mh) / (m.scale || 1));
    var others = monitors.filter(function (o) { return o.enabled && o.name !== m.name && !o.mirrorOf; });
    function free(x, y) {
        return w > 0 && !others.some(function (o) {
            var ow = Modes.logicalWidth(o.width, o.height, o.scale, o.transform);
            var oh = Math.round((o.transform % 2 === 1 ? o.width : o.height) / (o.scale || 1));
            return x < o.x + ow && o.x < x + w && y < o.y + oh && o.y < y + h;
        });
    }
    var r = remembered && remembered[m.name];
    if (r) {
        // The lit outputs may sit at their remembered spots shifted as a whole
        // (the layout is kept starting at 0,0, so turning the leftmost output
        // off moves the rest): apply the same shift.
        var dx = null, dy = null, same = true;
        others.forEach(function (o) {
            var ro = remembered[o.name];
            if (!ro)
                return;
            if (dx === null) {
                dx = o.x - ro.x;
                dy = o.y - ro.y;
            } else if (o.x - ro.x !== dx || o.y - ro.y !== dy) {
                same = false;
            }
        });
        if (same && dx !== null && free(r.x + dx, r.y + dy))
            return { x: r.x + dx, y: r.y + dy };
        if (free(r.x, r.y))
            return { x: r.x, y: r.y };
    }
    if (!wasMirror && m.x >= 0 && free(m.x, m.y))
        return { x: m.x, y: m.y };
    return rightEdge(monitors, m.name);
}

function setEnabled(monitors, name, on, remembered) {
    var plan = currentPlan(monitors);
    if (on) {
        var m = monitors.filter(function (o) { return o.name === name; })[0];
        var known = m.width > 0 && m.height > 0;
        var pos = placeFor(monitors, m, remembered);
        plan[name] = {
            enabled: true,
            wasOff: !m.enabled,
            mode: known ? m.width + "x" + m.height + "@" + m.refresh.toFixed(2) : "preferred",
            position: pos.x + "x" + pos.y,
            scale: known ? m.scale : "auto",
            transform: m.transform,
            mirror: ""
        };
    } else {
        plan[name] = { enabled: false };
        for (var n in plan)
            if (plan[n].enabled && plan[n].mirror === name)
                unmirror(plan, n, monitors.filter(function (o) { return o.name !== name; }), remembered);
    }
    return emit(plan, false, monitors);
}

function setMode(monitors, name, width, height, refresh) {
    var plan = currentPlan(monitors);
    var p = plan[name];
    p.mode = width + "x" + height + "@" + refresh.toFixed(2);
    p.pixelWidth = width;
    p.pixelHeight = height;
    return emit(plan, true, monitors);
}

function setScale(monitors, name, scale) {
    var plan = currentPlan(monitors);
    plan[name].scale = scale;
    return emit(plan, true, monitors);
}

// source "" stops mirroring.
function setMirror(monitors, target, source, remembered) {
    var plan = currentPlan(monitors);
    if (source) {
        plan[target].mirror = source;
        plan[target].position = "auto";
        delete plan[target].x;
    } else {
        unmirror(plan, target, monitors, remembered);
    }
    return emit(plan, true, monitors);
}

function setTransform(monitors, name, transform) {
    var plan = currentPlan(monitors);
    plan[name].transform = transform;
    return emit(plan, true, monitors);
}

// Whole-setup change (presets, arrangement, revert). See Layout.js for `spec`.
function applyLayout(monitors, spec) {
    var plan = currentPlan(monitors);
    monitors.forEach(function (m) {
        var s = spec[m.name];
        if (!s)
            return;
        if (s.enabled === false) {
            plan[m.name] = { enabled: false };
            return;
        }
        var w = s.width || m.width, h = s.height || m.height;
        var r = s.refresh || m.refresh;
        var mirror = s.mirror !== undefined ? s.mirror : (m.enabled ? m.mirrorOf : "");
        var pos;
        if (mirror)
            pos = "auto";
        else if (s.x !== undefined)
            pos = s.x + "x" + (s.y || 0);
        else {
            var pf = placeFor(monitors, m, null, !!m.mirrorOf);
            pos = pf.x + "x" + pf.y;
        }
        plan[m.name] = {
            enabled: true,
            wasOff: !m.enabled,
            mode: w > 0 && h > 0 ? w + "x" + h + "@" + r.toFixed(2) : "preferred",
            position: pos,
            scale: s.scale || (w > 0 ? m.scale : "auto"),
            transform: s.transform !== undefined ? s.transform : m.transform,
            mirror: mirror
        };
    });
    return emit(plan, false, monitors);
}

// Re-send the live rules, for an output the compositor reports lit while its
// connector is dark. Positions etc. are unchanged.
function reassert(monitors, names) {
    return emit(currentPlan(monitors), false, monitors);
}

// Bring one output back when none is lit. Others are left as they are.
function wake(monitors, name) {
    var plan = {};
    plan[name] = { enabled: true, wasOff: true, mode: "preferred", position: "0x0", scale: "auto", mirror: "" };
    return emit(plan, false, monitors);
}

// Hyprland answers `ok` to an accepted eval.
function accepted(exitCode, output) {
    return exitCode === 0 && (!output || output.trim() === "ok");
}
