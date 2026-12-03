# SPDX-License-Identifier: GPL-3.0-or-later
"""This script loads the Geometry Nodes asset and manages trail modifiers and materials."""

import math
from pathlib import Path
from typing import Any

import bpy

from .defaults import (
    ALT_MASK_ATTRIBUTE,
    ALT_PULSE_COLOR,
    ALT_PULSE_STRENGTH,
    BACKGROUND_ATTRIBUTE,
    BACKUP_KEY,
    DEFAULTS,
    EMITTER_GROUP_NODE,
    GRAPH_REVISION,
    GRAPH_REVISION_KEY,
    GROUP_NAME,
    GROUP_SCHEMA,
    GROUP_TAG,
    MASK_ATTRIBUTE,
    MATERIAL_INPUTS,
    MAX_SPLINES_PER_OBJECT,
    MIN_LENGTH,
    PULSE_COLOR,
    PULSE_STRENGTH,
    SPLINE_COUNT_KEY,
    SUPPORTED_GROUP_TAGS,
    TUBE_COLOR,
    TUBE_STRENGTH,
)
from .common import (
    _node,
    _record_repair,
)


SOCKET_KINDS = {bool: "NodeSocketBool", int: "NodeSocketInt", float: "NodeSocketFloat"}
INPUT_TYPES = {
    "Geometry": "NodeSocketGeometry",
    **{name: SOCKET_KINDS[type(value)] for name, value in DEFAULTS.items()},
    **dict.fromkeys(MATERIAL_INPUTS, "NodeSocketMaterial"),
}
INPUT_NAMES = (*DEFAULTS, *MATERIAL_INPUTS)


def input_binding(modifier, name):
    for item in modifier.node_group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == name:
            binding = getattr(modifier.properties.inputs, item.identifier, None)
            if binding is not None and hasattr(binding, "value"):
                return binding
            break
    raise RuntimeError(f"Missing Ant Trail input {name!r}. Use Repair Trail Inputs.")


get_value = lambda modifier, name: input_binding(modifier, name).value


def set_value(modifier, name, value):
    input_binding(modifier, name).value = value
    modifier.id_data.update_tag()


def require_modifier_bindings(modifier):
    for name in INPUT_NAMES:
        input_binding(modifier, name)


def _saved_input_values(modifier):
    values, warnings = {}, []
    if modifier is not None and modifier.node_group is not None:
        for name in INPUT_NAMES:
            try:
                values[name] = get_value(modifier, name)
            except (RuntimeError, AttributeError, TypeError, ValueError) as error:
                warnings.append(f"{name}: {error}")
    return values, warnings


def _check_source(obj: Any) -> None:
    if obj is None or obj.type != "CURVE":
        raise ValueError("Select a Bezier, NURBS, or poly curve object.")
    if obj.library is not None or obj.data.library is not None:
        raise ValueError("Create a local editable copy of this linked curve first.")
    count = len(obj.data.splines)
    if count < 1 or count > MAX_SPLINES_PER_OBJECT:
        raise ValueError(
            f"Use between 1 and {MAX_SPLINES_PER_OBJECT} splines per object."
        )
    for index, spline in enumerate(obj.data.splines, 1):
        if spline.type not in {"BEZIER", "NURBS", "POLY"}:
            raise ValueError(f"Spline {index} uses unsupported type {spline.type}.")
        points = spline.bezier_points if spline.type == "BEZIER" else spline.points
        if len(points) < 2 or spline.calc_length(resolution=64) < MIN_LENGTH:
            raise ValueError(
                f"Spline {index} needs at least two points and positive length."
            )
    if obj.data.bevel_object is not None or obj.data.taper_object is not None:
        raise ValueError(
            "Clear custom bevel/taper objects before attaching this effect."
        )


