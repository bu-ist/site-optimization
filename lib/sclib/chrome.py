"""Headless Chrome, Edge or Chromium driven from the standard library.

Two ways to talk to the browser, same DevTools protocol messages on both:

  pipe       --remote-debugging-pipe: messages separated by NUL on file descriptors 3 and 4.
             No network port is opened. macOS and Linux.
  websocket  --remote-debugging-port=0: the browser picks a free port on 127.0.0.1, writes it
             to DevToolsActivePort in its profile folder, and this module speaks WebSocket to
             it. Works everywhere, and is what Windows uses.

SITE_OPTIMIZATION_TRANSPORT=pipe|websocket forces one. SITE_OPTIMIZATION_CHROME names the browser
binary. SITE_OPTIMIZATION_CHROME_FLAGS adds flags (for example --no-sandbox in a container).
"""

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

from . import AGENT_TOKEN

WINDOWS = sys.platform.startswith("win")

MAC_APPS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
LINUX_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
               "microsoft-edge", "microsoft-edge-stable"]
WINDOWS_TAILS = [
    ("Google", "Chrome", "Application", "chrome.exe"),
    ("Microsoft", "Edge", "Application", "msedge.exe"),
    ("Chromium", "Application", "chrome.exe"),
]


def candidates(explicit=None):
    out = [explicit] if explicit else []
    env = os.environ.get("SITE_OPTIMIZATION_CHROME")
    if env:
        out.append(env)
    if WINDOWS:
        for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"),
                     os.environ.get("LOCALAPPDATA")):
            if root:
                out += [os.path.join(root, *tail) for tail in WINDOWS_TAILS]
        out += [shutil.which(n) for n in ("chrome.exe", "msedge.exe")]
    else:
        home_apps = os.path.join(os.path.expanduser("~"), "Applications")
        out += MAC_APPS + [os.path.join(home_apps, p[len("/Applications/"):]) for p in MAC_APPS]
        out += [shutil.which(n) for n in LINUX_NAMES]
    return [c for c in out if c]


def find_chrome(explicit=None):
    """The first usable browser binary, or None."""
    for c in candidates(explicit):
        if os.path.isfile(c) and (WINDOWS or os.access(c, os.X_OK)):
            return c
    return None


def browser_name(path):
    low = (path or "").lower()
    if "edge" in low:
        return "Microsoft Edge"
    if "chromium" in low:
        return "Chromium"
    return "Google Chrome"


