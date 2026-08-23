# Touchpad Customizations (Omarchy / Hyprland — Framework Laptop 13)

Machine: fresh Omarchy v4 install, Framework Laptop 13.

**File modified (only one, and it's the intended user-override location):**
`~/.config/hypr/input.lua`

This file is Omarchy's designated personal-override file for input
settings — its own header comment says "Keep only your personal input
overrides here." Nothing under `/usr/share/omarchy/` (the read-only,
package-owned system config) was touched at any point.

---

## Change 1: 3-finger touchpad swipe to switch workspaces

**Goal:** Swipe left/right with 3 fingers on the touchpad to change
workspaces (virtual desktops), equivalent to `Super + <number>`.

**Added:**
```lua
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
```

This line existed in the default Omarchy template, commented out, under
the "Enable touchpad gestures for changing workspaces" section. It was
uncommented as-is.

**Known limitation observed:** on this machine, swipe currently only
reliably moves one direction (right); swiping left from workspace 2 back
to 1 did not register. This is a known Hyprland gesture-direction quirk
(see https://github.com/hyprwm/Hyprland/discussions/11701). Not yet
resolved — flagging here for follow-up, not fixed.

Reference: https://wiki.hypr.land/Configuring/Advanced-and-Cool/Gestures/

---

## Change 2: Fixed inverted vertical touchpad scrolling

**Goal:** Swiping down on the touchpad should scroll content down
(natural/touch-style scrolling), matching typical browser/app behavior
on this hardware. Before this change, `natural_scroll` was explicitly
`false`, causing inverted scrolling.

**Added:**
```lua
hl.config({
  input = {
    touchpad = {
      natural_scroll = true,
    },
  },
})
```

Verified before/after with:
```bash
hyprctl getoption input:touchpad:natural_scroll
# before: bool: false
# after:  bool: true
```

---

## Validation performed after each change

```bash
hyprctl reload
hyprctl configerrors   # returned: ok (both times)
```

No errors. Changes are live immediately (Hyprland Lua config hot-reloads
on save; `hyprctl reload` forces it).

---

## Current full contents of `~/.config/hypr/input.lua` (relevant section)

```lua
-- Fix inverted vertical scroll direction (swipe down = scroll down).
hl.config({
  input = {
    touchpad = {
      natural_scroll = true,
    },
  },
})

-- App-specific touchpad scroll speeds.
-- o.window("(Alacritty|kitty|foot)", { scroll_touchpad = 1.5 })
-- o.window("com.mitchellh.ghostty", { scroll_touchpad = 0.2 })

-- Enable touchpad gestures for changing workspaces.
-- See https://wiki.hypr.land/Configuring/Advanced-and-Cool/Gestures/
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

-- Enable touchpad gestures for moving focus (helpful on scrolling layout).
-- hl.gesture({ fingers = 3, direction = "left", action = function() hl.dispatch(hl.dsp.focus({ direction = "l" })) end })
-- hl.gesture({ fingers = 3, direction = "right", action = function() hl.dispatch(hl.dsp.focus({ direction = "r" })) end })
```

---

## How to recreate on another Omarchy machine

Idempotent script — safe to re-run. Backs up `input.lua` before editing.

```bash
#!/usr/bin/env bash
# recreate-touchpad-changes.sh
# Applies two Omarchy/Hyprland touchpad customizations:
#   1. 3-finger horizontal swipe to switch workspaces
#   2. natural_scroll = true (fixes inverted vertical scrolling)
set -euo pipefail

CONFIG_FILE="$HOME/.config/hypr/input.lua"

if [[ ! -f "$CONFIG_FILE" ]]; then
  echo "Error: $CONFIG_FILE not found. Is this an Omarchy install?" >&2
  exit 1
fi

cp "$CONFIG_FILE" "$CONFIG_FILE.bak.$(date +%s)"

GESTURE_LINE='hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })'
if ! grep -qxF "$GESTURE_LINE" "$CONFIG_FILE"; then
  {
    echo ""
    echo "-- Touchpad 3-finger swipe to switch workspaces"
    echo "$GESTURE_LINE"
  } >> "$CONFIG_FILE"
  echo "Added workspace swipe gesture."
else
  echo "Workspace swipe gesture already present."
fi

if ! grep -q "natural_scroll = true" "$CONFIG_FILE"; then
  {
    echo ""
    echo "-- Fix inverted vertical scroll direction (swipe down = scroll down)."
    echo "hl.config({"
    echo "  input = {"
    echo "    touchpad = {"
    echo "      natural_scroll = true,"
    echo "    },"
    echo "  },"
    echo "})"
  } >> "$CONFIG_FILE"
  echo "Added natural_scroll = true."
else
  echo "natural_scroll already set to true."
fi

hyprctl reload
sleep 1
echo "Config errors (should print 'ok'):"
hyprctl configerrors
echo "natural_scroll value:"
hyprctl getoption input:touchpad:natural_scroll
```

Save as `recreate-touchpad-changes.sh`, `chmod +x`, and run it.

---

## Rollback

Restore from the timestamped `.bak.<timestamp>` backup created by the
script, or manually remove/comment out the `hl.gesture(...)` and
`hl.config({ input = { touchpad = { natural_scroll = true } } })` blocks
in `~/.config/hypr/input.lua`, then run `hyprctl reload`.

Full reset to Omarchy stock defaults (nuclear option, backs up first):
```bash
omarchy refresh hyprland
```
