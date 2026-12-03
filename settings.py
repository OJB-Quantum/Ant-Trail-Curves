# SPDX-License-Identifier: GPL-3.0-or-later
"""This script defines sidebar properties and copies settings between trails."""

import math

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty

from .defaults import (
    ALT_PULSE_COLOR,
    ALT_PULSE_STRENGTH,
    ARROW_DIRECTION_ITEMS,
    DEFAULTS,
    DEFAULT_PRESET,
    MAX_PULSES,
    MAX_SPLINES_PER_OBJECT,
    MIN_LENGTH,
    PRESET_DEFAULTS,
    PRESET_ITEMS,
    PULSE_COLOR,
    PULSE_STRENGTH,
    SHAPE_ITEMS,
    TUBE_COLOR,
    TUBE_STRENGTH,
)
from .trail import (
    _get_arrow_direction,
    emission_node,
    get_value,
    refresh_surface_material,
    set_value,
)
from .paths import _live_update_preset


class ANTTRAIL_PG_creation(bpy.types.PropertyGroup):
    __annotations__ = {
        'live_update': BoolProperty(
            name='Live Update Selected Preset Path', default=True,
            description=(
                'Update the selected Ant Trail preset path immediately as dimensions change; '
                'attached custom curves keep their original control points'
            ),
            update=_live_update_preset,
        ),
        'preset': EnumProperty(
            name='Path Preset', items=PRESET_ITEMS,
            default=DEFAULT_PRESET, update=_live_update_preset,
        ),
    }
    for key, label, *spec in (
            ('length', 'Length', 0.001, 10000.0),
            ('width', 'Width / Square Side', 0.001, 10000.0),
            ('height', 'Height / Return Lift', 0.001, 10000.0),
            ('radius', 'Loop Radius', 0.001, 10000.0),
            ('inner_ratio', 'Inner / Outer Radius', 0.05, 0.9),
            ('turns', 'Spring / Spiral Turns', 1, 100),
            ('coil_radius', 'Coil Radius', 0.001, 1000.0),
            ('waves', 'Sinusoid Cycles', 1, 100),
            ('amplitude', 'Sinusoid Amplitude', 0.0, 1000.0),
            ('samples_per_turn', 'Samples per Turn', 8, 128),
            ('star_points', 'Loop Star Points', 3, 16),
            ('multi_lines', 'Multi-Lines', dict(description='Create a translated family of the selected path')),
            ('multi_line_count', 'Multi-Line Count', 1, min(64, MAX_SPLINES_PER_OBJECT)),
            ('multi_line_spacing', 'Multi-Line Lateral Spacing', 0.0, 10000.0,
                dict(description='Object-local Y spacing between successive path lines')),
            ('multi_line_vertical_spacing', 'Multi-Line Vertical Spacing', 0.0, 10000.0,
                dict(description='Object-local Z spacing between successive path lines')),
            ('fractal_size', 'Fractal Size', 0.001, 10000.0),
            ('hilbert_iterations', 'Hilbert Iterations', 1, 7),
            ('hilbert_3d_iterations', '3D Hilbert Iterations', 1, 5),
            ('fibonacci_iterations', 'Fibonacci Word Iterations', 1, 20),
            ('mobius_width', 'Möbius Band Width', 0.001, 10000.0),
            ('mobius_lines', 'Möbius Line Count', 1, min(64, MAX_SPLINES_PER_OBJECT)),
            ('mobius_samples', 'Möbius Samples per Revolution', 24, 512),
            ('mobius_half_twists', '180° Rotations', 1, 64,
                dict(description='Number of 180-degree rotations around one orbital revolution')),
            ('lorenz_sigma', 'Sigma', 0.01, 100.0),
            ('lorenz_rho', 'Rho', 0.01, 200.0),
            ('lorenz_beta', 'Beta', 0.01, 30.0, dict(precision=6)),
            ('lorenz_dt', 'Time Step', 1e-05, 0.02,
                dict(precision=5, description='Dimensionless integration step; independent of animation FPS')),
            ('lorenz_steps', 'Integration Steps', 100, 100000),
            ('lorenz_warmup', 'Discard Initial Steps', 0, 20000),
            ('lorenz_stride', 'Keep Every N Steps', 1, 50),
            ('lorenz_size', 'Attractor Size', 0.001, 10000.0,
                dict(description='Largest bounding-box extent in object-local units')),
            ('lorenz_x0', 'Initial X', -100.0, 100.0, dict(precision=5)),
            ('lorenz_y0', 'Initial Y', -100.0, 100.0, dict(precision=5)),
            ('lorenz_z0', 'Initial Z', -100.0, 100.0, dict(precision=5)),
            ('fillet_subdivisions', 'Fillet Subdivisions', 4, 128,
                dict(description='Extra generated points per rounded corner')),
            ('fillet', 'Fillet Corners'),
            ('fillet_radius', 'Fillet Radius', 1e-05, 1000.0),
    ):
        property_name = key
        default = PRESET_DEFAULTS[key]
        if isinstance(default, bool):
            factory = BoolProperty
            options = spec[0] if spec else {}
        else:
            factory = IntProperty if isinstance(default, int) else FloatProperty
            low, high, *details = spec
            options = dict(min=low, max=high, **(details[0] if details else {}))
        __annotations__[property_name] = factory(
            name=label, default=default, update=_live_update_preset,
            **options,
        )


