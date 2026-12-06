"""Boolean operations on shared 053 native operands.

Configure the empty OCCT algorithm before Build. Updated topology stays
in the result and no second same-domain cleanup touches shared surfaces.
https://occt3d.com/dev/doc/refman/html/class_b_rep_algo_a_p_i___builder_algo.html
https://github.com/gumyr/build123d/blob/v0.13.0/src/build123d/topology/shape_core.py
"""

import math

def raw(operation,a,*tools):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
    from OCP.collections import List_TopoDS_Shape
    if not tools:raise ValueError('Boolean requires at least one tool')
    def seq(items):
        out=List_TopoDS_Shape()
        for v in items:out.Append(v.wrapped)
        return out
    algo={'common':BRepAlgoAPI_Common,'cut':BRepAlgoAPI_Cut,'fuse':BRepAlgoAPI_Fuse}[operation]()
    algo.SetNonDestructive(True)
    algo.SetRunParallel(False)
    algo.SetArguments(seq([a]))
    algo.SetTools(seq(tools))
    algo.Build()
    if not algo.IsDone() or algo.Shape().IsNull():raise RuntimeError('OCCT failed '+operation)
    return algo.Shape()

class InvalidResult(ValueError):
    pass

def operate(operation,a,*tools):
    import build123d as b
    result=b.Compound.cast(raw(operation,a,*tools))
    if not result.is_valid:raise InvalidResult("Invalid OCCT "+operation+" result")
    size=float(result.volume)
    if not math.isfinite(size) or size<0:raise InvalidResult(f"Invalid OCCT {operation} volume {size}")
    return result

def common(a,b):return operate('common',a,b)
def cut(a,*tools):return operate('cut',a,*tools)
def fuse(a,*tools):return operate('fuse',a,*tools)

def volume(a,b):return float(common(a,b).volume)
