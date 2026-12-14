"""Run against a disposable Hyprland instance nested in the current session."""

import json
import os
from pathlib import Path
import shlex
import signal
import socket
import stat
import subprocess as sp
import tempfile
import time
import unittest

from viewer import connect

SCRIPT = Path(__file__).resolve().parents[1] / "omarchy-extend-display"
BASE = "HEADLESS-base"
CUA = Path("/usr/lib/cua/hyprland/cua-hyprland-plugin.so")


def eventually(predicate, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.04)
    raise AssertionError("Timed out waiting for the test session")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except sp.TimeoutExpired:
            process.kill()
            process.wait()
            raise


class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent = Path(os.environ["XDG_RUNTIME_DIR"]) / os.environ["WAYLAND_DISPLAY"]
        if not parent.is_socket():
            raise RuntimeError("Run inside a Wayland session")
        # A short path leaves room for socket names below it.
        tmp = tempfile.TemporaryDirectory(prefix="ed-", dir="/tmp")
        cls.addClassCleanup(tmp.cleanup)
        root = cls.root = Path(tmp.name)
        env = cls.env = {k: v for k, v in os.environ.items()
                         if not k.startswith(("EXTEND_", "HYPRLAND_", "XDG_"))
                         and k not in ("DISPLAY", "SWAYSOCK")}
        nested = dict(HOME=tmp.name, XDG_RUNTIME_DIR=tmp.name, WAYLAND_DISPLAY=str(parent),
                      HYPRLAND_NO_SD_VARS="1", HYPRLAND_NO_SD_NOTIFY="1",
                      DBUS_SESSION_BUS_ADDRESS=f"unix:path={root}/bus")
        env.update(nested)
        config = root / "hyprland.lua"
        config.touch()
        cls.pidfile = root / "hypr.pid"
        launcher = root / "run-hypr.sh"
        exports = "".join(f"export {k}={shlex.quote(v)}\n" for k, v in nested.items())
        launcher.write_text(
            f"#!/bin/bash\n{exports}unset HYPRLAND_INSTANCE_SIGNATURE DISPLAY\n"
            f"echo $$ >{shlex.quote(str(cls.pidfile))}\n"
            f"exec Hyprland -c {shlex.quote(str(config))} >{shlex.quote(str(root / 'hypr.log'))} 2>&1\n")
        launcher.chmod(0o755)
        if "HYPRLAND_INSTANCE_SIGNATURE" in os.environ:
            # A hidden workspace keeps the nested window from taking focus.
            where = '{ workspace = "special:extend-test silent", float = true, no_initial_focus = true }'
            sp.run(["hyprctl", "dispatch", f"hl.dsp.exec_cmd({json.dumps(str(launcher))}, {where})"],
                   check=True, stdout=sp.DEVNULL, timeout=3)
        else:
            sp.Popen([launcher])
        cls.addClassCleanup(cls.stop_compositor)
        try:
            wayland = eventually(lambda: next((p for p in root.glob("wayland-*")
                                                if p.is_socket()), None))
            signature = eventually(lambda: next((root / "hypr").glob("*/.socket.sock"), None))
            env.update(WAYLAND_DISPLAY=wayland.name,
                       HYPRLAND_INSTANCE_SIGNATURE=signature.parent.name)
            eventually(cls.monitors)
            # Tests need no window on the desktop. Keep one headless output
            # as the reference screen and drop the one backed by a window.
            cls.ctl("output", "create", "headless", BASE)
            for name in cls.monitors() - {BASE}:
                cls.ctl("output", "remove", name)
            cls.original = eventually(lambda: cls.monitors() == {BASE} and {BASE})
        except Exception:
            print((root / "hypr.log").read_text()[-1500:])
            raise

    @classmethod
    def stop_compositor(cls):
        if not cls.pidfile.exists():
            return
        pid = int(cls.pidfile.read_text())
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.kill(pid, sig)
                eventually(lambda: not Path(f"/proc/{pid}").exists(), timeout=3)
                return
            except ProcessLookupError:
                return
            except AssertionError:
                continue

    @classmethod
    def ctl(cls, *args):
        return sp.check_output(["hyprctl", *args], env=cls.env, text=True, timeout=3).strip()

    @classmethod
    def monitors(cls):
        return {m["name"] for m in json.loads(cls.ctl("-j", "monitors"))}

    @classmethod
    def monitor(cls, name):
        return next((m for m in json.loads(cls.ctl("-j", "monitors")) if m["name"] == name), None)

    def vnc(self, port=None):
        return self.root / f"omarchy-extend-display-{port or self.port}.vnc"

    def setUp(self):
        self.port = free_port()
        self.output = f"HEADLESS-extend-{self.port}"

    def tearDown(self):
        self.doCleanups()
        self.assertEqual(self.monitors(), self.original)
        self.assertFalse(list(self.root.glob("omarchy-extend-display-*.sock")))
        self.assertFalse(list(self.root.glob("omarchy-extend-display-*.vnc")))

    def start(self, port=None, ready=True, **settings):
        port = port or self.port
        log = self.root / f"{port}-{time.monotonic_ns()}.log"
        with log.open("w") as out:
            proc = sp.Popen([SCRIPT, str(port)], stdout=out, stderr=sp.STDOUT,
                            env={**self.env, **settings})
        self.addCleanup(stop, proc)
        if ready:
            eventually(lambda: proc.poll() is not None or "Serving " in log.read_text())
            self.assertIsNone(proc.poll(), log.read_text())
        return proc, log


