import bpy
import bmesh
import time
from struct import pack
import re

# Material name mappings
long_materials = {
    "RWY_WHT_MED_LGHT": "RWY_WHITE_MEDIUM_LIGHTS",
    "RWY_YEL_MED_LGHT": "RWY_YELLOW_MEDIUM_LIGHTS",
    "RWY_YEL_LOW_LIGHT": "RWY_YELLOW_LOW_LIGHTS",
    "RWY_RED_MED_LGHT": "RWY_RED_MEDIUM_LIGHTS",
    "RWY_GRN_MED_LGHT": "RWY_GREEN_MEDIUM_LIGHTS",
    "RWY_GRN_TXI_LGHT": "RWY_GREEN_TAXIWAY_LIGHTS",
    "RWY_BLU_TXI_LGHT": "RWY_BLUE_TAXIWAY_LIGHTS"
}

class BTGExportOperator(bpy.types.Operator):
    bl_idname = "export_scene.btg"
    bl_label = "Export Simgear BTG"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    sphereX: bpy.props.StringProperty(
        name="Bounding Sphere X",
        default="0.0",
        description="Enter X coordinate with up to 9 decimal places"
    )
    sphereY: bpy.props.StringProperty(
        name="Bounding Sphere Y",
        default="0.0",
        description="Enter Y coordinate with up to 9 decimal places"
    )
    sphereZ: bpy.props.StringProperty(
        name="Bounding Sphere Z",
        default="0.0",
        description="Enter Z coordinate with up to 9 decimal places"
    )
    sphereRad: bpy.props.StringProperty(
        name="Bounding Sphere Radius",
        default="1.0",
        description="Enter radius with up to 9 decimal places"
    )

    def execute(self, context):
        try:
            # Converter strings para float com alta precisão
            sphereX = float(self.sphereX)
            sphereY = float(self.sphereY)
            sphereZ = float(self.sphereZ)
            sphereRad = float(self.sphereRad)
        except ValueError:
            self.report({'ERROR'}, "Invalid input: Bounding Sphere values must be valid numbers")
            return {'CANCELLED'}

        # Validar limites
        if not (-500000000 <= sphereX <= 500000000 and
                -500000000 <= sphereY <= 500000000 and
                -500000000 <= sphereZ <= 500000000 and
                1 <= sphereRad <= 500000000):
            self.report({'ERROR'}, "Bounding Sphere values out of range")
            return {'CANCELLED'}

        self.write_obj(self.filepath, sphereX, sphereY, sphereZ, sphereRad)
        self.report({'INFO'}, "Export done!")
        return {'FINISHED'}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def write_obj(self, filepath, sphereX, sphereY, sphereZ, sphereRad):
        vertices = []
        texcoords = []
        facegroups = []
        normals = []
        points = {}

        # Process selected objects
        obs = [ob for ob in bpy.context.selected_objects if ob.type in ('MESH', 'EMPTY')]
        counter = 0
        for ob in obs:
            counter += 1
            print(f"Optimizing object {counter}/{len(obs)}")

            if ob.type == "MESH":
                mesh = ob.data
                data = {}

                # Get materials
                mats = mesh.materials
                matname = "Default"
                if mats:
                    matname = mats[0].name
                    # Remove .001, .002, etc. suffixes
                    matname = re.sub(r"\.\d{3}$", "", matname)
                    if matname in long_materials:
                        matname = long_materials[matname]

                data["material"] = matname

                # Create a bmesh for accessing mesh data
                bm = bmesh.new()
                bm.from_mesh(mesh)
                bm.verts.ensure_lookup_table()
                bm.faces.ensure_lookup_table()

                faces = []
                uvs = []
                norms = []

                uv_layer = bm.loops.layers.uv.active if bm.loops.layers.uv else None

                for face in bm.faces:
                    if len(face.verts) != 3:
                        continue

                    verts = []
                    for vert in face.verts:
                        v = {"x": vert.co.x, "y": vert.co.y, "z": vert.co.z}
                        if v not in vertices:
                            vertices.append(v)
                            verts.append(len(vertices) - 1)
                        else:
                            verts.append(vertices.index(v))

                    uv = []
                    if uv_layer:
                        for loop in face.loops:
                            coord = {"u": loop[uv_layer].uv[0], "v": loop[uv_layer].uv[1]}
                            if coord not in texcoords:
                                texcoords.append(coord)
                                uv.append(len(texcoords) - 1)
                            else:
                                uv.append(texcoords.index(coord))

                    no = {"x": face.normal.x, "y": face.normal.y, "z": face.normal.z}
                    if no not in normals:
                        normals.append(no)
                        norms.append(len(normals) - 1)
                    else:
                        norms.append(normals.index(no))

                    faces.append(verts)
                    if uv:
                        uvs.append(uv)
                    if norms:
                        data["normal"] = norms

                data["faces"] = faces
                if uvs:
                    data["uv"] = uvs

                facegroups.append(data)
                bm.free()

            elif ob.type == "EMPTY":
                loc = ob.location
                v = {"x": loc.x, "y": loc.y, "z": loc.z}
                point = {}
                if v not in vertices:
                    vertices.append(v)
                    point["vert"] = len(vertices) - 1
                else:
                    point["vert"] = vertices.index(v)

                name = ob.name
                name = re.sub(r"\.\d{3}$", "", name)
                if name in long_materials:
                    name = long_materials[name]

                point["name"] = name
                if name in points:
                    points[name].append(point)
                else:
                    points[name] = [point]

            else:
                print(f"Unknown object type {ob.type}, discarding...")

        # Write BTG file
        objects = 4 + len(facegroups) + len(points)
        magic = 0x5347
        version = 7
        creation_time = int(time.time())

        with open(filepath, 'wb') as out:
            # Write header
            header = pack("<HHIH", version, magic, creation_time, objects)
            out.write(header)

            # Bounding sphere
            print(f"Bounding sphere, X: {sphereX}, Y: {sphereY}, Z: {sphereZ}, Rad: {sphereRad}")
            out.write(pack("<BHH", 0, 0, 1))
            out.write(pack("<I", 28))
            out.write(pack("<dddf", sphereX, sphereY, sphereZ, sphereRad))

            # Vertex List
            print(f"verts: {len(vertices)}")
            out.write(pack("<BHH", 1, 0, 1))
            out.write(pack("<I", len(vertices) * 3 * 4))
            for vertex in vertices:
                out.write(pack("<fff", vertex["x"] * 1000, vertex["y"] * 1000, vertex["z"] * 1000))

            # Normal List
            print(f"normals: {len(normals)}")
            out.write(pack("<BHH", 2, 0, 1))
            out.write(pack("<I", len(normals) * 3 * 1))
            for normal in normals:
                out.write(pack("<BBB", int((normal["x"] + 1) * 127.5), int((normal["y"] + 1) * 127.5), int((normal["z"] + 1) * 127.5)))

            # TexCoords List
            print(f"texture coords: {len(texcoords)}")
            out.write(pack("<BHH", 3, 0, 1))
            out.write(pack("<I", len(texcoords) * 2 * 4))
            for uv in texcoords:
                out.write(pack("<ff", uv["u"], -uv["v"]))

            # Points
            for pname in points:
                point_list = points[pname]
                print(f"Points: {pname}")
                out.write(pack("<BHH", 9, 1, 1))
                out.write(pack("<BI", 0, len(pname)))
                out.write(pname.encode('utf-8'))
                out.write(pack("<I", len(point_list) * 2))
                for p in point_list:
                    print(f"Point vert: {p['vert']}")
                    out.write(pack("<H", p["vert"]))

            # Faces
            print(f"objects: {len(facegroups)}")
            for faces in facegroups:
                out.write(pack("<BHH", 10, 2, 1))
                type_flag = 0x01
                size = 2
                if "normal" in faces:
                    type_flag |= 0x02
                    size += 2
                if "uv" in faces:
                    type_flag |= 0x08
                    size += 2
                out.write(pack("<BIB", 1, 1, type_flag))
                material = faces["material"]
                out.write(pack("<BI", 0, len(material)))
                out.write(material.encode('utf-8'))
                out.write(pack("<I", len(faces["faces"]) * 3 * size))
                print(f"faces: {len(faces['faces'])}")
                for n in range(len(faces["faces"])):
                    face = faces["faces"][n]
                    uv = faces["uv"][n] if "uv" in faces else None
                    normal = faces["normal"][n] if "normal" in faces else None
                    for f in range(3):
                        data = b""
                        if type_flag & 0x01:
                            data += pack("<H", face[f])
                        if type_flag & 0x02:
                            data += pack("<H", normal)
                        if type_flag & 0x08:
                            data += pack("<H", uv[f])
                        out.write(data)

class BTGExportPanel(bpy.types.Panel):
    bl_label = "BTG Export Options"
    bl_idname = "PT_BTGExportPanel"
    bl_space_type = 'FILE_BROWSER'
    bl_region_type = 'TOOL_PROPS'
    bl_parent_id = "FILE_PT_operator"

    @classmethod
    def poll(cls, context):
        operator = context.space_data.active_operator
        return operator and operator.bl_idname == "EXPORT_SCENE_OT_btg"

    def draw(self, context):
        layout = self.layout
        operator = context.space_data.active_operator
        layout.prop(operator, "sphereX")
        layout.prop(operator, "sphereY")
        layout.prop(operator, "sphereZ")
        layout.prop(operator, "sphereRad")

def menu_func_export(self, context):
    self.layout.operator(BTGExportOperator.bl_idname, text="Simgear BTG (.btg)")

def register():
    bpy.utils.register_class(BTGExportOperator)
    bpy.utils.register_class(BTGExportPanel)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
    bpy.utils.unregister_class(BTGExportOperator)
    bpy.utils.unregister_class(BTGExportPanel)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

if __name__ == "__main__":
    register()