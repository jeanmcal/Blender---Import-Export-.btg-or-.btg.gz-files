import bpy
import bmesh
import gzip
import math
import os
from struct import unpack

# Check for xml.dom.minidom availability
HAS_XML = False
try:
    import xml.dom.minidom
    HAS_XML = True
except ImportError:
    HAS_XML = False

# Material name mappings
long_materials = {
    "RWY_WHITE_MEDIUM_LIGHTS": "RWY_WHT_MED_LGHT",
    "RWY_YELLOW_MEDIUM_LIGHTS": "RWY_YEL_MED_LGHT",
    "RWY_YELLOW_LOW_LIGHTS": "RWY_YEL_LOW_LIGHT",
    "RWY_RED_MEDIUM_LIGHTS": "RWY_RED_MED_LGHT",
    "RWY_GREEN_MEDIUM_LIGHTS": "RWY_GRN_MED_LGHT",
    "RWY_GREEN_TAXIWAY_LIGHTS": "RWY_GRN_TXI_LGHT",
    "RWY_BLUE_TAXIWAY_LIGHTS": "RWY_BLU_TXI_LGHT"
}

# Object types
BOUNDINGSPHERE = 0
VERTEXLIST = 1
NORMALLIST = 2
TEXTURECOORDLIST = 3
COLORLIST = 4
POINTS = 9
TRIANGLES = 10
TRIANGLESTRIPS = 11
TRIANGLEFANS = 12

# Property types
MATERIAL = 0
INDEX = 1

# Property flags
VERTICES = 0x01
NORMALS = 0x02
COLORS = 0x04
TEXCOORDS = 0x08

# Global settings
FG_ROOT = os.getenv("FG_ROOT", "/usr/local/share/flightgear/")
MaterialList = {}

