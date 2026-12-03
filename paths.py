# SPDX-License-Identifier: GPL-3.0-or-later
"""This script generates editable paths and updates preset-controlled curves."""

import math
from typing import Any

import bpy

from .defaults import (
    DEFAULTS,
    GENERATED_PRESET_KEY,
    MAX_GENERATED_PATH_POINTS,
    MAX_SPLINES_PER_OBJECT,
    PRESET_DEFAULTS,
    PRESET_ITEMS,
)
from .common import log_error
from .trail import (
    attach_trail,
    find_modifier,
    set_value,
)


LIVE_PRESET_UPDATE_GUARD = False


def lorenz_derivative(state: tuple[float, float, float], sigma: float,
                      rho: float, beta: float) -> tuple[float, float, float]:
    x, y, z = state
    return sigma * (y - x), x * (rho - z) - y, x * y - beta * z


def lorenz_rk4_step(state: tuple[float, float, float], dt: float,
                    sigma: float, rho: float,
                    beta: float) -> tuple[float, float, float]:
    k1 = lorenz_derivative(state, sigma, rho, beta)
    k2 = lorenz_derivative(
        tuple(a + 0.5 * dt * b for a, b in zip(state, k1)), sigma, rho, beta
    )
    k3 = lorenz_derivative(
        tuple(a + 0.5 * dt * b for a, b in zip(state, k2)), sigma, rho, beta
    )
    k4 = lorenz_derivative(
        tuple(a + dt * b for a, b in zip(state, k3)), sigma, rho, beta
    )
    return tuple(a + dt * (b + 2.0 * c + 2.0 * d + e) / 6.0
                 for a, b, c, d, e in zip(state, k1, k2, k3, k4))


def lorenz_points(values: dict) -> list[tuple[float, float, float]]:
    p = {**PRESET_DEFAULTS, **values}
    bounds = {
        "lorenz_sigma": (0.01, 100.0), "lorenz_rho": (0.01, 200.0),
        "lorenz_beta": (0.01, 30.0), "lorenz_dt": (0.00001, 0.02),
        "lorenz_size": (0.001, 10000.0),
        "lorenz_x0": (-100.0, 100.0), "lorenz_y0": (-100.0, 100.0),
        "lorenz_z0": (-100.0, 100.0),
    }
    for key, (lower, upper) in bounds.items():
        value = float(p[key])
        if not math.isfinite(value) or not lower <= value <= upper:
            raise ValueError(f"{key} must be finite and in [{lower}, {upper}].")
        p[key] = value
    for key, lower, upper in (("lorenz_steps", 100, 100000),
                              ("lorenz_warmup", 0, 20000),
                              ("lorenz_stride", 1, 50)):
        value = float(p[key])
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError(f"{key} requires an integer.")
        if not lower <= value <= upper:
            raise ValueError(f"{key} must be in [{lower}, {upper}].")
        p[key] = int(value)
    retained_count = 1 + (p["lorenz_steps"] + p["lorenz_stride"] - 1) // p["lorenz_stride"]
    if retained_count > 20000:
        raise ValueError("Increase Keep Every N Steps to limit the path to 20000 points.")
    state = (p["lorenz_x0"], p["lorenz_y0"], p["lorenz_z0"])
    result = []
    total = p["lorenz_warmup"] + p["lorenz_steps"]
    for step in range(total + 1):
        if step >= p["lorenz_warmup"]:
            index = step - p["lorenz_warmup"]
            if index % p["lorenz_stride"] == 0 or step == total:
                result.append(state)
        if step == total:
            break
        state = lorenz_rk4_step(
            state, p["lorenz_dt"], p["lorenz_sigma"], p["lorenz_rho"],
            p["lorenz_beta"],
        )
        if any(not math.isfinite(v) or abs(v) > 1.0e6 for v in state):
            raise ValueError("Lorenz integration diverged; lower Time Step or parameters.")
    lower = tuple(min(point[i] for point in result) for i in range(3))
    upper = tuple(max(point[i] for point in result) for i in range(3))
    extent = max(b - a for a, b in zip(lower, upper))
    if extent < 1.0e-9:
        raise ValueError("The selected Lorenz state has negligible motion; change its seed.")
    center = tuple(0.5 * (a + b) for a, b in zip(lower, upper))
    scale = p["lorenz_size"] / extent
    fitted = [tuple((value - origin) * scale for value, origin in zip(point, center))
              for point in result]
    filtered = [fitted[0]]
    for point in fitted[1:]:
        if math.dist(point, filtered[-1]) > 1.0e-9:
            filtered.append(point)
    if len(filtered) < 2:
        raise ValueError("The Lorenz path needs two distinct retained points.")
    return filtered


