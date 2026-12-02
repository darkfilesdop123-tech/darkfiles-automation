"""Render stylized, real 3D historical dioramas with Blender.

The output is intentionally an illustrative reconstruction, not photoreal archival footage.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def material(name, color, metallic=0.0, roughness=0.8):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1.0)
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Roughness"].default_value = roughness
    return m


def cube(name, loc, scale, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = o.modifiers.new("Soft bevels", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    o.data.materials.append(mat)
    return o


def cylinder(name, loc, radius, depth, mat, vertices=12, rotation=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    o = bpy.context.object
    o.name = name
    if rotation:
        o.rotation_euler = rotation
    o.data.materials.append(mat)
    return o


def ico(name, loc, scale, mat, subdivisions=1):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, radius=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.data.materials.append(mat)
    return o


def cone(name, loc, radius1, radius2, depth, mat):
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=radius1, radius2=radius2, depth=depth, location=loc)
    o = bpy.context.object
    o.name = name
    o.data.materials.append(mat)
    return o


def tree(x, y, trunk, leaf):
    cylinder("Tree trunk", (x, y, 0.75), 0.13, 1.5, trunk)
    for z, r in [(1.5, 0.8), (2.15, 0.58), (2.65, 0.35)]:
        cone("Tree crown", (x, y, z), r, 0.04, 1.0, leaf)


def build_scene(query, index, total, is_short=False):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        # Keep datablocks harmlessly reusable; objects are cleared each scene.
        pass

    q = query.lower()
    water = any(k in q for k in ["ship", "fleet", "boat", "naval", "ocean", "sea", "wreck", "lighthouse"])
    fire = any(k in q for k in ["fire", "inferno", "mine", "coal", "burn", "volcano"])
    war = any(k in q for k in ["war", "army", "battle", "soldier", "military", "fort", "tank", "aircraft", "wwii", "world war"])
    town = any(k in q for k in ["town", "city", "street", "building", "house", "village", "factory", "prison"])
    forest = any(k in q for k in ["forest", "wood", "tree", "wilderness", "frontier"])
    cold = any(k in q for k in ["alaska", "snow", "arctic", "winter", "ice", "frozen"])

    ground = material("Ground", (0.055, 0.09, 0.11) if water else ((0.12, 0.105, 0.085) if fire else (0.12, 0.16, 0.13)))
    dark = material("Dark structures", (0.045, 0.055, 0.065), 0.15)
    stone = material("Weathered stone", (0.32, 0.30, 0.26))
    wood = material("Aged timber", (0.22, 0.105, 0.045))
    metal = material("Old metal", (0.17, 0.20, 0.22), 0.65, 0.35)
    leaf = material("Foliage", (0.045, 0.16, 0.095))
    snow = material("Snow", (0.68, 0.76, 0.80))
    flame = material("Ember", (1.0, 0.18, 0.015), 0.0, 0.35)
    watermat = material("Deep water", (0.012, 0.09, 0.15), 0.25, 0.28)
    sand = material("Earth", (0.26, 0.19, 0.12))

    cube("Diorama base", (0, 0, -0.35), (18, 14, 0.7), ground, 0.25)
    if water:
        cube("Ocean surface", (0, 0, 0.02), (17.8, 13.8, 0.12), watermat)
        # A wooden steamship with hull, deck, smokestacks and masts.
        hull = cube("Ship hull", (0, 0, 0.65), (7.2, 1.8, 0.85), wood, 0.25)
        hull.rotation_euler[1] = -0.06
        cube("Ship deck", (0, 0, 1.15), (5.8, 1.55, 0.25), stone, 0.08)
        for x in [-1.6, 0.0, 1.6]:
            cube("Deck cabin", (x, 0, 1.65), (0.9, 1.05, 0.8), wood, 0.08)
        for x in [-1.0, 1.0]:
            cylinder("Funnel", (x, 0, 2.35), 0.22, 1.2, dark)
        for x in [-2.3, 2.3]:
            cylinder("Mast", (x, 0, 2.65), 0.075, 3.0, wood)
            cube("Rigging beam", (x, 0, 3.3), (1.15, 0.08, 0.08), wood)
        for x in [-6, -4, 4, 6]:
            ico("Wave crest", (x, 1.5, 0.18), (1.0, 0.18, 0.06), watermat)
    else:
        # Layered terrain and distant ridges establish depth.
        for x, y, s in [(-6, 4, 2.2), (-3, 5, 2.8), (1, 5, 2.3), (5, 4, 2.6), (7, 1, 2.0)]:
            ico("Distant ridge", (x, y, 0.35), (s, 1.6, s * (0.8 if cold else 0.48)), snow if cold else sand, 2)
        if cold:
            cube("Snow field", (0, 0, 0.08), (17.5, 13.5, 0.15), snow)
        if forest:
            for x, y in [(-6,-3),(-5,2),(-3,-4),(4,-3),(6,1),(5,3),(2,4),(-7,0)]:
                tree(x, y, wood, leaf)
        if town or not (fire or war or forest):
            for x, y, h in [(-4,-1,2.8),(-1,-2,3.8),(2,-1,2.5),(4,1,3.4)]:
                cube("Historic building", (x,y,h/2+0.12), (1.8,1.6,h), stone if index % 2 else wood, 0.08)
                cone("Roof", (x,y,h+0.3), 1.25, 0.05, 1.0, dark)
                for wx in [-0.45,0.45]:
                    cube("Window", (x+wx,y-0.82,h*0.55), (0.22,0.04,0.38), metal)
        if war:
            for x in [-4, 0, 4]:
                cube("Field fortification", (x,-2,0.65), (2.2,0.9,1.2), dark, 0.12)
                cylinder("Watch post", (x, -2, 1.7), 0.25, 1.2, wood)
            for x in [-2.5, 2.5]:
                cube("Military vehicle silhouette", (x,1,0.7), (2.1,1.0,0.75), metal, 0.15)
                cylinder("Vehicle wheel", (x-0.6,0.45,0.25), 0.32, 0.18, dark, rotation=(math.pi/2,0,0))
                cylinder("Vehicle wheel", (x+0.6,0.45,0.25), 0.32, 0.18, dark, rotation=(math.pi/2,0,0))
        if fire:
            # Mine mouth and glowing underground seam.
            cube("Mine entrance", (0,-2,1.15), (3.2,0.22,2.3), dark, 0.08)
            cube("Tunnel darkness", (0,-2.14,0.85), (1.75,0.08,1.5), dark)
            for x in [-1.0,-0.5,0,0.5,1.0]:
                ico("Glowing coal seam", (x,-1.0,0.18), (0.42,0.3,0.12), flame)
            for x,y,z in [(-2,0,1.1),(2,0,1.4),(-1,2,1.2),(2,2,1.0)]:
                ico("Smoke plume", (x,y,z), (0.8,0.8,1.0), dark, 2)

    # Atmospheric 3D particles / lights.
    for i in range(16):
        x = ((i * 37) % 13) - 6
        y = ((i * 19) % 9) - 4
        z = 1.8 + (i % 4) * 0.55
        if fire:
            ico("Floating ember", (x,y,z), (0.055,0.055,0.055), flame)
    if fire:
        ld = bpy.data.lights.new("Fire glow", "POINT")
        ld.energy = 950
        ld.color = (1.0, 0.19, 0.025)
        lo = bpy.data.objects.new("Fire glow", ld)
        bpy.context.collection.objects.link(lo)
        lo.location = (0, -1.5, 2.0)

    # Camera and dramatic lighting.
    bpy.ops.object.camera_add(location=(11, -18, 11))
    cam = bpy.context.object
    direction = Vector((0, 0, 1.0)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 48
    bpy.context.scene.camera = cam

    bpy.ops.object.light_add(type="AREA", location=(-7, -10, 13))
    key = bpy.context.object
    key.data.energy = 1800
    key.data.shape = "DISK"
    key.data.size = 10
    bpy.ops.object.light_add(type="AREA", location=(7, 5, 8))
    fill = bpy.context.object
    fill.data.energy = 900
    fill.data.color = (0.28, 0.48, 1.0)
    fill.data.size = 8

    world = bpy.context.scene.world
    world.color = (0.018, 0.025, 0.045)
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.02, 0.04, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.45

    scene = bpy.context.scene
    available_engines = {
        item.identifier
        for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    }
    scene.render.engine = (
        "BLENDER_EEVEE" if "BLENDER_EEVEE" in available_engines
        else "BLENDER_EEVEE_NEXT"
    )
    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = 16
    scene.render.resolution_x = 720 if is_short else 1280
    scene.render.resolution_y = 1280 if is_short else 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    scene.render.filepath = str(OUTPUT_DIR / f"scene-{index:02d}.png")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    jobs_path = Path(argv[0])
    OUTPUT_DIR = Path(argv[1])
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    jobs = json.loads(jobs_path.read_text(encoding="utf-8"))
    for job in jobs:
        build_scene(job["query"], job["index"], len(jobs), job.get("is_short", False))
