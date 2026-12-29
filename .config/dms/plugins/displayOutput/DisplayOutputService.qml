pragma Singleton
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import qs.Common
import qs.Services
import qs.Modules.Settings.DisplayConfig
import "js/Config.js" as Config
import "js/Modes.js" as Modes
import "js/Ddc.js" as Ddc
import "js/HyprlandBackend.js" as HyprlandBackend
import "js/NiriBackend.js" as NiriBackend
import "js/Layout.js" as Layout
import "js/Workspaces.js" as Workspaces
import "ui"

// State and side effects for the plugin. Backends (js/*Backend.js) only plan;
// this singleton runs their steps, keeps the monitor list fresh and owns the
// processes (ddcutil, wl-mirror). UI components call the request functions.
Singleton {
    id: root

    // ------------------------------------------------------------------ state

    readonly property string backendId: CompositorService.isHyprland ? "hyprland" : (CompositorService.isNiri ? "niri" : "")
    readonly property bool supported: backendId !== ""

    property var monitors: []
    property bool loading: false

    // connector -> i2c bus, connector -> { brightness, contrast }
    property var ddcBuses: ({})
    property var ddcValues: ({})
    property bool ddcScanned: false

    // niri only: target -> { source, proc }
    property var wlMirrors: ({})

    property var widgets: []

    readonly property int activeCount: monitors.filter(m => m.enabled).length
    readonly property string currentPreset: Layout.currentPreset(monitors)

    signal monitorsUpdated

    function backend() {
        if (backendId === "hyprland")
            return HyprlandBackend;
        if (backendId === "niri")
            return NiriBackend;
        return null;
    }

    // Bumped when plugin settings change, so bindings that read settings update live.
    property int settingsVersion: 0

    Connections {
        target: PluginService
        function onPluginDataChanged(pluginId) {
            if (pluginId !== Config.pluginId)
                return;
            root.settingsVersion++;
            const ddcNow = root.ddcEnabled();
            if (ddcNow && !root.ddcWasEnabled)
                root.scanDdc(true);
            root.ddcWasEnabled = ddcNow;
        }
    }

    // The data is already saved when the signal arrives, so remember the old value.
    // (Plain value, set once at startup: a binding would update before the handler.)
    property bool ddcWasEnabled: false

    function setting(key, fallback) {
        void settingsVersion;
        const v = PluginService.loadPluginData(Config.pluginId, key, fallback);
        return v === undefined || v === null ? fallback : v;
    }

    function autoFallbackEnabled() {
        return setting("autoFallback", Config.fallback.enabledByDefault) !== false;
    }

    function ddcEnabled() {
        return setting("showDdc", true) !== false;
    }

    function workspacesEnabled() {
        return setting("restoreWorkspaces", true) !== false;
    }

    // ------------------------------------------------------------------ notices

    property var notices: []
    property int noticeSeq: 0

    // kind: success | info | warning | error | connected | disconnected
    function notify(kind, title, body) {
        noticeSeq++;
        const list = notices.concat([{ id: noticeSeq, kind: kind, title: title, body: body || "" }]);
        notices = list.slice(Math.max(0, list.length - Config.notice.maxVisible));
    }

    function dismissNotice(id) {
        notices = notices.filter(n => n.id !== id);
    }

    // Short "make · WxH · Hz" description of an output for notice bodies.
    function describeMon(m) {
        if (!m)
            return "";
        const parts = [m.label !== m.name ? m.label : "", m.name];
        if (m.enabled)
            parts.push(m.width + "×" + m.height + " @ " + Modes.rateText(m.refresh));
        return parts.filter(p => p).join(" · ");
    }

    LazyLoader {
        active: root.notices.length > 0
        NoticeWindow {
            service: root
        }
    }

    function find(name) {
        return monitors.find(m => m.name === name) || null;
    }

    // Outputs another output can mirror: lit, not itself, not already a mirror.
    function mirrorSources(target) {
        return monitors.filter(m => m.enabled && m.name !== target && !m.mirrorOf).map(m => m.name);
    }

    // ------------------------------------------------------------------ refresh

    // Callbacks waiting for the next listing. Proc.runCommand debounces by id and
    // keeps only the last callback, so waiters are queued here instead.
    property var refreshWaiters: []

    function refresh(done) {
        const b = backend();
        if (!b)
            return;
        if (done)
            refreshWaiters = refreshWaiters.concat([done]);
        loading = true;
        Proc.runCommand("displayOutput:list", b.listCommand(), (output, exitCode) => {
            loading = false;
            const waiters = refreshWaiters;
            refreshWaiters = [];
            if (exitCode !== 0) {
                console.warn("displayOutput: listing outputs failed:", exitCode);
                return;
            }
            let list;
            try {
                list = b.parse(output);
            } catch (e) {
                console.warn("displayOutput: cannot parse outputs:", e);
                return;
            }
            for (const m of list) {
                m.ddcBus = ddcBuses[m.name] !== undefined ? ddcBuses[m.name] : -1;
                if (b.externalMirror && wlMirrors[m.name])
                    m.mirrorOf = wlMirrors[m.name].source;
            }
            monitors = Modes.sortByName(list);
            monitorsUpdated();
            pruneWlMirrors();
            const setChanged = noteOutputSet(monitors.map(m => m.name));
            if (pendingWakeCheck || setChanged) {
                pendingWakeCheck = false;
                wakeIfDark();
            }
            syncWorkspaces();
            for (const w of waiters)
                w();
        });
    }

    Timer {
        id: refreshTimer
        interval: Config.timing.refreshDelayMs
        onTriggered: root.refresh()
    }

    function refreshSoon() {
        refreshTimer.restart();
    }

    // ------------------------------------------------------------------ steps

    property int stepSeq: 0

    // Like run(), for changes that may turn outputs on or off. DMS applies its
    // display profile (rewriting the outputs config and reloading the
    // compositor) whenever the set of lit outputs changes; on Hyprland an output
    // that is off is not in that set. During a change:
    //  - DMS's automatic profile selection is held (holdDmsProfiles, the flag
    //    DMS itself sets while it applies a profile);
    //  - the profiles for the sets this change passes through get its result
    //    (Hyprland: steps.final), so later hotplugs and logins agree with it.
    function runEnabling(steps, done) {
        if (steps && steps.final) {
            holdDmsProfiles(true);
            syncDmsProfiles(steps.final, () => run(steps, () => {
                holdDmsProfiles(false);
                if (done)
                    done();
            }, () => holdDmsProfiles(false)));
            return;
        }
        const turningOn = monitors.filter(m => !m.enabled && stepsEnable(steps, m.name)).map(m => m.name);
        if (!turningOn.length) {
            run(steps, done);
            return;
        }
        allowInDmsProfile(turningOn, () => run(steps, done));
    }

    function stepsEnable(steps, name) {
        return steps.some(st => {
            if (!st.exec)
                return false;
            const text = st.exec.join(" ");
            return text.indexOf('output = "' + name + '", disabled = false') >= 0 // Hyprland
                || (st.exec.indexOf(name) >= 0 && st.exec[st.exec.length - 1] === "on"); // niri
        });
    }

    // niri: positions for a profile whose outputs `names` were just switched
    // on, without overlaps: the remembered layout when every lit output has a
    // spot in it, otherwise the new outputs go right of the others.
    function placeInProfile(outputs, names, idOf) {
        const lit = monitors.filter(m => outputs[idOf(m)] && !outputs[idOf(m)].disabled);
        const size = m => {
            const cfg = outputs[idOf(m)];
            const mm = /^(\d+)x(\d+)/.exec(cfg.mode || "") || [0, m.width || (m.modes[0] || {}).width || 0, m.height || (m.modes[0] || {}).height || 0];
            const rot = /90|270/.test(String(cfg.transform || ""));
            const sc = cfg.scale || 1;
            return { w: Math.round((rot ? +mm[2] : +mm[1]) / sc), h: Math.round((rot ? +mm[1] : +mm[2]) / sc) };
        };
        if (lit.every(m => layoutHome && layoutHome[m.name])) {
            const minX = Math.min.apply(null, lit.map(m => layoutHome[m.name].x));
            const minY = Math.min.apply(null, lit.map(m => layoutHome[m.name].y));
            lit.forEach(m => outputs[idOf(m)].position = { x: layoutHome[m.name].x - minX, y: layoutHome[m.name].y - minY });
            return;
        }
        let right = 0;
        lit.filter(m => names.indexOf(m.name) < 0).forEach(m => {
            const p = outputs[idOf(m)].position || { x: 0 };
            right = Math.max(right, p.x + size(m).w);
        });
        lit.filter(m => names.indexOf(m.name) >= 0).forEach(m => {
            outputs[idOf(m)].position = { x: right, y: 0 };
            right += size(m).w;
        });
    }

    property int dmsHolds: 0

    function holdDmsProfiles(on) {
        if (on) {
            dmsHolds++;
            dmsReleaseTimer.stop();
            DisplayConfigState.manualActivation = true;
        } else if (dmsHolds > 0) {
            dmsHolds--;
            if (dmsHolds === 0)
                dmsReleaseTimer.restart();
        }
    }

    // Released a little after the last step: the compositor reports the new
    // output set with a delay, and DMS debounces it (400 ms).
    Timer {
        id: dmsReleaseTimer
        interval: Config.timing.dmsHoldMs
        onTriggered: {
            if (root.dmsHolds === 0)
                DisplayConfigState.manualActivation = false;
        }
    }

    // finalLayout: name -> { enabled, mirror, x, y } (HyprlandBackend.finalOf). It goes
    // into the profiles for the sets of lit outputs the change passes through.
    function syncDmsProfiles(finalLayout, cont) {
        const st = DisplayConfigState;
        const idOf = m => st.getOutputIdentifier({ make: m.make, model: m.model, serial: m.serial }, m.name);
        const litNow = monitors.filter(m => m.enabled);
        const woke = monitors.filter(m => !m.enabled && finalLayout[m.name] && finalLayout[m.name].enabled);
        const litEnd = monitors.filter(m => finalLayout[m.name] ? finalLayout[m.name].enabled : m.enabled);
        const key = list => list.map(idOf).sort().join("\n");
        const sets = [];
        if (woke.length)
            sets.push(litNow.concat(woke));
        if (key(litEnd) !== key(litNow) && (!sets.length || key(litEnd) !== key(sets[0])))
            sets.push(litEnd);
        if (!sets.length) {
            cont();
            return;
        }
        st.readMonitorsJson(json => {
            const touched = [];
            for (const set of sets) {
                const match = st.findConfigEntryByFingerprint(json, set.map(idOf).sort(), false);
                if (!match)
                    continue;
                let changed = false;
                for (const m of set) {
                    const cfg = match.entry.outputs[idOf(m)];
                    const f = finalLayout[m.name];
                    if (!cfg || !f)
                        continue;
                    if (!!cfg.disabled !== !f.enabled) {
                        cfg.disabled = !f.enabled;
                        changed = true;
                    }
                    if (f.enabled && f.x !== undefined && (!cfg.position || cfg.position.x !== f.x || cfg.position.y !== f.y)) {
                        cfg.position = { x: f.x, y: f.y };
                        changed = true;
                    }
                }
                if (changed)
                    touched.push(match.entry);
            }
            if (!touched.length) {
                cont();
                return;
            }
            st.writeMonitorsJson(json, ok => {
                if (ok) {
                    const profiles = JSON.parse(JSON.stringify(st.validatedProfiles));
                    for (const e of touched)
                        if (profiles[e.id])
                            profiles[e.id].outputs = e.outputs;
                    st.validatedProfiles = profiles;
                }
                cont();
            });
        });
    }

    // niri: mark outputs being switched on as on in the profile for the set
    // they will make (no final layout is known there).
    function allowInDmsProfile(names, cont) {
        const st = DisplayConfigState;
        const idOf = m => st.getOutputIdentifier({ make: m.make, model: m.model, serial: m.serial }, m.name);
        const set = monitors.filter(m => m.enabled || names.indexOf(m.name) >= 0).map(idOf).sort();
        st.readMonitorsJson(json => {
            const match = st.findConfigEntryByFingerprint(json, set, false);
            if (!match) {
                cont();
                return;
            }
            let changed = false;
            for (const n of names) {
                const m = find(n);
                const cfg = m && match.entry.outputs[idOf(m)];
                if (cfg && cfg.disabled) {
                    cfg.disabled = false;
                    changed = true;
                }
            }
            if (changed)
                placeInProfile(match.entry.outputs, names, idOf);
            if (!changed) {
                cont();
                return;
            }
            st.writeMonitorsJson(json, ok => {
                if (ok) {
                    const profiles = JSON.parse(JSON.stringify(st.validatedProfiles));
                    if (profiles[match.entry.id])
                        profiles[match.entry.id].outputs = match.entry.outputs;
                    st.validatedProfiles = profiles;
                }
                cont();
            });
        });
    }

    // Steps run one after another; a rejected step stops the rest.
    // `done` runs after the last step succeeded, `failed` (optional) when the
    // steps stopped early.
    function run(steps, done, failed) {
        if (!steps || steps.length === 0) {
            refreshSoon();
            if (done)
                done();
            return;
        }
        const step = steps[0];
        const rest = steps.slice(1);
        if (step.mirrorStop !== undefined) {
            stopWlMirrorsFor(step.mirrorStop);
            run(rest, done, failed);
        } else if (step.mirrorStart !== undefined) {
            // niri: move the target's workspaces to the source first, so the
            // mirror window does not hide them (Hyprland does this itself).
            evacuateOutput(step.mirrorStart.target, step.mirrorStart.source, () => {
                startWlMirror(step.mirrorStart.target, step.mirrorStart.source);
                run(rest, done, failed);
            });
        } else if (step.waitLit !== undefined) {
            // An output the compositor lists as on but whose connector is still
            // dark is slow, not missing: go on (it counts as lit, so turning the
            // others off cannot leave the compositor without outputs). One the
            // compositor never turned on stops the change, so nothing goes dark.
            waitUntilLit(step.waitLit, Date.now() + Config.timing.waitLitMs, step.kick || null, (lit, listed) => {
                if (lit || listed) {
                    if (!lit)
                        console.info("displayOutput:", step.waitLit.join(", "), "on but no signal yet; going on");
                    run(rest, done, failed);
                } else {
                    console.warn("displayOutput:", step.waitLit.join(", "), "did not come on; keeping the other displays on");
                    refreshSoon();
                    if (failed)
                        failed();
                }
            });
        } else if (step.exec !== undefined) {
            stepSeq++;
            Proc.runCommand("displayOutput:step:" + stepSeq, step.exec, (out, code) => {
                if (!backend().accepted(code, out)) {
                    notify("error", Config.text.notice.rejected, (out || "退出码 " + code).trim());
                    refreshSoon();
                    if (failed)
                        failed();
                    return;
                }
                run(rest, done, failed);
            }, 0);
        }
    }

    // Poll until every name has been lit without a break for
    // Config.timing.litStableMs, then cont(true, true); at the deadline
    // cont(false, listed), `listed` telling whether the compositor has them on.
    // A monitor waking from sleep often drops its hot-plug line once right
    // after it comes on. Both the compositor and the kernel's DRM connector must
    // agree; outputs without a connector (virtual) only need the compositor.
    // While waiting, `kickSteps` are re-sent every waitLitKickMs: an output that
    // was off for a while can be reported on while its connector stays dark
    // until it gets its rule again.
    function waitUntilLit(names, deadline, kickSteps, cont, since, nextKick) {
        const kick = nextKick || Date.now() + Config.timing.waitLitKickMs;
        const again = s => waitTimerComponent.createObject(root, { callback: () => waitUntilLit(names, deadline, kickSteps, cont, s, kick > Date.now() ? kick : Date.now() + Config.timing.waitLitKickMs) });
        if (Date.now() > deadline) {
            refresh(() => cont(false, names.every(n => {
                const m = find(n);
                return m && m.enabled;
            })));
            return;
        }
        if (Date.now() >= kick && !since) {
            const steps = kickSteps || names.map(n => ({ exec: ["true"] }));
            run(steps, () => waitTimerComponent.createObject(root, { callback: () => waitUntilLit(names, deadline, kickSteps, cont, 0, Date.now() + Config.timing.waitLitKickMs) }));
            return;
        }
        refresh(() => {
            const listed = names.every(n => {
                const m = find(n);
                return m && m.enabled;
            });
            if (!listed) {
                again(0);
                return;
            }
            drmState(names, states => {
                const lit = names.every(n => states[n] === undefined || states[n] === "enabled");
                if (!lit) {
                    again(0);
                    return;
                }
                const start = since || Date.now();
                if (Date.now() - start >= Config.timing.litStableMs)
                    cont(true, true);
                else
                    again(start);
            });
        });
    }

    // name -> "enabled" | "disabled" for outputs with a connected DRM connector.
    function drmState(names, cb) {
        procSeq++;
        // Multi-GPU systems can have the same connector name on several cards;
        // use the one that is connected.
        const script = 'for n; do for f in /sys/class/drm/card*-"$n"; do [ "$(cat "$f/status" 2>/dev/null)" = connected ] && { echo "$n $(cat "$f/enabled")"; break; }; done; done';
        Proc.runCommand("displayOutput:drm:" + procSeq, ["sh", "-c", script, "sh"].concat(names), (out, code) => {
            const states = {};
            for (const line of (out || "").split("\n")) {
                const p = line.trim().split(" ");
                if (p.length === 2)
                    states[p[0]] = p[1];
            }
            cb(states);
        }, 0);
    }

    Component {
        id: waitTimerComponent
        Timer {
            property var callback
            interval: 200
            running: true
            onTriggered: {
                callback();
                destroy();
            }
        }
    }

    // ------------------------------------------------------------------ requests

    // Every request is checked twice: once against what we know, for an instant
    // answer, and again on a fresh listing right before acting. Hyprland rules are
    // written for *all* outputs, so planning from a stale list would move or
    // rescale outputs the user never touched (the layout changes behind our back,
    // e.g. DMS applies its saved profile at login).
    // A check returns { error, toast } or { steps }.
    // opts.confirm: ask "Save changes?" afterwards and revert when not saved
    // (arrangement, resolution/refresh rate, rotation). Other changes are saved
    // to the DMS profile right away, unless a "Save changes?" is pending: then
    // they join it (Save stores everything, Revert undoes everything).
    function submit(check, opts) {
        const first = check();
        if (first.error) {
            if (first.toast)
                notify("warning", Config.text.notice.blocked, first.error);
            return "ERROR: " + first.error;
        }
        refresh(() => {
            const r = check();
            if (r.error) {
                notify("warning", Config.text.notice.blocked, r.error);
                return;
            }
            if (!r.steps.length)
                return;
            // A newer change replaces whatever the guard of the previous one
            // expects; otherwise it would "restore" the old value.
            guard = null;
            guardTimer.stop();
            const ask = !!(opts && opts.confirm);
            const before = ask && !pendingConfirm ? Layout.fromMonitors(monitors) : null;
            const wereOff = monitors.filter(m => !m.enabled).map(m => m.name);
            runEnabling(r.steps, () => {
                verifyLit(wereOff);
                if (!opts || opts.guard !== false)
                    guardChange(check);
                if (ask)
                    startConfirm(before);
                else if (!pendingConfirm)
                    autoSaveTimer.restart();
                if (r.after)
                    r.after();
            });
        });
        return "OK";
    }

    function usable(name) {
        const m = find(name);
        if (!m)
            return { error: "找不到显示输出 " + name };
        if (!m.enabled)
            return { error: name + " 已关闭" };
        return { mon: m };
    }

    function setEnabled(name, on) {
        return submit(() => {
            const m = find(name);
            if (!m)
                return { error: "找不到显示输出 " + name };
            if (m.enabled === on)
                return { steps: [] };
            if (!on && activeCount <= 1)
                return { error: Config.text.cannotDisableLast, toast: true };
            return { steps: backend().setEnabled(monitors, name, on, layoutHome) };
        });
    }

    // refresh may be omitted: keeps the current rate when the resolution offers it.
    function setMode(name, width, height, refresh) {
        return submit(() => {
            const u = usable(name);
            if (u.error)
                return u;
            const offered = Modes.rates(u.mon, width, height);
            if (offered.length === 0)
                return { error: `${name} 不支持 ${width}×${height} 分辨率` };
            const rate = refresh === undefined ? Modes.rateForResolution(u.mon, width, height) : Modes.closest(offered, refresh);
            if (u.mon.width === width && u.mon.height === height && Math.abs(u.mon.refresh - rate) < 0.01)
                return { steps: [] };
            return { steps: backend().setMode(monitors, name, width, height, rate) };
        }, { confirm: true });
    }

    function setResolution(name, width, height) {
        return setMode(name, width, height, undefined);
    }

    function clampScale(scale) {
        return Math.round(Math.min(Config.scale.max, Math.max(Config.scale.min, scale)) * 100) / 100;
    }

    function scaleFits(mon, s) {
        if (CompositorService.isNiri || !mon.width || !mon.height)
            return true;
        const whole = v => Math.abs(v - Math.round(v)) < 0.0001;
        return whole(mon.width / s) && whole(mon.height / s);
    }

    function setScale(name, scale) {
        return submit(() => {
            const u = usable(name);
            if (u.error)
                return u;
            const s = clampScale(scale);
            if (!scaleFits(u.mon, s))
                return { error: "缩放比例 " + s + " 不适用于分辨率 " + u.mon.width + "x" + u.mon.height + "，缩放后的宽高必须为整数像素" };
            if (Math.abs(s - u.mon.scale) < 0.001)
                return { steps: [] };
            return { steps: backend().setScale(monitors, name, s) };
        });
    }

    // Relative step, resolved against the fresh scale (so quick clicks add up).
    function stepScale(name, direction) {
        return submit(() => {
            const u = usable(name);
            if (u.error)
                return u;
            let s = clampScale(u.mon.scale + direction * Config.scale.step);
            // Hyprland needs a scale that gives whole logical pixels (wiki:
            // "Invalid scale"); skip the steps that don't.
            while (!scaleFits(u.mon, s) && s > Config.scale.min + 0.001 && s < Config.scale.max - 0.001)
                s = clampScale(s + direction * Config.scale.step);
            if (!scaleFits(u.mon, s))
                return { steps: [] };
            if (Math.abs(s - u.mon.scale) < 0.001)
                return { steps: [] };
            return { steps: backend().setScale(monitors, name, s) };
        }, { guard: false });
    }

    // source "" turns mirroring off for `target`.
    function setMirror(target, source) {
        return submit(() => {
            const u = usable(target);
            if (u.error)
                return u;
            if (u.mon.mirrorOf === source)
                return { steps: [] };
            if (source && mirrorSources(target).indexOf(source) < 0)
                return { error: source + " 无法镜像到 " + target };
            return { steps: backend().setMirror(monitors, target, source, layoutHome) };
        });
    }

    function setTransform(name, transform) {
        return submit(() => {
            const u = usable(name);
            if (u.error)
                return u;
            const t = Math.round(transform);
            if (t < 0 || t > 7)
                return { error: "旋转参数须在 0 到 7 之间" };
            if (u.mon.transform === t)
                return { steps: [] };
            return { steps: backend().setTransform(monitors, name, t) };
        }, { confirm: true });
    }

    // Quick layouts: internal | extend | mirror | external.
    function applyPreset(id, opts) {
        const confirm = !!(opts && opts.confirm);
        return submit(() => {
            const r = Layout.preset(id, monitors, layoutHome);
            if (r.error)
                return { error: r.error, toast: true };
            if (Layout.currentPreset(monitors) === id && (id !== "extend" || Layout.matches(monitors, r.spec)))
                return { steps: [] };
            return { steps: backend().applyLayout(monitors, r.spec) };
        }, { confirm: confirm });
    }

    // From the arrangement editor: { name: { x, y } } for lit, unmirrored outputs.
    function setPositions(positions) {
        // Target = whole layout shifted to start at 0,0 (as Hyprland keeps it),
        // fixed now, so re-running the check later (change guard) is idempotent.
        const all = {};
        for (const m of monitors) {
            if (m.enabled && !m.mirrorOf)
                all[m.name] = positions[m.name] ? { x: positions[m.name].x, y: positions[m.name].y } : { x: m.x, y: m.y };
        }
        const names = Object.keys(all);
        const x0 = Math.min(...names.map(n => all[n].x)), y0 = Math.min(...names.map(n => all[n].y));
        const target = {};
        for (const n of names)
            target[n] = { x: all[n].x - x0, y: all[n].y - y0 };
        return submit(() => {
            const spec = {};
            let changed = false;
            for (const n in target) {
                const m = find(n);
                if (!m || !m.enabled || m.mirrorOf)
                    continue;
                spec[n] = target[n];
                if (m.x !== target[n].x || m.y !== target[n].y)
                    changed = true;
            }
            return { steps: changed ? backend().applyLayout(monitors, spec) : [] };
        }, { confirm: true });
    }

    // ------------------------------------------------------------------ change guard

    // After a change, DMS may apply a display profile and reload the compositor
    // config (it does so when the output set changes, e.g. a monitor waking up
    // re-announces itself), which drops runtime rules. For a while after each
    // change, its check is re-run on fresh data and whatever was undone is
    // applied again. Checks are idempotent (no steps when the state matches).
    property var guard: null    // { check, until, left }

    function guardChange(check) {
        guard = { check: check, until: Date.now() + Config.timing.guardMs, left: Config.timing.guardRetries };
        guardTimer.restart();
    }

    Timer {
        id: guardTimer
        interval: Config.timing.guardDelayMs
        onTriggered: root.guardCheck()
    }

    function guardCheck() {
        const g = guard;
        if (!g || Date.now() > g.until) {
            guard = null;
            return;
        }
        refresh(() => {
            if (guard !== g)
                return;
            const r = g.check();
            if (r.error || !r.steps || !r.steps.length) {
                // Keep watching for the rest of the window (niri has no
                // compositor event that would wake the guard up).
                guardTimer.restart();
                return;
            }
            if (g.left <= 0) {
                guard = null;
                return;
            }
            g.left--;
            console.info("displayOutput: a change was undone (display profile / config reload?), applying it again");
            const wereOff = monitors.filter(m => !m.enabled).map(m => m.name);
            runEnabling(r.steps, () => {
                verifyLit(wereOff);
                guardTimer.restart();
                if (!pendingConfirm)
                    autoSaveTimer.restart();
            });
        });
    }

    // ------------------------------------------------------------------ save to DMS

    // "Save" in the Save changes dialog writes the live setup into the DMS
    // display profile for the connected set of displays (~/.config/dms/monitors.json)
    // and into the compositor's DMS outputs file, exactly as DMS's own display
    // settings do. DMS then owns it: at login and whenever that set of displays
    // is connected it applies the profile; a set it has never seen gets a new
    // default profile. With DMS's "Name format: Model", profiles follow each
    // monitor (make, model, serial) instead of the connector.
    // Changes without a dialog are saved once things settle (several clicks in a
    // row, the change guard, workspace moves).
    Timer {
        id: autoSaveTimer
        interval: Config.timing.autoSaveDelayMs
        onTriggered: {
            // Saved soon, before a monitor that sleeps once it is turned off
            // re-announces itself and DMS re-applies the old profile. If that
            // still undoes the change, the guard re-applies it and saves again.
            if (root.pendingConfirm)
                return;
            root.saveToDms(true);
        }
    }

    // niri drops outputs that are off from wlr-output-management, so DMS cannot
    // keep them off: when such a monitor re-announces itself (many monitors drop
    // their hot-plug line once after being turned off, or after sleep), DMS
    // writes an outputs file without it and niri turns it on. When outputs
    // appear, turn off again those the DMS profile for the whole connected set
    // keeps off, and re-save so the outputs file says "off" again.
    Timer {
        id: enforceOffTimer
        interval: 1500
        onTriggered: root.enforceOffOutputs()
    }

    function enforceOffOutputs() {
        if (backendId !== "niri" || pendingConfirm)
            return;
        refresh(() => {
            const st = DisplayConfigState;
            const ids = {};
            for (const m of monitors)
                ids[st.getOutputIdentifier({ make: m.make, model: m.model, serial: m.serial }, m.name)] = m;
            st.readMonitorsJson(json => {
                const match = st.findConfigEntryByFingerprint(json, Object.keys(ids).sort(), false);
                if (!match)
                    return;
                const cfgs = match.entry.outputs || {};
                const off = Object.keys(cfgs).filter(id => cfgs[id].disabled && ids[id] && ids[id].enabled).map(id => ids[id].name);
                const keepLit = monitors.filter(m => m.enabled && off.indexOf(m.name) < 0);
                if (!off.length || !keepLit.length)
                    return;
                console.info("displayOutput: turning off", off.join(", "), "again (off in the DMS profile)");
                const spec = {};
                for (const n of off)
                    spec[n] = { enabled: false };
                run(backend().applyLayout(monitors, spec), () => autoSaveTimer.restart());
            });
        });
    }

    readonly property var dmsTransformNames: ["Normal", "90", "180", "270", "Flipped", "Flipped90", "Flipped180", "Flipped270"]

    function saveToDms(quiet) {
        refresh(() => saveToDmsNow(quiet));
    }

    function saveToDmsNow(quiet) {
        const st = DisplayConfigState;
        if (st.readOnly) {
            notify("error", Config.text.notice.saveFailed, Config.text.notice.readOnly);
            return;
        }
        st.outputs = st.buildOutputsMap();
        const data = st.buildOutputsWithPendingChanges();
        const niriSettings = st.buildMergedNiriSettings();
        const hyprSettings = st.buildMergedHyprlandSettings();
        const hypr = CompositorService.isHyprland;
        const outputs = {};
        for (const name in st.outputs) {
            const od = data[name];
            if (!od)
                continue;
            const cfg = st.extractOutputNeutralConfig(name, od, niriSettings, hyprSettings);
            const live = find(name);
            // The live state (just re-read by the plugin) wins: DMS's own copy of
            // positions can lag behind runtime changes, and its per-output flags
            // only know what was last written to the config.
            if (live) {
                cfg.disabled = !live.enabled;
                if (live.enabled && live.width > 0 && live.height > 0) {
                    cfg.mode = live.width + "x" + live.height + "@" + live.refresh.toFixed(3);
                    cfg.position = { x: live.x, y: live.y };
                    cfg.scale = live.scale;
                    cfg.transform = dmsTransformNames[live.transform] || "Normal";
                }
                if (cfg.hyprland) {
                    delete cfg.hyprland.disabled;
                    if (hypr && live.enabled && live.mirrorOf)
                        cfg.hyprland.mirror = live.mirrorOf;
                    else
                        delete cfg.hyprland.mirror;
                }
                if (cfg.niri)
                    delete cfg.niri.disabled;
            }
            outputs[st.getOutputIdentifier(od, name)] = cfg;
        }
        if (!Object.keys(outputs).length)
            return;
        // Outputs DMS does not list because they are off (niri can drop them
        // from wlr-output-management): add them as disabled, keyed the way DMS
        // keys them.
        const offIds = {};
        for (const m of monitors) {
            if (!st.outputs[m.name])
                offIds[st.getOutputIdentifier({ make: m.make, model: m.model, serial: m.serial }, m.name)] = m;
        }
        st.readMonitorsJson(json => {
            json.configurations = json.configurations || [];
            const put = (cfgs) => {
                const set = Object.keys(cfgs).sort();
                const match = st.findConfigEntryByFingerprint(json, set, false);
                const entry = {
                    id: match ? match.entry.id : st.generateAutoProfileId(set),
                    name: match ? (match.entry.name || "") : "",
                    outputs: cfgs
                };
                st.ensureEnabledOutput(entry);
                if (match)
                    json.configurations[match.index] = entry;
                else
                    json.configurations.push(entry);
                return entry;
            };
            const all = Object.assign({}, outputs);
            const known = st.findConfigEntryByFingerprint(json, Object.keys(outputs).concat(Object.keys(offIds)).sort(), false);
            for (const id in offIds) {
                const prev = known && known.entry.outputs[id];
                const home = layoutHome && layoutHome[offIds[id].name];
                all[id] = Object.assign({ mode: null, position: home ? { x: home.x, y: home.y } : { x: 0, y: 0 }, scale: 1, transform: "Normal", vrr: false }, prev ? JSON.parse(JSON.stringify(prev)) : {}, { disabled: true });
                if (all[id].niri)
                    delete all[id].niri.disabled;
            }
            // With a display off, also store the set without it, matching the
            // live state: a monitor that is off often drops its hot-plug line
            // (standby). DMS then switches to the profile for the remaining
            // displays; if that one differed from the live state, DMS would
            // rewrite the outputs file without the sleeping monitor, and niri
            // turns a monitor missing from its config on when it comes back,
            // over and over.
            const lit = {};
            for (const id in all) {
                if (!all[id].disabled)
                    lit[id] = all[id];
            }
            if (Object.keys(lit).length && Object.keys(lit).length < Object.keys(all).length)
                put(lit);
            const entry = put(all);
            st.writeMonitorsJson(json, ok => {
                if (!ok) {
                    notify("error", Config.text.notice.saveFailed, "monitors.json");
                    return;
                }
                const profiles = JSON.parse(JSON.stringify(st.validatedProfiles));
                profiles[entry.id] = { id: entry.id, name: entry.name, outputs: entry.outputs };
                st.validatedProfiles = profiles;
                st.lastAppliedEntry = JSON.parse(JSON.stringify(entry));
                SessionData.setActiveDisplayProfile(CompositorService.compositor, entry.id);
                st.publishActiveProfileModes();
                const outputsData = st.generateOutputsDataFromConfig(entry);
                const settings = st.backendSettingsFromConfig(entry);
                const written = done => {
                    if (!done) {
                        notify("error", Config.text.notice.saveFailed, "显示输出配置");
                        return;
                    }
                    st.reloadSavedOutputs();
                    if (!quiet)
                        notify("success", Config.text.notice.saved, Config.text.notice.savedBody);
                };
                // The live state already matches; skip Hyprland's config reload.
                if (hypr)
                    HyprlandService.generateOutputsConfig(outputsData, settings, written, true);
                else
                    st.backendWriteOutputsConfig(outputsData, settings, written);
            });
        });
    }

    // ------------------------------------------------------------------ signal check

    // An output that was off for a while can be reported as on by the
    // compositor while the kernel never lit its connector (black screen). After
    // turning outputs on, the DRM connector state is read from sysfs and the
    // rules are re-sent for any output the compositor calls lit but the kernel
    // does not. Outputs without a DRM connector (virtual, headless) are skipped.
    property var verifyQueue: []
    property int verifyAttempt: 0
    property int procSeq: 0

    function verifyLit(names) {
        if (!names || !names.length)
            return;
        verifyQueue = Array.from(new Set(verifyQueue.concat(names)));
        verifyAttempt = 0;
        verifyTimer.restart();
    }

    Timer {
        id: verifyTimer
        interval: Config.timing.signalCheckDelayMs
        onTriggered: root.checkSignal()
    }

    function checkSignal() {
        const names = verifyQueue;
        refresh(() => {
            const lit = names.filter(n => {
                const m = find(n);
                return m && m.enabled && !m.mirrorOf;
            });
            if (!lit.length) {
                verifyQueue = [];
                return;
            }
            drmState(lit, states => {
                const dark = lit.filter(n => states[n] === "disabled");
                if (!dark.length) {
                    verifyQueue = [];
                    return;
                }
                if (verifyAttempt >= Config.timing.signalRetries) {
                    verifyQueue = [];
                    notify("error", Config.text.notice.noSignal(dark.join(", ")), Config.text.notice.noSignalBody);
                    return;
                }
                verifyAttempt++;
                console.info("displayOutput: no signal on", dark.join(", "), "- re-sending rules (attempt " + verifyAttempt + ")");
                run(backend().reassert(monitors, dark), () => verifyTimer.restart());
            });
        });
    }

    // ------------------------------------------------------------------ confirm / revert

    // { snapshot: spec, remaining: seconds } while waiting for an answer.
    property var pendingConfirm: null

    function startConfirm(snapshot) {
        if (pendingConfirm) {
            // Several changes in a row: keep the oldest snapshot, restart the clock.
            pendingConfirm = { snapshot: pendingConfirm.snapshot, remaining: Config.timing.confirmSeconds };
        } else if (snapshot) {
            pendingConfirm = { snapshot: snapshot, remaining: Config.timing.confirmSeconds };
        }
    }

    function keepChanges() {
        if (!pendingConfirm)
            return "ERROR: 没有待确认的更改";
        pendingConfirm = null;
        saveToDms();
        return "OK";
    }

    function revertChanges() {
        if (!pendingConfirm)
            return "ERROR: 没有可还原的更改";
        const spec = pendingConfirm.snapshot;
        pendingConfirm = null;
        // Don't let the change guard re-apply what is being reverted.
        guard = null;
        guardTimer.stop();
        refresh(() => {
            const wereOff = monitors.filter(m => !m.enabled).map(m => m.name);
            runEnabling(backend().applyLayout(monitors, spec), () => {
                verifyLit(wereOff);
                notify("info", Config.text.notice.reverted, "");
            });
        });
        return "OK";
    }

    Timer {
        interval: 1000
        repeat: true
        running: root.pendingConfirm !== null
        onTriggered: {
            const left = root.pendingConfirm.remaining - 1;
            if (left <= 0)
                root.revertChanges();
            else
                root.pendingConfirm = { snapshot: root.pendingConfirm.snapshot, remaining: left };
        }
    }

    LazyLoader {
        active: root.pendingConfirm !== null
        ConfirmWindow {
            service: root
        }
    }

    // ------------------------------------------------------------------ identify

    property bool identifying: false

    function identify() {
        identifying = true;
        identifyTimer.restart();
        return "OK";
    }

    Timer {
        id: identifyTimer
        interval: Config.timing.identifyMs
        onTriggered: root.identifying = false
    }

    LazyLoader {
        active: root.identifying
        IdentifyOverlay {
            service: root
        }
    }

    // ------------------------------------------------------------------ workspaces

    // Last normal setup (every output on, none mirroring): where each workspace
    // lived and where each output sat. Saved, so a DMS restart keeps them.
    property var workspaceHome: setting("workspaceHome", null)
    property var layoutHome: setting("layoutHome", null)
    // True from the moment the setup leaves normal until workspaces are home.
    property bool degraded: false
    property bool restoring: false

    function wsBackend() {
        return backendId === "hyprland" ? Workspaces.hyprland : (backendId === "niri" ? Workspaces.niri : null);
    }

    function readWorkspaces(cb) {
        const wb = wsBackend();
        if (!wb)
            return;
        procSeq++;
        Proc.runCommand("displayOutput:ws:" + procSeq, wb.listCommand(), (out, code) => {
            if (code !== 0)
                return;
            let st;
            try {
                st = wb.parse(out);
            } catch (e) {
                console.warn("displayOutput: cannot parse workspaces:", e);
                return;
            }
            cb(st);
        }, 0);
    }

    function runMoves(moves, active, focus, state, done) {
        const steps = wsBackend().steps(moves, active, focus, state);
        run(steps, done);
    }

    // Called after every listing.
    function syncWorkspaces() {
        if (!workspacesEnabled() || !wsBackend())
            return;
        if (!Workspaces.isNormal(monitors)) {
            const first = !degraded;
            degraded = true;
            // Hyprland: workspaces of an output that went off/mirroring (niri
            // mirrors are handled in evacuateOutput, before wl-mirror starts).
            if (backendId === "hyprland")
                readWorkspaces(st => {
                    const plan = Workspaces.planEvacuate(st, monitors, workspaceHome, first);
                    if (plan.moves.length || Object.keys(plan.active).length)
                        runMoves(plan.moves, plan.active, plan.focus, st);
                });
            return;
        }
        if (degraded) {
            if (!restoring) {
                restoring = true;
                restoreTimer.restart();
            }
            return;
        }
        if (!snapping)
            wsSnapTimer.restart();
    }

    Timer {
        id: restoreTimer
        interval: Config.timing.workspaceRestoreDelayMs
        onTriggered: root.restoreWorkspaces()
    }

    function restoreWorkspaces() {
        refresh(() => {
            if (!Workspaces.isNormal(monitors)) {
                restoring = false;
                return;
            }
            readWorkspaces(st => {
                const plan = Workspaces.planRestore(st, workspaceHome, monitors);
                const finish = () => {
                    degraded = false;
                    restoring = false;
                    wsSnapTimer.restart();
                };
                // Focus what the focused output will show, not a workspace that
                // only came along while its output mirrored.
                const fw = st.workspaces.find(w => w.key === st.focused);
                const focus = fw && plan.active[fw.output] ? plan.active[fw.output] : st.focused;
                if (!plan.moves.length) {
                    // Hyprland: an output may still show a workspace that came
                    // along; show what it showed before.
                    if (backendId === "hyprland" && Object.keys(plan.active).length)
                        runMoves([], plan.active, focus, st, finish);
                    else
                        finish();
                    return;
                }
                runMoves(plan.moves, plan.active, backendId === "hyprland" ? focus : st.focused, st, () => {
                    notify("success", Config.text.notice.workspacesRestored, Config.text.notice.workspacesRestoredBody(plan.moves.length));
                    // Hyprland shows plan.active as part of the moves; niri
                    // addresses workspaces by index, which the moves changed.
                    if (backendId === "niri")
                        showActiveNiri(plan.active, st.focused, finish);
                    else
                        finish();
                });
            });
        });
    }

    // niri: show workspace active[output] (keys) on each output, then focus the
    // output of `focusKey` again.
    function showActiveNiri(active, focusKey, cont) {
        readWorkspaces(st => {
            const steps = [];
            for (const out in active) {
                const w = st.workspaces.find(x => x.key === active[out] && x.output === out);
                if (!w)
                    continue;
                steps.push({ exec: ["niri", "msg", "action", "focus-monitor", out] });
                steps.push({ exec: ["niri", "msg", "action", "focus-workspace", String(w.idx)] });
            }
            const f = st.workspaces.find(x => x.key === focusKey);
            if (steps.length && f)
                steps.push({ exec: ["niri", "msg", "action", "focus-monitor", f.output] });
            run(steps, cont);
        });
    }

    // niri mirror: move workspaces with windows off `name` to `to`, then continue.
    function evacuateOutput(name, to, cont) {
        if (!workspacesEnabled() || backendId !== "niri") {
            cont();
            return;
        }
        degraded = true;
        readWorkspaces(st => {
            const moves = st.workspaces.filter(w => w.output === name && w.hasWindows).map(w => ({
                        key: w.key,
                        to: to
                    }));
            if (!moves.length) {
                cont();
                return;
            }
            // What `to` showed before (normal-setup record, else right now).
            const want = (workspaceHome && workspaceHome.active && workspaceHome.active[to]) || st.active[to] || "";
            runMoves(moves, {}, "", st, () => {
                notify("info", Config.text.notice.workspacesMoved, Config.text.notice.workspacesMovedBody(moves.length, to));
                // niri addresses workspaces by index, which the moves changed:
                // look it up again, then show it on `to` and focus that output.
                readWorkspaces(st2 => {
                    const w = st2.workspaces.find(x => x.key === want && x.output === to);
                    const steps = [{ exec: ["niri", "msg", "action", "focus-monitor", to] }];
                    if (w)
                        steps.push({ exec: ["niri", "msg", "action", "focus-workspace", String(w.idx)] });
                    run(steps, cont);
                });
            });
        });
    }

    // Record the normal setup (debounced; workspace events come in bursts).
    // `snapping` is true while the snapshot timer refreshes, so that refresh does not
    // restart the timer again.
    property bool snapping: false

    Timer {
        id: wsSnapTimer
        interval: 1000
        onTriggered: {
            if (root.degraded || root.restoring)
                return;
            // Re-read outputs first: workspace events arrive before the output
            // list shows that an output went off or started mirroring, and that
            // in-between state must not be recorded as normal.
            root.snapping = true;
            root.refresh(() => {
                root.snapping = false;
                if (root.degraded || root.restoring || root.dmsHolds > 0 || !Workspaces.isNormal(root.monitors))
                    return;
                root.recordNormal();
            });
        }
    }

    function recordNormal() {
        root.readWorkspaces(st => {
            // Not while a change runs: outputs may sit in a parking spot.
            if (root.degraded || root.restoring || root.dmsHolds > 0 || !Workspaces.isNormal(root.monitors))
                return;
            const snap = Workspaces.snapshot(st);
            const layout = Layout.positions(root.monitors);
            if (JSON.stringify(snap) !== JSON.stringify(root.workspaceHome)) {
                root.workspaceHome = snap;
                PluginService.savePluginData(Config.pluginId, "workspaceHome", snap);
            }
            if (JSON.stringify(layout) !== JSON.stringify(root.layoutHome)) {
                root.layoutHome = layout;
                PluginService.savePluginData(Config.pluginId, "layoutHome", layout);
            }
        });
    }

    // ------------------------------------------------------------------ fallback

    // If every output ends up dark (a cable pulled while the laptop panel was
    // off), light one up again.
    property bool pendingWakeCheck: false

    // ------------------------------------------------------------------ hotplug

    // Connected outputs seen by the last listing ([] until the first one).
    property var knownOutputs: []
    property bool knownOutputsReady: false

    // Returns true when the set of connected outputs changed since last time.
    property var lastDescriptions: ({})

    function noteOutputSet(names) {
        const sorted = names.slice().sort();
        const prevDescriptions = lastDescriptions;
        const d = {};
        for (const m of monitors)
            d[m.name] = describeMon(Object.assign({}, m, { enabled: false }));
        lastDescriptions = Object.assign({}, prevDescriptions, d);
        if (!knownOutputsReady) {
            knownOutputs = sorted;
            knownOutputsReady = true;
            return false;
        }
        const added = sorted.filter(n => knownOutputs.indexOf(n) < 0);
        const removed = knownOutputs.filter(n => sorted.indexOf(n) < 0);
        if (added.length === 0 && removed.length === 0)
            return false;
        knownOutputs = sorted;
        for (const n of added)
            notify("connected", Config.text.notice.connected, describeMon(find(n)));
        for (const n of removed)
            notify("disconnected", Config.text.notice.disconnected, lastDescriptions[n] || n);
        if (added.length && backendId === "niri")
            enforceOffTimer.restart();
        // A new monitor gets a new I2C bus; let it settle before probing DDC/CI.
        ddcRescanTimer.restart();
        verifyLit(monitors.filter(m => m.enabled).map(m => m.name));
        return true;
    }

    // Anything that hints at a hotplug lands here: kernel DRM uevents (works on
    // every compositor), plus compositor events as a backup.
    function hotplugHint() {
        pendingWakeCheck = true;
        hotplugTimer.restart();
    }

    function scheduleWakeCheck() {
        hotplugHint();
    }

    Timer {
        id: hotplugTimer
        interval: Config.timing.hotplugDelayMs
        onTriggered: root.refresh()
    }

    Timer {
        id: ddcRescanTimer
        interval: Config.timing.ddcRescanDelayMs
        onTriggered: root.scanDdc(true)
    }

    // `udevadm monitor` prints one line per uevent, e.g.
    //   UDEV  [1234.56] change   /devices/pci0000:00/.../drm/card1 (drm)
    Process {
        id: udevWatch
        command: ["udevadm", "monitor", "--udev", "--subsystem-match=drm"]
        running: root.supported
        stdout: SplitParser {
            onRead: line => {
                if (/^UDEV\s.*\b(change|add|remove)\b/.test(line))
                    root.hotplugHint();
            }
        }
        // udevadm missing (non-systemd systems): give up after a few tries; the
        // compositor events below still catch hotplugs.
        onExited: {
            root.udevFailures++;
            if (root.udevFailures <= 5)
                udevRestart.restart();
        }
    }

    property int udevFailures: 0

    Timer {
        id: udevRestart
        interval: 5000
        onTriggered: udevWatch.running = root.supported
    }

    // While a popout is visible, keep its numbers live.
    readonly property bool anyPopoutOpen: widgets.some(w => w.interactionActive)

    Timer {
        interval: Config.timing.openPollMs
        running: root.anyPopoutOpen
        repeat: true
        onTriggered: root.refresh()
    }

    // Workspaces or windows changed: re-record the normal setup (debounced).
    function noteWorkspaceActivity() {
        if (!degraded && !restoring && Workspaces.isNormal(monitors))
            wsSnapTimer.restart();
    }

    Connections {
        target: root.backendId === "niri" ? NiriService : null
        function onWindowsChanged() {
            root.noteWorkspaceActivity();
        }
    }

    function wakeIfDark() {
        if (!autoFallbackEnabled() || monitors.length === 0 || activeCount > 0)
            return;
        const target = (Config.fallback.preferInternal && monitors.find(m => m.internal)) || monitors[0];
        notify("info", Config.text.notice.fallback, Config.text.notice.fallbackBody(target.label || target.name));
        runEnabling(backend().wake(monitors, target.name), () => verifyLit([target.name]));
    }

    Connections {
        target: root.backendId === "hyprland" ? Hyprland : null
        function onRawEvent(event) {
            if (event.name.startsWith("monitoradded") || event.name.startsWith("monitorremoved")) {
                root.scheduleWakeCheck();
                if (root.guard)
                    guardTimer.restart();
            }
            else if (event.name === "configreloaded") {
                root.refreshSoon(); // a reload re-applies the config's monitor rules
                if (root.guard)
                    guardTimer.restart();
            }
            else if (/^(workspace|moveworkspace|createworkspace|destroyworkspace|focusedmon|openwindow|closewindow|movewindow)/.test(event.name))
                root.noteWorkspaceActivity();
        }
    }

    // niri sends no OutputsChanged event for `output off` or an unplugged cable,
    // but workspaces always move to another output (or to none). Watch the set of
    // outputs that hold workspaces; switching workspaces does not change it.
    property string niriOutputSignature: ""

    Connections {
        target: root.backendId === "niri" ? NiriService : null
        function onAllWorkspacesChanged() {
            root.noteWorkspaceActivity();
            const ws = NiriService.allWorkspaces || [];
            const sig = Array.from(new Set(ws.map(w => w.output || ""))).sort().join(",");
            if (sig === root.niriOutputSignature)
                return;
            root.niriOutputSignature = sig;
            root.scheduleWakeCheck();
        }
    }

    // ------------------------------------------------------------------ wl-mirror (niri)

    Component {
        id: wlMirrorComponent
        Process {
            property string target
            property string source
            command: ["wl-mirror", "--fullscreen-output", target, source]
            onExited: root.wlMirrorExited(this)
        }
    }

    property bool wlMirrorChecked: false
    property bool wlMirrorAvailable: false

    function startWlMirror(target, source) {
        if (!wlMirrorChecked) {
            Proc.runCommand("displayOutput:wlMirrorCheck", ["sh", "-c", "command -v wl-mirror"], (out, code) => {
                wlMirrorChecked = true;
                wlMirrorAvailable = code === 0;
                startWlMirror(target, source);
            }, 0);
            return;
        }
        if (!wlMirrorAvailable) {
            notify("error", Config.text.notice.wlMirrorMissing, Config.text.notice.wlMirrorMissingBody);
            return;
        }
        const proc = wlMirrorComponent.createObject(root, {
            target: target,
            source: source
        });
        const next = Object.assign({}, wlMirrors);
        next[target] = {
            source: source,
            proc: proc
        };
        wlMirrors = next;
        proc.running = true;
        refreshSoon();
    }

    function stopWlMirrorsFor(name) {
        const next = Object.assign({}, wlMirrors);
        for (const t in next) {
            if (t === name || next[t].source === name) {
                const p = next[t].proc;
                delete next[t];
                p.running = false;
                p.destroy();
            }
        }
        wlMirrors = next;
    }

    function wlMirrorExited(proc) {
        for (const t in wlMirrors) {
            if (wlMirrors[t].proc === proc) {
                const next = Object.assign({}, wlMirrors);
                delete next[t];
                wlMirrors = next;
                notify("info", Config.text.notice.mirrorStopped, Config.text.notice.mirrorStoppedBody(t));
                proc.destroy();
                refreshSoon();
                return;
            }
        }
    }

    // A mirror whose target or source is gone or off has nothing to show.
    function pruneWlMirrors() {
        for (const t in wlMirrors) {
            const tm = find(t);
            const sm = find(wlMirrors[t].source);
            if (!tm || !tm.enabled || !sm || !sm.enabled)
                stopWlMirrorsFor(t);
        }
    }

    // ------------------------------------------------------------------ DDC/CI

    function scanDdc(force) {
        if ((ddcScanned && !force) || !ddcEnabled())
            return;
        ddcScanned = true;
        Proc.runCommand("displayOutput:ddcDetect", Ddc.detectCommand(), (out, code) => {
            const buses = Ddc.parseDetect(out);
            ddcBuses = buses;
            monitors = monitors.map(m => Object.assign({}, m, {
                    ddcBus: buses[m.name] !== undefined ? buses[m.name] : -1
                }));
            for (const name in buses)
                readCaps(name);
        }, 0, Config.timing.ddcDetectTimeoutMs);
    }

    // connector -> { codes } (ddcutil capabilities, slow: once per monitor)
    property var ddcCaps: ({})

    function readCaps(name) {
        const bus = ddcBuses[name];
        if (bus === undefined)
            return;
        if (ddcCaps[name]) {
            readDdc(name);
            return;
        }
        Proc.runCommand("displayOutput:ddcCaps:" + name, Ddc.capabilitiesCommand(bus), (out, code) => {
            const next = Object.assign({}, ddcCaps);
            next[name] = code === 0 ? Ddc.parseCapabilities(out) : null;
            ddcCaps = next;
            readDdc(name);
        }, 0, Config.timing.ddcDetectTimeoutMs);
    }

    function ddcSupports(name, key) {
        const c = ddcCaps[name];
        // Without capabilities, assume the basics.
        return c ? !!c.codes[Ddc.features[key]] : (key === "brightness" || key === "contrast");
    }

    // ------------------------------------------------------------------ built-in panel backlight

    // The laptop panel has no DDC/CI; its brightness goes through DMS's own
    // BrightnessService (backlight device), so the OSD and DMS stay in sync.
    function backlightDevice() {
        const d = BrightnessService.internalPanelDevice ? BrightnessService.internalPanelDevice() : null;
        return d ? d.id : "";
    }

    function backlightValue() {
        const id = backlightDevice();
        if (!id)
            return -1;
        void BrightnessService.brightnessVersion;
        return BrightnessService.getDeviceBrightness(id);
    }

    function setBacklight(value) {
        const id = backlightDevice();
        if (!id)
            return "ERROR: 未检测到背光设备";
        BrightnessService.setBrightness(Math.round(value), id, false);
        return "OK";
    }

    function readDdc(name) {
        const bus = ddcBuses[name];
        if (bus === undefined)
            return;
        Proc.runCommand("displayOutput:ddcRead:" + name, Ddc.readCommand(bus, ddcCaps[name]), (out, code) => {
            if (code !== 0)
                return;
            const next = Object.assign({}, ddcValues);
            next[name] = Object.assign({}, next[name] || {}, Ddc.parseRead(out));
            ddcValues = next;
        }, 0);
    }

    function ddcValue(name, key) {
        const v = ddcValues[name];
        return v && v[key] !== undefined ? v[key] : -1;
    }

    property var ddcPending: ({})

    function setDdc(name, key, value) {
        const bus = ddcBuses[name];
        if (bus === undefined)
            return;
        value = Math.max(0, Math.min(100, Math.round(+value || 0)));
        const p = Object.assign({}, ddcPending);
        p[name + "|" + key] = {
            bus: bus,
            key: key,
            value: value
        };
        ddcPending = p;
        const next = Object.assign({}, ddcValues);
        next[name] = Object.assign({}, next[name] || {});
        next[name][key] = Math.round(value);
        ddcValues = next;
        ddcTimer.restart();
    }

    Timer {
        id: ddcTimer
        interval: Config.timing.ddcDebounceMs
        onTriggered: {
            const jobs = Object.values(root.ddcPending);
            root.ddcPending = {};
            for (const j of jobs)
                Proc.runCommand("displayOutput:ddcSet:" + j.bus + ":" + j.key, Ddc.writeCommand(j.bus, j.key, j.value), () => {}, 0);
        }
    }

    // ------------------------------------------------------------------ widgets

    // Bar widgets (one per bar); used to keep numbers live while a popout is open.
    function registerWidget(w) {
        if (widgets.indexOf(w) < 0)
            widgets = widgets.concat([w]);
    }

    function unregisterWidget(w) {
        widgets = widgets.filter(x => x !== w);
    }

    Component.onCompleted: {
        ddcWasEnabled = ddcEnabled();
        refresh();
    }
}