def _mobius_point(
    radius: float,
    offset: float,
    parameter: float,
    half_twists: int,
) -> tuple[float, float, float]:
    twist_angle = 0.5 * half_twists * parameter
    radial = radius + offset * math.cos(twist_angle)
    return (
        radial * math.cos(parameter),
        radial * math.sin(parameter),
        offset * math.sin(twist_angle),
    )


def _mobius_offsets(width: float, line_count: int) -> list[float]:
    if line_count == 1:
        return [0.5 * width]
    return [
        width * (index / (line_count - 1) - 0.5)
        for index in range(line_count)
    ]


def mobius_curve_specs(
    values: dict,
) -> list[tuple[list[tuple[float, float, float]], bool, str]]:
    p = {**PRESET_DEFAULTS, **values}
    radius = float(p["radius"])
    width = float(p["mobius_width"])
    line_count = int(p["mobius_lines"])
    samples = int(p["mobius_samples"])
    half_twists = int(p["mobius_half_twists"])
    max_lines = min(64, MAX_SPLINES_PER_OBJECT)

    if not math.isfinite(radius) or radius <= 0.0:
        raise ValueError("Loop Radius needs a finite positive value.")
    if not math.isfinite(width) or width <= 0.0:
        raise ValueError("Möbius Band Width needs a finite positive value.")
    if line_count < 1 or line_count > max_lines:
        raise ValueError(f"Möbius Line Count must be in [1, {max_lines}].")
    if samples < 24 or samples > 512:
        raise ValueError("Möbius Samples per Revolution must be in [24, 512].")
    if half_twists < 1 or half_twists > 64:
        raise ValueError("Möbius 180-Degree Rotations must be in [1, 64].")

    spline_specs = []
    for offset in _mobius_offsets(width, line_count):
        coords = [
            _mobius_point(
                radius,
                offset,
                math.tau * sample_index / samples,
                half_twists,
            )
            for sample_index in range(samples + 1)
        ]
        spline_specs.append((coords, False, "POLY"))
    return spline_specs


def _hilbert_integer_to_transpose(
    distance: int,
    iterations: int,
    dimensions: int,
) -> list[int]:
    bit_count = iterations * dimensions
    bits = bin(distance)[2:].zfill(bit_count)
    return [
        int(bits[axis::dimensions], 2)
        for axis in range(dimensions)
    ]


def _hilbert_lattice_point(
    distance: int,
    iterations: int,
    dimensions: int,
) -> list[int]:
    coordinates = _hilbert_integer_to_transpose(
        distance,
        iterations,
        dimensions,
    )
    stop = 2 << (iterations - 1)
    transfer = coordinates[dimensions - 1] >> 1

    for axis in range(dimensions - 1, 0, -1):
        coordinates[axis] ^= coordinates[axis - 1]
    coordinates[0] ^= transfer

    mask = 2
    while mask != stop:
        inversion = mask - 1
        for axis in range(dimensions - 1, -1, -1):
            if coordinates[axis] & mask:
                coordinates[0] ^= inversion
            else:
                transfer = (
                    coordinates[0] ^ coordinates[axis]
                ) & inversion
                coordinates[0] ^= transfer
                coordinates[axis] ^= transfer
        mask <<= 1
    return coordinates


def hilbert_points(
    values: dict,
    *,
    dimensions: int,
) -> list[tuple[float, float, float]]:
    p = {**PRESET_DEFAULTS, **values}
    if dimensions not in {2, 3}:
        raise ValueError("Hilbert dimensions must be 2 or 3.")

    key = "hilbert_iterations" if dimensions == 2 else "hilbert_3d_iterations"
    iterations = int(p[key])
    maximum = 7 if dimensions == 2 else 5
    if iterations < 1 or iterations > maximum:
        raise ValueError(
            f"{dimensions}D Hilbert Iterations must be in [1, {maximum}]."
        )

    size = float(p["fractal_size"])
    if not math.isfinite(size) or size <= 0.0:
        raise ValueError("Fractal Size needs a finite positive value.")

    side = 1 << iterations
    denominator = max(1, side - 1)
    point_count = 1 << (iterations * dimensions)
    result = []

    for distance in range(point_count):
        lattice = _hilbert_lattice_point(
            distance,
            iterations,
            dimensions,
        )
        normalized = [
            size * (coordinate / denominator - 0.5)
            for coordinate in lattice
        ]
        if dimensions == 2:
            result.append((normalized[0], normalized[1], 0.0))
        else:
            result.append(tuple(normalized))
    return result