def group_is_current(tree):
    if (tree is None or tree.bl_idname != "GeometryNodeTree"
            or tree.get(GROUP_TAG) != GROUP_SCHEMA
            or tree.get(GRAPH_REVISION_KEY) != GRAPH_REVISION):
        return False

    sockets = [item for item in tree.interface.items_tree if item.item_type == "SOCKET"]
    inputs = {item.name: item.socket_type for item in sockets if item.in_out == "INPUT"}
    outputs = [(item.name, item.socket_type) for item in sockets if item.in_out == "OUTPUT"]
    if (inputs != INPUT_TYPES or outputs != [("Geometry", "NodeSocketGeometry")]
            or len(sockets) != len(INPUT_TYPES) + 1
            or len({item.identifier for item in sockets}) != len(sockets)):
        return False

    controls = tree.nodes.get("Trail Controls")
    output = tree.nodes.get("Ant Trail Output")
    if (controls is None or controls.bl_idname != "NodeGroupInput"
            or output is None or output.bl_idname != "NodeGroupOutput"
            or not output.is_active_output or not output.inputs["Geometry"].is_linked):
        return False
    if any(not controls.outputs[name].is_linked for name in INPUT_TYPES):
        return False

    count = tree.get(SPLINE_COUNT_KEY, 1)
    if not isinstance(count, int) or not 1 <= count <= MAX_SPLINES_PER_OBJECT:
        return False
    if count == 1:
        return True

    checked_cores = set()
    for index in range(1, count + 1):
        child = tree.nodes.get(f"Trail for Spline {index}")
        if child is None or child.bl_idname != "GeometryNodeGroup":
            return False
        core = child.node_tree
        if core is None or core.get(SPLINE_COUNT_KEY, 1) != 1:
            return False
        if core not in checked_cores:
            if not group_is_current(core):
                return False
            checked_cores.add(core)
        if not child.outputs["Geometry"].is_linked or any(
            not child.inputs[name].is_linked for name in INPUT_TYPES
        ):
            return False
    return True


def build_object_node_group(spline_count, *, force_rebuild=False):
    core = None
    if not force_rebuild:
        for tree in bpy.data.node_groups:
            count = tree.get(SPLINE_COUNT_KEY, 1)
            if count in (1, spline_count) and group_is_current(tree):
                if count == spline_count:
                    return tree
                core = tree

    loaded_core = core is None
    if loaded_core:
        asset = Path(__file__).with_name("ant_trail_geometry.blend")
        if not asset.is_file():
            raise FileNotFoundError(f"Bundled Ant Trail geometry is missing: {asset.name}")
        with bpy.data.libraries.load(str(asset)) as (available, loaded):
            if GROUP_NAME not in available.node_groups:
                raise RuntimeError("The Ant Trail Geometry Nodes asset is incomplete.")
            loaded.node_groups = [GROUP_NAME]
        core = loaded.node_groups[0]
        if not group_is_current(core):
            if core is not None:
                bpy.data.node_groups.remove(core)
            raise RuntimeError("The bundled Ant Trail graph has missing inputs or links.")
        core.use_fake_user = False
    if spline_count == 1:
        return core

    tree = core.copy()
    try:
        tree.name = f"{GROUP_NAME} | {spline_count} Splines"
        tree[SPLINE_COUNT_KEY] = spline_count
        tree.nodes.clear()
        controls = _node(tree, "NodeGroupInput", "Trail Controls", 0, 0)
        index = _node(tree, "GeometryNodeInputIndex", "Source Spline Index", 0, -420)
        join = _node(tree, "GeometryNodeJoinGeometry", "All Spline Trails", 1040, 0)
        output = _node(tree, "NodeGroupOutput", "Ant Trail Output", 1290, 0)
        links = tree.links
        for number in range(spline_count):
            label = number + 1
            y = -360 * number
            test = _node(tree, "ShaderNodeMath", f"Select Spline {label}", 240, y)
            test.operation = "COMPARE"
            test.inputs[1].default_value = number
            links.new(index.outputs[0], test.inputs[0])
            separate = _node(
                tree, "GeometryNodeSeparateGeometry", f"Isolate Spline {label}", 490, y
            )
            separate.domain = "CURVE"
            links.new(controls.outputs["Geometry"], separate.inputs["Geometry"])
            links.new(test.outputs[0], separate.inputs["Selection"])
            child = _node(tree, "GeometryNodeGroup", f"Trail for Spline {label}", 750, y)
            child.node_tree = core
            links.new(separate.outputs["Selection"], child.inputs["Geometry"])
            for name in INPUT_NAMES:
                links.new(controls.outputs[name], child.inputs[name])
            links.new(child.outputs["Geometry"], join.inputs["Geometry"])
        links.new(join.outputs["Geometry"], output.inputs["Geometry"])
        output.is_active_output = True
        tree.interface_update(bpy.context)
        if not group_is_current(tree):
            raise RuntimeError("The multi-spline trail graph has missing inputs or links.")
    except Exception:
        bpy.data.node_groups.remove(tree)
        if loaded_core and not core.users:
            bpy.data.node_groups.remove(core)
        raise
    return tree


