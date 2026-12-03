# SPDX-License-Identifier: GPL-3.0-or-later
"""This script draws the Ant Trail controls in Blender's 3D View."""

from typing import Any

import bpy

from .trail import (
    _current_modifier,
    emission_node,
    find_modifier,
    get_value,
    input_binding,
)
from .paths import _is_generated_preset_object
from .glow import (
    GLOW_ERRORS,
    find_glow,
)


def _draw_input(layout: Any, modifier: Any, name: str, text: str = "") -> None:
    layout.prop(input_binding(modifier, name), "value", text=text or name)


def _draw_material(
    layout: Any,
    modifier: Any,
    name: str,
    *,
    color_text: str = "Color",
    strength_text: str = "Emission Strength",
) -> None:
    emission = emission_node(get_value(modifier, name))
    if emission is None:
        layout.label(text="Assign a managed emission material.")
        return
    layout.prop(emission.inputs["Color"], "default_value", text=color_text)
    layout.prop(
        emission.inputs["Strength"],
        "default_value",
        text=strength_text,
    )


class ANTTRAIL_PT_main(bpy.types.Panel):

    bl_label = "Ant Trail Curves"
    bl_idname = "ANTTRAIL_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ant Trail"
    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(context.scene.ant_trail_create, "preset")
        layout.operator("ant_trail.create", icon="CURVE_BEZCURVE")
        attach_row = layout.row()
        attach_row.scale_y = 1.15
        attach_row.operator(
            "ant_trail.attach_selected_curve", icon="CURVE_DATA"
        )
        apply_row = layout.row()
        apply_row.scale_y = 1.15
        apply_row.operator("ant_trail.attach", icon="MOD_NODES")

        modifier = _current_modifier(context)
        if modifier is None:
            existing = find_modifier(context.object)
            if existing is not None:
                box = layout.box()
                box.alert = True
                box.label(text="This trail needs its tool-menu inputs refreshed.")
                box.operator("ant_trail.repair", icon="FILE_REFRESH")
            else:
                layout.label(text="Select one or more curve objects, then Apply.")
            layout.label(text="Ant Geometry and Parameters stays available below.")
            return

        obj = context.object
        layout.label(text=obj.name, icon="CURVE_DATA")
        scale = [abs(float(value)) for value in obj.matrix_world.to_scale()]
        if max(scale) - min(scale) > 1.0e-5:
            box = layout.box()
            box.alert = True
            box.label(text="Unequal scale changes spacing and ant proportions.")
        if len(obj.data.splines) > 1:
            layout.label(text=f"{len(obj.data.splines)} independent spline trains.")

        box = layout.box()
        box.label(text="Spacing and Motion")
        _draw_input(box, modifier, "Fit Spacing")
        _draw_input(
            box,
            modifier,
            "Target Spacing" if get_value(modifier, "Fit Spacing") else "Pulse Count",
        )
        row = box.row(align=True)
        _draw_input(row, modifier, "Animate")
        _draw_input(row, modifier, "Reverse")
        _draw_input(box, modifier, "Use Loop Period")
        _draw_input(
            box,
            modifier,
            "Frames per Lap" if get_value(modifier, "Use Loop Period") else "Speed",
        )
        _draw_input(box, modifier, "Phase")
        box.operator("ant_trail.match_timeline")
        if (
            get_value(modifier, "Use Loop Period")
            and not get_value(modifier, "Fit Spacing")
        ):
            ratio = get_value(modifier, "Pulse Count") / max(
                1, get_value(modifier, "Frames per Lap")
            )
            if get_value(modifier, "Animate") and ratio >= 0.5:
                warning = box.column()
                warning.alert = True
                warning.label(text="Fast frame steps can appear reversed.")
                warning.label(text="Increase Frames per Lap.")


