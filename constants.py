"""All tunable constants for Gravity Defied terminal edition."""

import math

# --- Physics (world units = Braille pixels) ---
GRAVITY = 150.0           # px/s^2 downward
ENGINE_ACCEL = 550.0      # px/s^2 along frame direction (rear wheel)
BRAKE_FRICTION = 0.15     # tangential velocity damping fraction per substep when braking
ROLLING_FRICTION = 0.003  # tangential velocity damping fraction per substep when rolling
LEAN_STRENGTH = 550.0     # perpendicular force magnitude for lean
BOUNCE = 0.05             # coefficient of restitution
AIR_RESISTANCE = 0.0005   # velocity^2 damping coefficient
MAX_SPEED = 300.0         # soft speed cap (px/s)

# --- Bike dimensions ---
WHEEL_RADIUS = 6.0
WHEELBASE = 20.0
RIDER_TORSO_LEN = 10.0
RIDER_HEAD_RADIUS = 2.5

# --- Timestep ---
PHYSICS_FPS = 60
PHYSICS_DT = 1.0 / PHYSICS_FPS
PHYSICS_SUBSTEPS = 4
SUB_DT = PHYSICS_DT / PHYSICS_SUBSTEPS

# --- Crash thresholds ---
MAX_LEAN_ANGLE = 2.1      # radians (~120 degrees from horizontal)
DEATH_Y = -500.0          # world y below which = death

# --- Input ---
KEY_HOLD_SECONDS = 0.3    # how long a key stays "held" after last event (covers macOS repeat delay)

# --- Rendering ---
TARGET_FPS = 30
TERRAIN_FILL_DEPTH = 8    # pixels below terrain surface to fill
CAMERA_SMOOTH = 0.1       # lerp factor for camera tracking
CAMERA_LEAD_X = 0.3       # seconds of velocity look-ahead (x)
CAMERA_LEAD_Y = 0.1       # seconds of velocity look-ahead (y)

# --- Braille dot mapping: (col_offset, row_offset) -> bit position ---
BRAILLE_MAP = {
    (0, 0): 0,
    (1, 0): 3,
    (0, 1): 1,
    (1, 1): 4,
    (0, 2): 2,
    (1, 2): 5,
    (0, 3): 6,
    (1, 3): 7,
}
BRAILLE_BASE = 0x2800
