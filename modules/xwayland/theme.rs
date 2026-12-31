// SPDX-License-Identifier: MPL-2.0
// NiriFlow: observe DMS palette replacement without polling or starting subprocesses.
use rustix::fs::inotify::{self, CreateFlags, WatchFlags};
use serde_json::Value;
use std::{cell::Cell, env, fs, mem::MaybeUninit, os::fd::OwnedFd, path::PathBuf};

type Rgb = [u8; 3];
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub struct Palette(pub Rgb, pub Rgb);

const DARK: Palette = Palette([22, 26, 29], [241, 244, 247]);
const LIGHT: Palette = Palette([250; 3], [30; 3]);
thread_local! {
    static COLORS: Cell<Palette> = const { Cell::new(DARK) };
}

pub fn colors() -> Palette {
    COLORS.get()
}

fn hex(raw: &Value) -> Option<Rgb> {
    let s = raw.as_str()?.strip_prefix('#')?;
    if s.len() != 6 || !s.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let [_, r, g, b] = u32::from_str_radix(s, 16).ok()?.to_be_bytes();
    Some([r, g, b])
}

fn luminance(rgb: Rgb) -> f32 {
    let [r, g, b] = rgb.map(|c| {
        let x = c as f32 / 255.0;
        if x <= 0.04045 { x / 12.92 } else { ((x + 0.055) / 1.055).powf(2.4) }
    });
    0.2126 * r + 0.7152 * g + 0.0722 * b
}

fn parse(raw: &[u8], light: Option<bool>) -> Option<Palette> {
    let data: Value = serde_json::from_slice(raw).ok()?;
    let mode = match light {
        Some(true) => "light",
        Some(false) => "dark",
        None => data["mode"].as_str()?,
    };
    if !matches!(mode, "light" | "dark") {
        return None;
    }
    let palette = &data["colors"][mode];
    let bg = hex(&palette["surface_container"]).or_else(|| hex(&palette["surface"]))?;
    let mut fg = hex(&palette["on_surface"])?;
    let (a, b) = (luminance(bg), luminance(fg));
    if (a.max(b) + 0.05) / (a.min(b) + 0.05) < 4.5 {
        fg = if a > 0.179 { [0; 3] } else { [255; 3] };
    }
    Some(Palette(bg, fg))
}

fn gtk_fallback(ini: &str) -> Option<Palette> {
    let mut theme = None;
    for (key, value) in ini.lines().filter_map(|line| line.split_once('=')) {
        let v = value.trim().to_ascii_lowercase();
        match (key.trim(), v.as_str()) {
            ("gtk-application-prefer-dark-theme", "1" | "true") => return Some(DARK),
            ("gtk-application-prefer-dark-theme", "0" | "false") => return Some(LIGHT),
            ("gtk-theme-name", _) if v.contains("dark") => theme = Some(DARK),
            ("gtk-theme-name", _) if v.contains("light") => theme = Some(LIGHT),
            _ => {}
        }
    }
    theme
}

fn paths() -> [PathBuf; 2] {
    let home = PathBuf::from(env::var_os("HOME").unwrap_or_default());
    let dir = |var, base| env::var_os(var).map(PathBuf::from)
        .filter(|p| p.is_absolute()).unwrap_or_else(|| home.join(base));
    [dir("XDG_STATE_HOME", ".local/state").join("dms/dms-colors.json"),
     dir("XDG_CONFIG_HOME", ".config").join("gtk-3.0/settings.ini")]
}

fn session_mode(bytes: &[u8]) -> Option<bool> {
    let data: Value = serde_json::from_slice(bytes).ok()?;
    match data.as_object()?.get("isLightMode") {
        Some(value) => value.as_bool(),
        None => Some(false),
    }
}

fn refresh(initial: bool) -> bool {
    let [json, gtk] = paths();
    // DMS omits its default (dark) from a valid session. Its cached
    // palette can still say "dark" after switching the shell to light.
    let session = json.with_file_name("session.json");
    let light = match fs::read(&session) {
        Ok(raw) => match session_mode(&raw) {
            Some(mode) => Some(mode),
            None if !initial => return false,
            None => None,
        },
        Err(_) => None,
    };
    let palette = fs::read(&json).ok().and_then(|raw| parse(&raw, light));
    let next = palette.or_else(|| {
        if !initial && json.exists() { return None; }
        light.map(|v| if v { LIGHT } else { DARK })
            .or_else(|| gtk_fallback(&fs::read_to_string(gtk).ok()?))
    });
    next.is_some_and(|p| COLORS.replace(p) != p)
}

fn subscribe(fd: &OwnedFd) {
    for file in paths() {
        if let Some(dir) = file.parent().and_then(|p| p.ancestors().find(|d| d.is_dir())) {
            let flags = WatchFlags::CLOSE_WRITE | WatchFlags::MOVED_TO | WatchFlags::CREATE
                | WatchFlags::DELETE | WatchFlags::MOVE_SELF | WatchFlags::DELETE_SELF;
            if let Err(err) = inotify::add_watch(fd, dir, flags) {
                log::warn!("NiriFlow palette watch failed: {err}");
            }
        }
    }
}

pub fn init() -> Option<OwnedFd> {
    let fd = inotify::init(CreateFlags::NONBLOCK | CreateFlags::CLOEXEC).ok();
    if let Some(fd) = fd.as_ref() { subscribe(fd); }
    refresh(true);
    fd
}

pub fn changed(fd: &OwnedFd) -> bool {
    let mut buf = [MaybeUninit::uninit(); 4096];
    let mut events = inotify::Reader::new(fd, &mut buf);
    let mut dirty = false;
    let mut rewatch = false;
    while let Ok(event) = events.next() {
        match event.file_name().map(|n| n.to_bytes()) {
            Some(b"dms-colors.json" | b"session.json" | b"settings.ini") => dirty = true,
            Some(b"dms" | b"gtk-3.0" | b".config" | b".local" | b"state") | None => rewatch = true,
            _ => {}
        }
    }
    if rewatch { subscribe(fd); }
    (dirty || rewatch) && refresh(false)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn selects_mode_and_handles_low_contrast() {
        let json = br##"{"mode":"light","colors":{"light":{"surface_container":"#ffffff","on_surface":"#eeeeee"}}}"##;
        assert_eq!(parse(json, None), Some(Palette([255; 3], [0; 3])));
        let json = br##"{"mode":"dark","colors":{"dark":{"surface":"#010203","on_surface":"#fefdfc"}}}"##;
        assert_eq!(parse(json, None), Some(Palette([1,2,3], [254,253,252])));
        assert_eq!(parse(b"{", None), None);
        assert_eq!(parse(b"{}", None), None);
    }

    #[test]
    fn session_beats_stale_palette_mode() {
        let json = br##"{"mode":"dark","colors":{"light":{"surface":"#fafafa","on_surface":"#1e1e1e"}}}"##;
        assert_eq!(parse(json, session_mode(br#"{"isLightMode":true}"#)), Some(LIGHT));
        assert_eq!(session_mode(b"{}"), Some(false));
        assert_eq!(session_mode(b"["), None);
    }

    #[test]
    fn preference_beats_theme_name() {
        assert_eq!(gtk_fallback("gtk-theme-name=Adwaita-dark\ngtk-application-prefer-dark-theme = false"), Some(LIGHT));
        assert_eq!(gtk_fallback("gtk-application-prefer-dark-theme=1"), Some(DARK));
    }
}
