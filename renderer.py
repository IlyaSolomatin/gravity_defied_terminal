"""Braille framebuffer and drawing primitives for terminal rendering."""

import math
import curses
from constants import BRAILLE_MAP, BRAILLE_BASE


class Camera:
    """Tracks the bike with smooth follow and velocity lead."""

    def __init__(self):
        self.x = 0.0
        self.y = 0.0

    def update(self, bike, pixel_w, pixel_h, smooth=0.1, lead_x=0.3, lead_y=0.1):
        mid_x = (bike.rear.x + bike.front.x) / 2
        mid_y = (bike.rear.y + bike.front.y) / 2
        avg_vx = (bike.rear.vx + bike.front.vx) / 2
        avg_vy = (bike.rear.vy + bike.front.vy) / 2

        target_x = mid_x + avg_vx * lead_x
        target_y = mid_y + avg_vy * lead_y

        self.x += (target_x - self.x) * smooth
        self.y += (target_y - self.y) * smooth

    def world_to_screen(self, wx, wy, pixel_w, pixel_h):
        """Convert world coords (y-up) to screen pixel coords (y-down)."""
        sx = (wx - self.x) + pixel_w / 2
        sy = pixel_h / 2 - (wy - self.y)
        return sx, sy


class BrailleFramebuffer:
    """Pixel buffer that renders to Unicode Braille characters."""

    def __init__(self, term_cols, term_rows):
        self.term_cols = term_cols
        self.term_rows = term_rows - 1  # reserve 1 row for HUD
        self.pixel_w = term_cols * 2
        self.pixel_h = self.term_rows * 4
        self.buffer = bytearray(self.pixel_w * self.pixel_h)

    def clear(self):
        self.buffer = bytearray(self.pixel_w * self.pixel_h)

    def set_pixel(self, x, y):
        ix = int(round(x))
        iy = int(round(y))
        if 0 <= ix < self.pixel_w and 0 <= iy < self.pixel_h:
            self.buffer[iy * self.pixel_w + ix] = 1

    def render_to_curses(self, stdscr):
        pw = self.pixel_w
        buf = self.buffer
        for row in range(self.term_rows):
            chars = []
            base_y = row * 4
            for col in range(self.term_cols):
                base_x = col * 2
                code = 0
                for (dx, dy), bit in BRAILLE_MAP.items():
                    if buf[(base_y + dy) * pw + base_x + dx]:
                        code |= (1 << bit)
                chars.append(chr(BRAILLE_BASE + code))
            line = ''.join(chars)
            try:
                stdscr.addstr(row, 0, line)
            except curses.error:
                pass


# --- Drawing primitives ---

def draw_line(fb, x0, y0, x1, y1):
    """Draw a line using parametric stepping (oversampled for clean Braille)."""
    dx = x1 - x0
    dy = y1 - y0
    dist = max(abs(dx), abs(dy), 1)
    steps = int(dist * 2)
    if steps == 0:
        fb.set_pixel(x0, y0)
        return
    for i in range(steps + 1):
        t = i / steps
        fb.set_pixel(x0 + t * dx, y0 + t * dy)


def draw_circle(fb, cx, cy, r):
    """Draw circle outline."""
    circumference = max(int(2 * math.pi * r * 2), 16)
    for i in range(circumference):
        angle = 2 * math.pi * i / circumference
        fb.set_pixel(cx + r * math.cos(angle), cy + r * math.sin(angle))


def draw_filled_circle(fb, cx, cy, r):
    """Draw filled circle."""
    ri = int(r) + 1
    r_sq = r * r
    for dy in range(-ri, ri + 1):
        dx_max = math.sqrt(max(r_sq - dy * dy, 0))
        for dx in range(int(-dx_max), int(dx_max) + 1):
            fb.set_pixel(cx + dx, cy + dy)


def draw_terrain(fb, level, camera, pixel_w, pixel_h):
    """Draw terrain as wireframe lines — just the surface polyline."""
    pts = level.terrain_points
    for i in range(len(pts) - 1):
        wx0, wy0 = pts[i]
        wx1, wy1 = pts[i + 1]

        sx0, sy0 = camera.world_to_screen(wx0, wy0, pixel_w, pixel_h)
        sx1, sy1 = camera.world_to_screen(wx1, wy1, pixel_w, pixel_h)

        # Cull segments completely off-screen
        if max(sx0, sx1) < 0 or min(sx0, sx1) > pixel_w:
            continue
        if min(sy0, sy1) > pixel_h:
            continue

        draw_line(fb, sx0, sy0, sx1, sy1)


def draw_bike(fb, bike, camera, pixel_w, pixel_h):
    """Draw bike: wheels, frame, and stick-figure rider."""
    # Wheel positions in screen space
    rsx, rsy = camera.world_to_screen(bike.rear.x, bike.rear.y, pixel_w, pixel_h)
    fsx, fsy = camera.world_to_screen(bike.front.x, bike.front.y, pixel_w, pixel_h)

    # Draw wheels
    draw_circle(fb, rsx, rsy, bike.rear.radius)
    draw_circle(fb, fsx, fsy, bike.front.radius)

    # Frame angle (in screen space, y is flipped)
    angle = bike.frame_angle
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)

    # Perpendicular direction in world (pointing "up" from saddle)
    perp_wx = -sin_a
    perp_wy = cos_a

    # Frame direction in world
    dir_wx = cos_a
    dir_wy = sin_a

    mid_wx = (bike.rear.x + bike.front.x) / 2
    mid_wy = (bike.rear.y + bike.front.y) / 2

    # Frame line (slightly above wheel axis)
    frame_offset = 3.0
    f0_wx = bike.rear.x + perp_wx * frame_offset
    f0_wy = bike.rear.y + perp_wy * frame_offset
    f1_wx = bike.front.x + perp_wx * frame_offset
    f1_wy = bike.front.y + perp_wy * frame_offset
    f0sx, f0sy = camera.world_to_screen(f0_wx, f0_wy, pixel_w, pixel_h)
    f1sx, f1sy = camera.world_to_screen(f1_wx, f1_wy, pixel_w, pixel_h)
    draw_line(fb, f0sx, f0sy, f1sx, f1sy)

    # Rider stick figure
    rider = bike.compute_rider()
    parts = [
        ('seat', 'shoulder'),
        ('shoulder', 'head_base'),
        ('shoulder', 'handlebar'),
        ('seat', 'foot_peg'),
    ]
    for start_name, end_name in parts:
        sx, sy = camera.world_to_screen(*rider[start_name], pixel_w, pixel_h)
        ex, ey = camera.world_to_screen(*rider[end_name], pixel_w, pixel_h)
        draw_line(fb, sx, sy, ex, ey)

    # Head
    hx, hy = camera.world_to_screen(*rider['head'], pixel_w, pixel_h)
    draw_filled_circle(fb, hx, hy, 2.0)


def draw_markers(fb, level, camera, pixel_w, pixel_h):
    """Draw start and finish line markers."""
    for x_world, label in [(level.start_x, "S"), (level.finish_x, "F")]:
        h = level.terrain_height_at(x_world)
        if h is None:
            h = 0
        # Vertical dashed line from terrain upward
        sx, sy_base = camera.world_to_screen(x_world, h, pixel_w, pixel_h)
        for i in range(0, 40, 2):  # dashed
            fb.set_pixel(sx, sy_base - i)
            fb.set_pixel(sx + 1, sy_base - i)
