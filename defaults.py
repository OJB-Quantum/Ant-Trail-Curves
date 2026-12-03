# SPDX-License-Identifier: GPL-3.0-or-later
"""This script defines the default settings and saved trail identifiers."""


MAX_SPLINES_PER_OBJECT = 256
MAX_GENERATED_PATH_POINTS = 300000
SPLINE_COUNT_KEY = "ant_trail_spline_count"
BATCH_TEXT_NAME = "Ant Trail | Batch Report"
DEFAULT_PRESET = "STRAIGHT"
ADDON_VERSION_TEXT = "1.0.1"
PULSE_COLOR = (0.015, 0.25, 1.0, 1.0)
PULSE_STRENGTH = 50.0
ALT_PULSE_COLOR = (1.0, 0.055, 0.012, 1.0)
ALT_PULSE_STRENGTH = 50.0
TUBE_COLOR = (0.012, 0.024, 0.06, 1.0)
TUBE_STRENGTH = 0.6
MAX_PULSES = 5000
MIN_LENGTH = 1.0e-6
GROUP_NAME = "Ant Trail Curves | Geometry"
GROUP_TAG = "ant_trail_schema"
GROUP_SCHEMA = 3
SUPPORTED_GROUP_TAGS = (1, 2, GROUP_SCHEMA)
GRAPH_REVISION_KEY = "ant_trail_graph_revision"
GRAPH_REVISION = "corner_follow_1"
MATERIAL_INPUTS = (
    "Tube Material", "Pulse Material", "Alternate Pulse Material", "Surface Material"
)
REPAIR_TEXT_NAME = "Ant Trail | Repair Report"
BACKUP_KEY = "ant_trail_original_settings"
GLOW_TAG = "ant_trail_glow"
ERROR_TEXT_NAME = "Ant Trail | Last Error"
FOG_GLOW_DEFAULTS = {"Threshold": 1.0, "Strength": 1.0, "Size": 0.5}
EMITTER_GROUP_NODE = "Ant Trail Source"
MASK_ATTRIBUTE = "ant_trail_mask"
ALT_MASK_ATTRIBUTE = "ant_trail_alt_mask"
BACKGROUND_ATTRIBUTE = "ant_trail_background"
GENERATED_PRESET_KEY = "ant_trail_generated_preset"
DEFAULTS = {
    "Fit Spacing": True, "Pulse Count": 32, "Target Spacing": 0.45,
    "Animate": True, "Reverse": False, "Use Loop Period": False,
    "Frames per Lap": 240, "Speed": 0.9, "Phase": 0.0,
    "Show Tube": True, "Tube Radius": 0.025, "Show Pulses": True,
    "Pulse Shape": 0, "Pulse Radius": 0.065, "Pulse Length": 0.25,
    "Pulse Stretch": 1.0, "Width Scale": 1.0, "Height Scale": 1.0,
    "Arrow Shaft Factor": 1.0, "Arrow Head Factor": 0.45,
    "Arrow Joint Overlap": 0.04, "Arrow Reverse": False,
    "Arrow Alternate": False, "Alternate Ant Colors": False,
    "Bend Ants": False, "Surface Mode": False,
    "Blur Surface Edges": True, "Blur Iterations": 15,
    "Surface Width": 0.09, "Surface Angle": 0.0, "Wrap Surface": False,
    "Surface Samples": 2048, "Fillet Corners": False,
    "Fillet Radius": 0.15, "Fillet Subdivisions": 16,
    "Curve Resolution": 64,
    "Tube Sides": 48, "Pulse Detail": 3, "Realize Instances": False,
}
PRESET_DEFAULTS = {
    "length": 8.0, "width": 8.0, "height": 4.0, "radius": 3.0,
    "inner_ratio": 0.4, "turns": 6, "coil_radius": 0.45,
    "waves": 3, "amplitude": 0.4, "samples_per_turn": 32,
    "star_points": 5, "fillet": False, "fillet_radius": 0.15,
    "fillet_subdivisions": 16,
    "multi_lines": False, "multi_line_count": 3,
    "multi_line_spacing": 0.0, "multi_line_vertical_spacing": 0.0,
    "fractal_size": 8.0, "hilbert_iterations": 4,
    "hilbert_3d_iterations": 3, "fibonacci_iterations": 10,
    "lorenz_sigma": 10.0, "lorenz_rho": 28.0,
    "lorenz_beta": 8.0 / 3.0, "lorenz_dt": 0.005,
    "lorenz_steps": 4000, "lorenz_warmup": 1000,
    "lorenz_stride": 2, "lorenz_size": 8.0,
    "lorenz_x0": 0.1, "lorenz_y0": 0.0, "lorenz_z0": 0.0,
    "mobius_width": 1.75, "mobius_lines": 7, "mobius_samples": 96,
    "mobius_half_twists": 1,
}

