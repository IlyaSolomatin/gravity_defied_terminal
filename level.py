"""Level data structure, terrain queries, and test level definition."""

import bisect
from constants import WHEEL_RADIUS, WHEELBASE


class Level:
    """A level defined by a terrain polyline."""

    def __init__(self, name, terrain_points, start_x, finish_x):
        self.name = name
        self.terrain_points = terrain_points  # list of (x, y), y-up, sorted by x
        self.start_x = start_x
        self.finish_x = finish_x

        # Pre-process segments: (ax, ay, bx, by)
        self.segments = []
        for i in range(len(terrain_points) - 1):
            ax, ay = terrain_points[i]
            bx, by = terrain_points[i + 1]
            self.segments.append((ax, ay, bx, by))

        # X-sorted starts for fast spatial lookup
        self._seg_x_starts = [s[0] for s in self.segments]
        self._seg_x_ends = [s[2] for s in self.segments]

    def terrain_height_at(self, x):
        """Interpolate terrain y at a given world x. Returns None if off-terrain."""
        pts = self.terrain_points
        if x < pts[0][0] or x > pts[-1][0]:
            return None
        # Binary search for the segment
        idx = bisect.bisect_right(self._seg_x_starts, x) - 1
        if idx < 0:
            idx = 0
        if idx >= len(self.segments):
            idx = len(self.segments) - 1

        ax, ay, bx, by = self.segments[idx]
        if bx == ax:
            return ay
        t = (x - ax) / (bx - ax)
        t = max(0.0, min(1.0, t))
        return ay + t * (by - ay)

    def point_below_terrain(self, x, y):
        """Check if a point is below (inside) the terrain surface."""
        h = self.terrain_height_at(x)
        if h is None:
            return False
        return y < h

    def nearby_segments(self, x, margin=20.0):
        """Return segments whose x-range overlaps [x - margin, x + margin]."""
        lo = x - margin
        hi = x + margin
        result = []
        # Find starting index
        start = bisect.bisect_right(self._seg_x_ends, lo) - 1
        start = max(0, start)
        for i in range(start, len(self.segments)):
            ax, ay, bx, by = self.segments[i]
            if ax > hi:
                break
            if bx >= lo:
                result.append(self.segments[i])
        return result

    def get_start_positions(self):
        """Return (rear_x, rear_y, front_x, front_y) for bike spawn."""
        rx = self.start_x
        fx = self.start_x + WHEELBASE
        ry = self.terrain_height_at(rx)
        fy = self.terrain_height_at(fx)
        if ry is None:
            ry = 0.0
        if fy is None:
            fy = 0.0
        return rx, ry + WHEEL_RADIUS, fx, fy + WHEEL_RADIUS


def load_test_level():
    """Create the test level."""
    return Level(
        name="Test Track",
        terrain_points=[
            # Section 1: Flat start
            (0, 0), (100, 0),
            # Section 2: Gentle uphill
            (200, 30),
            # Section 3: Hilltop plateau
            (260, 30),
            # Section 4: Gap
            (262, 25), (270, -50), (290, -50), (298, 15), (300, 20),
            # Section 5: Landing and downhill
            (380, 0), (450, -10),
            # Section 6: Bumpy section
            (475, -2), (500, -18), (525, -2), (550, -18), (575, -2), (600, -10),
            # Section 7: Flat to finish
            (750, -10),
        ],
        start_x=40,
        finish_x=700,
    )
