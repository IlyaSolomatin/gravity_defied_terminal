"""Game loop, input handling, state machine, and HUD.

Architecture:
- Main thread: input polling (raw fd, no curses) + physics at 60Hz
- Render thread: draws to terminal via curses asynchronously
Input never waits for rendering, so every key event is captured.
"""

import time
import curses
import threading
from enum import Enum

from constants import TARGET_FPS, PHYSICS_DT, CAMERA_SMOOTH, CAMERA_LEAD_X, CAMERA_LEAD_Y
from level import load_test_level
from physics import Bike
from renderer import (
    BrailleFramebuffer, Camera,
    draw_terrain, draw_bike, draw_markers,
)


class GameState(Enum):
    PLAYING = 'playing'
    CRASHED = 'crashed'
    FINISHED = 'finished'


class Game:
    """Main game controller."""

    def __init__(self, stdscr, input_handler):
        self.stdscr = stdscr
        self.input_handler = input_handler
        curses.curs_set(0)
        stdscr.nodelay(True)

        self.level = load_test_level()
        self._init_bike()
        self.camera = Camera()
        self.state = GameState.PLAYING
        self.timer = 0.0

        rows, cols = stdscr.getmaxyx()
        self.fb = BrailleFramebuffer(cols, rows)

        # Lock for curses output (render thread)
        self._curses_lock = threading.Lock()
        self._running = True

        # Initialize camera to bike position
        self.camera.x = (self.bike.rear.x + self.bike.front.x) / 2
        self.camera.y = (self.bike.rear.y + self.bike.front.y) / 2

    def _init_bike(self):
        rx, ry, fx, fy = self.level.get_start_positions()
        self.bike = Bike(rx, ry, fx, fy)

    def restart(self):
        self._init_bike()
        self.state = GameState.PLAYING
        self.timer = 0.0

    def run(self):
        """Main loop: input + physics at 60Hz. Rendering in separate thread."""
        render_thread = threading.Thread(target=self._render_loop, daemon=True)
        render_thread.start()

        try:
            while self._running:
                tick_start = time.monotonic()

                # --- Input (reads raw fd, no curses involved) ---
                self.input_handler.poll()

                if self.input_handler.is_held('q'):
                    break

                if self.input_handler.is_held('r'):
                    if self.state != GameState.PLAYING:
                        self.restart()

                # --- Controls ---
                if self.state == GameState.PLAYING:
                    inp = self.input_handler
                    self.bike.throttle = inp.is_held('w') or inp.is_held('up')
                    self.bike.braking = inp.is_held('s') or inp.is_held('down')
                    self.bike.lean_input = 0.0
                    if inp.is_held('a') or inp.is_held('left'):
                        self.bike.lean_input = -1.0
                    if inp.is_held('d') or inp.is_held('right'):
                        self.bike.lean_input = 1.0

                    # --- Physics ---
                    self.bike.step(self.level, PHYSICS_DT)
                    self.timer += PHYSICS_DT
                    self._check_state()

                # --- Camera ---
                self.camera.update(
                    self.bike, self.fb.pixel_w, self.fb.pixel_h,
                    smooth=CAMERA_SMOOTH, lead_x=CAMERA_LEAD_X, lead_y=CAMERA_LEAD_Y,
                )

                # --- Resize check ---
                with self._curses_lock:
                    rows, cols = self.stdscr.getmaxyx()
                    if cols != self.fb.term_cols or rows - 1 != self.fb.term_rows:
                        self.fb = BrailleFramebuffer(cols, rows)

                # --- Sleep for remainder of 1/60s tick ---
                elapsed = time.monotonic() - tick_start
                sleep_time = PHYSICS_DT - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
        finally:
            self._running = False
            render_thread.join(timeout=1.0)

    def _check_state(self):
        if self.bike.check_finish(self.level):
            self.state = GameState.FINISHED
            self.bike.finished = True
        elif self.bike.check_crash(self.level):
            self.state = GameState.CRASHED
            self.bike.crashed = True

    # --- Render thread ---

    def _render_loop(self):
        """Runs in separate thread, draws to terminal at TARGET_FPS."""
        frame_duration = 1.0 / TARGET_FPS
        while self._running:
            frame_start = time.monotonic()

            self._render()

            elapsed = time.monotonic() - frame_start
            sleep_time = frame_duration - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _render(self):
        self.fb.clear()
        pw = self.fb.pixel_w
        ph = self.fb.pixel_h

        # Build framebuffer (reads game state, no lock needed)
        draw_terrain(self.fb, self.level, self.camera, pw, ph)
        draw_markers(self.fb, self.level, self.camera, pw, ph)
        draw_bike(self.fb, self.bike, self.camera, pw, ph)

        # Write to terminal (needs lock)
        with self._curses_lock:
            self.stdscr.erase()
            self.fb.render_to_curses(self.stdscr)

            hud_row = self.fb.term_rows
            speed = self.bike.speed
            mins = int(self.timer) // 60
            secs = self.timer - mins * 60

            hud_left = f" Speed: {speed:.0f}  Time: {mins}:{secs:05.2f}"
            hud_right = " [Arrows/WASD] Move  [R] Restart  [Q] Quit"

            if self.state == GameState.CRASHED:
                hud_mid = "  ** CRASHED! **  Press R to restart"
            elif self.state == GameState.FINISHED:
                hud_mid = f"  ** FINISHED! {mins}:{secs:05.2f} **  Press R to restart"
            else:
                hud_mid = ""

            cols = self.fb.term_cols
            hud = hud_left + hud_mid
            if len(hud) < cols - len(hud_right):
                hud = hud + " " * (cols - len(hud) - len(hud_right)) + hud_right
            hud = hud[:cols - 1]

            try:
                self.stdscr.addstr(hud_row, 0, hud, curses.A_REVERSE)
            except curses.error:
                pass

            self.stdscr.refresh()
