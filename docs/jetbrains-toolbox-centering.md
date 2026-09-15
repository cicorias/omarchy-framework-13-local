# JetBrains Toolbox Window Centering (Omarchy / Hyprland — Framework Laptop 13)

Machine: Omarchy install, Framework Laptop 13.

**File modified:** `~/.config/hypr/hyprland.lua` (the designated location
for personal Hyprland config not covered by the other override files —
see its own "Add any other personal Hyprland configuration below" comment).
Nothing under `/usr/share/omarchy/` (read-only, package-owned) was touched.
No JetBrains Toolbox files were modified in the end (see "Dead ends" below
for two approaches that were tried and reverted).

---

## Problem

JetBrains Toolbox (installed manually from the tarball at
`~/Apps/jetbrains-toolbox-3.7.2.87231/`, launched via
`~/.local/share/applications/jetbrains-toolbox.desktop` and autostarted via
`~/.config/autostart/jetbrains-toolbox.desktop --minimize`) always opens
flush against the top bar, in the top-right corner (`at: 1055,0` on this
2880x1920@2x monitor, i.e. logical `1440x960`). Too close to the top to be
comfortable.

## Root cause

No Omarchy default rule floats/centers this window — the only existing
rule for JetBrains apps is
`/usr/share/omarchy/default/hypr/apps/jetbrains.lua`:
```lua
o.window("^(jetbrains-.*)$", { no_follow_mouse = true })
```
which doesn't touch position. Toolbox is left to Hyprland's default
placement for its class (`jetbrains-toolbox`, confirmed via
`hyprctl -j clients`), which lands it top-right.

**Static Hyprland window rules do not work on this window at all**, verified
empirically:
- Added `o.window("^jetbrains-toolbox$", { float = true, center = true })`
  to `hyprland.lua`, reloaded (`hyprctl reload`, `hyprctl configerrors` →
  `ok`) — no effect, window still opened at `1055,0`.
- Same null result with an explicit `size = { 500, 700 }` rule and a fixed
  `move = { 100, 300 }` rule. Neither the position nor the size rule had
  any observable effect across multiple relaunches — strong evidence the
  declarative rule engine simply never matches/applies to this window,
  not that something else overrides it afterwards.

**A live dispatch after the window maps does work**, verified empirically:
```bash
hyprctl dispatch 'hl.dsp.window.center()'
```
run against the already-open window moved it to `530,194` (centered,
accounting for the reserved top-bar area) immediately. This Omarchy build
uses Hyprland's newer Lua config (hyprlang is deprecated as of Hyprland
0.55 in favor of Lua) — raw `hyprctl dispatch <command>` strings are
rejected; dispatch arguments must be Lua dispatcher expressions like
`hl.dsp.window.center()`, matching the style already used in
`/usr/share/omarchy/default/hypr/bindings/tiling.lua`.

## Dead ends (tried and reverted — noted so they aren't retried)

1. **Launcher-level wrapper via the `.desktop` Exec= line.** Pointed
   `Exec=` at a wrapper script that launched the real binary, waited for
   the window to map, then ran the `hl.dsp.window.center()` dispatch. This
   worked for one launch, but JetBrains Toolbox **self-rewrites its own
   `.desktop` files' `Exec=` line back to its real binary's path every time
   it starts** (both `~/.local/share/applications/jetbrains-toolbox.desktop`
   and `~/.config/autostart/jetbrains-toolbox.desktop` got overwritten).
   Reverted.
2. **Shim in place of the real binary** (renamed the real ELF to
   `jetbrains-toolbox.real`, put the wrapper script at the original
   `jetbrains-toolbox` path). Toolbox's self-registration reads its own
   resolved executable image (`/proc/self/exe`-equivalent), not the
   invoked path, so after one run it rewrote the `.desktop` files' `Exec=`
   to point straight at `jetbrains-toolbox.real`, bypassing the shim
   entirely on the next launch. Reverted (binary renamed back, shim
   deleted, both `.desktop` files' `Exec=` restored to the plain
   `jetbrains-toolbox` path).

Both dead ends are launcher-level approaches that Toolbox's own startup
behavior fights. The fix that actually sticks has to live in Hyprland
itself and react to the window regardless of how it was launched.

## Fix

Registered a live Hyprland event hook (Lua, not a static window rule) in
`~/.config/hypr/hyprland.lua` that watches for the Toolbox window opening
and re-centers it shortly after, once it has settled into its own
requested size:

```lua
hl.on("window.open", function(win)
  if win.class == "jetbrains-toolbox" then
    hl.exec_cmd("sleep 0.3 && hyprctl dispatch 'hl.dsp.window.center()'")
  end
end)
```

`hl.on` is the same event-hook mechanism Omarchy's own shipped config uses
for `layer.opened`/`layer.closed` (see
`/usr/share/omarchy/default/hypr/bindings/utilities.lua`) and
`hyprland.start` (see `/usr/share/omarchy/default/hypr/helpers.lua`); the
`window.open` event name was found via
`strings /usr/bin/Hyprland | grep -i window` (`window.open`,
`window.open_early`, `window.close`, etc. are all valid event names built
into the binary).

The 0.3s delay avoids the same race that defeats a plain static rule:
Toolbox maps its window, then repositions/resizes itself shortly after —
firing the dispatch too early would get overwritten by that. A static
`o.window(...)` rule fires once, too early, with no way to delay it; the
event hook can defer via a plain shell `sleep`.

## Validation performed

```bash
hyprctl reload
hyprctl configerrors   # ok
```

Killed and relaunched the real Toolbox binary directly (the same path the
`.desktop` launcher invokes) three times, confirming the window lands at
`530,194` (centered, size `380x598` on a `1440x960` logical monitor) every
time, and that the `.desktop` files' `Exec=` lines are untouched (Toolbox
has no reason to rewrite them now — nothing about the launch path changed).

## How to recreate on another Omarchy machine

Add this block near the bottom of `~/.config/hypr/hyprland.lua` (after the
`require("hypr...")` lines), then `hyprctl reload`:

```lua
hl.on("window.open", function(win)
  if win.class == "jetbrains-toolbox" then
    hl.exec_cmd("sleep 0.3 && hyprctl dispatch 'hl.dsp.window.center()'")
  end
end)
```

No package installs, no launcher edits, no binary renames required.

## Rollback

Remove the `hl.on("window.open", ...)` block above from
`~/.config/hypr/hyprland.lua`, then `hyprctl reload`.

Full reset to Omarchy stock defaults (nuclear option, backs up first):
```bash
omarchy refresh hyprland
```

## Known limitation

This centers Toolbox specifically (matched by `class == "jetbrains-toolbox"`).
It does not change placement for the IDEs Toolbox launches (GoLand,
CLion, DataGrip, etc.) — those weren't reported as an issue and weren't
touched.
