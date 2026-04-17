"""Keyboard input with Kitty protocol support and legacy terminal fallback.

Kitty keyboard protocol (supported by Kitty, WezTerm, Ghostty, iTerm2, foot)
provides true key press/release events. For terminals without support, falls
back to sticky-key timing.

The protocol is enabled/disabled via escape sequences — no system or terminal
config changes needed. Everything resets when the game exits.
"""

import fcntl
import os
import sys
import time

from constants import KEY_HOLD_SECONDS


class InputHandler:
    """Reads raw keyboard input, parses Kitty protocol or falls back to sticky keys."""

    # Kitty flags: disambiguate(1) + report_event_types(2) + report_all_keys(8)
    _ENABLE = b'\x1b[>11u'
    _DISABLE = b'\x1b[<u'

    def __init__(self):
        self._in_fd = sys.stdin.fileno()
        self._out_fd = sys.stdout.fileno()
        self._buf = bytearray()

        # Kitty mode: true press/release tracking
        self._held_keys = set()
        self._kitty_detected = False

        # Fallback mode: time-based sticky keys
        self._key_expiry = {}
        self._hold = KEY_HOLD_SECONDS

    def enable(self):
        """Enable Kitty keyboard protocol and set stdin to non-blocking."""
        # Set stdin fd to non-blocking so os.read() returns immediately
        flags = fcntl.fcntl(self._in_fd, fcntl.F_GETFL)
        fcntl.fcntl(self._in_fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        self._orig_fl = flags

        try:
            os.write(self._out_fd, self._ENABLE)
        except OSError:
            pass

    def disable(self):
        """Disable Kitty keyboard protocol and restore stdin flags."""
        try:
            os.write(self._out_fd, self._DISABLE)
        except OSError:
            pass
        try:
            fcntl.fcntl(self._in_fd, fcntl.F_SETFL, self._orig_fl)
        except (OSError, AttributeError):
            pass

    def poll(self):
        """Read and process all available input bytes. Call at 60Hz from main loop."""
        # Drain all available data from stdin
        while True:
            try:
                chunk = os.read(self._in_fd, 4096)
                if not chunk:
                    break
                self._buf.extend(chunk)
            except (BlockingIOError, OSError):
                break

        self._parse()

    def is_held(self, key):
        """Check if a key is currently held down."""
        if self._kitty_detected:
            return key in self._held_keys
        return self._key_expiry.get(key, 0.0) > time.monotonic()

    # --- Internal event handling ---

    def _on_press(self, key):
        self._held_keys.add(key)
        self._key_expiry[key] = time.monotonic() + self._hold

    def _on_repeat(self, key):
        self._held_keys.add(key)
        self._key_expiry[key] = time.monotonic() + self._hold

    def _on_release(self, key):
        self._held_keys.discard(key)
        self._key_expiry[key] = 0.0
        self._kitty_detected = True

    # --- Parser ---

    def _parse(self):
        while self._buf:
            b = self._buf[0]

            if b == 0x1b:
                if len(self._buf) < 2:
                    break  # incomplete escape, wait for more

                if self._buf[1] == ord('['):
                    # CSI sequence: ESC [
                    consumed = self._parse_csi()
                    if consumed == 0:
                        break  # incomplete
                    self._buf = self._buf[consumed:]

                elif self._buf[1] == ord('O'):
                    # SS3 sequence: ESC O (arrow keys in application mode)
                    consumed = self._parse_ss3()
                    if consumed == 0:
                        break
                    self._buf = self._buf[consumed:]

                else:
                    # Unknown escape, skip the ESC byte
                    self._buf = self._buf[1:]
            else:
                # Plain character (fallback for non-Kitty terminals)
                self._buf = self._buf[1:]
                key = _byte_to_key(b)
                if key:
                    self._on_press(key)

    def _parse_csi(self):
        """Parse CSI sequence. Returns bytes consumed (0 = incomplete)."""
        buf = self._buf
        if len(buf) < 3:
            return 0

        # Scan for final byte (0x40-0x7E)
        i = 2
        while i < len(buf):
            if 0x40 <= buf[i] <= 0x7E:
                break
            i += 1
        else:
            return 0 if (i - 2) < 64 else i  # incomplete or too long

        final = chr(buf[i])
        params = buf[2:i].decode('ascii', errors='replace')
        consumed = i + 1

        if final == 'u':
            self._handle_csi_u(params)
        elif final in 'ABCD':
            self._handle_arrow(final, params)
        elif final == '~':
            pass  # function keys, ignore
        elif final == 'R':
            pass  # cursor position report, ignore
        # else: mouse or other CSI, ignore

        return consumed

    def _parse_ss3(self):
        """Parse SS3 sequence (ESC O <final>). Used for arrow keys in app mode."""
        buf = self._buf
        if len(buf) < 3:
            return 0

        final = chr(buf[2])
        if final in 'ABCD':
            arrow_map = {'A': 'up', 'B': 'down', 'C': 'right', 'D': 'left'}
            self._on_press(arrow_map[final])

        return 3

    def _handle_csi_u(self, params):
        """Handle CSI <keycode>[;<modifiers>[:<event_type>]] u"""
        parts = params.split(';')
        if not parts or not parts[0]:
            return

        try:
            keycode = int(parts[0])
        except ValueError:
            return

        event_type = self._extract_event_type(parts)
        key = _codepoint_to_key(keycode)
        if key is None:
            return

        self._dispatch_event(key, event_type)

    def _handle_arrow(self, final, params):
        """Handle CSI [<params>] A/B/C/D (arrow keys, legacy or Kitty)."""
        arrow_map = {'A': 'up', 'B': 'down', 'C': 'right', 'D': 'left'}
        key = arrow_map[final]

        parts = params.split(';')
        event_type = self._extract_event_type(parts)
        self._dispatch_event(key, event_type)

    @staticmethod
    def _extract_event_type(parts):
        """Extract event type from CSI parameter parts. Default: 1 (press)."""
        if len(parts) > 1:
            sub = parts[1].split(':')
            if len(sub) > 1:
                try:
                    return int(sub[1])
                except ValueError:
                    pass
        return 1

    def _dispatch_event(self, key, event_type):
        if event_type == 1:
            self._on_press(key)
        elif event_type == 2:
            self._on_repeat(key)
        elif event_type == 3:
            self._on_release(key)


def _byte_to_key(b):
    """Map a plain byte to a key name."""
    c = chr(b).lower()
    if c in ('w', 'a', 's', 'd', 'q', 'r'):
        return c
    return None


def _codepoint_to_key(cp):
    """Map a Unicode codepoint to a key name."""
    c = chr(cp).lower()
    if c in ('w', 'a', 's', 'd', 'q', 'r'):
        return c
    return None