class BTGImporter:
    def __init__(self):
        self.f = None
        self.mesh = None
        self.name = ""
        self.base = ""
        self.index = 0
        self.x = 0
        self.y = 0
        self.lat = 0
        self.lon = 0
        self.center_lat = 0
        self.center_lon = 0
        self.has_coords = False
        self.boundingspheres = []
        self.points = []
        self.vertices = []
        self.normals = []
        self.texcoords = []
        self.colors = []
        self.faceidx = []
        self.normalidx = []
        self.texcoordidx = []
        self.coloridx = []
        self.objvertices = []
        self.nobjects = 0
        self.readers = []
        self.materials = []
        self.material = ""
        self.materialname = ""
        self.mesh_materials = 0
        self.faces = []

    def span(self, lat):
        lat = abs(lat)
        if lat >= 89: return 360
        elif lat >= 88: return 8
        elif lat >= 86: return 4
        elif lat >= 83: return 2
        elif lat >= 76: return 1
        elif lat >= 62: return 0.5
        elif lat >= 22: return 0.25
        elif lat >= 0: return 0.125
        return 360

    def read_vertex(self, data):
        (vertex,) = unpack("<H", data)
        self.faceidx.append(vertex)

    def read_normal(self, data):
        (normal,) = unpack("<H", data)
        self.normalidx.append(normal)

    def read_color(self, data):
        (color,) = unpack("<H", data)
        self.coloridx.append(color)

    def read_texcoord(self, data):
        (texcoord,) = unpack("<H", data)
        self.texcoordidx.append(texcoord)

    def parse_property(self, objtype, proptype, data):
        if objtype >= POINTS:
            if proptype == MATERIAL:
                data = data.decode('utf-8')
                if data in long_materials:
                    data = long_materials[data]
                if len(data) >= 21:
                    print(f"Warning: Material name too long: {data}")
                if data not in self.materials:
                    self.materials.append(data)
                self.material = self.materials.index(data) + 1
                self.materialname = data
                if objtype != POINTS:
                    self.mesh_materials += 1
            elif proptype == INDEX:
                (idx,) = unpack("B", data[:1])
                self.readers = []
                if idx & VERTICES: self.readers.append(self.read_vertex)
                if idx & NORMALS: self.readers.append(self.read_normal)
                if idx & COLORS: self.readers.append(self.read_color)
                if idx & TEXCOORDS: self.readers.append(self.read_texcoord)
                if objtype == POINTS:
                    self.readers = [self.read_vertex]
                if not self.readers:
                    self.readers = [self.read_vertex, self.read_texcoord]

    def add_face(self, n1, n2, n3):
        face = {"verts": [self.faceidx[n1], self.faceidx[n2], self.faceidx[n3]]}
        if self.material:
            face["material"] = [self.material - 1, self.materialname]
        if self.texcoordidx:
            face["texcoord"] = [self.texcoordidx[n1], self.texcoordidx[n2], self.texcoordidx[n3]]
        if self.normalidx:
            face["normal"] = [self.normalidx[n1], self.normalidx[n2], self.normalidx[n3]]
        if self.coloridx:
            face["color"] = [self.coloridx[n1], self.coloridx[n2], self.coloridx[n3]]
        self.faces.append(face)

    def parse_element(self, objtype, nbytes, data):
        if objtype == BOUNDINGSPHERE:
            (bs_x, bs_y, bs_z, bs_rad) = unpack("<dddf", data[:28])
            self.boundingspheres.append({"x": bs_x, "y": bs_y, "z": bs_z, "radius": bs_rad})
        elif objtype == VERTEXLIST:
            for n in range(0, nbytes // 12):
                (v_x, v_y, v_z) = unpack("<fff", data[n*12:(n+1)*12])
                self.vertices.append({"x": v_x/1000, "y": v_y/1000, "z": v_z/1000})
        elif objtype == NORMALLIST:
            for n in range(0, nbytes // 3):
                (n_x, n_y, n_z) = unpack("BBB", data[n*3:(n+1)*3])
                self.normals.append({"x": n_x/127.5-1, "y": n_y/127.5-1, "z": n_z/127.5-1})
        elif objtype == TEXTURECOORDLIST:
            for n in range(0, nbytes // 8):
                (t_x, t_y) = unpack("<ff", data[n*8:(n+1)*8])
                self.texcoords.append({"x": t_x, "y": 1.0 - t_y})
        elif objtype == COLORLIST:
            for n in range(0, nbytes // 16):
                (r, g, b, a) = unpack("<ffff", data[n*16:(n+1)*16])
                self.colors.append({"red": r, "green": g, "blue": b, "alpha": a})
        else:
            self.faceidx = []
            self.normalidx = []
            self.texcoordidx = []
            self.coloridx = []
            n = 0
            while n < nbytes:
                for reader in self.readers:
                    reader(data[n:n+2])
                    n += 2
            if not self.material:
                self.materialname = "Default"
            if objtype == POINTS:
                for face in self.faceidx:
                    self.points.append([self.vertices[face]["x"], self.vertices[face]["y"], self.vertices[face]["z"], self.materialname])
            elif objtype == TRIANGLES:
                for n in range(0, len(self.faceidx) // 3):
                    self.add_face(3*n, 3*n+1, 3*n+2)
            elif objtype == TRIANGLESTRIPS:
                for n in range(0, len(self.faceidx)-2):
                    if n % 2 == 0:
                        self.add_face(n, n+1, n+2)
                    else:
                        self.add_face(n, n+2, n+1)
            elif objtype == TRIANGLEFANS:
                for n in range(1, len(self.faceidx)-1):
                    self.add_face(0, n, n+1)

    def add_blender_face(self, bm, face, single_mesh=True):
        if not single_mesh:
            v = [self.vertices[face["verts"][0]], self.vertices[face["verts"][1]], self.vertices[face["verts"][2]]]
            for n, ve in enumerate(v):
                self.objvertices.append(ve)
                bm.verts.new((ve["x"], ve["y"], ve["z"]))
                face["verts"][n] = len(bm.verts) - 1
        bm.verts.ensure_lookup_table()
        try:
            bface = bm.faces.new([bm.verts[face["verts"][0]], bm.verts[face["verts"][1]], bm.verts[face["verts"][2]]])
        except ValueError:
            return  # Skip invalid faces
        if not face.get("material"):
            face["material"] = [0, "Default"]
        mat_name = face["material"][1]
        if mat_name not in bpy.data.materials:
            mat = bpy.data.materials.new(name=mat_name)
            if mat_name in MaterialList:
                texturepath = MaterialList[mat_name]
                if texturepath:
                    try:
                        img = bpy.data.images.load(os.path.join(FG_ROOT, "Textures.High", texturepath))
                    except:
                        try:
                            img = bpy.data.images.load(os.path.join(FG_ROOT, "Textures", texturepath))
                        except:
                            print(f"Error loading texture {texturepath}")
                        else:
                            mat.use_nodes = True
                            bsdf = mat.node_tree.nodes.get("Principled BSDF")
                            tex_node = mat.node_tree.nodes.new("ShaderNodeTexImage")
                            tex_node.image = img
                            mat.node_tree.links.new(bsdf.inputs["Base Color"], tex_node.outputs["Color"])
                    else:
                        mat.use_nodes = True
                        bsdf = mat.node_tree.nodes.get("Principled BSDF")
                        tex_node = mat.node_tree.nodes.new("ShaderNodeTexImage")
                        tex_node.image = img
                        mat.node_tree.links.new(bsdf.inputs["Base Color"], tex_node.outputs["Color"])
        mat_idx = self.mesh.materials.find(mat_name)
        if mat_idx == -1:
            self.mesh.materials.append(bpy.data.materials[mat_name])
            mat_idx = len(self.mesh.materials) - 1
        bface.material_index = mat_idx
        if face.get("texcoord"):
            uv_layer = bm.loops.layers.uv.verify()
            for i, loop in enumerate(bface.loops):
                loop[uv_layer].uv = (self.texcoords[face["texcoord"][i]]["x"], 1.0 - self.texcoords[face["texcoord"][i]]["y"])
        if face.get("normal"):
            for i, vert in enumerate(bface.verts):
                vert.normal = (self.normals[face["normal"][i]]["x"], self.normals[face["normal"][i]]["y"], self.normals[face["normal"][i]]["z"])

    def read_objects(self, batch):
        self.loadBatch = batch
        for _ in range(self.nobjects):
            try:
                obj_data = self.f.read(5)
                (object_type, object_properties, object_elements) = unpack("<BHH", obj_data)
            except:
                print("Error in file format (object header)")
                return
            for _ in range(object_properties):
                try:
                    prop_data = self.f.read(5)
                    (property_type, databytes) = unpack("<BI", prop_data)
                    data = self.f.read(databytes)
                except:
                    print("Error in file format (object properties)")
                    return
                self.parse_property(object_type, property_type, data)
            for _ in range(object_elements):
                try:
                    elem_data = self.f.read(4)
                    (databytes,) = unpack("<I", elem_data)
                    data = self.f.read(databytes)
                except:
                    print("Error in file format (object elements)")
                    return
                self.parse_element(object_type, databytes, data)

    def pushtoblender(self, doImportSeparate, doImportPoints, doRotateObjects):
        if self.mesh_materials < 17 and not doImportSeparate:
            print("Less than 17 materials, importing as one mesh")
            self.mesh = bpy.data.meshes.new(self.name)
            bm = bmesh.new()
            for vert in self.vertices:
                bm.verts.new((vert["x"], vert["y"], vert["z"]))
            for face in self.faces:
                self.add_blender_face(bm, face)
            bm.to_mesh(self.mesh)
            bm.free()
            self.mesh.update(calc_edges=True)
            ob = bpy.data.objects.new(self.name, self.mesh)
            bpy.context.collection.objects.link(ob)
            self.rotateobj(ob, doRotateObjects)
        else:
            print("Loading materials as separate objects" if doImportSeparate else "Over 16 materials, splitting into individual meshes")
            used_materials = []
            for n, face in enumerate(self.faces):
                if not face.get("material"):
                    face["material"] = [0, "Default"]
                mat_name = face["material"][1]
                if mat_name in used_materials:
                    continue
                used_materials.append(mat_name)
                self.mesh = bpy.data.meshes.new(f"{self.name}_{mat_name}")
                self.objvertices = []
                bm = bmesh.new()
                for f in range(n, len(self.faces)):
                    if self.faces[f].get("material", [0, "Default"])[1] == mat_name:
                        self.add_blender_face(bm, self.faces[f], False)
                bm.to_mesh(self.mesh)
                bm.free()
                self.mesh.update(calc_edges=True)
                ob = bpy.data.objects.new(f"{self.name}_{mat_name}", self.mesh)
                bpy.context.collection.objects.link(ob)
                self.rotateobj(ob, doRotateObjects)
        if doImportPoints:
            print(f"Adding points {len(self.points)}")
            for point in self.points:
                ob = bpy.data.objects.new(point[3], None)
                ob.empty_display_type = 'PLAIN_AXES'
                bpy.context.collection.objects.link(ob)
                self.rotatelamp(ob, doRotateObjects, [point[0], point[1], point[2]])
        print(f"Adding bounding spheres {len(self.boundingspheres)}")
        for bs in self.boundingspheres:
            print(bs)

    def rotateobj(self, ob, doRotate, batch=False):
        if doRotate and self.has_coords:
            ca = math.cos(self.center_lon / 180.0 * math.pi)
            sa = math.sin(self.center_lon / 180.0 * math.pi)
            cb = math.cos(-self.center_lat / 180.0 * math.pi)
            sb = math.sin(-self.center_lat / 180.0 * math.pi)
            if not batch:
                self.x = 0
                self.y = 0
            mat = [
                [ca*cb, -sa, ca*sb, 0],
                [sa*cb, ca, sa*sb, 0],
                [-sb, 0, cb, 0],
                [0, self.x*22, self.y*14, 1]
            ]
            ob.matrix_world = mat

    def rotatelamp(self, ob, doRotate, location, batch=False):
        if doRotate and self.has_coords:
            ca = math.cos(self.center_lon / 180.0 * math.pi)
            sa = math.sin(self.center_lon / 180.0 * math.pi)
            cb = math.cos(-self.center_lat / 180.0 * math.pi)
            sb = math.sin(-self.center_lat / 180.0 * math.pi)
            if not batch:
                self.x = 0
                self.y = 0
            ob.location = (
                ca*cb*location[0] + sa*cb*location[1] - sb*location[2] + self.x*22,
                -sa*location[0] + ca*location[1] + self.y*14,
                ca*sb*location[0] + sa*sb*location[1] + cb*location[2]
            )
        else:
            ob.location = location

    def load(self, path, batch):
        self.name = os.path.basename(path)
        try:
            if self.name.lower().endswith(".btg.gz"):
                self.f = gzip.open(path, "rb")
                self.base = self.name[:-7]
            elif self.name.lower().endswith(".btg"):
                self.f = open(path, "rb")
                self.base = self.name[:-4]
            else:
                return
        except:
            print(f"Cannot open file {path}")
            return
        try:
            self.index = int(self.base)
        except:
            print("Could not parse tile location from filename")
            if batch:
                return
        else:
            self.lon = (self.index >> 14) - 180
            self.index -= (self.lon + 180) << 14
            self.lat = (self.index >> 6) - 90
            self.index -= (self.lat + 90) << 6
            self.y = self.index >> 3
            self.x = self.index - (self.y << 3)
            self.center_lat = self.lat + self.y / 8.0 + 0.0625
            self.center_lon = self.span(self.center_lat)
            if self.center_lon >= 1.0:
                self.center_lon = self.lon + self.center_lon / 2.0
            else:
                self.center_lon = self.lon + self.x * self.center_lon * self.center_lon / 2.0
            self.has_coords = True
            print(f"Tile location: Lat: {self.lat}, Lon: {self.lon}, X: {self.x}, Y: {self.y}")
            print(f"Tile span (width): {self.span(self.lat)} degrees")
            print(f"Center: {self.center_lat}, {self.center_lon}")
        self.f.seek(0)
        try:
            header = self.f.read(8)
            nobjects_ushort = self.f.read(2)
            (version, magic, creation_time) = unpack("<HHI", header)
            if version >= 7:
                (self.nobjects,) = unpack("<H", nobjects_ushort)
            else:
                (self.nobjects,) = unpack("<h", nobjects_ushort)
            if magic != 0x5347:
                print("Magic is not correct ('SG')")
                return
            self.read_objects(batch)
        except:
            print("File in wrong format")
            return
        finally:
            self.f.close()

class BTGImportOperator(bpy.types.Operator):
    bl_idname = "import_scene.btg"
    bl_label = "Import Simgear BTG"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    batch: bpy.props.BoolProperty(default=False)
    rotate_objects: bpy.props.BoolProperty(name="Rotate Objects", default=True)
    import_points: bpy.props.BoolProperty(name="Import Points", default=True)
    separate_objects: bpy.props.BoolProperty(name="Separate Objects by Material", default=True)

    def execute(self, context):
        importer = BTGImporter()
        importer.load(self.filepath, self.batch)
        importer.pushtoblender(self.separate_objects, self.import_points, self.rotate_objects)
        return {'FINISHED'}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

class BTGImportPanel(bpy.types.Panel):
    bl_label = "BTG Import Options"
    bl_idname = "PT_BTGImportPanel"
    bl_space_type = 'FILE_BROWSER'
    bl_region_type = 'TOOL_PROPS'
    bl_parent_id = "FILE_PT_operator"

    @classmethod
    def poll(cls, context):
        operator = context.space_data.active_operator
        return operator and operator.bl_idname == "IMPORT_SCENE_OT_btg"

    def draw(self, context):
        layout = self.layout
        operator = context.space_data.active_operator
        layout.prop(operator, "rotate_objects")
        layout.prop(operator, "import_points")
        layout.prop(operator, "separate_objects")

def menu_func_import(self, context):
    self.layout.operator(BTGImportOperator.bl_idname, text="Simgear BTG (.btg)")

def register():
    if FG_ROOT and HAS_XML:
        try:
            matxml = xml.dom.minidom.parse(os.path.join(FG_ROOT, "materials.xml"))
            proplist = matxml.getElementsByTagName("PropertyList")[0]
            if proplist:
                for e in matxml.getElementsByTagName("material"):
                    for nameNode in e.getElementsByTagName("name"):
                        for tname in nameNode.childNodes:
                            if tname.nodeType == tname.TEXT_NODE:
                                for texNode in e.getElementsByTagName("texture"):
                                    for tpath in texNode.childNodes:
                                        if tpath.nodeType == tpath.TEXT_NODE:
                                            MaterialList[tname.nodeValue] = tpath.nodeValue
        except:
            print("Could not load materials.xml")
    bpy.utils.register_class(BTGImportOperator)
    bpy.utils.register_class(BTGImportPanel)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)

def unregister():
    bpy.utils.unregister_class(BTGImportOperator)
    bpy.utils.unregister_class(BTGImportPanel)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)

if __name__ == "__main__":
    register()