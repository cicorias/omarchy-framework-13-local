# Touchpad 3-Finger Swipe to Switch Workspaces (Omarchy / Hyprland)

## What changed

On this Omarchy v4 install (Framework Laptop 13), enabled a 3-finger
horizontal touchpad swipe gesture to switch between virtual desktops
(workspaces) — the touchpad equivalent of the `Super + <number>`
keybinding.

**File modified:** `~/.config/hypr/input.lua`

Uncommented (added) the following line:

```lua
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
```

This line was already present (commented out) in the default Omarchy
`input.lua` template, under the "Enable touchpad gestures for changing
workspaces" section. Reference:
https://wiki.hypr.land/Configuring/Advanced-and-Cool/Gestures/

Applied immediately via `hyprctl reload` (Hyprland auto-reloads on save,
so no reboot/logout was required). Verified with `hyprctl configerrors`
(returned `ok`).

## How to recreate

Run the script below. It is idempotent — safe to re-run; it will only
add the gesture line if it isn't already active, and it makes a timestamped
backup of `input.lua` before editing.

```bash
#!/usr/bin/env bash
# recreate-touchpad-workspace-swipe.sh
# Enables 3-finger horizontal touchpad swipe to switch Hyprland workspaces
# on an Omarchy install.
set -euo pipefail

CONFIG_FILE="$HOME/.config/hypr/input.lua"
GESTURE_LINE='hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })'

if [[ ! -f "$CONFIG_FILE" ]]; then
  echo "Error: $CONFIG_FILE not found. Is this an Omarchy install?" >&2
  exit 1
fi

# Already active? Nothing to do.
if grep -qxF "$GESTURE_LINE" "$CONFIG_FILE"; then
  echo "Gesture already enabled in $CONFIG_FILE"
else
  cp "$CONFIG_FILE" "$CONFIG_FILE.bak.$(date +%s)"

  # If the commented-out default line exists, uncomment it in place.
  COMMENTED_LINE='-- hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })'
  if grep -qxF "$COMMENTED_LINE" "$CONFIG_FILE"; then
    sed -i "s|^-- hl.gesture({ fingers = 3, direction = \"horizontal\", action = \"workspace\" })\$|hl.gesture({ fingers = 3, direction = \"horizontal\", action = \"workspace\" })|" "$CONFIG_FILE"
  else
    # Otherwise, just append it.
    {
      echo ""
      echo "-- Touchpad 3-finger swipe to switch workspaces"
      echo "$GESTURE_LINE"
    } >> "$CONFIG_FILE"
  fi

  echo "Enabled 3-finger workspace swipe gesture in $CONFIG_FILE"
fi

# Apply and validate.
hyprctl reload
sleep 1
echo "Config errors (should print 'ok'):"
hyprctl configerrors
```

Save this as `recreate-touchpad-workspace-swipe.sh`, `chmod +x` it, and run
it. It edits `~/.config/hypr/input.lua`, reloads Hyprland, and prints any
config errors so you can confirm success.

## Rollback

Restore from the timestamped backup created by the script, or simply
comment out (or delete) the `hl.gesture(...)` line in `~/.config/hypr/input.lua`
and run `hyprctl reload`.