class Display(Session):
    def test_invalid_settings(self):
        for key, value in [("EXTEND_MODE", "0x720"), ("EXTEND_SCALE", "0"),
                           ("EXTEND_POSITION", "auto;"), ("EXTEND_FPS", "-1"),
                           ("EXTEND_START_TIMEOUT", "0"), ("EXTEND_PORT", "65536"),
                           ("EXTEND_PORT", "05901"), ("WAYLAND_DISPLAY", "")]:
            with self.subTest(key=key):
                result = sp.run([SCRIPT], env={**self.env, key: value},
                                capture_output=True, text=True, timeout=2)
                self.assertEqual(result.returncode, 1)
                self.assertIn("omarchy-extend-display:", result.stderr)

    def test_duplicate_and_timeout(self):
        proc, log = self.start(EXTEND_START_TIMEOUT="2")
        other, failure = self.start(ready=False)
        self.assertEqual(other.wait(timeout=2), 1)
        self.assertIn("already running", failure.read_text())
        self.assertIn(self.output, self.monitors())
        self.assertEqual(proc.wait(timeout=4), 0, log.read_text())
        self.assertIn("No viewer", log.read_text())

    def test_existing_output(self):
        self.assertEqual(self.ctl("output", "create", "headless", self.output), "ok")
        self.addCleanup(self.ctl, "output", "remove", self.output)
        proc, log = self.start(ready=False)
        self.assertEqual(proc.wait(timeout=3), 1, log.read_text())
        self.assertIn(self.output, self.monitors())

    def test_private_socket(self):
        self.vnc().write_text("left over from a crash")
        proc, log = self.start()
        mode = self.vnc().stat().st_mode
        self.assertTrue(stat.S_ISSOCK(mode), log.read_text())
        self.assertEqual(stat.S_IMODE(mode) & 0o077, 0)
        with socket.socket() as sock:
            self.assertNotEqual(sock.connect_ex(("127.0.0.1", self.port)), 0)
        with connect(self.vnc(), 1366, 768):
            pass
        self.assertEqual(proc.wait(timeout=3), 0, log.read_text())

    def test_positions(self):
        sides = {"auto-left": lambda b, m: (m["x"] + 1280, m["y"]) == (b["x"], b["y"]),
                 "auto-right": lambda b, m: (m["x"], m["y"]) == (b["x"] + b["width"] / b["scale"], b["y"]),
                 "auto-up": lambda b, m: (m["x"], m["y"] + 720) == (b["x"], b["y"]),
                 "auto-down": lambda b, m: (m["x"], m["y"]) == (b["x"], b["y"] + b["height"] / b["scale"])}
        for position, beside in sides.items():
            with self.subTest(position=position):
                port = free_port()
                proc, log = self.start(port, EXTEND_MODE="1280x720", EXTEND_POSITION=position)
                base, found = self.monitor(BASE), self.monitor(f"HEADLESS-extend-{port}")
                self.assertTrue(beside(base, found), (base["x"], base["y"], found["x"], found["y"]))
                stop(proc)
                eventually(lambda: self.monitors() == self.original)

    def test_config_reload(self):
        proc, log = self.start(EXTEND_MODE="1280x720", EXTEND_POSITION="auto-left")

        def placed():
            found = self.monitor(self.output)
            return (found["width"], found["height"], found["x"]) == (1280, 720, -1280)

        self.assertTrue(placed())
        self.ctl("reload")
        time.sleep(1)
        eventually(placed)
        self.assertIsNone(proc.poll(), log.read_text())

    def test_stop_and_reuse(self):
        proc, _ = self.start(ready=False)
        eventually(lambda: self.output in self.monitors())
        stop(proc)
        self.assertNotIn(self.output, self.monitors())
        proc, log = self.start(EXTEND_MODE="1280x720@60", EXTEND_POSITION="auto-left")
        with connect(self.vnc(), 1280, 720):
            stop(proc)
        self.assertEqual(proc.returncode, 0, log.read_text())

    def test_control_connection_lost(self):
        proc, log = self.start()
        children = Path(f"/proc/{proc.pid}/task/{proc.pid}/children").read_text().split()
        watcher, = [pid for pid in children
                    if Path(f"/proc/{pid}/comm").read_text().strip() == "wayvncctl"]
        os.kill(int(watcher), 15)
        self.assertEqual(proc.wait(timeout=3), 1, log.read_text())
        self.assertIn("Lost WayVNC event stream", log.read_text())

    def test_independent_monitors(self):
        first, log = self.start(EXTEND_START_TIMEOUT="3")
        second_port = free_port()
        second, other_log = self.start(second_port, EXTEND_MODE="1024x768")
        with connect(self.vnc(second_port), 1024, 768):
            with connect(self.vnc(), 1366, 768):
                time.sleep(3.1)
                self.assertIsNone(first.poll(), log.read_text())
                self.ctl("output", "remove", self.output)
                self.assertEqual(first.wait(timeout=2), 1, log.read_text())
                self.assertIn("changed capture", log.read_text())
            self.assertIsNone(second.poll(), other_log.read_text())
            self.assertEqual(self.monitors(), self.original | {f"HEADLESS-extend-{second_port}"})
        self.assertEqual(second.wait(timeout=3), 0, other_log.read_text())


@unittest.skipUnless(CUA.exists(), "Needs the Cua plugin, which adds a second seat")
class SecondSeat(Session):
    def test_viewer_uses_hyprland_seat(self):
        self.assertEqual(self.ctl("plugin", "load", str(CUA)), "ok")
        (self.root / "hyprland.lua").write_text("hl.config({ plugin = { cua = { enabled = true } } })\n")
        self.ctl("reload")
        transport = eventually(lambda: next(
            (t for t in [json.loads(self.ctl("-j", "cua:status"))["transport"]]
             if t["ready"] or t["last_error"]), None))
        if not transport["ready"]:
            self.skipTest(transport["last_error"])
        proc, log = self.start()
        with connect(self.vnc(), 1366, 768):
            control = self.root / f"omarchy-extend-display-{self.port}.sock"
            clients = json.loads(sp.check_output(["wayvncctl", "-S", control, "-j", "client-list"],
                                                 env=self.env, timeout=3))
            self.assertEqual([client["seat"] for client in clients], ["Hyprland"])
            self.assertEqual(self.monitors(), self.original | {self.output})
        self.assertEqual(proc.wait(timeout=3), 0, log.read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