class ANTTRAIL_PG_ant_defaults(bpy.types.PropertyGroup):
    __annotations__ = {
        'shape': EnumProperty(name='Ant Shape', items=SHAPE_ITEMS, default='CYLINDER'),
        'arrow_direction': EnumProperty(name='Arrow Direction', items=ARROW_DIRECTION_ITEMS, default='FORWARD'),
        'pulse_color': FloatVectorProperty(
            name='Ant Color', subtype='COLOR', size=4,
            default=PULSE_COLOR, min=0.0, max=1.0,
        ),
        'pulse_emission_strength': FloatProperty(
            name='Ant Emission Strength',
            default=PULSE_STRENGTH, min=0.0, max=100000.0,
        ),
        'alternate_pulse_color': FloatVectorProperty(
            name='Alternate Ant Color', subtype='COLOR', size=4,
            default=ALT_PULSE_COLOR, min=0.0, max=1.0,
        ),
        'alternate_pulse_emission_strength': FloatProperty(
            name='Alternate Ant Emission Strength',
            default=ALT_PULSE_STRENGTH, min=0.0, max=100000.0,
        ),
        'tube_color': FloatVectorProperty(
            name='Tube Color', subtype='COLOR', size=4,
            default=TUBE_COLOR, min=0.0, max=1.0,
        ),
        'tube_emission_strength': FloatProperty(
            name='Tube Emission Strength',
            default=TUBE_STRENGTH, min=0.0, max=100000.0,
        ),
    }
    for key, label, *spec in (
            ('Fit Spacing', 'Fit Spacing'),
            ('Pulse Count', 'Pulse Count', 1, MAX_PULSES),
            ('Target Spacing', 'Target Spacing', MIN_LENGTH, 10000.0),
            ('Animate', 'Animate'),
            ('Reverse', 'Reverse'),
            ('Use Loop Period', 'Use Loop Period'),
            ('Frames per Lap', 'Frames per Lap', 1, 1000000),
            ('Speed', 'Speed', 0.0, 10000.0),
            ('Phase', 'Phase', 0.0, 1.0),
            ('Show Tube', 'Show Tube'),
            ('Tube Radius', 'Tube Radius', MIN_LENGTH, 1000.0),
            ('Show Pulses', 'Show Pulses'),
            ('Pulse Radius', 'Pulse Radius', MIN_LENGTH, 1000.0),
            ('Pulse Length', 'Pulse Length', MIN_LENGTH, 10000.0),
            ('Pulse Stretch', 'Pulse Stretch', 0.02, 30.0),
            ('Width Scale', 'Width Scale', 0.02, 30.0),
            ('Height Scale', 'Height Scale', 0.02, 30.0),
            ('Arrow Shaft Factor', 'Arrow Shaft Factor', 0.05, 10.0),
            ('Arrow Head Factor', 'Arrow Head Factor', 0.05, 10.0),
            ('Arrow Joint Overlap', 'Arrow Joint Overlap', 0.001, 1.0),
            ('Alternate Ant Colors', 'Alternate Ant Colors'),
            ('Bend Ants', 'Deform Ant Geometry',
                dict(description='Off keeps each solid ant rigid and tangent-aligned to the path')),
            ('Surface Mode', 'Apply to Tube Surface'),
            ('Blur Surface Edges', 'Blur Surface Edges'),
            ('Blur Iterations', 'Blur Iterations', 0, 200),
            ('Surface Width', 'Surface Width', MIN_LENGTH, 10000.0),
            ('Surface Angle', 'Surface Angle', -math.tau, math.tau, dict(subtype='ANGLE')),
            ('Wrap Surface', 'Wrap Surface'),
            ('Surface Samples', 'Surface Samples', 64, 16384),
            ('Fillet Corners', 'Fillet Corners'),
            ('Fillet Radius', 'Fillet Radius', MIN_LENGTH, 1000.0),
            ('Fillet Subdivisions', 'Fillet Subdivisions', 4, 128),
            ('Curve Resolution', 'Curve Resolution', 4, 256),
            ('Tube Sides', 'Tube Sides', 8, 128),
            ('Pulse Detail', 'Pulse Detail', 1, 4),
            ('Realize Instances', 'Realize Instances'),
    ):
        property_name = key.lower().replace(' ', '_')
        default = DEFAULTS[key]
        if isinstance(default, bool):
            factory = BoolProperty
            options = spec[0] if spec else {}
        else:
            factory = IntProperty if isinstance(default, int) else FloatProperty
            low, high, *details = spec
            options = dict(min=low, max=high, **(details[0] if details else {}))
        __annotations__[property_name] = factory(
            name=label, default=default,
            **options,
        )


