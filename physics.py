"""Bike model and physics simulation for Gravity Defied."""

import math
from constants import (
    GRAVITY, ENGINE_ACCEL, BRAKE_FRICTION, ROLLING_FRICTION,
    LEAN_STRENGTH, BOUNCE, AIR_RESISTANCE, MAX_SPEED,
    WHEEL_RADIUS, WHEELBASE, RIDER_HEAD_RADIUS,
    PHYSICS_SUBSTEPS, SUB_DT, DEATH_Y,
)


class Wheel:
    """A single wheel: point mass with position, velocity, and radius."""
    __slots__ = ('x', 'y', 'vx', 'vy', 'radius')

    def __init__(self, x, y, radius=WHEEL_RADIUS):
        self.x = x
        self.y = y
        self.vx = 0.0
        self.vy = 0.0
        self.radius = radius


class Bike:
    """Two-wheel bike with rigid distance constraint."""

    def __init__(self, rear_x, rear_y, front_x, front_y):
        self.rear = Wheel(rear_x, rear_y)
        self.front = Wheel(front_x, front_y)
        self.throttle = False
        self.braking = False
        self.lean_input = 0.0  # -1 = lean back, +1 = lean forward
        self.crashed = False
        self.finished = False

    @property
    def frame_angle(self):
        """Angle of the frame from rear to front wheel (radians, world coords)."""
        return math.atan2(
            self.front.y - self.rear.y,
            self.front.x - self.rear.x
        )

    @property
    def speed(self):
        """Average speed of the bike in px/s."""
        vx = (self.rear.vx + self.front.vx) / 2
        vy = (self.rear.vy + self.front.vy) / 2
        return math.sqrt(vx * vx + vy * vy)

    def compute_rider(self):
        """Compute rider stick-figure positions in world coords."""
        angle = self.frame_angle
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)

        # Perpendicular to frame (points "up" from saddle in world)
        perp_x = -sin_a
        perp_y = cos_a

        mid_x = (self.rear.x + self.front.x) / 2
        mid_y = (self.rear.y + self.front.y) / 2

        # Seat: slightly behind center, on frame
        seat_x = mid_x - cos_a * 2
        seat_y = mid_y - sin_a * 2

        # Shoulder: up from seat
        shoulder_x = seat_x + perp_x * 7
        shoulder_y = seat_y + perp_y * 7

        # Head center: above shoulder
        head_x = shoulder_x + perp_x * 3.5
        head_y = shoulder_y + perp_y * 3.5

        # Head base (neck): between shoulder and head
        head_base_x = shoulder_x + perp_x * 1
        head_base_y = shoulder_y + perp_y * 1

        # Handlebar: near front wheel, above axis
        hbar_x = self.front.x + perp_x * 5
        hbar_y = self.front.y + perp_y * 5

        # Foot peg: near rear wheel, slightly up
        peg_x = self.rear.x + cos_a * 3 + perp_x * 2
        peg_y = self.rear.y + sin_a * 3 + perp_y * 2

        return {
            'seat': (seat_x, seat_y),
            'shoulder': (shoulder_x, shoulder_y),
            'head': (head_x, head_y),
            'head_base': (head_base_x, head_base_y),
            'handlebar': (hbar_x, hbar_y),
            'foot_peg': (peg_x, peg_y),
        }

    def step(self, level, dt):
        """Advance physics by dt using substeps."""
        if self.crashed or self.finished:
            return

        for _ in range(PHYSICS_SUBSTEPS):
            self._substep(level)

    def _substep(self, level):
        """One physics substep."""
        dt = SUB_DT
        rear = self.rear
        front = self.front

        # --- Frame direction ---
        dx = front.x - rear.x
        dy = front.y - rear.y
        frame_len = math.sqrt(dx * dx + dy * dy)
        if frame_len < 0.001:
            return
        dir_x = dx / frame_len
        dir_y = dy / frame_len
        perp_x = -dir_y
        perp_y = dir_x

        # --- Gravity ---
        rear.vy -= GRAVITY * dt
        front.vy -= GRAVITY * dt

        # --- Engine force (rear wheel, along frame direction) ---
        if self.throttle:
            rear.vx += dir_x * ENGINE_ACCEL * dt
            rear.vy += dir_y * ENGINE_ACCEL * dt

        # --- Lean torque (perpendicular force pair) ---
        # lean_input=-1 (back): front goes up, rear goes down (wheelie)
        # lean_input=+1 (forward): front goes down, rear goes up (stoppie)
        if self.lean_input != 0.0:
            force = self.lean_input * LEAN_STRENGTH * dt
            front.vx -= perp_x * force * 0.5
            front.vy -= perp_y * force * 0.5
            rear.vx += perp_x * force * 0.5
            rear.vy += perp_y * force * 0.5

        # --- Air resistance ---
        for w in (rear, front):
            speed_sq = w.vx * w.vx + w.vy * w.vy
            if speed_sq > 0.01:
                speed = math.sqrt(speed_sq)
                drag = AIR_RESISTANCE * speed_sq
                w.vx -= (w.vx / speed) * drag * dt
                w.vy -= (w.vy / speed) * drag * dt

        # --- Integrate positions ---
        rear.x += rear.vx * dt
        rear.y += rear.vy * dt
        front.x += front.vx * dt
        front.y += front.vy * dt

        # --- Rigid wheelbase constraint (Jakobsen) ---
        self._enforce_constraint()

        # --- Terrain collision ---
        segments = level.nearby_segments(
            (rear.x + front.x) / 2, margin=WHEELBASE + WHEEL_RADIUS + 10
        )
        for w in (rear, front):
            self._collide_wheel(w, segments, dt)

    def _enforce_constraint(self):
        """Enforce rigid distance between wheels."""
        rear = self.rear
        front = self.front

        dx = front.x - rear.x
        dy = front.y - rear.y
        dist = math.sqrt(dx * dx + dy * dy)
        if dist < 0.001:
            return

        # Position correction
        correction = (dist - WHEELBASE) / dist * 0.5
        rear.x += dx * correction
        rear.y += dy * correction
        front.x -= dx * correction
        front.y -= dy * correction

        # Velocity projection to remove constraint-axis drift
        nx = dx / dist
        ny = dy / dist
        rel_vn = (front.vx - rear.vx) * nx + (front.vy - rear.vy) * ny
        rear.vx += nx * rel_vn * 0.5
        rear.vy += ny * rel_vn * 0.5
        front.vx -= nx * rel_vn * 0.5
        front.vy -= ny * rel_vn * 0.5

    def _collide_wheel(self, wheel, segments, dt):
        """Collide a wheel against terrain segments."""
        for seg in segments:
            ax, ay, bx, by = seg
            dist, nx, ny = _circle_segment_collision(
                wheel.x, wheel.y, wheel.radius, ax, ay, bx, by
            )
            if dist is None:
                continue

            penetration = wheel.radius - dist
            if penetration <= 0:
                continue

            # Push wheel out along normal
            wheel.x += nx * penetration
            wheel.y += ny * penetration

            # Velocity response
            v_normal = wheel.vx * nx + wheel.vy * ny
            if v_normal < 0:  # moving into surface
                wheel.vx -= nx * v_normal * (1 + BOUNCE)
                wheel.vy -= ny * v_normal * (1 + BOUNCE)

            # Friction along tangent
            tx = -ny
            ty = nx
            v_tangent = wheel.vx * tx + wheel.vy * ty
            friction = BRAKE_FRICTION if self.braking else ROLLING_FRICTION
            wheel.vx -= tx * v_tangent * friction
            wheel.vy -= ty * v_tangent * friction

    def check_crash(self, level):
        """Check crash conditions. Returns True if crashed.

        Matches original game: only crashes when rider body touches terrain,
        not from rotation angle alone. You can do full flips if you land clean.
        """
        # Both wheels fallen below death threshold
        if self.rear.y < DEATH_Y and self.front.y < DEATH_Y:
            return True

        # Rider body parts touching terrain
        rider = self.compute_rider()
        for part in ('head', 'shoulder', 'seat'):
            px, py = rider[part]
            if level.point_below_terrain(px, py):
                return True

        return False

    def check_finish(self, level):
        """Check if bike has reached the finish line."""
        mid_x = (self.rear.x + self.front.x) / 2
        return mid_x >= level.finish_x