class ANTTRAIL_PT_ant_parameters(bpy.types.Panel):

    bl_label = "Ant Geometry and Parameters"
    bl_idname = "ANTTRAIL_PT_ant_parameters"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ant Trail"
    bl_parent_id = "ANTTRAIL_PT_main"
    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        modifier = _current_modifier(context)

        if modifier is None:
            p = context.scene.ant_trail_ant_defaults
            layout.label(text="Defaults for new or selected plain curves.")
            spacing = layout.box()
            spacing.label(text="Spacing and Motion Defaults")
            spacing.prop(p, "fit_spacing")
            spacing.prop(p, "target_spacing" if p.fit_spacing else "pulse_count")
            row = spacing.row(align=True)
            row.prop(p, "animate")
            row.prop(p, "reverse")
            spacing.prop(p, "use_loop_period")
            spacing.prop(p, "frames_per_lap" if p.use_loop_period else "speed")
            spacing.prop(p, "phase")
            layout.prop(p, "shape")
            layout.prop(p, "show_pulses")
            layout.prop(p, "pulse_length")
            layout.prop(p, "pulse_radius")
            layout.prop(p, "pulse_stretch")
            layout.prop(p, "width_scale")
            layout.prop(p, "height_scale")
            layout.prop(p, "pulse_detail")
            layout.prop(p, "bend_ants")
            if p.shape == "ARROW":
                box = layout.box()
                box.label(text="3D Arrow Proportions")
                box.prop(p, "arrow_direction")
                box.prop(p, "arrow_shaft_factor")
                box.prop(p, "arrow_head_factor")
                box.prop(p, "arrow_joint_overlap")
            material = layout.box()
            material.label(text="Ant Emission")
            material.prop(p, "alternate_ant_colors")
            material.prop(p, "pulse_color", text="Primary Ant Color")
            material.prop(
                p, "pulse_emission_strength", text="Primary Emission"
            )
            if p.alternate_ant_colors:
                material.prop(
                    p, "alternate_pulse_color", text="Alternate Ant Color"
                )
                material.prop(
                    p,
                    "alternate_pulse_emission_strength",
                    text="Alternate Emission",
                )
            surface = layout.box()
            surface.label(text="Surface Trail")
            surface.prop(p, "surface_mode")
            if p.surface_mode:
                surface.prop(p, "surface_width")
                surface.prop(p, "surface_angle")
                surface.prop(p, "wrap_surface")
                surface.prop(p, "blur_surface_edges")
                column = surface.column()
                column.enabled = p.blur_surface_edges
                column.prop(p, "blur_iterations")
                surface.prop(p, "surface_samples")
            layout.operator(
                "ant_trail.attach_selected_curve", icon="CURVE_DATA"
            )
            layout.operator("ant_trail.attach", icon="MOD_NODES")
            layout.label(text="Active trail settings are copied if one is active.")
            return

        obj = context.object

        spacing = layout.box()
        spacing.label(text="Spacing and Motion")
        _draw_input(spacing, modifier, "Fit Spacing")
        _draw_input(spacing, modifier, "Pulse Count")
        _draw_input(spacing, modifier, "Target Spacing")
        row = spacing.row(align=True)
        _draw_input(row, modifier, "Animate")
        _draw_input(row, modifier, "Reverse")
        _draw_input(spacing, modifier, "Use Loop Period")
        _draw_input(spacing, modifier, "Frames per Lap")
        _draw_input(spacing, modifier, "Speed")
        _draw_input(spacing, modifier, "Phase")

        geometry = layout.box()
        geometry.label(text="Ant Geometry")
        geometry.prop(obj, "ant_trail_shape", text="Ant Shape")
        for name in (
            "Show Pulses",
            "Pulse Length",
            "Pulse Radius",
            "Pulse Stretch",
            "Width Scale",
            "Height Scale",
            "Pulse Detail",
        ):
            _draw_input(geometry, modifier, name)
        _draw_input(geometry, modifier, "Bend Ants", text="Deform Ant Geometry")
        geometry.label(text="Rigid ants follow the path tangent by default.")

        if int(get_value(modifier, "Pulse Shape")) == 1:
            box = geometry.box()
            box.label(text="3D Arrow Proportions")
            box.prop(obj, "ant_trail_arrow_direction", text="Arrow Direction")
            for name in (
                "Arrow Shaft Factor",
                "Arrow Head Factor",
                "Arrow Joint Overlap",
            ):
                _draw_input(box, modifier, name)
            box.label(text="Factors multiply Pulse Length and Stretch.")

        emission = layout.box()
        emission.label(text="Ant Emission")
        _draw_input(
            emission, modifier, "Alternate Ant Colors", text="Alternate Ant Colors"
        )
        _draw_material(
            emission,
            modifier,
            "Pulse Material",
            color_text="Primary Ant Color",
            strength_text="Primary Emission",
        )
        if bool(get_value(modifier, "Alternate Ant Colors")):
            _draw_material(
                emission,
                modifier,
                "Alternate Pulse Material",
                color_text="Alternate Ant Color",
                strength_text="Alternate Emission",
            )

        surface = layout.box()
        surface.label(text="Surface Trail")
        _draw_input(
            surface,
            modifier,
            "Surface Mode",
            text="Apply to Tube Surface",
        )
        if get_value(modifier, "Surface Mode"):
            for name in (
                "Surface Width",
                "Surface Angle",
                "Wrap Surface",
                "Blur Surface Edges",
                "Surface Samples",
            ):
                _draw_input(surface, modifier, name)
            row = surface.row()
            row.enabled = bool(get_value(modifier, "Blur Surface Edges"))
            _draw_input(row, modifier, "Blur Iterations")
            surface.label(text="Surface footprints conform to the beveled tube.")
        materials = layout.box()
        materials.label(text="Material Datablocks")
        for name in (
            "Pulse Material", "Alternate Pulse Material", "Tube Material", "Surface Material"
        ):
            _draw_input(materials, modifier, name)
        layout.operator("ant_trail.load_active_defaults", icon="IMPORT")
        layout.operator(
            "ant_trail.attach_selected_curve", icon="CURVE_DATA"
        )
        layout.operator("ant_trail.attach", icon="MOD_NODES")
        layout.label(text="Apply copies this active trail to all selected curves.")


