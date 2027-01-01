"""Read only the requested GUIDs of the local EDWall IFC4 swept-solid training export."""
import json
import re

from .assignment_inventory import require


def geometry(path, guids):
    points, axes, placements, profiles, parts = {}, {}, {}, {}, {}
    bodies, shapes, result = {}, {}, {}
    with path.open(encoding="utf8") as lines:
        for line in lines:
            if not line.startswith("#"):
                continue
            key, _, entity = line.partition("=")
            kind, _, args = entity.partition("(")
            refs = re.findall(r"#\d+", args)
            if kind in ("IFCCARTESIANPOINT", "IFCDIRECTION"):
                points[key] = [float(x) for x in args.strip("();\r\n").split(",")]
            elif kind == "IFCAXIS2PLACEMENT3D":
                origin, vertical, horizontal = refs
                axes[key] = [points[origin], points[vertical], points[horizontal]]
            elif kind == "IFCLOCALPLACEMENT":
                pos, z, x = axes[refs[-1]]
                require(z == [0, 0, 1] and x == [1, 0, 0])
                parent = placements[refs[0]] if len(refs) == 2 else (0, 0, 0)
                placements[key] = [a+b for a, b in zip(parent, pos, strict=True)]
            elif kind == "IFCRECTANGLEPROFILEDEF":
                profiles[key] = [float(v) for v in args.strip(");\r\n").split(",")[-2:]]
            elif kind == "IFCCIRCLEPROFILEDEF":
                profiles[key] = [float(args.strip(");\r\n").split(",")[-1]), 0]
            elif kind == "IFCEXTRUDEDAREASOLID":
                profile, frame, vector = refs
                require(points[vector] == [0, 0, 1])
                p, z, x = axes[frame]
                parts[key] = [*p, *z, *x, *profiles[profile], float(args.strip(");\r\n").split(",")[-1])]
            elif kind == "IFCSHAPEREPRESENTATION" and "'SweptSolid'" in args:
                bodies[key] = [parts[k] for k in refs[1:]]
            elif kind == "IFCPRODUCTDEFINITIONSHAPE":
                shapes[key] = bodies[refs[-1]]
            elif args.startswith("'") and args[1:23] in guids and len(refs) >= 2 and refs[-1] in shapes:
                guid = args[1:23]
                require(guid not in result)
                result[guid] = json.dumps([placements[refs[-2]], shapes[refs[-1]]], separators=(",", ":"))
                require(len(result[guid]) <= 4096)
    return result
