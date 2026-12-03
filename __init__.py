# SPDX-License-Identifier: GPL-3.0-or-later
"""This script registers the Ant Trail Curves extension with Blender."""

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty

from . import operators, panels
from .defaults import ARROW_DIRECTION_ITEMS, SHAPE_ITEMS
from .glow import _get_fog_glow, _set_fog_glow
from .settings import ANTTRAIL_PG_ant_defaults, ANTTRAIL_PG_creation
from .trail import _get_arrow_direction, _get_shape, _set_arrow_direction, _set_shape


CLASSES = (
    ANTTRAIL_PG_creation,
    ANTTRAIL_PG_ant_defaults,
    *operators.CLASSES,
    *panels.CLASSES,
)
_registered_properties = []
_menu_registered = False


def draw_add_menu(self, context):
    self.layout.separator()
    self.layout.operator("ant_trail.create", text="Ant Trail Curve", icon="CURVE_BEZCURVE")


def register():
    global _menu_registered
    if _menu_registered:
        return
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
        properties = (
            (bpy.types.Scene, "ant_trail_create", PointerProperty(type=ANTTRAIL_PG_creation)),
            (bpy.types.Scene, "ant_trail_ant_defaults", PointerProperty(type=ANTTRAIL_PG_ant_defaults)),
            (bpy.types.Scene, "ant_trail_fog_glow", BoolProperty(
                name="Fog Glow", get=_get_fog_glow, set=_set_fog_glow,
            )),
            (bpy.types.Object, "ant_trail_shape", EnumProperty(
                name="Ant Shape", items=SHAPE_ITEMS, get=_get_shape, set=_set_shape,
            )),
            (bpy.types.Object, "ant_trail_arrow_direction", EnumProperty(
                name="Arrow Direction", items=ARROW_DIRECTION_ITEMS,
                get=_get_arrow_direction, set=_set_arrow_direction,
            )),
        )
        for owner, name, prop in properties:
            setattr(owner, name, prop)
            _registered_properties.append((owner, name))
        bpy.types.VIEW3D_MT_curve_add.append(draw_add_menu)
    except Exception:
        unregister()
        raise
    else:
        _menu_registered = True


def unregister():
    global _menu_registered
    if _menu_registered:
        bpy.types.VIEW3D_MT_curve_add.remove(draw_add_menu)
        _menu_registered = False
    while _registered_properties:
        owner, name = _registered_properties.pop()
        delattr(owner, name)
    for cls in reversed(CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
