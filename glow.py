# SPDX-License-Identifier: GPL-3.0-or-later
"""This script manages the scene's Fog Glow compositor effect."""

import bpy

from .defaults import (
    FOG_GLOW_DEFAULTS,
    GLOW_TAG,
)
from .common import (
    _node,
    enable_preview,
    log_error,
)


GLOW_ERRORS: dict[str, str] = {}
GLOW_NAME = "Ant Trail | Fog Glow"


def _glow_in_stack(scene):
    existing = (None, None)
    for effect in reversed(tuple(scene.compositor_effects)):
        tree = effect.node_group
        if tree is None:
            continue
        outputs = [
            node for node in tree.nodes
            if node.bl_idname == "NodeGroupOutput" and node.is_active_output
        ]
        if not outputs:
            continue
        pending = [link.from_node for link in outputs[0].inputs[0].links]
        visited = set()
        while pending:
            node = pending.pop()
            if node in visited:
                continue
            visited.add(node)
            if node.bl_idname == "CompositorNodeGlare":
                mode = node.inputs["Type"]
                if node.get(GLOW_TAG):
                    return effect, node
                if existing[1] is None and not mode.is_linked and mode.default_value == "Fog Glow":
                    existing = effect, node
            for socket in node.inputs:
                pending.extend(link.from_node for link in socket.links)
    return existing


find_glow = lambda scene: _glow_in_stack(scene)[1]


def setup_glow(scene, enabled=True):
    effect, glow = _glow_in_stack(scene)
    if glow is None:
        if not enabled:
            return None
        tree = bpy.data.node_groups.new(GLOW_NAME, "CompositorNodeTree")
        effect = None
        try:
            for direction in ("INPUT", "OUTPUT"):
                tree.interface.new_socket(name="Image", in_out=direction, socket_type="NodeSocketColor")
            source = _node(tree, "NodeGroupInput", "Previous Effect", 0, 0)
            glow = _node(tree, "CompositorNodeGlare", GLOW_NAME, 250, 0)
            output = _node(tree, "NodeGroupOutput", "Compositor Output", 550, 0)
            glow.inputs["Type"].default_value = "Fog Glow"
            glow.inputs["Quality"].default_value = "Medium"
            for name, value in FOG_GLOW_DEFAULTS.items():
                glow.inputs[name].default_value = value
            glow[GLOW_TAG] = True
            tree[GLOW_TAG] = True
            tree.links.new(source.outputs["Image"], glow.inputs["Image"])
            tree.links.new(glow.outputs["Image"], output.inputs["Image"])
            effect = scene.compositor_effects.new(GLOW_NAME)
            effect.node_group = tree
        except Exception:
            if effect is not None:
                scene.compositor_effects.remove(effect)
            bpy.data.node_groups.remove(tree)
            raise
    else:
        tree = effect.node_group
        if tree.users - int(tree.use_fake_user) > 1:
            name = glow.name
            tree = tree.copy()
            effect.node_group = tree
            glow = tree.nodes[name]
        if enabled and glow.get(GLOW_TAG) and not glow.inputs["Type"].is_linked:
            glow.inputs["Type"].default_value = "Fog Glow"

    glow.mute = not enabled
    if enabled:
        scene.render.use_compositing = True
        if tree.get(GLOW_TAG):
            effect.enable_for_render = True
            effect.enable_for_preview = True
    tree.update_tag()
    scene.update_tag()
    GLOW_ERRORS.pop(scene.name_full, None)
    return glow


def _get_fog_glow(scene):
    effect, glow = _glow_in_stack(scene)
    return bool(
        glow is not None and not glow.mute and scene.render.use_compositing
        and glow.inputs["Type"].default_value == "Fog Glow"
        and (effect.enable_for_render or effect.enable_for_preview)
    )


def _set_fog_glow(scene, value):
    try:
        setup_glow(scene, value)
        if value and bpy.context.scene == scene:
            enable_preview(bpy.context)
    except Exception as error:
        GLOW_ERRORS[scene.name_full] = str(error)
        log_error("Fog Glow toggle failed", error)