class _Pipe(object):
    """DevTools messages over two pipes the browser inherits as fds 3 and 4."""

    def __init__(self, argv):
        import fcntl
        import select
        self._select = select
        to_r, to_w = os.pipe()
        from_r, from_w = os.pipe()

        def child():
            # The browser reads fd 3 and writes fd 4. Copy both above 10 first: a plain dup()
            # can return 3 itself, and dup2(3, 3) leaves it close-on-exec.
            a, b = fcntl.fcntl(to_r, fcntl.F_DUPFD, 10), fcntl.fcntl(from_w, fcntl.F_DUPFD, 10)
            os.dup2(a, 3)
            os.dup2(b, 4)
            os.set_inheritable(3, True)
            os.set_inheritable(4, True)

        self.proc = subprocess.Popen(argv + ["--remote-debugging-pipe", "about:blank"], preexec_fn=child,
                                     close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(to_r)
        os.close(from_w)
        self._w = os.fdopen(to_w, "wb", buffering=0)
        self._r = os.fdopen(from_r, "rb", buffering=0)
        self._buf = b""

    def write(self, msg):
        self._w.write(json.dumps(msg).encode() + b"\0")

    def read(self, deadline):
        while b"\0" not in self._buf:
            left = deadline - time.time()
            if left <= 0 or not self._select.select([self._r], [], [], left)[0]:
                raise TimeoutError("the browser did not answer")
            chunk = self._r.read(1 << 16)
            if not chunk:
                raise RuntimeError("the browser closed the connection")
            self._buf += chunk
        msg, self._buf = self._buf.split(b"\0", 1)
        return json.loads(msg)

    def close(self):
        for fh in (self._w, self._r):
            try:
                fh.close()
            except OSError:
                pass


class _WebSocket(object):
    """DevTools messages over a WebSocket to 127.0.0.1 (RFC 6455, text frames only)."""

    def __init__(self, argv, profile, wait=30):
        self.proc = subprocess.Popen(argv + ["--remote-debugging-port=0", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self._connect(profile, wait)
        except Exception:
            # Do not leave a browser running that nothing is talking to.
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            raise

    def _connect(self, profile, wait):
        port_file = os.path.join(profile, "DevToolsActivePort")
        deadline = time.time() + wait
        lines = []
        while time.time() < deadline:
            try:
                with open(port_file, encoding="utf-8") as fh:
                    lines = fh.read().split()
                if len(lines) >= 2:
                    break
            except OSError:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError("the browser exited before it was ready")
            time.sleep(0.1)
        if len(lines) < 2:
            raise RuntimeError("the browser did not report its debugging port")
        port, path = int(lines[0]), lines[1]
        self._sock = socket.create_connection(("127.0.0.1", port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        # No Origin header: the browser accepts a local client that sends none.
        self._sock.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\n"
                            "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
                            % (path, port, key)).encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("the browser closed the connection during the handshake")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError("the browser refused the debugging connection")
        self._buf = head.split(b"\r\n\r\n", 1)[1]

    def _frame(self, opcode, payload):
        mask = os.urandom(4)
        n = len(payload)
        if n < 126:
            head = struct.pack("!BB", 0x80 | opcode, 0x80 | n)
        elif n < 1 << 16:
            head = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, n)
        # XOR with the mask repeated; int.from_bytes keeps this fast for large scripts.
        reps = mask * (n // 4 + 1)
        masked = (int.from_bytes(payload, "big") ^ int.from_bytes(reps[:n], "big")).to_bytes(n, "big") if n else b""
        self._sock.sendall(head + mask + masked)

    def write(self, msg):
        self._frame(0x1, json.dumps(msg).encode())

    def _need(self, n, deadline):
        while len(self._buf) < n:
            left = deadline - time.time()
            if left <= 0:
                raise TimeoutError("the browser did not answer")
            self._sock.settimeout(left)
            try:
                chunk = self._sock.recv(1 << 16)
            except socket.timeout:
                raise TimeoutError("the browser did not answer")
            if not chunk:
                raise RuntimeError("the browser closed the connection")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def read(self, deadline):
        message = b""
        while True:
            b0, b1 = struct.unpack("!BB", self._need(2, deadline))
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._need(2, deadline))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._need(8, deadline))[0]
            mask = self._need(4, deadline) if b1 & 0x80 else None
            data = self._need(n, deadline)
            if mask and n:
                reps = mask * (n // 4 + 1)
                data = (int.from_bytes(data, "big") ^ int.from_bytes(reps[:n], "big")).to_bytes(n, "big")
            opcode = b0 & 0x0F
            if opcode == 0x8:
                raise RuntimeError("the browser closed the connection")
            if opcode == 0x9:
                self._frame(0xA, data)
                continue
            if opcode == 0xA:
                continue
            message += data
            if b0 & 0x80:
                return json.loads(message)

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass


class Chrome(object):
    """One headless browser with a throwaway profile and one tab.

    The profile is new each time, so no cookies, sign-ins or extensions come along: every page
    is seen as a visitor who is not signed in.
    """

    def __init__(self, path, width=1280, height=900, user_agent=None, block_media=True, transport=None,
                 extra_args=()):
        self.path = path
        transport = transport or os.environ.get("SITE_OPTIMIZATION_TRANSPORT") or ("websocket" if WINDOWS else "pipe")
        self.transport = transport
        # The first start of a browser after an update or a restart can take longer than any
        # later one, so a start that does not answer is tried once more, with a longer wait.
        for wait in (30, 90):
            self.profile = tempfile.mkdtemp(prefix="site-optimization-")
            argv = [path, "--headless=new", "--user-data-dir=" + self.profile, "--no-first-run",
                    "--no-default-browser-check", "--disable-extensions", "--mute-audio",
                    "--autoplay-policy=no-user-gesture-required", "--window-size=%d,%d" % (width, height)]
            argv += list(extra_args) + os.environ.get("SITE_OPTIMIZATION_CHROME_FLAGS", "").split()
            try:
                self._io = _WebSocket(argv, self.profile, wait) if transport == "websocket" else _Pipe(argv)
                break
            except Exception:
                shutil.rmtree(self.profile, ignore_errors=True)
                if wait == 90 or transport != "websocket":
                    raise
        self.proc = self._io.proc
        self._id, self.events = 0, []
        try:
            version = self.send("Browser.getVersion")
            self.product = version.get("product", "")
            # Say what this is. "HeadlessChrome" alone is refused by some sites' bot rules, and
            # hiding would be dishonest, so: the browser's own string plus the tool's name.
            self.user_agent = user_agent or (version.get("userAgent", "").replace("HeadlessChrome", "Chrome")
                                             + " " + AGENT_TOKEN)
            target = self.send("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.session = self.send("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            for m in ("Page.enable", "Runtime.enable", "Network.enable"):
                self.send(m, session=True)
            self.send("Network.setUserAgentOverride", {"userAgent": self.user_agent}, session=True)
            if block_media:
                # Video and audio files are not needed to check a page and are the heaviest requests.
                self.send("Network.setBlockedURLs",
                          {"urls": ["*.mp4", "*.webm", "*.mov", "*.m4v", "*.mp3", "*.m4a"]}, session=True)
        except Exception:
            self.close()
            raise

    def send(self, method, params=None, session=False, timeout=60):
        self._id += 1
        msg = {"id": self._id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = self.session
        self._io.write(msg)
        deadline = time.time() + timeout
        while True:
            r = self._io.read(deadline)
            if r.get("id") == self._id:
                if "error" in r:
                    raise RuntimeError("%s: %s" % (method, r["error"].get("message")))
                return r.get("result", {})
            self.events.append(r)

    def wait_event(self, name, timeout):
        deadline = time.time() + timeout
        while True:
            for i, e in enumerate(self.events):
                if e.get("method") == name:
                    del self.events[: i + 1]
                    return e
            try:
                self.events.append(self._io.read(deadline))
            except TimeoutError:
                return None

    def drain(self, seconds=0.0):
        """Collect events that have arrived (waiting up to `seconds`); returns and clears them."""
        deadline = time.time() + seconds
        while True:
            try:
                self.events.append(self._io.read(max(deadline, time.time() + 0.01)))
            except TimeoutError:
                break
            if time.time() >= deadline:
                break
        out, self.events = self.events, []
        return out

    def navigate(self, url, timeout=45, settle=1.0, keep_events=False):
        """Load a page. Returns "" when it loaded, else a short reason."""
        if not keep_events:
            self.events = []
        self._world = None                    # an isolated world ends with the page it was made in
        r = self.send("Page.navigate", {"url": url}, session=True)
        if r.get("errorText"):
            return r["errorText"]
        if keep_events:
            deadline = time.time() + timeout
            while True:
                if any(e.get("method") == "Page.loadEventFired" for e in self.events):
                    break
                try:
                    self.events.append(self._io.read(deadline))
                except TimeoutError:
                    return "timed out loading"
        elif not self.wait_event("Page.loadEventFired", timeout):
            return "timed out loading"
        time.sleep(settle)  # scripts that build the page after load (sliders, animations)
        return ""

    def evaluate(self, expression, timeout=120, isolated=False):
        """Run a script in the page and return its value. With `isolated`, it runs in a world of
        its own that shares the page's document but not its JavaScript, so a page script that
        replaces built-in functions cannot change what the checks see."""
        params = {"expression": expression, "awaitPromise": True, "returnByValue": True}
        if isolated:
            if getattr(self, "_world", None) is None:
                frame = self.send("Page.getFrameTree", session=True)["frameTree"]["frame"]["id"]
                self._world = self.send("Page.createIsolatedWorld", {"frameId": frame, "worldName": "site-optimization"},
                                        session=True)["executionContextId"]
            params["contextId"] = self._world
        r = self.send("Runtime.evaluate", params, session=True, timeout=timeout)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError((d.get("exception") or {}).get("description") or d.get("text") or "script error")
        return r.get("result", {}).get("value")

    def viewport(self, width=None, height=812):
        if width:
            self.send("Emulation.setDeviceMetricsOverride",
                      {"width": width, "height": height, "deviceScaleFactor": 2, "mobile": True}, session=True)
        else:
            self.send("Emulation.clearDeviceMetricsOverride", session=True)

    def close(self):
        try:
            # Ask, without waiting for an answer the browser may never send while it shuts down.
            self._id += 1
            self._io.write({"id": self._id, "method": "Browser.close", "params": {}})
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self._io.close()
        for _ in range(5):  # Windows releases the profile's files a moment after exit
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.isdir(self.profile):
                break
            time.sleep(0.3)


def open_browser(explicit=None, **kwargs):
    """Find and start the browser, or exit with a sentence a non-technical reader can act on."""
    path = find_chrome(explicit)
    if not path:
        sys.exit("No Chrome, Edge or Chromium browser was found on this computer. Install Google Chrome "
                 "(https://www.google.com/chrome/) and try again.")
    return Chrome(path, **kwargs)