ARROW_DIRECTION_ITEMS = (
    ("FORWARD", "Forward", "Arrow head follows the ant travel direction", 0),
    ("REVERSE", "Reverse", "Arrow head faces opposite the ant travel direction", 1),
    (
        "ALTERNATING",
        "Alternating",
        "Successive arrows alternate between forward and reverse headings",
        2,
    ),
)

SHAPE_ITEMS = (
    ("CYLINDER", "Cylinder", "Cylinder with its axis along travel", 0),
    ("ARROW", "3D Arrow", "Cone head and cylindrical shaft, facing travel", 1),
    (
        "SPHERE",
        "Sphere / Ellipsoid",
        "Set length to twice the radius for a sphere",
        2,
    ),
    (
        "BOX",
        "Cube / Block",
        "Adjust length, width, and height independently",
        3,
    ),
    ("CONE", "Cone", "Cone tip faces the travel direction", 4),
    ("ICO", "Icosahedron", "Faceted 20-face solid", 5),
    (
        "STAR5",
        "5-Point Star",
        "Extruded five-point star, one point forward",
        6,
    ),
    (
        "STAR4",
        "4-Point Star",
        "Extruded four-point star, one point forward",
        7,
    ),
    ("DISC", "Disc", "Thin circular coin, its plane along the path", 8),
)
PRESET_ITEMS = (
    ("STRAIGHT", "Straight Open Bezier", "Editable straight two-point Bezier"),
    (
        "STRAIGHT_PATH",
        "Straight Open Path Curve",
        "Straight open NURBS path with evenly spaced control points",
    ),
    ("CIRCLE", "Round Loop", "Planar circular loop"),
    ("SQUARE", "Square Loop", "Four equal sides with optional fillets"),
    ("RECTANGLE", "Rectangle Loop", "Independent width and height"),
    (
        "TRIANGLE",
        "Triangle Loop",
        "Equilateral triangle with optional fillets",
    ),
    ("STAR", "Star Loop", "Alternating outer and inner radii"),
    (
        "SPIRAL_LOOP",
        "Spiral Loop",
        "Planar spiral with an elevated return arc",
    ),
    ("SPIRAL_OPEN", "Spiral Open Curve", "Planar Archimedean spiral"),
    (
        "CIRCULAR_SPRING_LOOP",
        "Circular Spring Loop",
        "Toroidal circular helix",
    ),
    (
        "CIRCULAR_SPRING_OPEN",
        "Circular Spring Open Curve",
        "Circular helix along X",
    ),
    (
        "MOBIUS_LOOP",
        "Möbius Multi-Line Loop",
        "Open longitudinal Möbius line family with selectable 180-degree rotations",
    ),
    (
        "HILBERT_OPEN",
        "Hilbert Open Curve",
        "Planar Hilbert space-filling curve with selectable iteration order",
    ),
    (
        "HILBERT_3D_OPEN",
        "3D Hilbert Open Curve",
        "Spatial Hilbert curve with selectable iteration order",
    ),
    (
        "FIBONACCI_WORD_OPEN",
        "Fibonacci Word Fractal Open Curve",
        "Planar Fibonacci word curve using the odd-even drawing rule",
    ),
    (
        "LORENZ_OPEN",
        "Lorenz Attractor Open Curve",
        "Open trajectory of the Lorenz equations with adjustable parameters",
    ),
    (
        "SQUARE_SPRING_OPEN",
        "Square Spring Open Curve",
        "Square-section helix along X",
    ),
    (
        "SINUSOID_OPEN",
        "Sinusoidal Open Curve",
        "Sinusoidal displacement along X",
    ),
    (
        "SINUSOID_LOOP",
        "Sinusoidal Loop",
        "Closed circle with sinusoidal radial displacement",
    ),
)