def _circle_segment_collision(cx, cy, radius, ax, ay, bx, by):
    """Find distance from circle center to line segment, plus outward normal.

    Returns (distance, normal_x, normal_y) or (None, None, None) if too far.
    """
    # Vector from a to b
    abx = bx - ax
    aby = by - ay
    # Vector from a to circle center
    acx = cx - ax
    acy = cy - ay

    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 0.0001:
        # Degenerate segment
        dx = cx - ax
        dy = cy - ay
        dist = math.sqrt(dx * dx + dy * dy)
        if dist < 0.0001:
            return None, None, None
        return dist, dx / dist, dy / dist

    # Project circle center onto segment line
    t = (acx * abx + acy * aby) / ab_len_sq
    t = max(0.0, min(1.0, t))

    # Closest point on segment
    closest_x = ax + t * abx
    closest_y = ay + t * aby

    # Distance and normal
    dx = cx - closest_x
    dy = cy - closest_y
    dist = math.sqrt(dx * dx + dy * dy)

    if dist < 0.0001:
        # Circle center exactly on segment — use segment normal
        seg_len = math.sqrt(ab_len_sq)
        # Normal pointing "up" (perpendicular, left-hand side of segment direction)
        nx = -aby / seg_len
        ny = abx / seg_len
        return 0.0, nx, ny

    return dist, dx / dist, dy / dist
