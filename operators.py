# SPDX-License-Identifier: GPL-3.0-or-later
"""This script implements the Ant Trail actions registered with Blender."""

from typing import Any

import bpy

from . import paths
from .defaults import (
    ADDON_VERSION_TEXT,
    BACKUP_KEY,
    BATCH_TEXT_NAME,
    DEFAULTS,
    DEFAULT_PRESET,
    EMITTER_GROUP_NODE,
    GENERATED_PRESET_KEY,
    PRESET_DEFAULTS,
    PRESET_ITEMS,
)
from .common import (
    _report_text,
    enable_preview,
    log_error,
)
from .trail import (
    _current_modifier,
    _object_trail,
    attach_trail,
    find_modifier,
    get_value,
    refresh_surface_material,
    set_value,
)
from .paths import (
    _live_update_preset,
    _replace_generated_preset_path,
    creation_values,
    make_curve_data,
)
from .glow import (
    find_glow,
    setup_glow,
)
from .settings import (
    ant_template_snapshot,
    apply_snapshot_to_modifier,
    load_active_trail_into_defaults,
    modifier_snapshot,
)


def create_curve(context: Any, preset: str = DEFAULT_PRESET) -> Any:
    values = creation_values(context.scene)
    label = next(item[1] for item in PRESET_ITEMS if item[0] == preset)
    name = f"Ant Trail | {label}"
    data = make_curve_data(preset, values, name)
    obj = bpy.data.objects.new(name, data)
    context.collection.objects.link(obj)
    obj.location = context.scene.cursor.location
    for selected in context.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    try:
        modifier = attach_trail(obj)
        if hasattr(context.scene, "ant_trail_ant_defaults"):
            apply_snapshot_to_modifier(modifier, ant_template_snapshot(context.scene))
        set_value(modifier, "Fillet Corners", values["fillet"])
        set_value(modifier, "Fillet Radius", values["fillet_radius"])
        set_value(modifier, "Fillet Subdivisions", values["fillet_subdivisions"])
        obj["ant_trail_preset"] = preset
        obj["ant_trail_preset_settings"] = values
        obj[GENERATED_PRESET_KEY] = True
    except Exception:
        bpy.data.objects.remove(obj, do_unlink=True)
        if data.users == 0:
            bpy.data.curves.remove(data)
        raise
    return obj


_poll_object_mode = classmethod(lambda cls, context: context.mode == "OBJECT")
_poll_current_trail = classmethod(lambda cls, context: _current_modifier(context) is not None)
_poll_managed_trail = classmethod(lambda cls, context: _object_trail(context.object) is not None)
_poll_edit_trail = classmethod(
    lambda cls, context: context.mode == "OBJECT" and context.object is not None
    and context.object.type == "CURVE" and find_modifier(context.object) is not None
)


class ANTTRAIL_OT_create(bpy.types.Operator):

    bl_idname = "ant_trail.create"
    bl_label = "Add Selected Preset"
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_object_mode
    def execute(self, context: Any) -> set[str]:
        try:
            obj = create_curve(context, context.scene.ant_trail_create.preset)
        except Exception as error:
            self.report({"ERROR"}, log_error("Curve creation failed", error))
            return {"CANCELLED"}
        try:
            if find_glow(context.scene) is None:
                setup_glow(context.scene)
            enable_preview(context)
        except Exception as error:
            self.report(
                {"WARNING"},
                log_error("Trail created; preview setup failed", error),
            )
        self.report(
            {"INFO"},
            f"Created {obj.name}. Space plays the animation.",
        )
        return {"FINISHED"}


def apply_to_curve_objects(
    objects: Any,
    snapshot: dict[str, Any] | None = None,
) -> dict[str, list]:
    result = {"applied": [], "skipped": [], "failed": []}
    seen = set()
    for obj in tuple(objects):
        identity = obj.as_pointer() if hasattr(obj, "as_pointer") else id(obj)
        if identity in seen:
            continue
        seen.add(identity)
        if getattr(obj, "type", None) != "CURVE":
            result["skipped"].append((obj.name, "Object type is outside CURVE."))
            continue
        try:
            modifier = attach_trail(obj)
            if snapshot is not None:
                apply_snapshot_to_modifier(modifier, snapshot)
        except ValueError as error:
            result["skipped"].append((obj.name, str(error)))
        except Exception as error:
            message = log_error(f"Attach failed on {obj.name}", error)
            result["failed"].append((obj.name, message))
        else:
            result["applied"].append(obj.name)
    return result


