# Use a second Omarchy device as an extended monitor

Extend your Omarchy desktop onto another Omarchy device over SSH. Move a window onto the second screen while you keep working on the first. Each additional device can display its own part of the desktop.

- The **host** runs your apps. Hyprland creates a virtual monitor to the right of the existing display by default. WayVNC streams the new monitor.
- The **viewer** displays that monitor in a VNC window or full screen. Its keyboard and mouse can control the host.

## Before you start

Use devices and accounts you trust. SSH authenticates and encrypts traffic between the devices. Both ends listen only on the local machine, but WayVNC has no separate password here. Other local users on either device can connect while the corresponding port is open.

**Stop the service before removing the virtual monitor.** If a monitor disappears unexpectedly, WayVNC can switch to another display. The script stops the server when it detects a capture change. Another display may be visible briefly before shutdown.

On the viewer, check that `ssh omarchy-host` logs in as the user running the host desktop. Replace `omarchy-host` throughout with your SSH alias or `user@hostname`. Install a VNC viewer such as TigerVNC with `omarchy pkg add tigervnc` if needed.

## Install on the host

Use a running Omarchy session with Hyprland 0.57 or later, Bash, jq, coreutils, util-linux and WayVNC with `wayvncctl`. Install WayVNC with `omarchy pkg add wayvnc` if needed. Run these commands as your desktop user.

```bash
git clone https://github.com/a-polle/omarchy-extend-display.git
cd omarchy-extend-display
install -Dm755 omarchy-extend-display ~/.local/bin/omarchy-extend-display
install -Dm644 -t ~/.config/systemd/user omarchy-extend-display.service omarchy-extend-display@.service
systemctl --user daemon-reload
```

## Connect from the viewer

Start the host service and open an SSH tunnel from the viewer.

```bash
ssh omarchy-host systemctl --user start omarchy-extend-display.service
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:5901:127.0.0.1:5901 omarchy-host
```

Leave the tunnel open. In a second terminal on the viewer, run TigerVNC.

```bash
vncviewer 127.0.0.1::5901
```

With Remmina, select VNC and connect to `127.0.0.1` on port `5901`. On the host, move a window to the new monitor using your usual Hyprland controls.

Closing the last viewer for a monitor stops its server and removes that monitor. If nobody connects within 60 seconds, the service removes it automatically. Press Ctrl+C in the tunnel terminal to close the SSH connection. To stop the service manually, run this on the viewer.

```bash
ssh omarchy-host systemctl --user stop omarchy-extend-display.service
```

## Add more Omarchy devices

Give each additional monitor a different host port. For example, leave the first viewer on port `5901`. On another Omarchy device, start a second monitor on port `5902` and open its tunnel.

```bash
ssh omarchy-host systemctl --user start omarchy-extend-display@5902.service
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:5902:127.0.0.1:5902 omarchy-host
```

In a second terminal on that device, run `vncviewer 127.0.0.1::5902`. Repeat with another unused port for each additional monitor. To stop just this monitor, run `ssh omarchy-host systemctl --user stop omarchy-extend-display@5902.service`.

## Configure the host

Copy [config.example](config.example) to the host path for the service you want to customize. Create the directory with `mkdir -p ~/.config/omarchy-extend-display` if needed.

| Service | Configuration file | Host port |
| --- | --- | --- |
| `omarchy-extend-display.service` | `~/.config/omarchy-extend-display/config` | `EXTEND_PORT` defaults to 5901 |
| `omarchy-extend-display@5902.service` | `~/.config/omarchy-extend-display/5902.conf` | The number after `@` overrides `EXTEND_PORT` |

Each service reads only its own file. For example, to put a 1920×1080 monitor on the left, set these values in its file.

```ini
EXTEND_MODE=1920x1080@60
EXTEND_POSITION=auto-left
```

Restart the corresponding service and reconnect. If you change the host port, change the last port in the SSH forward too. The first port is local to the viewer and must match the one you give the VNC client.

## Troubleshooting

- **Connection refused.** Check `journalctl --user -u omarchy-extend-display.service -e` on the host. Substitute the numbered service name if applicable. Wait for `Serving HEADLESS-extend-…` before connecting. Start the service again if it timed out.
- **Session unavailable.** The host user service needs `HYPRLAND_INSTANCE_SIGNATURE`, `WAYLAND_DISPLAY` and `XDG_RUNTIME_DIR` from the running desktop. Check with `systemctl --user show-environment | grep -E '^(HYPRLAND_INSTANCE_SIGNATURE|WAYLAND_DISPLAY|XDG_RUNTIME_DIR)='`.
- **Port or output in use.** Each service needs a free port and monitor name. Check `hyprctl monitors all` for `HEADLESS-extend-<port>`. The script leaves existing monitors alone.
- **Layout changed.** Restart the affected service after a Hyprland configuration reload to reapply its settings. Closing a host laptop's lid can switch off its built-in display while a virtual monitor is active.

## Tests

Run `python3 -B tests/integration.py` from a Wayland desktop with the host dependencies installed. The suite opens a temporary nested Hyprland window and local VNC listeners. It checks pixel delivery, independent monitors, duplicate starts, invalid settings, occupied ports, existing outputs, timeouts, disconnects, forced output loss and cleanup.

Tested with Omarchy 4.6.1, Hyprland 0.57.2 and WayVNC 0.10.2. A VNC protocol client on a second Omarchy device received a 1280×720 frame over SSH while a local client received a separate 1024×768 frame.

## Remove from the host

```bash
systemctl --user stop omarchy-extend-display.service 'omarchy-extend-display@*.service'
rm ~/.config/systemd/user/omarchy-extend-display{,@}.service ~/.local/bin/omarchy-extend-display
systemctl --user daemon-reload
```

Remove your configuration files separately if you no longer want the settings.
