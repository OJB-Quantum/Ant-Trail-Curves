# SPDX-License-Identifier: GPL-3.0-or-later
"""This script provides node placement, diagnostics, and viewport preview."""

import traceback
from typing import Any

import bpy

from .defaults import (
    ADDON_VERSION_TEXT,
    DEFAULTS,
    ERROR_TEXT_NAME,
    REPAIR_TEXT_NAME,
)


def _node(tree, kind, label, x=0, y=0):
    node = tree.nodes.new(kind)
    node.name = node.label = label
    node.location = (x, y)
    node.width = 180
    return node


def _report_text(name, message):
    print(message)
    try:
        text = bpy.data.texts.get(name) or bpy.data.texts.new(name)
        text.clear()
        text.write(message)
    except (AttributeError, RuntimeError) as error:
        print(f"Could not write {name}: {error}")


def _record_repair(obj, source_group, restored, warnings):
    reset = ", ".join(name for name in DEFAULTS if name not in restored) or "none"
    lines = [
        f"Ant Trail Curves {ADDON_VERSION_TEXT}",
        f"Object: {obj.name}",
        f"Source group: {source_group}",
        f"Controls initialized from defaults: {reset}",
        "Source curve control points were kept.",
        *warnings,
    ]
    _report_text(REPAIR_TEXT_NAME, "\n".join(lines) + "\n")


def log_error(stage, error):
    trace = "".join(traceback.format_exception(error))
    _report_text(ERROR_TEXT_NAME, f"Blender {bpy.app.version_string}\n{stage}\n\n{trace}")
    return f"{stage}: {error}. Details: {ERROR_TEXT_NAME}."


def enable_preview(context: Any) -> int:
    changed = 0
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                shading = area.spaces.active.shading
                if shading.type in {"SOLID", "WIREFRAME"}:
                    shading.type = "MATERIAL"
                if hasattr(shading, "use_compositor"):
                    shading.use_compositor = "ALWAYS"
                area.tag_redraw()
                changed += 1
    return changed