def fibonacci_word(iterations: int) -> str:
    if iterations < 1 or iterations > 20:
        raise ValueError("Fibonacci Word Iterations must be in [1, 20].")
    if iterations == 1:
        return "0"
    first = "0"
    second = "01"
    if iterations == 2:
        return second
    for _ in range(3, iterations + 1):
        first, second = second, second + first
    return second


def fibonacci_word_points(values: dict) -> list[tuple[float, float, float]]:
    p = {**PRESET_DEFAULTS, **values}
    iterations = int(p["fibonacci_iterations"])
    word = fibonacci_word(iterations)
    size = float(p["fractal_size"])
    if not math.isfinite(size) or size <= 0.0:
        raise ValueError("Fractal Size needs a finite positive value.")

    x = 0
    y = 0
    direction = 1
    directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
    points = [(0.0, 0.0, 0.0)]

    for position, digit in enumerate(word, start=1):
        dx, dy = directions[direction]
        x += dx
        y += dy
        points.append((float(x), float(y), 0.0))
        if digit == "0":
            direction = (
                direction + 1
                if position % 2 == 0
                else direction - 1
            ) % 4

    lower_x = min(point[0] for point in points)
    upper_x = max(point[0] for point in points)
    lower_y = min(point[1] for point in points)
    upper_y = max(point[1] for point in points)
    extent = max(upper_x - lower_x, upper_y - lower_y, 1.0)
    center_x = 0.5 * (lower_x + upper_x)
    center_y = 0.5 * (lower_y + upper_y)
    scale = size / extent

    return [
        (
            (point[0] - center_x) * scale,
            (point[1] - center_y) * scale,
            0.0,
        )
        for point in points
    ]


def _translated_spline_specs(
    spline_specs: list[tuple[list[tuple], bool, str]],
    values: dict,
) -> list[tuple[list[tuple], bool, str]]:
    p = {**PRESET_DEFAULTS, **values}
    if not bool(p["multi_lines"]):
        return spline_specs

    line_count = int(p["multi_line_count"])
    spacing = float(p["multi_line_spacing"])
    vertical_spacing = float(p["multi_line_vertical_spacing"])
    max_lines = min(64, MAX_SPLINES_PER_OBJECT)

    if line_count < 1 or line_count > max_lines:
        raise ValueError(f"Multi-Line Count must be in [1, {max_lines}].")
    if not math.isfinite(spacing) or spacing < 0.0:
        raise ValueError("Multi-Line Lateral Spacing needs a finite nonnegative value.")
    if not math.isfinite(vertical_spacing) or vertical_spacing < 0.0:
        raise ValueError(
            "Multi-Line Vertical Spacing needs a finite nonnegative value."
        )
    if len(spline_specs) * line_count > MAX_SPLINES_PER_OBJECT:
        raise ValueError(
            f"Generated spline count exceeds {MAX_SPLINES_PER_OBJECT}."
        )
    point_count = sum(len(coordinates) for coordinates, _cyclic, _policy in spline_specs)
    if point_count * line_count > MAX_GENERATED_PATH_POINTS:
        raise ValueError(
            "Multi-line path exceeds the generated point budget; lower the "
            "line count or fractal iteration count."
        )

    result = []
    center = 0.5 * (line_count - 1)
    for line_index in range(line_count):
        centered_index = line_index - center
        y_offset = centered_index * spacing
        z_offset = centered_index * vertical_spacing
        for coordinates, cyclic, policy in spline_specs:
            shifted = [
                (x, y + y_offset, z + z_offset)
                for x, y, z in coordinates
            ]
            result.append((shifted, cyclic, policy))
    return result


def square_perimeter(t: float) -> tuple[float, float]:
    phase = (t % 1.0) * 4.0
    edge = int(math.floor(phase))
    local = phase - edge
    return ((1.0, -1.0 + 2.0 * local),
            (1.0 - 2.0 * local, 1.0),
            (-1.0, 1.0 - 2.0 * local),
            (-1.0 + 2.0 * local, -1.0))[edge]