class ANTTRAIL_PT_curve_parameters(bpy.types.Panel):

    bl_label = "Beveled Curve and Corners"
    bl_idname = "ANTTRAIL_PT_curve_parameters"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ant Trail"
    bl_parent_id = "ANTTRAIL_PT_main"
    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        modifier = _current_modifier(context)
        if modifier is None:
            p = context.scene.ant_trail_ant_defaults
            layout.prop(p, "show_tube")
            layout.prop(p, "tube_radius")
            layout.prop(p, "tube_color")
            layout.prop(p, "tube_emission_strength")
            layout.prop(p, "fillet_corners")
            layout.prop(p, "curve_resolution")
            layout.prop(p, "tube_sides")
            column = layout.column()
            column.enabled = p.fillet_corners
            column.prop(p, "fillet_radius")
            column.prop(p, "fillet_subdivisions")
            if p.fillet_corners:
                column.label(text="Subdivisions are generated near each corner.")
            return
        for name in (
            "Show Tube", "Tube Radius", "Fillet Corners",
            "Curve Resolution", "Tube Sides",
        ):
            _draw_input(layout, modifier, name)
        column = layout.column()
        column.enabled = bool(get_value(modifier, "Fillet Corners"))
        _draw_input(column, modifier, "Fillet Radius")
        _draw_input(column, modifier, "Fillet Subdivisions")
        if get_value(modifier, "Fillet Corners"):
            column.label(text="Corner points are generated automatically.")
        _draw_material(layout, modifier, "Tube Material")
        layout.label(text="Tab edits the path; Space plays the animation.")


PRESET_FIELDS = {
    "STRAIGHT": ("length",),
    "STRAIGHT_PATH": ("length",),
    "CIRCLE": ("radius",),
    "SQUARE": ("width",),
    "RECTANGLE": ("width", "height"),
    "TRIANGLE": ("radius",),
    "STAR": ("radius", "star_points", "inner_ratio"),
    "SPIRAL_LOOP": ("height", "radius", "inner_ratio", "turns", "samples_per_turn"),
    "SPIRAL_OPEN": ("radius", "inner_ratio", "turns", "samples_per_turn"),
    "CIRCULAR_SPRING_LOOP": ("radius", "turns", "coil_radius", "samples_per_turn"),
    "CIRCULAR_SPRING_OPEN": ("length", "turns", "coil_radius", "samples_per_turn"),
    "MOBIUS_LOOP": ("radius", "mobius_width", "mobius_lines", "mobius_half_twists", "mobius_samples"),
    "HILBERT_OPEN": ("fractal_size", "hilbert_iterations"),
    "HILBERT_3D_OPEN": ("fractal_size", "hilbert_3d_iterations"),
    "FIBONACCI_WORD_OPEN": ("fractal_size", "fibonacci_iterations"),
    "LORENZ_OPEN": (
        "lorenz_size", "lorenz_sigma", "lorenz_rho", "lorenz_beta", "lorenz_dt",
        "lorenz_steps", "lorenz_warmup", "lorenz_stride", "lorenz_x0", "lorenz_y0", "lorenz_z0",
    ),
    "SQUARE_SPRING_OPEN": ("length", "turns", "coil_radius", "samples_per_turn"),
    "SINUSOID_OPEN": ("length", "waves", "amplitude", "samples_per_turn"),
    "SINUSOID_LOOP": ("radius", "waves", "amplitude", "samples_per_turn"),
}


