bl_info = {
    "name": "Simgear BTG Import/Export",
    "author": "Jean M cal",
    "version": (0, 7, 1),
    "blender": (3, 3, 0),
    "location": "File > Import > Simgear BTG, File > Export > Simgear BTG",
    "description": "Imports and exports Simgear BTG files for Blender",
    "category": "Import-Export",
}

import bpy
from .import_btg import BTGImportOperator, BTGImportPanel, menu_func_import
from .export_btg import BTGExportOperator, BTGExportPanel, menu_func_export

def register():
    bpy.utils.register_class(BTGImportOperator)
    bpy.utils.register_class(BTGImportPanel)
    bpy.utils.register_class(BTGExportOperator)
    bpy.utils.register_class(BTGExportPanel)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
    bpy.utils.unregister_class(BTGImportOperator)
    bpy.utils.unregister_class(BTGImportPanel)
    bpy.utils.unregister_class(BTGExportOperator)
    bpy.utils.unregister_class(BTGExportPanel)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

if __name__ == "__main__":
    register()