# Use any device with a VNC viewer as an extra monitor for Omarchy

Turn a spare laptop, an old Mac or a tablet into one more screen for your Omarchy desktop. The Omarchy machine creates a virtual monitor and sends its picture through SSH, the encrypted remote login that Omarchy already has. The other device needs only an SSH client and a viewer for VNC, a common protocol for showing a remote screen.

**Two Omarchy machines?** Use `gliff --headless user@host` on the machine that should show the picture. gliff is Omarchy's own remote desktop and is already installed. It sizes the virtual monitor to its window and encodes video on the graphics chip where it can. This project is for screens that cannot run gliff. [omarchy-screen-share](https://github.com/a-polle/omarchy-screen-share) wraps that in commands and menu rows, and also does control and present.

- The **host** is the Omarchy machine that runs your apps. Hyprland adds a virtual monitor next to the existing display, and WayVNC streams it.
- The **viewer** shows that monitor in a window or full screen. Its keyboard and mouse can control the host.

You choose the side: right (the default), left, above or below the existing display, or exact coordinates. See [Choose the side and size](#choose-the-side-and-size).

## Before you start

Use devices and accounts you trust. The host serves the picture on a Unix socket, a file that works like a network port, in your runtime directory `/run/user/<uid>`. Only your own user can open it, and no network port is opened on the host. SSH logs you in and encrypts the traffic. There is no separate VNC password. On the viewer, the tunnel opens port 5901 on that device only, so other users logged in to the viewer device could connect while the tunnel is open.

**Stop the service before removing the virtual monitor by hand.** If a monitor disappears unexpectedly, WayVNC can switch to another display. The script stops the server when it sees that change. Another display may be visible briefly before shutdown.

On the viewer, check that `ssh omarchy-host` logs in as the user who runs the host desktop. Replace `omarchy-host` throughout with your SSH alias or `user@hostname`. The viewer needs OpenSSH 6.7 or later, which can forward a local port to a Unix socket, and a VNC viewer. On another Omarchy or Arch machine, `omarchy pkg add tigervnc` installs TigerVNC.

## Install on the host

The host needs a running Omarchy session with Hyprland 0.57 or later and WayVNC with `wayvncctl`. Install WayVNC with `omarchy pkg add wayvnc`. The other tools (Bash, jq, socat, coreutils, util-linux) are part of Omarchy. Run these commands as your desktop user.

```bash
git clone https://github.com/a-polle/omarchy-extend-display.git
cd omarchy-extend-display
install -Dm755 omarchy-extend-display ~/.local/bin/omarchy-extend-display
install -Dm644 -t ~/.config/systemd/user omarchy-extend-display.service omarchy-extend-display@.service
systemctl --user daemon-reload
```

## Connect from the viewer

Start the host service, then open an SSH tunnel from the viewer. The tunnel connects port 5901 on the viewer to the socket on the host.

```bash
ssh omarchy-host systemctl --user start omarchy-extend-display.service
ssh -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -N \
  -L "127.0.0.1:5901:/run/user/$(ssh omarchy-host id -u)/omarchy-extend-display-5901.vnc" omarchy-host
```

Leave the tunnel open. In a second terminal on the viewer, start the VNC viewer.

```bash
vncviewer 127.0.0.1::5901
```

In any other VNC viewer, connect to `127.0.0.1` on port `5901`. On the host, move a window to the new monitor with your usual Hyprland controls.

Closing the viewer stops the server and removes the monitor within about 2 seconds. If nobody connects within 60 seconds, the service removes the monitor by itself. Press Ctrl+C in the tunnel terminal to close the SSH connection. To stop the service by hand, run this on the viewer.

```bash
ssh omarchy-host systemctl --user stop omarchy-extend-display.service
```

### If the viewer vanishes

A viewer that loses its network or goes to sleep cannot say goodbye. `ServerAliveInterval=15` ends the tunnel command on the viewer after about 45 seconds without an answer. The host notices later. With Omarchy's default network settings the host waits 120 seconds and then sends 9 checks 75 seconds apart, so the monitor can stay for about 13 minutes. This figure is calculated from those settings, not measured. Stop the service by hand to remove the monitor sooner.

## Choose the side and size

Copy [config.example](config.example) to `~/.config/omarchy-extend-display/config` on the host, change the values and restart the service. Create the directory with `mkdir -p ~/.config/omarchy-extend-display` if needed.

| `EXTEND_POSITION` | Where the new monitor sits |
| --- | --- |
| `auto-right` | Right of the existing display. This is the default. |
| `auto-left` | Left of it |
| `auto-up` | Above it |
| `auto-down` | Below it |
| `-1920x0` | At these coordinates, written as `XxY` in Hyprland's layout |

For example, to put a 1920×1080 monitor on the left, set these values.

```ini
EXTEND_MODE=1920x1080@60
EXTEND_POSITION=auto-left
```

`EXTEND_MODE` is the size and refresh rate of the virtual monitor. Match it to the viewer's screen for a sharp picture. `EXTEND_SCALE` is Hyprland's scale factor for it, and `EXTEND_FPS` limits the frames per second that WayVNC sends. The settings survive a Hyprland configuration reload, for example a theme change. The script applies them again after each reload.

## Add more viewers

Each additional monitor needs its own number. The number names the monitor and its socket. The first monitor uses `5901`. For a second device, start a monitor numbered `5902` and open its tunnel.

```bash
ssh omarchy-host systemctl --user start omarchy-extend-display@5902.service
ssh -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -N \
  -L "127.0.0.1:5902:/run/user/$(ssh omarchy-host id -u)/omarchy-extend-display-5902.vnc" omarchy-host
```

In a second terminal on that device, run `vncviewer 127.0.0.1::5902`. To stop just this monitor, run `ssh omarchy-host systemctl --user stop omarchy-extend-display@5902.service`.

| Service | Configuration file | Number |
| --- | --- | --- |
| `omarchy-extend-display.service` | `~/.config/omarchy-extend-display/config` | `EXTEND_PORT`, 5901 by default |
| `omarchy-extend-display@5902.service` | `~/.config/omarchy-extend-display/5902.conf` | The number after `@` |

Each service reads only its own file. The first port in the SSH forward is local to the viewer and must match the one you give the VNC viewer. The number in the socket name must match the service.

## Troubleshooting

- **Connection refused.** Check `journalctl --user -u omarchy-extend-display.service -e` on the host. Use the numbered service name if that applies. Wait for `Serving HEADLESS-extend-…` before you connect. Start the service again if it timed out.
- **The tunnel cannot forward.** The SSH client on the viewer must support forwarding to a Unix socket (OpenSSH 6.7 or later). Check that the socket exists with `ssh omarchy-host 'ls /run/user/$(id -u)/omarchy-extend-display-*.vnc'`.
- **Session unavailable.** The host user service needs `HYPRLAND_INSTANCE_SIGNATURE`, `WAYLAND_DISPLAY` and `XDG_RUNTIME_DIR` from the running desktop. Check with `systemctl --user show-environment | grep -E '^(HYPRLAND_INSTANCE_SIGNATURE|WAYLAND_DISPLAY|XDG_RUNTIME_DIR)='`.
- **Number or output in use.** Each service needs its own number and monitor name. Check `hyprctl monitors all` for `HEADLESS-extend-<number>`. The script leaves existing monitors alone.
- **Lid closed.** Closing a host laptop's lid can switch off its built-in display while a virtual monitor is active.

## Known limits

- Tested so far with TigerVNC 1.16.2 on a second Linux laptop. Viewers on macOS, Windows, Android and iPadOS use the same protocol but have not been tested here.
- VNC sends compressed pictures, not video. For fast-moving content between two Omarchy machines, gliff is the better tool.
- Viewer input goes to Hyprland's own seat, the group of input devices that belongs to the desktop. The script names that seat for WayVNC. Without the name, WayVNC takes the newest seat, and a Hyprland plugin that adds one (for example the Cua plugin) made Hyprland 0.57.2 crash when a viewer connected.

## Tests

Run `python3 -B tests/integration.py` from a Hyprland desktop with the host tools installed. The suite starts a temporary nested Hyprland on a hidden workspace, so no window appears and nothing takes focus. It checks pixel delivery, the private socket and the absence of a network listener, all four sides, a configuration reload, independent monitors, duplicate starts, invalid settings, existing outputs, timeouts, disconnects, forced output loss and cleanup. One more test loads the Cua plugin to check the seat. It is skipped when that plugin is not installed.

Tested on 2026-12-14 with Omarchy 4.6.1, Hyprland 0.57.2, WayVNC 0.10.2 and TigerVNC 1.16.2. A 2012 MacBook Air served a 1280×720 monitor on its left and a 1366×768 monitor above its display to a second laptop through the SSH tunnel.

## Remove from the host

```bash
systemctl --user stop omarchy-extend-display.service 'omarchy-extend-display@*.service'
rm ~/.config/systemd/user/omarchy-extend-display{,@}.service ~/.local/bin/omarchy-extend-display
systemctl --user daemon-reload
```

Remove your configuration files separately if you no longer want the settings.