def preset_points(preset: str, values: dict) -> tuple[list[tuple], bool, str]:
    p = {**PRESET_DEFAULTS, **values}
    if preset not in {item[0] for item in PRESET_ITEMS}:
        raise ValueError(f"Unknown curve preset: {preset}")
    if preset == "LORENZ_OPEN":
        return lorenz_points(p), False, "POLY"
    if preset == "MOBIUS_LOOP":
        return mobius_curve_specs(p)[0]
    if preset == "HILBERT_OPEN":
        return hilbert_points(p, dimensions=2), False, "POLY"
    if preset == "HILBERT_3D_OPEN":
        return hilbert_points(p, dimensions=3), False, "POLY"
    if preset == "FIBONACCI_WORD_OPEN":
        return fibonacci_word_points(p), False, "POLY"
    for key in ("length", "width", "height", "radius", "coil_radius"):
        if not math.isfinite(float(p[key])) or float(p[key]) <= 0.0:
            raise ValueError(f"{key} needs a finite positive value.")
    length, width, height, radius = (float(p[key]) for key in
                                      ("length", "width", "height", "radius"))
    turns = max(1, min(100, int(p["turns"])))
    samples = max(8, min(128, int(p["samples_per_turn"])))
    amplitude = max(0.0, float(p["amplitude"]))
    coil = float(p["coil_radius"])
    ratio = max(0.05, min(0.9, float(p["inner_ratio"])))
    if preset == "STRAIGHT":
        return [
            (-length / 2, 0.0, 0.0),
            (length / 2, 0.0, 0.0),
        ], False, "VECTOR"
    if preset == "STRAIGHT_PATH":
        return [
            (length * (i / 4.0 - 0.5), 0.0, 0.0)
            for i in range(5)
        ], False, "NURBS"
    if preset == "CIRCLE":
        points = [(radius * math.cos(math.tau * i / 8),
                   radius * math.sin(math.tau * i / 8), 0.0) for i in range(8)]
        return points, True, "CIRCLE"
    if preset in {"SQUARE", "RECTANGLE"}:
        h = width if preset == "SQUARE" else height
        return [(-width / 2, -h / 2, 0.0), (width / 2, -h / 2, 0.0),
                (
                    width / 2,
                    h / 2,
                    0.0,
                ), (-width / 2, h / 2, 0.0)], True, "POLY"
    if preset in {"TRIANGLE", "STAR"}:
        n = 3 if preset == "TRIANGLE" else max(
            3,
            min(16, int(p["star_points"])),
        )
        total = n if preset == "TRIANGLE" else 2 * n
        points = []
        for i in range(total):
            r = radius * (ratio if preset == "STAR" and i % 2 else 1.0)
            theta = math.pi / 2 + math.tau * i / total
            points.append((r * math.cos(theta), r * math.sin(theta), 0.0))
        return points, True, "POLY"
    if preset in {"SPIRAL_OPEN", "SPIRAL_LOOP"}:
        n = turns * samples
        inner = radius * ratio
        points = []
        for i in range(n + 1):
            u = i / n
            theta = math.tau * turns * u
            r = inner + (radius - inner) * u
            points.append((r * math.cos(theta), r * math.sin(theta), 0.0))
        if preset == "SPIRAL_LOOP":
            for i in range(1, samples):
                u = i / samples
                x = (radius + inner) / 2 + (radius - inner) * math.cos(math.pi * u) / 2
                points.append((x, 0.0, height * math.sin(math.pi * u)))
        return points, preset == "SPIRAL_LOOP", "AUTO"
    if preset in {"CIRCULAR_SPRING_OPEN", "SQUARE_SPRING_OPEN"}:
        square = preset.startswith("SQUARE")
        n = turns * (4 if square else samples)
        points = []
        for i in range(n + 1):
            u = i / n
            if square:
                a, b = square_perimeter(turns * u)
            else:
                a, b = math.cos(math.tau * turns * u), math.sin(math.tau * turns * u)
            points.append((length * (u - 0.5), coil * a, coil * b))
        return points, False, "POLY" if square else "AUTO"
    if preset == "CIRCULAR_SPRING_LOOP":
        if coil >= 0.8 * radius:
            raise ValueError(
                "For spring loops, Coil Radius must be below "
                "0.8 times Loop Radius."
            )
        n = 4 * turns * max(2, samples // 4)
        points = []
        for i in range(n):
            theta = math.tau * i / n
            a, b = math.cos(turns * theta), math.sin(turns * theta)
            x = (radius + coil * a) * math.cos(theta)
            y = (radius + coil * a) * math.sin(theta)
            points.append((x, y, coil * b))
        return points, True, "AUTO"
    waves = max(1, min(100, int(p["waves"])))
    n = waves * samples
    if preset == "SINUSOID_OPEN":
        points = [
            (
                length * (i / n - 0.5),
                amplitude * math.sin(math.tau * waves * i / n),
                0.0,
            )
            for i in range(n + 1)
        ]
        return points, False, "AUTO"
    if amplitude >= 0.9 * radius:
        raise ValueError(
            "For a sinusoidal loop, Amplitude must be below "
            "0.9 times Loop Radius."
        )
    points = []
    for i in range(n):
        theta = math.tau * i / n
        r = radius + amplitude * math.sin(waves * theta)
        points.append((r * math.cos(theta), r * math.sin(theta), 0.0))
    return points, True, "AUTO"


def make_curve_data(preset: str, values: dict, name: str) -> Any:
    if preset == "MOBIUS_LOOP":
        spline_specs = mobius_curve_specs(values)
    else:
        coords, cyclic, policy = preset_points(preset, values)
        spline_specs = _translated_spline_specs(
            [(coords, cyclic, policy)],
            values,
        )

    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = DEFAULTS["Curve Resolution"]
    data.twist_mode = "MINIMUM"
    try:
        for coords, cyclic, policy in spline_specs:
            spline_type = (
                "POLY" if policy == "POLY"
                else "NURBS" if policy == "NURBS"
                else "BEZIER"
            )
            spline = data.splines.new(spline_type)
            spline.use_cyclic_u = cyclic
            if policy in {"POLY", "NURBS"}:
                spline.points.add(len(coords) - 1)
                for point, coordinate in zip(spline.points, coords):
                    point.co = (*coordinate, 1.0)
                if policy == "NURBS":
                    spline.order_u = min(5, len(coords))
                    spline.use_endpoint_u = True
            else:
                spline.bezier_points.add(len(coords) - 1)
                for point, coordinate in zip(spline.bezier_points, coords):
                    point.co = coordinate
                    point.handle_left_type = (
                        "AUTO" if policy == "AUTO" else "VECTOR"
                    )
                    point.handle_right_type = point.handle_left_type
                if policy == "CIRCLE":
                    k = 4.0 / 3.0 * math.tan(math.pi / (2 * len(coords)))
                    center_x = sum(x for x, _y, _z in coords) / len(coords)
                    center_y = sum(y for _x, y, _z in coords) / len(coords)
                    for point, (x, y, z) in zip(spline.bezier_points, coords):
                        local_x = x - center_x
                        local_y = y - center_y
                        point.handle_left_type = "FREE"
                        point.handle_right_type = "FREE"
                        point.handle_left = (
                            x + k * local_y,
                            y - k * local_x,
                            z,
                        )
                        point.handle_right = (
                            x - k * local_y,
                            y + k * local_x,
                            z,
                        )
        return data
    except Exception:
        bpy.data.curves.remove(data)
        raise


def creation_values(scene: Any) -> dict:
    options = scene.ant_trail_create
    return {name: getattr(options, name) for name in PRESET_DEFAULTS}


def _is_generated_preset_object(obj: Any) -> bool:
    if obj is None or getattr(obj, "type", None) != "CURVE":
        return False
    generated = bool(obj.get(GENERATED_PRESET_KEY, False))
    stored_generated = "ant_trail_preset" in obj and "ant_trail_preset_settings" in obj
    return (generated or stored_generated) and find_modifier(obj) is not None


def _replace_generated_preset_path(
    obj: Any, preset: str, values: dict[str, Any]
) -> Any:
    if obj is None or getattr(obj, "type", None) != "CURVE":
        raise ValueError("Select a generated Ant Trail curve before updating its preset.")
    data = make_curve_data(preset, values, f"{obj.name} | Path")
    source_data = obj.data
    try:
        obj.data = data
        modifier = attach_trail(obj)
        set_value(modifier, "Fillet Corners", values["fillet"])
        set_value(modifier, "Fillet Radius", values["fillet_radius"])
        set_value(modifier, "Fillet Subdivisions", values["fillet_subdivisions"])
        obj["ant_trail_preset"] = preset
        obj["ant_trail_preset_settings"] = values
        obj[GENERATED_PRESET_KEY] = True
        obj.update_tag()
    except Exception:
        obj.data = source_data
        if data.users == 0:
            bpy.data.curves.remove(data)
        raise
    if source_data.users == 0:
        bpy.data.curves.remove(source_data)
    return modifier


def _live_update_preset(self: Any, context: Any) -> None:
    global LIVE_PRESET_UPDATE_GUARD
    if LIVE_PRESET_UPDATE_GUARD or not getattr(self, "live_update", True):
        return
    context = context or getattr(bpy, "context", None)
    obj = getattr(context, "object", None)
    if (context is None or getattr(context, "mode", "OBJECT") != "OBJECT"
            or not _is_generated_preset_object(obj)):
        return
    LIVE_PRESET_UPDATE_GUARD = True
    try:
        values = {name: getattr(self, name) for name in PRESET_DEFAULTS}
        _replace_generated_preset_path(obj, self.preset, values)
    except Exception as error:
        log_error("Live preset path update failed", error)
    finally:
        LIVE_PRESET_UPDATE_GUARD = False