ANT_TEMPLATE_INPUT_MAP = {
    name: name.lower().replace(" ", "_")
    for name in DEFAULTS
    if name not in {"Pulse Shape", "Arrow Reverse", "Arrow Alternate"}
}
SHAPE_BY_INDEX = {index: identifier for identifier, _, _, index in SHAPE_ITEMS}
INDEX_BY_SHAPE = {identifier: index for index, identifier in SHAPE_BY_INDEX.items()}
EMISSION_FIELDS = (
    ("Pulse Material", "pulse", PULSE_COLOR, PULSE_STRENGTH),
    ("Alternate Pulse Material", "alternate_pulse", ALT_PULSE_COLOR, ALT_PULSE_STRENGTH),
    ("Tube Material", "tube", TUBE_COLOR, TUBE_STRENGTH),
)


def ant_template_snapshot(scene):
    options = scene.ant_trail_ant_defaults
    inputs = {
        name: getattr(options, field) for name, field in ANT_TEMPLATE_INPUT_MAP.items()
    }
    inputs["Pulse Shape"] = INDEX_BY_SHAPE[options.shape]
    inputs["Arrow Reverse"] = options.arrow_direction == "REVERSE"
    inputs["Arrow Alternate"] = options.arrow_direction == "ALTERNATING"
    emission = {
        prefix: (tuple(getattr(options, f"{prefix}_color")),
                 getattr(options, f"{prefix}_emission_strength"))
        for _, prefix, _, _ in EMISSION_FIELDS
    }
    return dict(inputs=inputs, emission=emission, source="Ant Trail tool-menu defaults")


def modifier_snapshot(modifier):
    inputs = {name: get_value(modifier, name) for name in DEFAULTS}
    emission = {}
    for material, prefix, color, strength in EMISSION_FIELDS:
        node = emission_node(get_value(modifier, material))
        if node is not None:
            color = tuple(node.inputs["Color"].default_value)
            strength = node.inputs["Strength"].default_value
        emission[prefix] = color, strength
    return dict(inputs=inputs, emission=emission, source=modifier.id_data.name)


def apply_snapshot_to_modifier(modifier, snapshot):
    for name, value in snapshot["inputs"].items():
        set_value(modifier, name, value)
    for material, prefix, _, _ in EMISSION_FIELDS:
        node = emission_node(get_value(modifier, material))
        if node is not None:
            color, strength = snapshot["emission"][prefix]
            node.inputs["Color"].default_value = color
            node.inputs["Strength"].default_value = strength
    refresh_surface_material(modifier)


def load_active_trail_into_defaults(scene, modifier):
    options = scene.ant_trail_ant_defaults
    snapshot = modifier_snapshot(modifier)
    inputs = snapshot["inputs"]
    for name, field in ANT_TEMPLATE_INPUT_MAP.items():
        setattr(options, field, inputs[name])
    options.shape = SHAPE_BY_INDEX.get(inputs["Pulse Shape"], "CYLINDER")
    options.arrow_direction = ARROW_DIRECTION_ITEMS[_get_arrow_direction(modifier.id_data)][0]
    for prefix, (color, strength) in snapshot["emission"].items():
        setattr(options, f"{prefix}_color", color)
        setattr(options, f"{prefix}_emission_strength", strength)