class ANTTRAIL_PT_paths(bpy.types.Panel):

    bl_label = "Path Presets and Dimensions"
    bl_idname = "ANTTRAIL_PT_paths"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ant Trail"
    bl_parent_id = "ANTTRAIL_PT_main"
    bl_options = {"DEFAULT_CLOSED"}
    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        p = context.scene.ant_trail_create
        layout.prop(p, "preset")
        preset = p.preset
        for key in PRESET_FIELDS[preset]:
            layout.prop(p, key)

        if preset != "MOBIUS_LOOP":
            family = layout.box()
            family.label(text="Multi-Line Path")
            family.prop(p, "multi_lines")
            if p.multi_lines:
                family.prop(p, "multi_line_count")
                family.prop(p, "multi_line_spacing")
                family.prop(p, "multi_line_vertical_spacing")

        if preset == "MOBIUS_LOOP":
            layout.label(text="Each Möbius line is an independent open spline.")
            layout.label(text="Each spline receives its own animated ant train.")
        if preset in {"HILBERT_OPEN", "HILBERT_3D_OPEN"}:
            layout.label(text="Iteration order controls Hilbert path recursion depth.")
        if preset == "FIBONACCI_WORD_OPEN":
            layout.label(text="Iteration number selects the finite Fibonacci word.")
        if preset == "LORENZ_OPEN":
            layout.label(text="Open numerical path; ants use equal arc spacing.")
            layout.label(text="Lower Time Step to refine the trajectory.")
        layout.prop(p, "fillet")
        column = layout.column()
        column.enabled = p.fillet
        column.prop(p, "fillet_radius")
        column.prop(p, "fillet_subdivisions")
        layout.prop(p, "live_update")
        if p.live_update:
            if _is_generated_preset_object(context.object):
                layout.label(text="Dimension changes update this preset path immediately.")
            else:
                layout.label(text="Live update activates on a selected preset-generated path.")
            layout.label(text="Attached custom curves keep their control points.")
        else:
            layout.operator("ant_trail.rebuild", icon="FILE_REFRESH")
        layout.operator("ant_trail.create")
        layout.operator("ant_trail.load_preset")
        layout.label(text="Preset parameters control generated paths in real time.")


class ANTTRAIL_PT_glow(bpy.types.Panel):

    bl_label = "Scene Fog Glow"
    bl_idname = "ANTTRAIL_PT_glow"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ant Trail"
    bl_parent_id = "ANTTRAIL_PT_main"
    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(context.scene, "ant_trail_fog_glow", text="Fog Glow")
        error = GLOW_ERRORS.get(context.scene.name_full)
        if error:
            box = layout.box()
            box.alert = True
            box.label(text="Glow setup failed. See Ant Trail | Last Error.")
        glow = find_glow(context.scene)
        if glow is not None:
            box = layout.column()
            box.enabled = context.scene.ant_trail_fog_glow
            for name in ("Threshold", "Strength", "Size"):
                socket = glow.inputs.get(name)
                if socket is not None:
                    box.prop(socket, "default_value", text=name)
        layout.operator("ant_trail.setup_glow", icon="SHADING_RENDERED")


class ANTTRAIL_PT_advanced(bpy.types.Panel):

    bl_label = "Quality and Utilities"
    bl_idname = "ANTTRAIL_PT_advanced"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ant Trail"
    bl_parent_id = "ANTTRAIL_PT_main"
    bl_options = {"DEFAULT_CLOSED"}
    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        modifier = _current_modifier(context)
        if modifier is not None:
            for name in (
                "Curve Resolution",
                "Tube Sides",
                "Pulse Detail",
                "Surface Samples",
                "Realize Instances",
            ):
                _draw_input(layout, modifier, name)
            if get_value(modifier, "Surface Mode"):
                vertices = get_value(
                    modifier,
                    "Tube Sides",
                ) * get_value(modifier, "Surface Samples")
                layout.label(text=f"Surface side vertices: {vertices:,}")
                layout.label(text="Blur width also changes with mesh sampling.")
            for name in (
                "Pulse Material",
                "Alternate Pulse Material",
                "Tube Material",
                "Surface Material",
            ):
                _draw_input(layout, modifier, name)
            layout.operator("ant_trail.refresh_surface")
            layout.operator("ant_trail.unique_materials")
            layout.operator("ant_trail.remove")
        if find_modifier(context.object) is not None:
            layout.operator("ant_trail.repair", icon="FILE_REFRESH")
        options = context.scene.ant_trail_create
        if (not options.live_update and _is_generated_preset_object(context.object)):
            layout.operator("ant_trail.rebuild", icon="FILE_REFRESH")
        layout.operator("ant_trail.demo_scene")


CLASSES = (
    ANTTRAIL_PT_main,
    ANTTRAIL_PT_ant_parameters,
    ANTTRAIL_PT_curve_parameters,
    ANTTRAIL_PT_paths,
    ANTTRAIL_PT_glow,
    ANTTRAIL_PT_advanced,
)
