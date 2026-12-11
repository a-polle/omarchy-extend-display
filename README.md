# Use an old Mac as a second monitor for Omarchy

Turn an old laptop into a second screen for an Omarchy desktop. Hyprland creates a new output to the right of the existing display. WayVNC serves that output on the Omarchy host's loopback interface, and an SSH tunnel carries it to a VNC viewer on the second machine.

The viewer can send keyboard and mouse input. SSH authenticates and encrypts the connection between machines. WayVNC has no separate password in this setup, so other local users on either machine can connect to its loopback port while it is open. Use this on machines you control.

## What you need

- An Omarchy host with Hyprland 0.57 or later, Bash, jq, util-linux, and WayVNC with `--exit-on-disconnect` support. Tested with Omarchy 4.6.1, Hyprland 0.57.2, and WayVNC 0.10.2.
- An SSH service already configured on the Omarchy host and an SSH client on the old Mac or other second machine. The example assumes that `ssh omarchy-host` logs in as the same user who owns the running desktop session.
- A VNC viewer on the second machine. TigerVNC and Remmina can connect to the loopback port at the client end of the tunnel.

## Install on the Omarchy host

Install WayVNC if needed with `omarchy pkg add wayvnc`. Then clone the repository and install the script and unit as your desktop user.

```bash
git clone https://github.com/a-polle/omarchy-extend-display.git
cd omarchy-extend-display
install -Dm755 omarchy-extend-display ~/.local/bin/omarchy-extend-display
install -Dm644 omarchy-extend-display.service ~/.config/systemd/user/omarchy-extend-display.service
systemctl --user daemon-reload
```

The service uses the Hyprland session variables already imported into Omarchy's user systemd manager. If necessary, check them with `systemctl --user show-environment`. It needs `HYPRLAND_INSTANCE_SIGNATURE`, `WAYLAND_DISPLAY`, and `XDG_RUNTIME_DIR`.

## Connect from the old Mac

Replace `omarchy-host` with your actual SSH host alias. From the old Mac, start the service and open the tunnel.

```bash
ssh omarchy-host systemctl --user start omarchy-extend-display.service
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:5901:127.0.0.1:5901 omarchy-host
```

Leave the tunnel open. The host service is ready when its journal reports `Serving HEADLESS-extend-…`. In the viewer, connect to host `127.0.0.1`, port `5901`. With TigerVNC's command line, use `vncviewer 127.0.0.1::5901`.

Move a window to the new output with your usual Hyprland monitor controls. If the host is a laptop, closing its lid with this output active can trigger Omarchy's clamshell behavior and switch off the built-in display.

Closing the last viewer ends the VNC server and removes the virtual output. If nobody connects within 60 seconds, the service removes the output on its own. Stop the SSH tunnel with Ctrl+C. To stop the host service manually:

```bash
ssh omarchy-host systemctl --user stop omarchy-extend-display.service
```

## Configure or troubleshoot

Copy `config.example` to `~/.config/omarchy-extend-display/config` to change resolution, scale, position, frame rate, port, or the initial connection timeout. Restart the service after making changes. If you change the host port, update the last port in the SSH forward as well.

Use `journalctl --user -u omarchy-extend-display.service -e` on the Omarchy host to inspect startup or connection problems. If a Hyprland configuration reload changes the virtual monitor's layout, restart the service to reapply its mode and position.

## Remove

```bash
systemctl --user stop omarchy-extend-display.service
rm ~/.config/systemd/user/omarchy-extend-display.service ~/.local/bin/omarchy-extend-display
systemctl --user daemon-reload
```

Remove `~/.config/omarchy-extend-display/config` separately if you created it and no longer want the settings.

## Verification

Verified with an isolated Hyprland compositor on the Omarchy host and an SSH tunnel initiated by a 2012 MacBook Air running Omarchy. The systemd-managed server delivered the requested 1280×720 output through the tunnel to a VNC protocol test client on the MacBook Air. WayVNC selected only that output and listened only on loopback. Tested cleanup after the last viewer disconnected, the connection timed out, a stop arrived during startup, and the port was already occupied. Also verified that a second launch leaves the running instance alone.
