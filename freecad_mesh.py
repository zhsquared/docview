# Run by docview inside freecadcmd: reads DOCVIEW_SRC (STEP, IGES, BREP, FreeCAD or 3MF) and writes an STL to DOCVIEW_OUT.
import os
import FreeCAD, Import, Mesh, MeshPart, Part

src, out = os.environ['DOCVIEW_SRC'], os.environ['DOCVIEW_OUT']
ext = src.lower().rsplit('.', 1)[-1]
if ext == '3mf':
    Mesh.Mesh(src).write(out)
else:
    doc = FreeCAD.openDocument(src) if ext == 'fcstd' else FreeCAD.newDocument('docview')
    if ext != 'fcstd':
        Import.insert(src, doc.Name)
    doc.recompute()
    # Part.getShape applies each assembly part's placement; a part's own Shape is in its local frame.
    shapes = [Part.getShape(o) for o in doc.RootObjects]
    shape = Part.makeCompound([s for s in shapes if not s.isNull() and s.Faces])
    # A tolerance tied to the model's size: a keycap keeps its detail, a robot frame stays a few MB.
    tolerance = max(0.01, shape.BoundBox.DiagonalLength / 2000)
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=tolerance, AngularDeflection=0.35, Relative=False).write(out)
