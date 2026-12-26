
"""
Roblox-style 3D animated scene generator.
Run with:
blender -b --python src/blender_scene.py -- --output output/roblox_demo.mp4
"""

import bpy
import math
import os
import sys
import argparse
from mathutils import Vector


# ----------------------------
# SETTINGS
# ----------------------------

def get_arguments():
    args = sys.argv
    if "--" in args:
        args = args[args.index("--") + 1:]
    else:
        args = []

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        default="output/roblox_demo.mp4"
    )
    return parser.parse_args(args)


# ----------------------------
# MATERIALS
# ----------------------------

def make_material(name, color, roughness=0.75):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True

    principled = material.node_tree.nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = (*color, 1)
        principled.inputs["Roughness"].default_value = roughness

    return material


# ----------------------------
# OBJECT HELPERS
# ----------------------------

def make_cube(name, location, scale, material, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale

    bpy.ops.object.transform_apply(
        location=False,
        rotation=False,
        scale=True
    )

    obj.data.materials.append(material)

    if parent:
        obj.parent = parent

    return obj


def make_empty(name, location):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    return obj


def animate_swing(obj, angle):
    for frame, value in [
        (1, -angle),
        (13, angle),
        (25, -angle),
        (37, angle),
        (49, -angle),
    ]:
        obj.rotation_euler[0] = value
        obj.keyframe_insert(
            data_path="rotation_euler",
            index=0,
            frame=frame
        )

    if obj.animation_data and obj.animation_data.action:
        for curve in obj.animation_data.action.fcurves:
            curve.modifiers.new(type="CYCLES")


# ----------------------------
# ROBLOX CHARACTER
# ----------------------------

def create_character(materials):
    root = make_empty("Roblox_Character", (0, 0, 0))

    # Body
    make_cube(
        "Blue_Block_Torso",
        (0, 0, 2.0),
        (0.9, 0.45, 1.0),
        materials["blue"],
        root
    )

    # Head
    make_cube(
        "Block_Head",
        (0, -0.015, 2.85),
        (0.75, 0.65, 0.75),
        materials["skin"],
        root
    )

    # Hair
    make_cube(
        "Hair",
        (0, 0, 3.24),
        (0.78, 0.67, 0.18),
        materials["black"],
        root
    )

    # Simple face
    make_cube(
        "Left_Eye",
        (-0.16, -0.346, 2.91),
        (0.07, 0.025, 0.09),
        materials["black"],
        root
    )

    make_cube(
        "Right_Eye",
        (0.16, -0.346, 2.91),
        (0.07, 0.025, 0.09),
        materials["black"],
        root
    )

    make_cube(
        "Smile",
        (0, -0.352, 2.72),
        (0.18, 0.025, 0.035),
        materials["black"],
        root
    )

    # Arms
    left_arm = make_empty("Left_Arm_Pivot", (-0.57, 0, 2.42))
    left_arm.parent = root

    make_cube(
        "Left_Arm",
        (0, 0, -0.52),
        (0.3, 0.38, 0.95),
        materials["skin"],
        left_arm
    )

    right_arm = make_empty("Right_Arm_Pivot", (0.57, 0, 2.42))
    right_arm.parent = root

    make_cube(
        "Right_Arm",
        (0, 0, -0.52),
        (0.3, 0.38, 0.95),
        materials["skin"],
        right_arm
    )

    # Legs
    left_leg = make_empty("Left_Leg_Pivot", (-0.23, 0, 1.48))
    left_leg.parent = root

    make_cube(
        "Left_Leg",
        (0, 0, -0.52),
        (0.38, 0.42, 0.95),
        materials["black"],
        left_leg
    )

    right_leg = make_empty("Right_Leg_Pivot", (0.23, 0, 1.48))
    right_leg.parent = root

    make_cube(
        "Right_Leg",
        (0, 0, -0.52),
        (0.38, 0.42, 0.95),
        materials["black"],
        right_leg
    )

    # Running animation
    animate_swing(left_arm, 0.65)
    animate_swing(right_arm, -0.65)
    animate_swing(left_leg, -0.65)
    animate_swing(right_leg, 0.65)

    return root


# ----------------------------
# 3D ENVIRONMENT
# ----------------------------

def create_environment(materials):
    # Ground
    make_cube(
        "Large_Ground",
        (0, 2, -0.18),
        (30, 35, 0.3),
        materials["grass"]
    )

    # Road
    make_cube(
        "Road",
        (0, 0, -0.015),
        (5, 30, 0.08),
        materials["road"]
    )

    # Road markings
    for y in range(-12, 15, 4):
        make_cube(
            "Road_Marking",
            (0, y, 0.035),
            (0.12, 1.5, 0.025),
            materials["white"]
        )

    # Buildings
    for side in [-1, 1]:
        for i in range(4):
            y = i * 6 - 8
            height = 3.5 + (i % 2) * 2

            make_cube(
                "Blocky_Building",
                (side * 6, y, height / 2),
                (3, 3.5, height),
                materials["building"]
            )

            # Windows
            for z in [1.3, 2.3]:
                make_cube(
                    "Building_Window",
                    (side * 4.46, y, z),
                    (0.035, 0.7, 0.65),
                    materials["window"]
                )

    # Blocky trees
    for side in [-1, 1]:
        for y in [-7, 0, 7]:
            make_cube(
                "Tree_Trunk",
                (side * 4, y, 0.8),
                (0.4, 0.4, 1.6),
                materials["wood"]
            )

            make_cube(
                "Tree_Leaves",
                (side * 4, y, 2.0),
                (1.7, 1.7, 1.5),
                materials["leaves"]
            )


# ----------------------------
# LIGHTING AND CAMERA
# ----------------------------

def setup_camera():
    bpy.ops.object.camera_add(
        location=(6, -11, 6)
    )

    camera = bpy.context.object
    camera.name = "Cinematic_Camera"

    target = Vector((0, 0, 1.7))
    direction = target - camera.location

    camera.rotation_euler = direction.to_track_quat(
        "-Z", "Y"
    ).to_euler()

    camera.data.lens = 42
    bpy.context.scene.camera = camera


def setup_lighting():
    bpy.ops.object.light_add(
        type="AREA",
        location=(1, -5, 9)
    )

    light = bpy.context.object
    light.name = "Large_Softbox"
    light.data.energy = 1500
    light.data.shape = "DISK"
    light.data.size = 7

    light.rotation_euler = (
        math.radians(25),
        0,
        math.radians(-15)
    )

    bpy.ops.object.light_add(
        type="AREA",
        location=(-5, 3, 5)
    )

    fill = bpy.context.object
    fill.data.energy = 700
    fill.data.size = 5


# ----------------------------
# MAIN RENDER
# ----------------------------

def main():
    args = get_arguments()

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    # Materials
    materials = {
        "blue": make_material("Hero Blue", (0.03, 0.18, 0.8)),
        "skin": make_material("Character Skin", (1.0, 0.68, 0.42)),
        "black": make_material("Black", (0.025, 0.025, 0.035)),
        "white": make_material("White", (0.95, 0.95, 0.95)),
        "grass": make_material("Grass", (0.12, 0.38, 0.12)),
        "road": make_material("Road", (0.09, 0.1, 0.13)),
        "building": make_material("Buildings", (0.25, 0.38, 0.55)),
        "window": make_material("Windows", (0.25, 0.75, 1.0)),
        "wood": make_material("Tree Wood", (0.35, 0.16, 0.06)),
        "leaves": make_material("Leaves", (0.04, 0.45, 0.12)),
    }

    create_environment(materials)
    create_character(materials)
    setup_camera()
    setup_lighting()

    # World
    world = bpy.data.worlds.new("Blue Sky")
    bpy.context.scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[
        "Color"
    ].default_value = (0.12, 0.2, 0.35, 1)

    world.node_tree.nodes["Background"].inputs[
        "Strength"
    ].default_value = 0.6

    # Render settings
    scene = bpy.context.scene

    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"

    scene.render.resolution_x = 720
    scene.render.resolution_y = 1280
    scene.render.resolution_percentage = 100

    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 144

    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.filepath = os.path.abspath(args.output)

    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"

    # Performance
    scene.render.resolution_percentage = 100

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)

    print("Starting Roblox-style 3D animation render...")

    bpy.ops.render.render(animation=True)

    print("3D VIDEO CREATED:", os.path.abspath(args.output))


if __name__ == "__main__":
    main()
