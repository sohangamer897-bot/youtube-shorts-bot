
"""Roblox-style 3D animated scene generator."""

import bpy
import math
import os
import sys
import argparse
from mathutils import Vector


def get_args():
    raw = sys.argv
    raw = raw[raw.index("--") + 1:] if "--" in raw else []

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="output/roblox_demo.mp4")
    parser.add_argument("--duration", type=float, default=30.0)
    parser.add_argument("--scenes", default="")
    parser.add_argument("--character", default="Roblox hero")
    return parser.parse_args(raw)


def material(name, color, roughness=0.8):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True

    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Roughness"].default_value = roughness

    return mat


def cube(name, location, size, mat, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size

    bpy.ops.object.transform_apply(
        location=False,
        rotation=False,
        scale=True,
    )

    obj.data.materials.append(mat)

    if parent:
        obj.parent = parent

    return obj


def key_location(obj, frame, location):
    obj.location = location
    obj.keyframe_insert(data_path="location", frame=frame)


def make_character(mats):
    root = bpy.data.objects.new("Roblox Hero", None)
    bpy.context.collection.objects.link(root)

    cube("Blue torso", (0, 0, 2), (0.9, 0.48, 1), mats["blue"], root)
    cube("Head", (0, 0, 2.85), (0.76, 0.68, 0.76), mats["skin"], root)
    cube("Hair", (0, 0, 3.25), (0.8, 0.7, 0.2), mats["black"], root)

    cube("Left eye", (-0.17, -0.35, 2.92), (0.07, 0.03, 0.09), mats["black"], root)
    cube("Right eye", (0.17, -0.35, 2.92), (0.07, 0.03, 0.09), mats["black"], root)
    cube("Smile", (0, -0.36, 2.72), (0.18, 0.03, 0.035), mats["black"], root)

    limbs = {}

    for side, x in [("L", -0.58), ("R", 0.58)]:
        pivot = bpy.data.objects.new(side + " Arm Pivot", None)
        bpy.context.collection.objects.link(pivot)
        pivot.location = (x, 0, 2.42)
        pivot.parent = root

        cube(
            side + " Arm",
            (0, 0, -0.48),
            (0.3, 0.4, 0.95),
            mats["skin"],
            pivot,
        )

        limbs[side + "_arm"] = pivot

    for side, x in [("L", -0.23), ("R", 0.23)]:
        pivot = bpy.data.objects.new(side + " Leg Pivot", None)
        bpy.context.collection.objects.link(pivot)
        pivot.location = (x, 0, 1.48)
        pivot.parent = root

        cube(
            side + " Leg",
            (0, 0, -0.48),
            (0.38, 0.42, 0.95),
            mats["black"],
            pivot,
        )

        limbs[side + "_leg"] = pivot

    return root, limbs


def make_world(m):
    cube("Grass", (0, 3, -0.25), (35, 45, 0.4), m["grass"])
    cube("Road", (0, 0, -0.02), (5, 45, 0.12), m["road"])

    for y in range(-18, 20, 4):
        cube("Road marking", (0, y, 0.05), (0.12, 1.6, 0.025), m["white"])

    for side in [-1, 1]:
        for i in range(5):
            y = i * 8 - 16
            height = 4 + (i % 2) * 2

            cube(
                "City building",
                (side * 7, y, height / 2),
                (3.5, 4, height),
                m["building"],
            )

            cube(
                "Building window",
                (side * 5.22, y, 2),
                (0.04, 0.9, 0.9),
                m["window"],
            )

        for y in [-10, 0, 10]:
            cube("Tree trunk", (side * 4.2, y, 0.9), (0.4, 0.4, 1.8), m["wood"])
            cube("Tree leaves", (side * 4.2, y, 2.2), (1.8, 1.8, 1.6), m["leaves"])


def setup_camera():
    bpy.ops.object.camera_add(location=(5, -10, 5))
    cam = bpy.context.object
    cam.name = "Story Camera"
    cam.data.lens = 38
    bpy.context.scene.camera = cam
    return cam


def aim_camera(cam, target):
    direction = Vector(target) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_lighting():
    bpy.ops.object.light_add(type="AREA", location=(0, -5, 9))
    light = bpy.context.object
    light.data.energy = 1800
    light.data.shape = "DISK"
    light.data.size = 8

    bpy.ops.object.light_add(type="AREA", location=(-5, 4, 6))
    fill = bpy.context.object
    fill.data.energy = 800
    fill.data.size = 6


def animate_scene(scene, cam, hero, limbs, total_frames):
    shot_positions = [
        (5, -10, 5),
        (-5, -8, 4),
        (4, -6, 3.5),
        (0, -9, 5),
    ]

    targets = [
        (0, 0, 1.8),
        (0, 0, 2.0),
        (0, 0, 2.1),
        (0, 0, 2.0),
    ]

    segment = max(24, total_frames // 4)
    shot_frames = [1, 1 + segment, 1 + segment * 2, 1 + segment * 3]

    for i, frame in enumerate(shot_frames):
        frame = min(frame, total_frames)

        cam.location = shot_positions[i]
        aim_camera(cam, targets[i])

        cam.keyframe_insert(data_path="location", frame=frame)
        cam.keyframe_insert(data_path="rotation_euler", frame=frame)

        x = [0, 1.0, -0.5, 0][i]

        key_location(hero, frame, (x, 0, 0))
        key_location(hero, min(frame + segment // 2, total_frames), (x + 0.5, 0, 0))

        for name, limb in limbs.items():
            swing = 0.65 if "arm" in name else -0.55
            direction = -1 if name.startswith("R") else 1

            limb.rotation_euler[0] = swing * direction
            limb.keyframe_insert(data_path="rotation_euler", frame=frame)

            middle = min(frame + segment // 2, total_frames)
            limb.rotation_euler[0] = -swing * direction
            limb.keyframe_insert(data_path="rotation_euler", frame=middle)

            end = min(frame + segment, total_frames)
            limb.rotation_euler[0] = swing * direction
            limb.keyframe_insert(data_path="rotation_euler", frame=end)


def main():
    args = get_args()

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    mats = {
        "blue": material("Hero blue", (0.025, 0.15, 0.85)),
        "skin": material("Skin", (1.0, 0.65, 0.4)),
        "black": material("Black", (0.015, 0.02, 0.035)),
        "white": material("White", (0.95, 0.95, 0.95)),
        "grass": material("Grass", (0.08, 0.32, 0.1)),
        "road": material("Road", (0.07, 0.08, 0.11)),
        "building": material("Building", (0.2, 0.32, 0.55)),
        "window": material("Window", (0.2, 0.7, 1.0)),
        "wood": material("Wood", (0.3, 0.12, 0.04)),
        "leaves": material("Leaves", (0.03, 0.4, 0.1)),
    }

    make_world(mats)
    hero, limbs = make_character(mats)
    cam = setup_camera()
    setup_lighting()

    world = bpy.data.worlds.new("Story sky")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.08, 0.14, 0.3, 1
    )
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.7

    scene = bpy.context.scene
    scene.world = world

    scene.render.fps = 24
    total_frames = max(48, int(math.ceil(args.duration * scene.render.fps)))

    scene.frame_start = 1
    scene.frame_end = total_frames

    animate_scene(scene, cam, hero, limbs, total_frames)

    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"

    scene.render.resolution_x = 720
    scene.render.resolution_y = 1280
    scene.render.resolution_percentage = 100

    
    # Video export settings (Blender 5.0 compatible)
    if hasattr(scene.render.image_settings, "media_type"):
        scene.render.image_settings.media_type = "VIDEO"

    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = os.path.abspath(args.output)

    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = os.path.abspath(args.output)

    scene.view_settings.view_transform = "Standard"

    output_folder = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(output_folder, exist_ok=True)

    print("Rendering Roblox-style 3D animation...")
    print("Duration:", args.duration, "seconds")
    print("Frames:", total_frames)

    bpy.ops.render.render(animation=True)

    print("VIDEO CREATED:", os.path.abspath(args.output))


if __name__ == "__main__":
    main()