def record_batch_result(result: dict[str, list], source: str = "") -> None:
    lines = [f"Ant Trail Curves {ADDON_VERSION_TEXT}", "Apply to Selected Curves", ""]
    if source:
        lines.append(f"Settings source: {source}")
        lines.append("")
    lines.extend(f"Applied: {name}" for name in result["applied"])
    for status in ("skipped", "failed"):
        lines.extend(
            f"{status.title()}: {name}: {reason}"
            for name, reason in result[status]
        )
    _report_text(BATCH_TEXT_NAME, "\n".join(lines) + "\n")


class ANTTRAIL_OT_attach_selected_curve(bpy.types.Operator):

    bl_idname = "ant_trail.attach_selected_curve"
    bl_label = "Attach to Selected Curve"
    bl_description = (
        "Attach the Ant Trail effect to the active curve and use the Ant Trail "
        "tool-menu defaults for a plain curve"
    )
    bl_options = {"REGISTER", "UNDO"}
    @classmethod
    def poll(cls, context: Any) -> bool:
        return (
            context.mode == "OBJECT"
            and context.object is not None
            and context.object.type == "CURVE"
        )
    def execute(self, context: Any) -> set[str]:
        obj = context.object
        existing = find_modifier(obj)
        try:
            modifier = attach_trail(obj)
            if existing is None:
                apply_snapshot_to_modifier(
                    modifier, ant_template_snapshot(context.scene)
                )
            enable_preview(context)
        except Exception as error:
            self.report({"ERROR"}, log_error("Attach trail failed", error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Attached Ant Trail to {obj.name}.")
        return {"FINISHED"}


class ANTTRAIL_OT_attach(bpy.types.Operator):

    bl_idname = "ant_trail.attach"
    bl_label = "Apply Ant Trail to Selected Curves"
    bl_description = (
        "Apply the active trail's settings to all selected curves. If the active "
        "object is a plain curve, use the Ant Geometry and Parameters defaults"
    )
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_object_mode
    def execute(self, context: Any) -> set[str]:
        curves = [obj for obj in context.selected_objects if obj.type == "CURVE"]
        if not curves:
            self.report({"WARNING"}, "Select at least one editable curve object.")
            return {"CANCELLED"}
        active_modifier = _current_modifier(context)
        if active_modifier is not None and context.object in curves:
            snapshot = modifier_snapshot(active_modifier)
        else:
            snapshot = ant_template_snapshot(context.scene)
        result = apply_to_curve_objects(curves, snapshot=snapshot)
        record_batch_result(result, source=snapshot.get("source", ""))
        applied = len(result["applied"])
        skipped = len(result["skipped"])
        failed = len(result["failed"])
        message = (
            f"Applied to {applied} curve object(s); "
            f"skipped {skipped}; failed {failed}."
        )
        if skipped or failed:
            message += f" Details: {BATCH_TEXT_NAME}."
        if applied:
            self.report({"WARNING"} if skipped or failed else {"INFO"}, message)
            return {"FINISHED"}
        self.report({"WARNING"}, message)
        return {"CANCELLED"}


class ANTTRAIL_OT_load_active_defaults(bpy.types.Operator):

    bl_idname = "ant_trail.load_active_defaults"
    bl_label = "Load Active Trail into Defaults"
    bl_description = (
        "Copy the active trail's shape, size, motion, surface, fillet, and emission "
        "settings into the Ant Trail tool-menu defaults"
    )
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_current_trail
    def execute(self, context: Any) -> set[str]:
        modifier = _current_modifier(context)
        load_active_trail_into_defaults(context.scene, modifier)
        self.report({"INFO"}, "Loaded active Ant Trail settings into tool-menu defaults.")
        return {"FINISHED"}


class ANTTRAIL_OT_repair(bpy.types.Operator):

    bl_idname = "ant_trail.repair"
    bl_label = "Repair Trail Inputs"
    bl_description = (
        "Build a fresh complete node group, preserve readable settings, "
        "and retain the selected curve's control points"
    )
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_edit_trail
    def execute(self, context: Any) -> set[str]:
        try:
            attach_trail(context.object, force_rebuild=True)
        except Exception as error:
            self.report({"ERROR"}, log_error("Trail input repair failed", error))
            return {"CANCELLED"}
        self.report({"INFO"}, "Trail inputs repaired. Source curve points were kept.")
        return {"FINISHED"}


class ANTTRAIL_OT_rebuild(bpy.types.Operator):

    bl_idname = "ant_trail.rebuild"
    bl_label = "Force Refresh Selected Preset Path"
    bl_description = (
        "Force one source-path refresh if live preset updating is disabled"
    )
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_edit_trail
    def invoke(self, context: Any, event: Any) -> set[str]:
        return context.window_manager.invoke_confirm(self, event)
    def execute(self, context: Any) -> set[str]:
        obj = context.object
        try:
            preset = context.scene.ant_trail_create.preset
            values = creation_values(context.scene)
            _replace_generated_preset_path(obj, preset, values)
        except Exception as error:
            self.report({"ERROR"}, log_error("Path refresh failed", error))
            return {"CANCELLED"}
        return {"FINISHED"}


class ANTTRAIL_OT_load_preset(bpy.types.Operator):

    bl_idname = "ant_trail.load_preset"
    bl_label = "Load Selected Preset Settings"
    bl_options = {"REGISTER", "UNDO"}
    @classmethod
    def poll(cls, context: Any) -> bool:
        return (
            context.object is not None
            and "ant_trail_preset_settings" in context.object
        )
    def execute(self, context: Any) -> set[str]:
        options = context.scene.ant_trail_create
        stored = context.object["ant_trail_preset"]
        aliases = {
            "SQUARE_SPRING_LOOP": "LORENZ_OPEN",
        }
        preset = aliases.get(stored, stored)
        values = dict(PRESET_DEFAULTS)
        values.update(context.object["ant_trail_preset_settings"].items())
        saved_guard = paths.LIVE_PRESET_UPDATE_GUARD
        paths.LIVE_PRESET_UPDATE_GUARD = True
        try:
            options.preset = preset
            for key, value in values.items():
                if hasattr(options, key):
                    setattr(options, key, value)
        finally:
            paths.LIVE_PRESET_UPDATE_GUARD = saved_guard
        if options.live_update:
            _live_update_preset(options, context)
        return {"FINISHED"}


class ANTTRAIL_OT_glow(bpy.types.Operator):

    bl_idname = "ant_trail.setup_glow"
    bl_label = "Enable Glow / Material Preview"
    bl_options = {"REGISTER", "UNDO"}
    def execute(self, context: Any) -> set[str]:
        try:
            setup_glow(context.scene)
            enable_preview(context)
        except Exception as error:
            self.report({"ERROR"}, log_error("Glow preview failed", error))
            return {"CANCELLED"}
        return {"FINISHED"}


class ANTTRAIL_OT_unique_materials(bpy.types.Operator):

    bl_idname = "ant_trail.unique_materials"
    bl_label = "Make Materials Independent"
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_managed_trail
    def execute(self, context: Any) -> set[str]:
        modifier = find_modifier(context.object)
        try:
            for key in ("Pulse Material", "Alternate Pulse Material", "Tube Material"):
                material = get_value(modifier, key)
                if material is None:
                    continue
                independent = material.copy()
                source = independent.node_tree.nodes.get(EMITTER_GROUP_NODE)
                if source is not None:
                    source.node_tree = source.node_tree.copy()
                set_value(modifier, key, independent)
            refresh_surface_material(modifier)
        except Exception as error:
            self.report({"ERROR"}, log_error("Material copy failed", error))
            return {"CANCELLED"}
        return {"FINISHED"}


class ANTTRAIL_OT_refresh_surface(bpy.types.Operator):

    bl_idname = "ant_trail.refresh_surface"
    bl_label = "Reconnect Surface Materials"
    bl_options = {"REGISTER", "UNDO"}

    poll = _poll_current_trail
    def execute(self, context: Any) -> set[str]:
        try:
            refresh_surface_material(find_modifier(context.object))
        except Exception as error:
            self.report(
                {"ERROR"},
                log_error("Surface material reconnect failed", error),
            )
            return {"CANCELLED"}
        return {"FINISHED"}


class ANTTRAIL_OT_remove(bpy.types.Operator):

    bl_idname = "ant_trail.remove"
    bl_label = "Remove Trail Effect"
    bl_options = {"REGISTER", "UNDO"}
    @classmethod
    def poll(cls, context: Any) -> bool:
        return context.mode == "OBJECT" and find_modifier(context.object) is not None
    def execute(self, context: Any) -> set[str]:
        obj = context.object
        obj.modifiers.remove(find_modifier(obj))
        backup = obj.get(BACKUP_KEY)
        if backup is not None and obj.type == "CURVE":
            obj.data.dimensions = backup["dimensions"]
            for name, value in backup.items():
                if name != "dimensions":
                    setattr(obj.data, name, value)
            del obj[BACKUP_KEY]
        return {"FINISHED"}


class ANTTRAIL_OT_match_timeline(bpy.types.Operator):

    bl_idname = "ant_trail.match_timeline"
    bl_label = "Match Timeline to One Lap"
    bl_options = {"REGISTER", "UNDO"}
    @classmethod
    def poll(cls, context: Any) -> bool:
        modifier = find_modifier(context.object)
        return (modifier is not None
                and bool(get_value(modifier, "Use Loop Period")))
    def execute(self, context: Any) -> set[str]:
        modifier = find_modifier(context.object)
        frames = int(get_value(modifier, "Frames per Lap"))
        context.scene.frame_start = 1
        context.scene.frame_end = max(1, frames)
        context.scene.use_preview_range = False
        context.scene.frame_set(1)
        return {"FINISHED"}


class ANTTRAIL_OT_demo(bpy.types.Operator):

    bl_idname = "ant_trail.demo_scene"
    bl_label = "Create Separate Demo Scene"
    bl_options = {"REGISTER", "UNDO"}
    @classmethod
    def poll(cls, context: Any) -> bool:
        return context.window is not None and context.mode == "OBJECT"
    def execute(self, context: Any) -> set[str]:
        source_scene = context.window.scene
        scene = bpy.data.scenes.new("Ant Trail | Demo")
        context.window.scene = scene
        try:
            scene.render.engine = "CYCLES"
            scene.cycles.samples = 32
            scene.render.resolution_x = 1280
            scene.render.resolution_y = 720
            scene.render.resolution_percentage = 100
            scene.render.fps = 30
            scene.frame_end = DEFAULTS["Frames per Lap"]
            world = bpy.data.worlds.new("Ant Trail | Dark World")
            world.node_tree.nodes.get("Background").inputs["Color"].default_value = (
                0.001, 0.002, 0.005, 1.0,
            )
            scene.world = world
            create_curve(context, DEFAULT_PRESET)
            data = bpy.data.cameras.new("Ant Trail | Camera")
            camera = bpy.data.objects.new("Ant Trail | Camera", data)
            scene.collection.objects.link(camera)
            camera.location = (3.0, -8.0, 7.0)
            rotation = (-camera.location).to_track_quat("-Z", "Y")
            camera.rotation_euler = rotation.to_euler()
            data.type = "ORTHO"
            data.ortho_scale = 10.0
            scene.camera = camera
            setup_glow(scene)
            enable_preview(context)
        except Exception as error:
            context.window.scene = source_scene
            self.report(
                {"ERROR"},
                log_error("Demo stopped; partial scene retained", error),
            )
            return {"CANCELLED"}
        return {"FINISHED"}


CLASSES = (
    ANTTRAIL_OT_create,
    ANTTRAIL_OT_attach_selected_curve,
    ANTTRAIL_OT_attach,
    ANTTRAIL_OT_load_active_defaults,
    ANTTRAIL_OT_repair,
    ANTTRAIL_OT_rebuild,
    ANTTRAIL_OT_load_preset,
    ANTTRAIL_OT_glow,
    ANTTRAIL_OT_unique_materials,
    ANTTRAIL_OT_refresh_surface,
    ANTTRAIL_OT_remove,
    ANTTRAIL_OT_match_timeline,
    ANTTRAIL_OT_demo,
)