def emission_node(material):
    if material is None or material.node_tree is None:
        return None
    nodes = material.node_tree.nodes
    direct = nodes.get("Ant Trail Emission")
    if direct is not None:
        return direct
    group = nodes.get(EMITTER_GROUP_NODE)
    if group is not None and group.node_tree is not None:
        return group.node_tree.nodes.get("Ant Trail Emission")
    return None


def ensure_emitter_group(material):
    material_tree = material.node_tree
    source = material_tree.nodes.get(EMITTER_GROUP_NODE)
    if source is not None and source.node_tree is not None:
        return source.node_tree
    emission = emission_node(material)
    if emission is None:
        raise ValueError("Use a managed Ant Trail emission material.")
    tree = bpy.data.node_groups.new(f"{material.name} | Emitter", "ShaderNodeTree")
    tree.interface.new_socket(name="Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    emit = _node(tree, "ShaderNodeEmission", "Ant Trail Emission")
    for name in ("Color", "Strength"):
        emit.inputs[name].default_value = emission.inputs[name].default_value
    output = _node(tree, "NodeGroupOutput", "Emission Output", 260, 0)
    tree.links.new(emit.outputs["Emission"], output.inputs["Shader"])

    if source is None:
        source = _node(material_tree, "ShaderNodeGroup", EMITTER_GROUP_NODE)
    source.node_tree = tree
    for link in tuple(emission.outputs["Emission"].links):
        material_tree.links.new(source.outputs["Shader"], link.to_socket)
    material_tree.nodes.remove(emission)
    return tree


def make_material(name, color, strength):
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    tree = material.node_tree
    tree.nodes.clear()
    emission = _node(tree, "ShaderNodeEmission", "Ant Trail Emission")
    emission.inputs["Color"].default_value = color
    emission.inputs["Strength"].default_value = strength
    output = _node(tree, "ShaderNodeOutputMaterial", "Material Output", 280, 0)
    tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    ensure_emitter_group(material)
    return material


def make_surface_material(pulse, alternate_pulse, tube, name):
    layers = (
        (BACKGROUND_ATTRIBUTE, tube, "Tube"),
        (MASK_ATTRIBUTE, pulse, "Primary Ants"),
        (ALT_MASK_ATTRIBUTE, alternate_pulse, "Alternate Ants"),
    )
    emitters = [ensure_emitter_group(material) for _, material, _ in layers]
    material = bpy.data.materials.new(name)
    material.surface_render_method = "DITHERED"
    tree = material.node_tree
    tree.nodes.clear()
    transparent = _node(tree, "ShaderNodeBsdfTransparent", "Hidden Tube", -260, 0)
    surface = transparent.outputs["BSDF"]
    for index, ((attribute, _, label), emitter) in enumerate(zip(layers, emitters)):
        x = index * 480
        mask = _node(tree, "ShaderNodeAttribute", f"{label} Mask", x, 330)
        mask.attribute_name = attribute
        source = _node(tree, "ShaderNodeGroup", f"{label} Emission", x, -230)
        source.node_tree = emitter
        mix = _node(tree, "ShaderNodeMixShader", f"Mix {label}", x + 240, 0)
        for value, socket in zip((mask.outputs["Fac"], surface, source.outputs["Shader"]),
                                 mix.inputs):
            tree.links.new(value, socket)
        surface = mix.outputs["Shader"]
    output = _node(tree, "ShaderNodeOutputMaterial", "Surface Output", 1440, 0)
    tree.links.new(surface, output.inputs["Surface"])
    return material


def find_modifier(obj: Any) -> Any:
    if obj is None:
        return None
    for modifier in obj.modifiers:
        if modifier.type == "NODES" and modifier.node_group is not None:
            if modifier.node_group.get(GROUP_TAG) in SUPPORTED_GROUP_TAGS:
                return modifier
    return None


def refresh_surface_material(modifier: Any) -> None:
    pulse = get_value(modifier, "Pulse Material")
    alternate = get_value(modifier, "Alternate Pulse Material")
    tube = get_value(modifier, "Tube Material")
    if pulse is None or alternate is None or tube is None:
        raise ValueError("Assign both pulse materials and the tube material first.")
    existing = get_value(modifier, "Surface Material")
    name = f"{modifier.id_data.name} | Surface"
    surface = make_surface_material(pulse, alternate, tube, name)
    set_value(modifier, "Surface Material", surface)
    if existing is not None and existing.users == 0:
        bpy.data.materials.remove(existing)


def normalized_input_values(
    saved_values: dict, source_revision: str
) -> tuple[dict, list[str]]:
    values = dict(saved_values)
    messages = []
    if source_revision == GRAPH_REVISION:
        return values, messages
    if values.get("Bend Ants", False):
        values["Bend Ants"] = False
        messages.append("Bend Ants was disabled for rigid path-following.")
    spacing_defaults = (
        not values.get("Fit Spacing", False)
        and int(values.get("Pulse Count", 32)) == 32
        and math.isclose(
            float(values.get("Target Spacing", 0.45)),
            0.45,
            rel_tol=0.0,
            abs_tol=1.0e-9,
        )
    )
    if spacing_defaults:
        values["Fit Spacing"] = True
        messages.append("Fit Spacing was enabled.")
    length = values.get("Pulse Length")
    if (isinstance(length, (int, float))
            and math.isclose(length, 0.16, rel_tol=0.0, abs_tol=1.0e-6)):
        values["Pulse Length"] = DEFAULTS["Pulse Length"]
        messages.append("Pulse Length was initialized to 0.25.")
    return values, messages


def attach_trail(obj: Any, *, force_rebuild: bool = False) -> Any:
    _check_source(obj)
    modifier = find_modifier(obj)
    spline_count = len(obj.data.splines)
    if (modifier is not None and group_is_current(modifier.node_group)
            and int(modifier.node_group.get(SPLINE_COUNT_KEY, 1)) == spline_count):
        if not force_rebuild:
            try:
                require_modifier_bindings(modifier)
            except RuntimeError:
                force_rebuild = True
            else:
                return modifier
    source_group = modifier.node_group if modifier is not None else None
    saved_values, recovery_warnings = _saved_input_values(modifier)
    source_revision = source_group.get(GRAPH_REVISION_KEY, "") if source_group else ""
    restored_values, changes = normalized_input_values(saved_values, source_revision)
    recovery_warnings.extend(changes)
    group = build_object_node_group(spline_count, force_rebuild=force_rebuild)
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    curve = obj.data
    backup = obj.get(BACKUP_KEY)
    had_backup = backup is not None
    if backup is None:
        backup = {name: getattr(curve, name) for name in (
            "dimensions", "bevel_depth", "bevel_resolution", "bevel_mode",
            "extrude", "fill_mode", "use_fill_caps",
        )}
        obj[BACKUP_KEY] = backup
    created = modifier is None
    materials = []
    try:
        curve.dimensions = "3D"
        curve.bevel_mode = "ROUND"
        curve.bevel_depth = 0.0
        curve.extrude = 0.0
        curve.fill_mode = "FULL"
        if created:
            modifier = obj.modifiers.new("Ant Trail Curves", "NODES")
        modifier.node_group = group
        group.interface_update(bpy.context)
        require_modifier_bindings(modifier)
        modifier.show_in_editmode = True
        modifier.show_on_cage = False
        for name, default in DEFAULTS.items():
            set_value(modifier, name, restored_values.get(name, default))
        if created and backup["bevel_depth"] > 0.0:
            set_value(modifier, "Tube Radius", backup["bevel_depth"])
            set_value(modifier, "Pulse Radius", 2.6 * backup["bevel_depth"])
        for key, label, color, strength in (
            ("Pulse Material", "Ants", PULSE_COLOR, PULSE_STRENGTH),
            (
                "Alternate Pulse Material",
                "Alternate Ants",
                ALT_PULSE_COLOR,
                ALT_PULSE_STRENGTH,
            ),
            ("Tube Material", "Tube", TUBE_COLOR, TUBE_STRENGTH),
        ):
            material = saved_values.get(key)
            if material is None:
                material = make_material(
                    f"{obj.name} | {label}",
                    color,
                    strength,
                )
                materials.append(material)
            else:
                ensure_emitter_group(material)
            set_value(modifier, key, material)
        surface = make_surface_material(
            get_value(modifier, "Pulse Material"),
            get_value(modifier, "Alternate Pulse Material"),
            get_value(modifier, "Tube Material"),
            f"{obj.name} | Surface",
        )
        materials.append(surface)
        set_value(modifier, "Surface Material", surface)
        if len(obj.modifiers) > 1 and obj.modifiers[0] != modifier:
            with bpy.context.temp_override(object=obj, active_object=obj):
                result = bpy.ops.object.modifier_move_to_index(
                    modifier=modifier.name,
                    index=0,
                )
            if "FINISHED" not in result:
                raise RuntimeError(
                    "Move the Ant Trail modifier to the top of its stack."
                )
        if source_group is not None:
            _record_repair(obj, source_group.name, restored_values, recovery_warnings)
        return modifier
    except Exception:
        if created and modifier is not None:
            obj.modifiers.remove(modifier)
            curve.dimensions = backup["dimensions"]
            for name, value in backup.items():
                if name != "dimensions":
                    setattr(curve, name, value)
        elif modifier is not None:
            modifier.node_group = source_group
            for name, value in saved_values.items():
                try:
                    set_value(modifier, name, value)
                except Exception as restore_error:
                    print(
                        f"Ant Trail rollback failed for {name}: {restore_error}"
                    )
        if created and not had_backup and BACKUP_KEY in obj:
            del obj[BACKUP_KEY]
        for material in materials:
            if material.users == 0:
                bpy.data.materials.remove(material)
        raise


def _object_trail(obj):
    modifier = find_modifier(obj)
    if modifier is not None and group_is_current(modifier.node_group):
        return modifier
    return None


def _get_shape(obj):
    modifier = _object_trail(obj)
    return max(0, min(8, int(get_value(modifier, "Pulse Shape")))) if modifier else 0


def _set_shape(obj, value):
    modifier = _object_trail(obj)
    if modifier is not None:
        set_value(modifier, "Pulse Shape", value)


def _get_arrow_direction(obj):
    modifier = _object_trail(obj)
    if modifier is None:
        return 0
    if get_value(modifier, "Arrow Alternate"):
        return 2
    return int(get_value(modifier, "Arrow Reverse"))


def _set_arrow_direction(obj, value):
    modifier = _object_trail(obj)
    if modifier is not None:
        set_value(modifier, "Arrow Alternate", value == 2)
        set_value(modifier, "Arrow Reverse", value == 1)


def _current_modifier(context: Any) -> Any:
    modifier = find_modifier(context.object)
    if (modifier is not None and group_is_current(modifier.node_group)
            and context.object.type == "CURVE"
            and int(modifier.node_group.get(SPLINE_COUNT_KEY, 1))
            == len(context.object.data.splines)):
        return modifier
    return None
