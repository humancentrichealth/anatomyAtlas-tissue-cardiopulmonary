# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Wave 65 alveolar barrier. Wave 59 enteric authoring workflow adapted for welded multiport lofts."""
import io
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
from pathlib import Path
from struct import iter_unpack, unpack_from

HERE = Path(__file__).resolve().parent
SYNTH = Path("C:/github/synth/target-prod/debug/synth.exe")
SYNTH_SHA = "8f482ddbda9bf10644d927b88e6f6a25159f6f4ace2f8bcd087a06382a177e04"
JOB = "TISSUE-CARDIOPULMONARY"
PRODUCER = "w65-p1-alveolar-capillary"
ASSET = "urn:qualia:anatomy:medical-atlas:tissue:adult-reference:adult-alveolar-sac-type1-type2-pneumocytes-and-pulmonary-capillary-septal-barrier:r2"
SLUG = ASSET.split(":")[-2]
WALL = ASSET + "#interalveolar-septal-tissue"
CAVITIES = {
    'air': ('alveolar-gas-exchange-airspace-lumen', 'Alveolar gas-exchange airspace'),
    'blood': ('septal-pulmonary-capillary-blood-lumen', 'Septal pulmonary capillary blood lumen'),
}
COPYRIGHT = "Copyright (c) 2026 Timothy Charles Holborn"
LICENSE = "CC BY-NC-ND 4.0"
LICENSE_URI = "https://creativecommons.org/licenses/by-nc-nd/4.0/"
RIGHTS = dict(copyright=COPYRIGHT, license=LICENSE, licenseIri=LICENSE_URI)
NOTICE = f"# {COPYRIGHT}\n# {LICENSE} {LICENSE_URI}\n"
SEAL_DIR = "native-fields"
PLANES = {}
N = 96


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def pin(path, expected=None):
    actual = sha(path)
    if expected and actual != expected:
        raise SystemExit(f"digest mismatch {path}\n expected {expected}\n actual   {actual}")
    return {"path": Path(path).as_posix(), "sha256": actual, "bytes": Path(path).stat().st_size}

def write_text(path, text, overwrite=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        prior = path.read_text(encoding="utf-8")
        if prior != text and not overwrite:
            raise SystemExit(f"refusing to overwrite differing {path}")
        if prior == text:
            return pin(path)
    path.write_text(text, encoding="utf-8", newline="\n")
    return pin(path)

def write_json(path, doc, overwrite=False):
    return write_text(path, json.dumps(doc, indent=2, ensure_ascii=False) + "\n", overwrite=overwrite)

def assemble_vibe(name, keys):
    parts = ",".join(f'{{key: "{key}", mesh: {key}}}' for key in keys)
    return f'let {name} = capability.invoke("hypermedia.manifold.sweep_assembly_profile", {{title: "{name}", parts: [{parts}]}});'

def native(args, log, check=True):
    if sha(SYNTH) != SYNTH_SHA:
        raise RuntimeError("Pinned Synth executable digest changed")
    env = dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result = subprocess.run([str(SYNTH),*map(str,args)],cwd=HERE,env=env,
                            capture_output=True,encoding="utf-8",timeout=2400)
    log.write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError(f"Pinned Synth failed ({result.returncode}), see {log}")
    return result

def invoke(name, operation, args):
    return f'let {name} = capability.invoke("hypermedia.{operation}", {args});'

def seal(scope, resolution):
    return invoke("sealed","manifold.seal_sdf_brick_10d",
                  f'{{mesh:wall_mesh,entity_iri:"{ASSET}",wall_iri:"{WALL}",lumen_iri:"{cavity(scope)}",'
                  f'resolution:{resolution},padding:0.004,narrow_band_voxels:4.0}}')

def preflight(vibe):
    if any(Path(f).parent == HERE.parent.parent for f in re.findall(r'"([^"\n]+\.q42)"', vibe)):
        raise RuntimeError("Vault output resolves to production root")
    denied = r'boolean_3d"\s*,\s*\{[^}]*op\s*:\s*"union"|seal_leaf_assembly_10d|compile_vertebrate_anatomy_10d|import_mesh|fovea_cutter|scale\s*:\s*\[\s*-\d'
    if re.search(denied,vibe):
        raise RuntimeError("Generated Vibe contains a forbidden operation")

def source(blocks, resources, inputs=()):
    files=[f'{{key:"{filename}",resource:{resource}}}' for filename,resource in resources.items()]
    files += [f'{{key:"{name}",kind:"{kind}",input:"{name}"}}' for name,kind in inputs]
    return "\n".join([*blocks,"let mut asset = {files:["+",\n".join(files)+"]};",""])

def execute_vibe(folder,vibe,out,inputs=()):
    folder.mkdir(parents=True,exist_ok=True)
    preflight(vibe)
    file=folder/"source.vibe"
    if file.exists() and file.read_text(encoding="utf-8") != vibe:
        raise RuntimeError(f"Retain existing source and use a new run: {file}")
    if (folder/out).exists():
        if not (folder/"export").is_dir():
            raise RuntimeError(f"Existing native bundle lacks its export: {folder/out}")
        return
    file.write_text(vibe,encoding="utf-8")
    args=["produce","--profile","files","--quality-profile","production16","--source",file]
    for key,kind,path in inputs:
        args.extend(["--input",key,kind,path])
    native([*args,"--out",folder/out,"--export-dir",folder/"export"],folder/"produce.log")

def cavity(scope):
    return ASSET+"#"+CAVITIES[scope][0]



def radial(station, center_u, center_v, radius_u, radius_v, detail=0, cell=0):
    """Polar ring in the X direction, clockwise viewed from +X."""
    points = []
    for index in range(N):
        angle = math.tau * index / N
        ripple = 1 + detail * (.56*math.cos(5*angle+.42) + .32*math.sin(3*angle-.3))
        # Type II cells bulge into the airspace near a septal corner.
        ripple -= cell * math.exp(-.5*(math.remainder(angle-2.0, math.tau)/.24)**2)
        points.append((station, center_u + radius_u*ripple*math.cos(angle),
                       center_v - radius_v*ripple*math.sin(angle)))
    return points


def partition(ring):
    one, two = N//4, 3*N//4
    p, q = ring[one], ring[two]
    seam = [tuple((1-f)*a+f*b for a,b in zip(p,q))
            for f in (i/(N//4) for i in range(1,N//4))]
    return ring[one:two+1]+seam[::-1], ring[two:]+ring[:one+1]+seam


def phased(reference, station, center_u, center_v, radius_u, radius_v):
    mid_u = sum(p[1] for p in reference)/len(reference)
    mid_v = sum(p[2] for p in reference)/len(reference)
    result = []
    for _, u, v in reference:
        length = math.hypot(u-mid_u, v-mid_v)
        result.append((station, center_u + radius_u*(u-mid_u)/length,
                       center_v + radius_v*(v-mid_v)/length))
    return result


def loft(name, rings, invert=False, samples=2, caps=False):
    if invert:
        rings = rings[::-1]
    points = json.dumps(rings, separators=(",",":"))
    points = json.dumps([[[round(v, 9) for v in p] for p in r] for r in rings], separators=(",",":"))
    return invoke(name,"manifold.loft",
                  f'{{sections:{points},interpolation:"cubic",samples:{samples},caps:{str(caps).lower()}}}')


def cap_loop(blocks, name, left, right, bridges, invert=False, transform=lambda p:p):
    """Weld a bifurcation and reunion along the actual shared seams."""
    parts = []
    for index, rings in enumerate((left,right)):
        local = f"{name}_chamber_{index}"
        blocks.append(loft(local, [[transform(p) for p in ring] for ring in rings], invert))
        parts.append(local)
    lo,hi = partition(left[-1]),partition(right[0])
    for index,(first,last,stations) in enumerate(zip(lo,hi,bridges)):
        rows = [first]+[phased(first,*s) for s in stations]+[last]
        local = f"{name}_route_{index}"
        blocks.append(loft(local, [[transform(p) for p in ring] for ring in rows], invert))
        parts.append(local)
    for index,(ring,delta) in enumerate(((left[0],-.0006),(right[-1],.0006))):
        center = (ring[0][0]+delta, sum(p[1] for p in ring)/len(ring),
                  sum(p[2] for p in ring)/len(ring))
        rows = [[center]*len(ring),ring] if index==0 else [ring,[center]*len(ring)]
        local = f"{name}_end_{index}"
        blocks.append(loft(local, [[transform(p) for p in row] for row in rows], invert, samples=1))
        blocks.append(invoke(local+"_clean", "manifold.realize_instances",
                             '{instances:{prototype:'+local+',points:[[0,0,0]]}}'))
        parts.append(local+"_clean")
    return parts


def geometry(emit_components=False):
    blocks = [f"// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}", 'requires [capability("capability.invoke")];',
              "// Local tissue frame. X left, Y superior, Z anterior. Main teaching specimen coordinates in metres."]
    envelope = [
        (-.053,-.000,-.003,.006,.007,.02),(-.050,-.001,-.003,.015,.022,.15),
        (-.044,-.001,-.004,.028,.033,.22),(-.035,-.001,-.005,.044,.040,.19),
        (-.026,-.002,-.007,.049,.042,.10),(-.016,0,-.009,.055,.043,.11),
        (-.006,0,-.010,.056,.039,.12),(0,0,-.011,.057,.036,.12),
        (.008,0,-.010,.056,.038,.10),(.019,.001,-.008,.055,.044,.12),
        (.031,.004,-.005,.049,.043,.13),(.041,.004,-.002,.033,.038,.22),
        (.050,.001,0,.020,.025,.18),(.054,0,0,.007,.010,.10),
    ]
    blocks.append(loft("outer", [radial(*r) for r in envelope], samples=3, caps=True))
    left_air = [radial(*r) for r in [
        (-.045,-.001,.005,.003,.004,.12),(-.041,-.002,.006,.010,.010,.21),
        (-.036,-.003,.006,.018,.016,.20),(-.028,-.002,.008,.024,.018,.21),
        (-.021,0,.009,.021,.017,.21,.12),(-.015,0,.010,.017,.013,.18,.09),
        (-.011,0,.010,.014,.011,.10)]]
    right_air = [radial(*r) for r in [
        (.011,.001,.009,.014,.011,.10),(.015,.002,.009,.017,.014,.14,.06),
        (.021,.003,.009,.022,.019,.24,.12),(.028,.005,.010,.026,.020,.28),
        (.035,.005,.009,.020,.018,.24),(.041,.004,.008,.011,.013,.21),
        (.047,.003,.005,.003,.005,.15)]]
    air_bridges = [
        [(-.007,-.010,.010,.0048,.0043),(-.003,-.010,.010,.0032,.0030),
         (.002,-.010,.010,.0032,.0030),(.007,-.009,.009,.0048,.0040)],
        [(-.007,.010,.009,.0048,.0044),(-.003,.010,.009,.0035,.0032),
         (.002,.010,.009,.0035,.0032),(.007,.011,.009,.0051,.0042)],
    ]
    air_parts = cap_loop(blocks, "air_inside", left_air, right_air, air_bridges, invert=True)
    # Both septal rails share the two junctions in this representative capillary sheet.
    left_blood = [radial(*r) for r in [
        (-.039,0,-.022,.005,.0035,.05),(-.035,0,-.023,.013,.0057,.05),
        (-.031,0,-.024,.020,.0067,.04),(-.027,0,-.024,.026,.0071,.05)]]
    right_blood = [radial(*r) for r in [
        (.028,0,-.024,.026,.0071,.04),(.032,0,-.024,.020,.0067,.04),
        (.037,0,-.023,.013,.0057,.05),(.041,0,-.022,.005,.0035,.05)]]
    blood_bridges = [
        [(-.023,-.023,-.024,.0081,.0067),(-.014,-.026,-.024,.0083,.0068),
         (0,-.028,-.023,.0084,.0066),(.014,-.026,-.023,.0081,.0069),
         (.023,-.023,-.024,.0082,.0068)],
        [(-.023,.023,-.025,.0084,.0066),(-.014,.026,-.025,.0083,.0068),
         (0,.029,-.024,.0084,.0067),(.014,.027,-.024,.0081,.0069),
         (.024,.023,-.024,.0082,.0068)],
    ]
    blood_parts = cap_loop(blocks,"blood_inside",left_blood,right_blood,blood_bridges,
                           invert=True,transform=lambda p:(-p[1],p[0],p[2]))
    blocks.append(assemble_vibe("stitched_specimen",["outer",*air_parts,*blood_parts]))
    blocks.append(invoke("wall_mesh","manifold.realize_instances",
                         '{instances:{prototype:stitched_specimen.mesh,points:[[0,0,0]]}}'))
    if emit_components:
        for scope,parts in (("air",air_parts),("blood",blood_parts)):
            # Dissection caches preserve the exact inward-wound tissue interfaces for inspection.
            blocks.append(assemble_vibe(scope+"_interface",parts))
            blocks.append(invoke(scope+"_mesh","manifold.realize_instances",
                                 '{instances:{prototype:'+scope+'_interface.mesh,points:[[0,0,0]]}}'))
    return blocks


def geometry_probe(attempt):
    blocks = geometry(emit_components=True)
    resources = {}
    for name in ("wall","air","blood"):
        blocks.append(invoke(name+"_10d","manifold.compile_10d",f'{{mesh:{name}_mesh}}'))
        resources[f"{name}-probe.10d"] = name+"_10d"
    execute_vibe(attempt/"geometry",source(blocks,resources),"geometry.hmc")
    for name in ("wall","air","blood"):
        location = attempt/"geometry"/"export"/f"{name}-probe.10d"
        preview = attempt/"geometry"/f"preview-{name}"
        if not preview.exists():
            native(["preview","--asset",location,"--out",preview],
                   attempt/"geometry"/f"preview-{name}.log")


def inspect_leaf(path):
    raw = path.read_bytes()
    if raw[:6] != b"10d\0\2\0":
        raise RuntimeError(f"Expected v2 10D: {path}")
    table, count = unpack_from("<II", raw, 56)
    sections = {}
    for row in range(table, table + count*24, 24):
        offset, length = unpack_from("<II", raw, row+4)
        sections[raw[row]] = raw[offset:offset+length]
    identity = sections[15]
    typed = {unpack_from("<H", identity, row+8)[0]
             for row in range(112, len(identity), 48)}
    mesh = sections[1]
    flags, vertices, triangles = unpack_from("<HxxII", mesh)
    end = 40 + 6*vertices
    points = list(iter_unpack("<HHH", mesh[40:end]))
    faces = [tuple(points[index] for index in tri)
             for tri in iter_unpack("<HHH" if flags & 1 else "<III", mesh[end:])]
    edges = Counter()
    directed = Counter()
    incident = defaultdict(list)
    for index, (a, b, c) in enumerate(faces):
        for vertex in (a, b, c):
            incident[vertex].append(index)
        for edge in ((a,b), (b,c), (c,a)):
            edges[tuple(sorted(edge))] += 1
            directed[edge] += 1
    pending = set(range(len(faces)))
    shells = []
    while pending:
        active = [pending.pop()]
        six_volume = 0
        size = 0
        while active:
            i = active.pop()
            a, b, c = faces[i]
            size += 1
            six_volume += (a[0]*(b[1]*c[2]-b[2]*c[1])
                           - a[1]*(b[0]*c[2]-b[2]*c[0])
                           + a[2]*(b[0]*c[1]-b[1]*c[0]))
            for point in (a, b, c):
                for neighbor in incident[point]:
                    if neighbor in pending:
                        pending.remove(neighbor)
                        active.append(neighbor)
        shells.append({"triangles": size, "signedSixVolumeQuantized": six_volume})
    return {
        "meshTriangles": triangles, "meshVertices": vertices,
        "coordinateWeldedVertices": len(set(points)), "coordinateWeldedEdges": len(edges),
        "coordinateWeldedEulerCharacteristic": len(set(points))-len(edges)+triangles,
        "hasHolo": 0x306 in typed, "hasSdfb": 0x307 in typed and 0x18 in sections,
        "hasCbld": 0x305 in typed, "hasSkl2": 0x10 in sections, "hasAref": 0x301 in typed,
        "boundaryEdges": sum(n == 1 for n in edges.values()),
        "nonmanifoldEdges": sum(n > 2 for n in edges.values()),
        "unbalancedEdges": sum(directed[a,b] != directed[b,a] for a,b in edges),
        "degenerateFaces": sum(len(set(face)) < 3 for face in faces),
        "shells": sorted(shells, key=lambda shell: abs(shell["signedSixVolumeQuantized"]), reverse=True),
    }

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({**RIGHTS,**data},indent=2)+"\n",encoding="utf-8")

def sha_mesh(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    for row in range(table,table+count*24,24):
        if raw[row]==1:
            offset,length=unpack_from("<II",raw,row+4)
            return sha256(raw[offset:offset+length]).hexdigest()
    raise RuntimeError(f"No inline mesh in {path}")

def decode_geometry(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    entry=next(row for row in range(table,table+count*24,24) if raw[row]==1)
    offset,length=unpack_from("<II",raw,entry+4)
    mesh=raw[offset:offset+length]
    flags,_,nv,nt,*bounds=unpack_from("<HHII6f",mesh)
    end=40+nv*6
    coords=[tuple(lo+(hi-lo)*k/65535 for lo,hi,k in zip(bounds[:3],bounds[3:],vertex))
            for vertex in iter_unpack("<HHH",mesh[40:end])]
    faces=list(iter_unpack("<HHH" if flags&1 else "<III",mesh[end:]))
    if len(faces)!=nt:
        raise RuntimeError(f"Unexpected section mesh layout for {path}")
    return coords,faces

def section_contours(mesh, plane, retain_points=False):
    points, faces = mesh
    distances=[sum(a*b for a,b in zip(p,plane))+plane[3] for p in points]
    pivot=max(range(3),key=lambda i:abs(plane[i]))
    u,v=[i for i in range(3) if i != pivot]
    links=defaultdict(set)
    for a,b,c in faces:
        cross=[]
        for i,j in ((a,b),(b,c),(c,a)):
            di,dj=distances[i],distances[j]
            if (di < 0)==(dj < 0):
                continue
            t=di/(di-dj)
            cross.append(tuple(round(points[i][k]+t*(points[j][k]-points[i][k]),8) for k in (u,v)))
        if len(cross)==2 and cross[0] != cross[1]:
            a,b=cross
            links[a].add(b)
            links[b].add(a)
    if any(len(adj)!=2 for adj in links.values()):
        raise ValueError("Non-closed section intersection")
    unseen=set(links)
    rings=[]
    while unseen:
        first=unseen.pop()
        ring=[first]
        prev,current=first,min(links[first])
        while current != first:
            unseen.remove(current)
            ring.append(current)
            prev,current=current,next(p for p in links[current] if p!=prev)
        rings.append(ring)
    def inside(point, ring):
        x,y=point
        return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
                   for a,b in zip(ring,ring[1:]+ring[:1]))%2
    results=[]
    for ring in rings:
        nested=sum(inside(ring[0],other) for other in rings if other is not ring)%2==1
        area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1])))/(2*abs(plane[pivot]))
        mins=[min(p[k] for p in ring) for k in range(2)]
        maxs=[max(p[k] for p in ring) for k in range(2)]
        results.append(dict(enclosedPositiveContour=nested,areaM2=area,
                            axes=[u,v],boundsM=[mins,maxs],vertices=len(ring)))
        if retain_points: results[-1]["points"] = ring
    return sorted(results,key=lambda row:-row["areaM2"])



def sub(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def cross(a,b):
    return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def edge_hits(source, target):
    target_a, target_b, target_c = target
    v, w = sub(target_b,target_a), sub(target_c,target_a)
    for a,b in zip(source,source[1:]+source[:1]):
        direction = sub(b,a)
        p = cross(direction,w)
        det = dot(v,p)
        if abs(det) < 1e-17:
            continue
        tvec = sub(a,target_a)
        u = dot(tvec,p)/det
        if not -1e-8 <= u <= 1+1e-8:
            continue
        q = cross(tvec,v)
        h = dot(direction,q)/det
        if h < -1e-8 or h+u > 1+1e-8:
            continue
        t = dot(w,q)/det
        if 1e-6 < t < 1-1e-6:
            return True
    return False


def intersection_screen(mesh):
    from itertools import product
    points,faces = mesh
    index = defaultdict(list)
    size = .003
    triangles = [tuple(points[i] for i in face) for face in faces]
    lower = [tuple(min(p[k] for p in tri) for k in range(3)) for tri in triangles]
    upper = [tuple(max(p[k] for p in tri) for k in range(3)) for tri in triangles]
    crossings = []
    tested = 0
    for i,tri in enumerate(triangles):
        cells = list(product(*(range(math.floor(a/size),math.floor(b/size)+1)
                               for a,b in zip(lower[i],upper[i]))))
        for j in {j for cell in cells for j in index[cell]}:
            other = triangles[j]
            if any(a in other for a in tri):
                continue
            if any(upper[i][k] < lower[j][k] or upper[j][k] < lower[i][k] for k in range(3)):
                continue
            tested += 1
            if edge_hits(tri,other) or edge_hits(other,tri):
                crossings.append([i,j])
        for cell in cells:
            index[cell].append(i)
    return {"testedAabbOverlaps":tested, "properNonAdjacentCrossings":crossings,
            "coordinateToleranceM":.000003}


EXACT_PLANES = {
    "coronal-alveolar-sac":[0,0,1,0],
    "axial-blood-air-barrier":[0,1,0,0],
    "sagittal-septal-capillary":[1,0,0,0],
}


def classify_plane(meshes,plane):
    result = {}
    for name,mesh in meshes.items():
        rows = section_contours(mesh,plane,True)
        for row in rows:
            row.pop("points",None)
        result[name] = rows
    return result


def metrology(attempt):
    folder = attempt/"geometry"
    leaves = {name:folder/"export"/f"{name}-probe.10d" for name in ("wall","air","blood")}
    meshes = {key:decode_geometry(path) for key,path in leaves.items()}
    topology = {name:inspect_leaf(path) for name,path in leaves.items()}
    contours = {name:classify_plane(meshes,plane) for name,plane in EXACT_PLANES.items()}
    intersection = intersection_screen(meshes["wall"])
    report = {"sources":{name:pin(path) for name,path in leaves.items()},
              "topology":topology,"intersection":intersection,"exactContours":contours}
    save(folder/"geometry-receipt.json",report)
    return report




def section_member(scope):
    return f"{scope}-section-source.10d"


def rig_source():
    children = ((cavity("air"),.035,.16),(cavity("blood"),.048,.04),
                (ASSET+"#left-alveolar-compliance",.030,.16),
                (ASSET+"#right-alveolar-compliance",.031,.16),
                (ASSET+"#septal-tether",.008,.08))
    joints=[f'{{iri:"{ASSET}",swing_twist_rad:[0.0,0.0,0.0,0.0]}}']
    for iri,length,swing in children:
        joints.append(f'{{iri:"{iri}",parent:0,bone_length_m:{length},'
                      f'swing_twist_rad:[{swing},{swing},-{swing},{swing}],'
                      'epistemic_tier:6,observation_method:0,confidence_q8:128}')
    return invoke("rigged","kinetics.compile_skl2_rig","{source:sealed.asset,joints:["+",".join(joints)+"]}")


def field_zone(attempt,scope):
    folder=attempt/SEAL_DIR/scope
    blocks=geometry()
    blocks.append(seal(scope,56 if scope=="air" else 48))
    resources={section_member(scope):"sealed.asset",f"{scope}.sdfb":"sealed.field"}
    if scope=="air":
        blocks.append(rig_source())
        resources[SLUG+".10d"]="rigged.container_10d"
        resources[SLUG+".sdfb"]="sealed.field"
    execute_vibe(folder,source(blocks,resources),SLUG+".hmc")


def normalize(plane):
    magnitude=math.sqrt(sum(v*v for v in plane[:3]))
    return [v/magnitude for v in plane]


def section_candidates(attempt):
    folder=attempt/"geometry"
    meshes={name:decode_geometry(folder/"export"/f"{name}-probe.10d") for name in ("air","blood")}
    candidates={}
    for section,original,tests,scope in (
        ("coronal-alveolar-sac","coronal-alveolar-sac",[(0,0,1,0)],"air"),
        ("axial-blood-air-barrier-offset","axial-blood-air-barrier",
         [(0,1,0,k) for k in (.025,.027,.028,.029,.030,.031,.032,.034)]+
         [(0,1,s,k) for s in (-.35,-.5,-.65,-.8,-1,-1.25) for k in (-.026,-.03,-.035)],"blood"),
        ("sagittal-septal-capillary-oblique","sagittal-septal-capillary",
         [(1,0,s,k) for s in (-.4,-.5,-.6,-.7,-.8,-.9,-1,-1.1)
          for k in (-.039,-.042,-.044,-.046,-.047,-.049,-.051)],"blood"),
    ):
        rows=[]
        for test in tests:
            p=normalize(test)
            try:
                registration=classify_plane(meshes,p)
            except ValueError:
                continue
            other="blood" if scope=="air" else "air"
            if registration[other] or not registration[scope]:
                continue
            rows.append({"plane":p,"scope":scope,"roster":original,"registration":registration,
                         "area":sum(loop["areaM2"] for loop in registration[scope])})
        candidates[section]=sorted(rows,key=lambda row:-row["area"])
    save(folder/"candidate-plane-receipt.json",candidates)
    return candidates


def run_metrology(attempt):
    geometry_probe(attempt)
    report=metrology(attempt)
    crossings=report["intersection"]["properNonAdjacentCrossings"]
    if crossings:
        raise RuntimeError(f"Geometry has {len(crossings)} proper nonadjacent crossings")
    options=section_candidates(attempt)
    print({key:[(r["plane"],round(r["area"]*1e6,2)) for r in rows[:4]]
           for key,rows in options.items()},flush=True)


def read_cbor(stream):
    # QBDL v1 writes a definite-length CBOR footer.
    def take(count):
        data = stream.read(count)
        if len(data) != count:
            raise ValueError("Truncated CBOR footer")
        return data

    header = take(1)[0]
    kind, extra = divmod(header, 32)
    if extra >= 28:
        raise ValueError("Unsupported CBOR header")
    value = extra if extra < 24 else int.from_bytes(take(1 << (extra - 24)), "big")
    if kind == 0:
        return value
    if kind == 1:
        return -1 - value
    if kind == 2:
        return take(value)
    if kind == 3:
        return take(value).decode("utf-8")
    if kind == 4:
        return [read_cbor(stream) for _ in range(value)]
    if kind == 5:
        return {read_cbor(stream): read_cbor(stream) for _ in range(value)}
    if kind == 7 and extra in (20, 21, 22):
        return {20: False, 21: True, 22: None}[extra]
    raise ValueError("Unsupported CBOR type in package index")

def verify_hmc_members(bundle, export, names):
    """Verify native bundle contents against their indexed and exported bytes."""
    verified = {}
    with bundle.open("rb") as stream:
        header = stream.read(64)
        version, flags, count, start, size, total = unpack_from("<HHIQQQ", header, 4)
        if header[:4] != b"QBDL" or version != 1 or total != bundle.stat().st_size or start+size != total:
            raise RuntimeError(f"Invalid QBDL bundle structure: {bundle}")
        stream.seek(start)
        index = io.BytesIO(stream.read(size))
        rows = read_cbor(index)
        entries = {row["key"]:row for row in rows}
        if count != len(entries) or index.tell() != size:
            raise RuntimeError(f"Invalid QBDL member index: {bundle}")
        for name in names:
            key = "outputs/" + name
            row = entries[key]
            offset,length = row["offset"],row["length"]
            if offset < 64 or offset%(4096 if flags & 1 else 64) or offset+length > start:
                raise RuntimeError(f"Invalid QBDL member extent: {key}")
            stream.seek(offset)
            data = stream.read(length)
            digest = sha256(data).hexdigest()
            if digest != bytes(row["sha256"]).hex() or digest != sha(export/name):
                raise RuntimeError(f"QBDL member digest mismatch: {key}")
            verified[key] = digest
    return verified


def renderer_graph(field):
    from collections import deque
    from functools import lru_cache
    from itertools import product
    raw=field.read_bytes()
    version,encoding,count=unpack_from("<HBxI",raw,4)
    if raw[:4]!=b"SDFB" or version not in (2,3) or encoding!=1:
        raise ValueError(f"Unrecognized signed field: {field}")
    origin=unpack_from("<3f",raw,12)
    bases=unpack_from("<3f",raw,24)
    scale=unpack_from("<f",raw,36)[0]
    stride=(len(raw)-64)//count
    bricks={}
    for start in range(64,len(raw),stride):
        x,y,z,level=unpack_from("<IIIB",raw,start)
        bricks[level,x,y,z]=start+64
    top=max(k[0] for k in bricks)
    size=[(n*8-1)*2**top+1 for n in unpack_from("<3I",raw,40)]
    spacing=[d/2**top for d in bases]
    @lru_cache(maxsize=200000)
    def sdf(p, level=top):
        x,y,z=p
        key=(level,x//8,y//8,z//8)
        if key in bricks:
            return unpack_from("<h",raw,bricks[key]+2*(x%8+8*(y%8)+64*(z%8)))[0]*scale
        if level==0:
            return 32767*scale
        axes=[[(v//2,1.)] if not v%2 else [(v//2,.5),(v//2+1,.5)] for v in p]
        return sum(wx*wy*wz*sdf((i,j,k),level-1)
                   for (i,wx),(j,wy),(k,wz) in product(*axes))
    def cell(p):
        return tuple(max(0,min(n-1,round((w-o)/d)))
                     for w,o,d,n in zip(p,origin,spacing,size))
    def metres(p):
        return tuple(o+i*d for i,o,d in zip(p,origin,spacing))
    steps=[tuple(s*v for v in edge) for edge in product((0,1),repeat=3) if any(edge) for s in (-1,1)]
    def trace(a,b,permit):
        parent={a:None}
        queue=deque((a,))
        while queue:
            current=queue.popleft()
            if current==b:
                steps_taken=[]
                while current is not None:
                    steps_taken.append(current)
                    current=parent[current]
                return steps_taken[::-1]
            for edge in steps:
                p=tuple(i+j for i,j in zip(current,edge))
                if (p not in parent and all(0<=i<n for i,n in zip(p,size)) and permit(metres(p)) and sdf(p)>0):
                    parent[p]=current
                    queue.append(p)
        raise RuntimeError(f"Renderer positive path absent from {metres(a)} to {metres(b)}")


    def region(seed):
        if sdf(seed)<=0:
            raise RuntimeError(f"Expected positive lumen at {metres(seed)}, got {sdf(seed)}")
        visited={seed}
        queue=deque((seed,))
        while queue:
            p=queue.popleft()
            for e in steps:
                q=tuple(a+b for a,b in zip(p,e))
                if q not in visited and all(0<=a<b for a,b in zip(q,size)) and sdf(q)>0:
                    visited.add(q)
                    queue.append(q)
        return visited

    air=cell((-.028,0,.007))
    air_other=cell((.029,.003,.009))
    blood=cell((.029,0,-.023))
    blood_other=cell((-.028,0,-.023))
    routes={}
    for name,(a,b,permit) in {
        "inferiorKohnPore":(air,air_other,lambda p:abs(p[0])>.009 or p[1]<-.005 and p[2]>.004),
        "superiorKohnPore":(air,air_other,lambda p:abs(p[0])>.009 or p[1]>.005 and p[2]>.004),
        "inferiorCapillaryJunction":(blood,blood_other,lambda p:abs(p[0])>.013 or p[1]<-.025 and p[2]<-.014),
        "superiorCapillaryJunction":(blood,blood_other,lambda p:abs(p[0])>.013 or p[1]>.025 and p[2]<-.014),
    }.items():
        link=trace(a,b,permit)
        routes[name]={"pathM":[metres(p) for p in link],"minSignedDistanceM":min(sdf(p) for p in link)}
    air_region=region(air)
    blood_region=region(blood)
    boundary=lambda cells:any(any(x in (0,n-1) for x,n in zip(p,size)) for p in cells)
    separation=(not air_region.intersection(blood_region) and not boundary(air_region) and not boundary(blood_region))
    barrier_samples=[]
    for cut_x in (-.026,.028):
        lower=cell((cut_x,0,-.023))
        upper=cell((cut_x,0,.007))
        values=[(metres((lower[0],lower[1],z)),sdf((lower[0],lower[1],z)))
                for z in range(lower[2],upper[2]+1)]
        barrier_samples.append({"probeM":[cut_x,0],"samples":values,
                                "tissueNodes":sum(d<0 for _,d in values)})
    if not separation or not all(row["tissueNodes"] for row in barrier_samples):
        raise RuntimeError(f"Renderer signed graph leaked or tissue bridge absent in {field}: "
                           f"air {len(air_region)}, blood {len(blood_region)}")
    return dict(sha256=sha(field),dimensions=size,spacingM=spacing,refinementLevel=top,
                neighborCount=len(steps),openRoutes=routes,separateAndInternal=separation,
                airPositiveNodes=len(air_region),bloodPositiveNodes=len(blood_region),barrierSamples=barrier_samples)


def q(value):
    return json.dumps(value,ensure_ascii=False)


def numseq(items):
    return "["+", ".join(f"{v:.9f}".rstrip("0").rstrip(".") if v else "0" for v in items)+"]"


def select_cuts(attempt):
    options=section_candidates(attempt)
    selected={}
    for name,choices in options.items():
        if not choices:
            raise RuntimeError(f"No isolated full-wall plane for {name}")
        row=choices[0] if not name.startswith("axial") else next(row for row in choices if row["plane"]==[0.0,1.0,0.0,.028])
        angle=math.degrees(math.acos(dot(row["plane"][:3],EXACT_PLANES[row["roster"]][:3])))
        row["angleDegrees"]=angle
        row["offsetM"]=-row["plane"][3]
        selected[name]=row
    save(attempt/"cut-selection.json",selected)
    return selected


def descriptor_pass(attempt, cuts):
    folder=attempt/"native-descriptors-b"
    blocks=[f"// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}",'requires [capability("capability.invoke")];']
    inputs={}
    resources={}
    for i,(key,row) in enumerate(cuts.items()):
        scope=row["scope"]
        filename=section_member(scope)
        inputs[filename]=(filename,"10d",attempt/SEAL_DIR/scope/"export"/filename)
        binding=f"descriptor_{i}"
        blocks.append(invoke(binding,"manifold.configure_interactive_cutaway",
                             '{source:'+q(filename)+',plane_abcd:'+numseq(row["plane"])+'}'))
        resources["sections/"+key+".json"]=binding+".descriptor"
    execute_vibe(folder,source(blocks,resources),SLUG+".hmc",list(inputs.values()))
    return folder/"export"


def field_review(attempt):
    field_root=attempt/SEAL_DIR
    raw_sources={scope:field_root/scope/"export"/section_member(scope) for scope in CAVITIES}
    meshes={scope:sha_mesh(p) for scope,p in raw_sources.items()}
    primary=field_root/"air"/"export"/(SLUG+".10d")
    meshes["rigged"]=sha_mesh(primary)
    meshes["probe"]=sha_mesh(attempt/"geometry"/"export"/"wall-probe.10d")
    if len(set(meshes.values()))!=1:
        raise RuntimeError("The full wall mesh differs across field passes, primary or probe")
    signed={}
    for scope in CAVITIES:
        signed[scope]=renderer_graph(field_root/scope/"export"/(scope+".sdfb"))
        save(attempt/f"signed-{scope}.json",signed[scope])
    save(attempt/"field-receipt.json",{"meshPayloads":meshes,"signedTopology":signed})
    return signed




LABEL = "Adult alveolar sac, type I and type II pneumocytes, and pulmonary capillary septal barrier"
NS = "https://schema.qualiadb.org/medical-atlas#"
FMA_VAULT = Path("C:/github/ontology/biomedical/FMA/fma.q42")
UBERON_VAULT = Path("C:/github/ontology/biomedical/uberon/uberon.q42")
FMA_BASE = "http://purl.org/sig/ont/fma/fma"
UBERON_BASE = "http://purl.obolibrary.org/obo/UBERON_"
FMA_IDENTITIES = {7317:"Alveolar sac",7318:"Pulmonary alveolus",14117:"Wall of pulmonary alveolus",
                  14121:"Pulmonary capillary",62500:"Type I alveolar epithelial cell",
                  62501:"Type II alveolar epithelial cell",264928:"Pulmonary capillary plexus"}
UBERON_IDENTITIES = {"0002169":"alveolar sac","0002299":"alveolus of lung","0002048":"lung"}
REFERENCES = {
    "https://doi.org/10.1126/science.137.3530.577":"Weibel and Gomez, quantitative human lung architecture.",
    "https://pubmed.ncbi.nlm.nih.gov/3693221/":"Human interalveolar pore distribution by scanning electron microscopy.",
    "https://academic.oup.com/ajrccm/article-abstract/119/3/425/8565693":"Adult human microscopy measured mean aperture diameter of 5.3 µm and identified lining material.",
    "https://rupress.org/jcb/article-abstract/21/3/367/16325/A-MORPHOMETRIC-STUDY-ON-THE-THICKNESS-OF-THE":"Rat microscopy supports the epithelial, interstitial and endothelial barrier ordering. Rat thickness is not applied as human measurement.",
    "https://journal.chestnet.org/article/S0012-3692%2815%29246314-5/fulltext":"Adult human lung biopsy morphometry, normal lung.",
}
CAVEATS = (
    "Adult local alveolar teaching block in an assumed lung-parenchymal frame. No donor, sex, disease, perfusion, inflation-pressure or population-average claim.",
    "Two neighbouring local chambers communicate through two discrete anatomical pore analogues. The chamber tips and vascular junction terminal sampling limits are intentionally closed at the bounds of this specimen. The alveolar duct and additional acini lie outside the block.",
    "A 200× base teaching enlargement registers the alveolar geometry. Pores, capillary lumen and wall are further enlarged to survive the pinned signed field; measured teaching coordinates must never be used for human physiology or morphometry.",
    "The two-rail anastomotic loop illustrates a local element of the septal microvascular mesh. A branching whole-lung network, vessel filling, endothelial permeability, lining surfactant and flow dynamics are outside this scope.",
    "Open pore patency means modeled gas-space connectivity. Surfactant or lining material may bridge openings in vivo. The specimen does not establish physiological collateral ventilation.",
    "The true-coordinate histology inset is an independent illustrative 0.60 µm thin-side diffusion stack. Its three layer thicknesses are model assumptions. The epithelial surface includes Type II dome relief at a corner, and Type I spreads over the thin gas-exchange region.",
    "SKL2 is a declarative alveolar compliance anchor registration. Tissue constitutive parameters and respiratory timing are unspecified.",
)
CUT_LABELS = {
    "coronal-alveolar-sac":("Coronal alveolar sac","Prescribed coronal z = 0. The airspace contours are isolated."),
    "axial-blood-air-barrier-offset":("Axial blood–air barrier, inferior offset",
        "Rule 9a. The prescribed axial level crosses both spaces. A 28 mm inferior teaching-coordinate offset shows the inferior septal capillary junction with air contours absent."),
    "sagittal-septal-capillary-oblique":("Sagittal septal capillary, posterior oblique",
        "Rule 9a. The prescribed midline crosses both pores and capillary junctions. Tilted about the superior axis, the selected plane isolates the posterior capillary rail and part of its junction."),
}


def dissection(attempt,display=False):
    folder=attempt/("histology-display-b" if display else "registered-dissection-b")
    blocks=geometry()
    resources={}
    for name,normal in (("axial-barrier-control",[0,1,0]),("sagittal-septal-control",[1,0,0])):
        key=name.replace("-","_")
        blocks.append(invoke(key,"manifold.bisect_plane",
                             '{mesh:wall_mesh,plane_origin:[0,0,0],plane_normal:'+numseq(normal)+','
                             'clear_outer:true,clear_inner:false,fill_cap:false}'))
        blocks.append(invoke(key+"_leaf","manifold.compile_10d",
                             '{mesh:'+key+',entity_iri:'+q(ASSET+"#"+name)+'}'))
        resources[name+".10d"]=key+"_leaf"
    # Each microscopic leaf uses physical metres. On screen the local window is magnified.
    # The relative z ordering and the non-overlapping interfaces are native geometry.
    layers={
        "type-i-pneumocyte":(-.008,.230,.110,0),
        "fused-basal-lamina":(-.008,.060,.060,0),
        "pulmonary-endothelium":(-.008,-.130,.130,0),
        "type-ii-pneumocyte":(8.5,.965,.635,1),
    }
    histology=[]
    for name, (x,z,rz,dome) in layers.items():
        key=name.replace("-","_")
        stations=[]
        if dome:
            profile=[(-2.5,.64,.39),(-1.8,1.42,.81),(-.5,2.15,.98),
                     (.9,1.92,.96),(2.1,1.40,.67),(2.7,.59,.38)]
        else:
            profile=[(-5.5,3.7,.74),(-3.7,4.1,1),(0,4.3,1),
                     (2.7,4.1,1),(4.7,3.7,1),(5.6,3.1,.73)]
        for sx,ry,rweight in profile:
            modulation=.018*math.cos(sx*.18)
            if dome:
                ring=radial(x+sx,0,z+modulation,ry,rz*rweight,.075)
            else:
                # Flat constituent interfaces use the same cubic control rows and curvature.
                # Ring runs right to left at the upper face and returns along the lower face.
                lateral=[ry*(1-2*i/(N//2-1)) for i in range(N//2)]
                bend=lambda y:.018*math.cos(sx*.18)-.032*(y/ry)**2
                ring=[(x+sx,y,z+rz+bend(y)) for y in lateral]
                ring += [(x+sx,y,z-rz+bend(y)) for y in reversed(lateral)]
            stations.append([tuple(v*(1e-2 if display else 1e-6) for v in row) for row in ring])
        blocks.append(loft(key,stations,samples=3,caps=True))
        blocks.append(invoke(key+"_leaf","manifold.compile_10d",
                             '{mesh:'+key+',entity_iri:'+q(ASSET+"#"+name)+'}'))
        resources["histology/"+name+".10d"]=key+"_leaf"
        histology.append(key)
    blocks.append(assemble_vibe("diffusion_stack",histology))
    blocks.append(invoke("histology_leaf","manifold.compile_10d",
                         '{mesh:diffusion_stack.mesh,entity_iri:'+q(ASSET+"#diffusion-stack")+'}'))
    resources["histology/diffusion-stack.10d"]="histology_leaf"
    execute_vibe(folder,source(blocks,resources),SLUG+".hmc")
    for name in ("axial-barrier-control","sagittal-septal-control","histology/diffusion-stack"):
        preview=folder/("preview-"+name.split("/")[-1])
        if not preview.exists():
            native(["preview","--asset",folder/"export"/(name+".10d"),"--out",preview],
                   folder/(preview.name+".log"))
    return folder/"export"


def sparql(vault,query,log,limit=1500):
    ret=native(["sparql","--vault",vault,"--query",query,"--limit",limit,"--format","json"],log)
    return json.loads(ret.stdout)["bindings"]


def confirm_identity(run):
    results={}
    for key,base,vault,items in (("fma",FMA_BASE,FMA_VAULT,FMA_IDENTITIES),
                                 ("uberon",UBERON_BASE,UBERON_VAULT,UBERON_IDENTITIES)):
        check={}
        for number,label in items.items():
            iri=base+str(number)
            rows=sparql(vault,f"SELECT ?label WHERE {{ <{iri}> <http://www.w3.org/2000/01/rdf-schema#label> ?label }}",
                        run/f"{key}-{number}-label.log",16)
            labels=[row["?label"] for row in rows]
            if not any(value.split("@",1)[0]==label for value in labels):
                raise RuntimeError(f"Pinned source IRI {iri} expected {label}: {labels}")
            check[iri]=labels
        results[key]={"vault":pin(vault),"labels":check}
    save(run/"identity.json",{"ontologyReadback":results,"pinnedSynth":pin(SYNTH,SYNTH_SHA)})
    return results


PREFIX = NOTICE+f"""@prefix a: <{NS}> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix fma: <{FMA_BASE}> .
@prefix uberon: <{UBERON_BASE}> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
"""


def frag(key):
    return f"<{ASSET}#{key}>"


def prepare_overlay(run, attempt, cuts, ontology):
    parent="urn:qualia:anatomy:medical-atlas:frame:adult-distal-lung-parenchyma"
    tether="urn:qualia:anatomy:medical-atlas:tether:interalveolar-elastin-septal-network"
    rows=[f"""<{ASSET}> a a:AnatomicalAsset .
<{ASSET}> rdfs:label {q(LABEL)} ;
    dct:rights {q(COPYRIGHT)} ; dct:license <{LICENSE_URI}> ;
    skos:closeMatch fma:7317, uberon:0002169 ;
    a:containedIn <{parent}> ; a:suspendedBy <{tether}> ;
    a:species <http://purl.obolibrary.org/obo/NCBITaxon_9606> ;
    a:teachingMagnification 200 ;
    a:teachingHmcMember {q("outputs/"+SLUG+".10d")} ;
    a:histologyStackMember "outputs/histology/diffusion-stack.10d" ;
    a:histologyThinSideAssumedM "0.00000060"^^xsd:decimal .
<{parent}> skos:closeMatch uberon:0002048 ; rdfs:label "Distal lung parenchymal frame" .
<{tether}> rdfs:label "Assumed septal attachment to surrounding extracellular elastin" .
<{WALL}> rdfs:label "Interalveolar septal tissue" ; a:partOf <{ASSET}> ; skos:closeMatch fma:14117 .
<{cavity("air")}> rdfs:label "Alveolar gas-exchange airspace lumen" ; a:partOf <{ASSET}> ; a:separatedFrom <{cavity("blood")}> .
<{cavity("blood")}> rdfs:label "Septal pulmonary capillary blood lumen" ; a:partOf <{ASSET}> ; skos:relatedMatch fma:264928 .
"""]
    for n,label,ref in (
        ("left-alveolus","Left model alveolus","fma:7318"),
        ("right-alveolus","Right model alveolus","fma:7318"),
        ("type-i-pneumocyte","Type I pneumocyte spread thin along diffusion surface","fma:62500"),
        ("type-ii-pneumocyte","Type II pneumocyte with corner dome","fma:62501"),
        ("fused-basal-lamina","Fused basal lamina at thin side of septum",None),
        ("pulmonary-endothelium","Pulmonary capillary endothelium",None),
        ("septal-capillary-loop","Representative local septal capillary loop","fma:264928"),
    ):
        link=f" ; skos:closeMatch {ref}" if ref else ""
        rows.append(f"{frag(n)} rdfs:label {q(label)} ; a:partOf <{ASSET}>{link} .")
    for name,min_diameter in (("inferior-kohn-pore",.0060),("superior-kohn-pore",.0064)):
        rows.append(f"{frag(name)} a a:InteralveolarPore ; "
                    f"a:partOf <{WALL}> ; a:nominalTeachingThroatDiameterM {min_diameter:.5f} .")
        for side in ("left-alveolus","right-alveolus"):
            rows.append(f"{frag(name)} a:opensBetween {frag(side)} .")
    rows.extend(f'<{ASSET}> a:namedCavity <{cavity(scope)}> .' for scope in CAVITIES)
    rows.append(f"{frag('type-i-pneumocyte')} a:immediatelyAdjacentTo {frag('fused-basal-lamina')} .")
    rows.append(f"{frag('fused-basal-lamina')} a:immediatelyAdjacentTo {frag('pulmonary-endothelium')} .")
    rows.append(f"{frag('pulmonary-endothelium')} a:immediatelyAdjacentTo <{cavity('blood')}> .")
    rows.append(f'<{cavity("air")}> a:terminalCroppingAxis "X" ; a:cropMinTeachingM -0.0456 ; a:cropMaxTeachingM 0.0476 .')
    rows.append(f'<{cavity("blood")}> a:terminalCroppingAxis "Y" ; a:cropMinTeachingM -0.0396 ; a:cropMaxTeachingM 0.0416 .')
    rows.append(f'{frag("diffusion-stack")} a:displayCopyScale 10000 ; a:displayGeometryMember "outputs/histology/diffusion-stack-display.10d" .')
    for message in CAVEATS:
        rows.append(f'<{ASSET}> rdfs:comment {q(message)} .')
    for uri,desc in REFERENCES.items():
        rows.append(f'<{ASSET}> dct:source <{uri}> . <{uri}> rdfs:comment {q(desc)} .')
    for name,row in cuts.items():
        label,reason=CUT_LABELS[name]
        src=attempt/SEAL_DIR/row["scope"]/"export"/section_member(row["scope"])
        rows.append(f"""{frag(name)} a a:NamedSection .
{frag(name)} a:partOf <{ASSET}> ;
    rdfs:label {q(label)} ;
    a:rosterSection {q(row["roster"])} ;
    a:angleFromPrescribedDegrees {row["angleDegrees"]:.7f} ;
    a:signedCoordinateOffsetM {row["offsetM"]:.9f} ;
    a:selectionReason {q(reason)} ; a:descriptorMember {q("outputs/sections/"+name+".json")} .
{frag(name)} a:planeABCD {q(numseq(row["plane"]))} .
{frag(name)} a:intendedLumen <{cavity(row["scope"])}> .
{frag(name)} a:sourceSHA256 {q(sha(src))} .""")
        if name != row["roster"]:
            exact=EXACT_PLANES[row["roster"]]
            dissection_member="axial-barrier-control" if name.startswith("axial") else "sagittal-septal-control"
            rows.append(f"""{frag("exact-"+row["roster"])} a a:MixedLumenMorphologySection ; a:partOf <{ASSET}> ;
    a:planeABCD {q(numseq(exact))} ; a:isolatingAlternative {frag(name)} ;
    a:lumenPickEnabled false ; a:geometryMember {q("outputs/dissection/"+dissection_member+".10d")} .""")
    for stem in ("element",SLUG):
        write_text(run/f"{stem}.n3",PREFIX+"\n".join(rows)+"\n")
        vault=run/f"{stem}.q42"
        if not vault.exists():
            native(["compile","--source",run/f"{stem}.n3","--out",vault,"--format","n3"],run/f"compile-{stem}.log")
    rights=PREFIX+f'<{ASSET}> dct:rights {q(COPYRIGHT)} ; dct:creator "Timothy Charles Holborn" ; dct:license <{LICENSE_URI}> .\n'
    write_text(run/"authorship.n3",rights)
    write_text(run/"rights/authorship.n3",rights)
    write_text(run/"partonomy-rules.n3",PREFIX+"""{ ?part a:partOf ?whole . ?whole a:partOf ?root . } => { ?part a:partOf ?root . } .
{ ?part a:partOf ?whole . ?whole a:containedIn ?root . } => { ?part a:containedIn ?root . } .
""")
    write_text(run/"element.shacl.ttl",PREFIX+"""
@prefix sh: <http://www.w3.org/ns/shacl#> .
a:AssetShape a sh:NodeShape .
a:AssetShape sh:targetClass a:AnatomicalAsset .
a:AssetShape sh:property a:CavityProperty .
a:CavityProperty sh:path a:namedCavity .
a:CavityProperty sh:minCount 2 .
a:CavityProperty sh:maxCount 2 .
a:CavityProperty sh:nodeKind sh:IRI .
a:SectionShape a sh:NodeShape .
a:SectionShape sh:targetClass a:NamedSection .
a:SectionShape sh:property a:LumenProperty .
a:SectionShape sh:property a:HashProperty .
a:SectionShape sh:property a:PlaneProperty .
a:LumenProperty sh:path a:intendedLumen .
a:LumenProperty sh:minCount 1 .
a:LumenProperty sh:maxCount 1 .
a:LumenProperty sh:nodeKind sh:IRI .
a:HashProperty sh:path a:sourceSHA256 .
a:HashProperty sh:minCount 1 .
a:HashProperty sh:maxCount 1 .
a:PlaneProperty sh:path a:planeABCD .
a:PlaneProperty sh:minCount 1 .
a:PlaneProperty sh:maxCount 1 .
a:PoreShape a sh:NodeShape .
a:PoreShape sh:targetClass a:InteralveolarPore .
a:PoreShape sh:property a:InteralveolarOpening .
a:InteralveolarOpening sh:path a:opensBetween .
a:InteralveolarOpening sh:minCount 2 .
a:InteralveolarOpening sh:maxCount 2 .
a:InteralveolarOpening sh:nodeKind sh:IRI .
""")
    write_text(run/"element.shex",NOTICE+f"""PREFIX a: <{NS}>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
START = @<AnatomicalAsset>
<AnatomicalAsset> {{ a:namedCavity @<Lumen> {{2}} ; a:containedIn IRI ; a:suspendedBy IRI }}
<Lumen> {{ rdfs:label LITERAL ; a:partOf IRI }}
<Section> {{ a:intendedLumen @<Lumen> ; a:planeABCD LITERAL ; a:sourceSHA256 LITERAL }}
<InteralveolarPore> {{ a:opensBetween IRI {{2}} }}
<Payload> @<LoadedHmcPayload> OR @<WireframeStub>
<LoadedHmcPayload> {{ a:containsSection @<Section> + }}
<WireframeStub> {{ rdfs:label LITERAL }}
""")
    manifest=NOTICE+f"""schema: yaml-ld-q42/v2
"@id": {q(ASSET)}
"@type": HumanAnatomy
label: {q(LABEL)}
license: {q(LICENSE_URI)}
copyright: {q(COPYRIGHT)}
species: Homo sapiens
age: adult-reference
parent_cavity_id: {q(parent)}
suspended_by_id: {q(tether)}
coordinate_frame: "+X patient left, +Y superior, +Z anterior, teaching metres"
teaching_base_enlargement: 200
teaching_scope: {q(CAVEATS[2])}
histology_thin_side_assumed_m: 0.00000060
primary: {q("outputs/"+SLUG+".10d")}
field: {q("outputs/"+SLUG+".sdfb")}
element_graph: "outputs/element.q42"
anatomical_graph: {q("outputs/"+SLUG+".q42")}
strata:
  L0: "Continuum tissue surface and two signed field bindings"
  L1: "SKL2 local compliance and septal attachment anchors"
  L2: "Compliant morphology; material coefficients unspecified"
  L3: "Gas transport kinetics unspecified"
  L4: "Pneumocyte, fused basal lamina and capillary endothelium interfaces"
  L5: "Whole-organ environment outside specimen"
  L6: L6QuantumPhysics
sections:
"""
    for name,row in cuts.items():
        label,reason=CUT_LABELS[name]
        manifest+=f'  {name}:\n    roster_key: {row["roster"]}\n    label: {q(label)}\n    plane_abcd: {numseq(row["plane"])}\n    angle_degrees: {row["angleDegrees"]:.7f}\n    signed_coordinate_offset_m: {row["offsetM"]:.9f}\n    cavity_iri: {q(cavity(row["scope"]))}\n    reason: {q(reason)}\n'
    manifest+="morphology_controls:\n"
    for name,row in cuts.items():
        if name!=row["roster"]:
            manifest+=f'  {row["roster"]}:\n    plane_abcd: {numseq(EXACT_PLANES[row["roster"]])}\n    alternate: {name}\n    lumen_pick_enabled: false\n'
    write_text(run/"manifest.q42.yaml",manifest)
    write_text(run/"species.md",f"# {LABEL}\n\n{COPYRIGHT}\n\n{LICENSE} {LICENSE_URI}\n\n"+
               "\n\n".join(CAVEATS)+"\n\n## Sources\n\n"+
               "\n".join(f"- {text} [Primary source]({uri})" for uri,text in REFERENCES.items())+"\n")




def ray_intercepts(mesh, x, y):
    coords,faces=mesh
    values=set()
    for i,j,k in faces:
        a,b,c=(coords[pos] for pos in (i,j,k))
        u,v=sub(b,a),sub(c,a)
        det=u[0]*v[1]-u[1]*v[0]
        if abs(det)<1e-16:
            continue
        tx,ty=x-a[0],y-a[1]
        beta=(v[1]*tx-v[0]*ty)/det
        gamma=(u[0]*ty-u[1]*tx)/det
        if beta>=-1e-7 and gamma>=-1e-7 and beta+gamma<=1+1e-7:
            values.add(round(a[2]+beta*u[2]+gamma*v[2],10))
    return sorted(values)


def section_plate(attempt, run, detail):
    from xml.sax.saxutils import escape
    probes=attempt/"geometry"/"export"
    wall_mesh=decode_geometry(probes/"wall-probe.10d")
    air_mesh=decode_geometry(probes/"air-probe.10d")
    blood_mesh=decode_geometry(probes/"blood-probe.10d")
    colors={"wall":"#c99c89","air":"#82c9e8","blood":"#9f3145",
            "type-i-pneumocyte":"#5f9cc7","fused-basal-lamina":"#977bc5",
            "pulmonary-endothelium":"#bc5261","type-ii-pneumocyte":"#e3a556"}
    components={}
    for name in ("type-i-pneumocyte","fused-basal-lamina","pulmonary-endothelium","type-ii-pneumocyte"):
        leaf=detail/"histology"/(name+".10d")
        mesh=decode_geometry(leaf)
        points=mesh[0]
        center_x=8.5e-6 if name=="type-ii-pneumocyte" else 0
        intercepts=ray_intercepts(mesh,center_x,0)
        if len(intercepts)!=2:
            raise RuntimeError(f"Unexpected microscopic intercepts {name}: {intercepts}")
        components[name]={"source":pin(leaf),"mesh":mesh,"centerInterceptsMetres":intercepts,
                          "centerThicknessMicrometres":(intercepts[-1]-intercepts[0])*1e6,
                          "xSpanMicrometres":(max(p[0] for p in points)-min(p[0] for p in points))*1e6}
    type_i=components["type-i-pneumocyte"]["centerInterceptsMetres"]
    ec=components["pulmonary-endothelium"]["centerInterceptsMetres"]
    thickness=(type_i[-1]-ec[0])*1e6
    bridges=[]
    for x in (-.026,.028):
        a=ray_intercepts(air_mesh,x,0)
        b=ray_intercepts(blood_mesh,x,0)
        if len(a)!=2 or len(b)!=2 or a[0]<=b[-1]:
            raise RuntimeError(f"Unresolved exact tissue clearance at x={x}: {a}, {b}")
        bridges.append({"xM":x,"yM":0,"airPosteriorEdgeM":a[0],"bloodAnteriorEdgeM":b[-1],
                        "tissueClearanceM":a[0]-b[-1]})
    crop={}
    for name,axis,mesh in (("air",0,air_mesh),("blood",1,blood_mesh)):
        values=[point[axis] for point in mesh[0]]
        crop[name]={"axis":"X" if axis==0 else "Y","closedTerminalLimitsM":[min(values),max(values)]}
    dome={"roomLocationsXMetres":[-.021,.021],"polarAngleRad":2.,
          "profileReductionAtCentre":.12,"profileGaussianAngularSDRad":.24,
          "typeICoverage":"Distal broad low-relief air-facing epithelial lining; patchwise distinction modeled only near two explicit Type II domes.",
          "empiricalSurfaceCoverage":"Unknown for this synthetic block"}
    save(run/"histology-receipt.json",{"thinSideThicknessMicrometres":thickness,
         "layerAssumptionsMicrometres":[.22,.12,.26],"components":{n:{k:v for k,v in row.items() if k!="mesh"}
                                                               for n,row in components.items()},
         "bridgeClearanceTeachingCoordinates":bridges,"croppedTermini":crop,"epithelialRelief":dome})
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="655" viewBox="0 0 1080 655">',
         f'<metadata>{COPYRIGHT}. {LICENSE} {LICENSE_URI}</metadata>',
         '<rect width="1080" height="655" fill="#faf8f4"/>',
         '<g font-family="Arial, sans-serif" fill="#251f20">',
         '<text x="45" y="52" font-size="28" font-weight="700">Pulmonary septal barrier</text>',
         '<text x="45" y="81" font-size="16">Adult reference teaching specimen and independent micrometre-scale inset</text>']
    def label(text,x,y,size=14,fill="#251f20"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}">{escape(text)}</text>')
    def shapes(mesh, transform, fill):
        for row in section_contours(mesh,(0,1,0,0),True):
            points=" ".join(f"{u:.2f},{v:.2f}" for u,v in (transform(a,b) for a,b in row["points"]))
            svg.append(f'<polygon points="{points}" fill="{fill}" stroke="#241a22" stroke-width="1.2"/>')
    label("Exact axial y = 0",45,133,18)
    label("This control shows air and blood without a single-lumen pick.",45,157,14)
    for name,mesh in (("wall",wall_mesh),("air",air_mesh),("blood",blood_mesh)):
        shapes(mesh,lambda a,b:(270+a*4000,320-b*4000),colors[name])
    label("Alveolar airspace",71,520,16,colors["air"].replace("82c9e8","147197"))
    label("Capillary blood",239,520,16,colors["blood"])
    label("Septal tissue",379,520,16,"#87503a")
    label("10 mm model coordinates",70,555,13)
    svg.append('<path d="M70 566h40" stroke="#251f20" stroke-width="3"/>')
    label("Thin-side section at native histology y = 0",547,133,18)
    label("Vertical display enlarged 3× relative to horizontal.",547,157,14)
    for name,row in components.items():
        shapes(row["mesh"],lambda a,b:(683+a*30e6,323-b*90e6),colors[name])
    label("Alveolar air",665,238,16,"#147197")
    label("Capillary blood",666,411,16,colors["blood"])
    for j,(name,text) in enumerate((("type-i-pneumocyte","Type I pneumocyte"),
                                   ("fused-basal-lamina","Fused basal lamina"),
                                   ("pulmonary-endothelium","Pulmonary endothelium"),
                                   ("type-ii-pneumocyte","Type II pneumocyte dome"))):
        x=547+(j%2)*252
        y=459+(j//2)*29
        svg.append(f'<rect x="{x}" y="{y-12}" width="15" height="15" fill="{colors[name]}"/>')
        label(text,x+23,y,14)
    label(f"Native centre-line thickness {thickness:.3f} µm (illustrative)",547,540,14)
    label("1 µm horizontal",547,570,13)
    svg.append('<path d="M547 580h30" stroke="#251f20" stroke-width="3"/>')
    label(f"{COPYRIGHT} · {LICENSE}",45,625,12)
    svg.append("</g></svg>")
    write_text(run/"septal-barrier-teaching-plate.svg","\n".join(svg)+"\n")
    return thickness


def produce_overlay(run,attempt,cuts,descriptors,detail,display):
    inputs={}
    records=[]
    def retain(key,kind,path,alias=None):
        alias=alias or key
        inputs.setdefault(alias,(alias,kind,path))
        records.append(f'{{key:{q(key)},kind:{q(kind)},input:{q(alias)}}}')
    for scope in CAVITIES:
        folder=attempt/SEAL_DIR/scope
        retain(section_member(scope),"10d",folder/"export"/section_member(scope))
        retain(scope+".sdfb","sdfb",folder/"export"/(scope+".sdfb"))
        retain(f"authoring/{scope}.vibe","vibe",folder/"source.vibe")
    primary=attempt/SEAL_DIR/"air"/"export"
    retain(SLUG+".10d","10d",primary/(SLUG+".10d"))
    retain(SLUG+".sdfb","sdfb",primary/"air.sdfb","air.sdfb")
    for name in cuts:
        member=f"sections/{name}.json"
        retain(member,"json",descriptors/member)
    retain("authoring/section-descriptors.vibe","vibe",descriptors.parent/"source.vibe")
    retain("authoring/dissection.vibe","vibe",detail.parent/"source.vibe")
    retain("authoring/histology-display.vibe","vibe",display.parent/"source.vibe")
    for leaf in detail.glob("*.10d"):
        retain("dissection/"+leaf.name,"10d",leaf)
    for leaf in detail.glob("histology/*.10d"):
        retain("histology/"+leaf.name,"10d",leaf)
    retain("histology/diffusion-stack-display.10d","10d",display/"histology/diffusion-stack.10d")
    for key,kind in {
        "element.n3":"n3","element.q42":"q42",SLUG+".n3":"n3",SLUG+".q42":"q42",
        "authorship.n3":"n3","rights/authorship.n3":"n3","partonomy-rules.n3":"n3","manifest.q42.yaml":"yaml",
        "element.shacl.ttl":"ttl","element.shex":"text","species.md":"text","identity.json":"json",
        "histology-receipt.json":"json","septal-barrier-teaching-plate.svg":"svg",
    }.items():
        retain(key,kind,run/key)
    vibe=f'// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}\nrequires [capability("capability.invoke")];\n'
    vibe+="let mut asset = {files:[\n"+",\n".join(records)+"]};\n"
    execute_vibe(run,vibe,SLUG+".hmc",list(inputs.values()))
    return run/f"{SLUG}.hmc"


def verify_graphs(run, cuts):
    iri=lambda pred:f"<{NS}{pred}>"
    queries={
       "cavities":f"SELECT ?lumen WHERE {{ <{ASSET}> {iri('namedCavity')} ?lumen }}",
       "sections":f"SELECT ?section ?lumen ?plane ?hash WHERE {{ ?section {iri('intendedLumen')} ?lumen . ?section {iri('planeABCD')} ?plane . ?section {iri('sourceSHA256')} ?hash }}",
       "controls":f"SELECT ?section ?plane ?alternative WHERE {{ ?section {iri('isolatingAlternative')} ?alternative . ?section {iri('planeABCD')} ?plane }}",
       "triples":"SELECT ?s ?p ?o WHERE { ?s ?p ?o }",
    }
    graphs={}
    for stem in ("element",SLUG):
        graphs[stem]={key:sorted(sparql(run/f"{stem}.q42",query,run/f"sparql-{stem}-{key}.log"),
                                 key=lambda row:json.dumps(row,sort_keys=True)) for key,query in queries.items()}
    expected={(ASSET+"#"+name,cavity(row["scope"]),numseq(row["plane"]),
               sha(run/"export"/section_member(row["scope"]))) for name,row in cuts.items()}
    docs=graphs["element"]
    actual={(row["?section"],row["?lumen"],row["?plane"],row["?hash"]) for row in docs["sections"]}
    passed=graphs["element"]==graphs[SLUG] and expected==actual and len(docs["controls"])==2 and len(docs["cavities"])==2
    save(run/"semantic-parity.json",{"parity":passed,"queries":queries,
         "queryResults":{key:val for key,val in docs.items() if key!="triples"},
         "triples":len(docs["triples"]),"vaults":{stem:pin(run/f"{stem}.q42") for stem in graphs}})
    if not passed:
        raise RuntimeError("Section and cavity SPARQL parity failed")
    return passed


def cavity_iri_gate(run,cuts,attempt):
    export=run/"export"
    leaf=export/(SLUG+".10d")
    raw=leaf.read_bytes()
    table,count=unpack_from("<II",raw,56)
    sections={}
    for row in range(table,table+count*24,24):
        offset,length=unpack_from("<II",raw,row+4)
        sections[raw[row]]=raw[offset:offset+length]
    semantic_sections={k:len(v) for k,v in sections.items() if b"CBLD" in v}
    semantic_blob=b"".join(sections[k] for k in semantic_sections)
    strings={scope:cavity(scope).encode() in raw for scope in CAVITIES}
    semantic_strings={scope:cavity(scope).encode() in semantic_blob for scope in CAVITIES}
    reports={}
    for name,row in cuts.items():
        desc=export/"sections"/(name+".json")
        source_10d=export/section_member(row["scope"])
        data=json.loads(desc.read_bytes())
        groups={group["surface_region"]:group["iri"] for group in data["pick_groups"] if group["index_count"]>0}
        valid=(groups.get(2)==cavity(row["scope"]) and groups.get(1)==WALL and
               data["source_sha256"]==sha(source_10d) and data["lumen_triangles"]>=350 and
               data["cut_wall_triangles"]>=200)
        reports[name]={**row,"label":CUT_LABELS[name][0],"reason":CUT_LABELS[name][1],
                       "pass":valid,"wallTriangles":data["cut_wall_triangles"],
                       "lumenTriangles":data["lumen_triangles"],"pickGroups":groups,
                       "source":pin(source_10d),"descriptor":pin(desc)}
    raw_geo=json.loads((attempt/"geometry"/"geometry-receipt.json").read_bytes())
    exact={name:{"plane":plane,"contours":raw_geo["exactContours"][name],
                 "lumenPickEnabled":False} for name,plane in EXACT_PLANES.items() if name not in cuts}
    passed=all(strings.values()) and all(semantic_strings.values()) and all(report["pass"] for report in reports.values())
    save(run/"cavity-iri-gate.json",{"pass":passed,"primaryStringTable":strings,
         "primaryCbldStrings":semantic_strings,"semanticSectionTags":list(semantic_sections),
         "sections":reports,"exactControls":exact})
    if not passed:
        raise RuntimeError(f"Native cutaway semantic gate failed, strings {strings}, CBLD {semantic_strings}")
    return reports


def reopen_overlay(run):
    strict=run/"strict"
    strict.mkdir(exist_ok=True)
    main=run/f"{SLUG}.hmc"
    replay=strict/main.name
    if not replay.exists():
        native(["produce","--reopen",main,"--out",replay,"--export-dir",strict/"export"],run/"reopen.log")
    if sha(replay)!=sha(main):
        raise RuntimeError("Strict replay digest differs from canonical HMC")
    return replay


def preview_overlay(run):
    dest=run/"preview"
    if not dest.exists():
        native(["preview","--asset",run/"export"/(SLUG+".10d"),"--out",dest,"--hmc",run/(SLUG+".hmc"),
                "--asset-key",f"outputs/{SLUG}.10d"],run/"preview.log")
    for view in ("front","side","three-quarter"):
        if not (dest/f"{view}-view-assumed.png").is_file():
            raise RuntimeError(f"Missing native {view} view")
    return dest


def verify_overlay(run):
    result=native(["verify-outputs",run/"export"],run/"verify.log")
    report=json.loads(result.stdout)
    if report["overall_technical_status"]!="pass":
        raise RuntimeError("Native output verification failed")
    return report


def validate_overlay(run,metrics):
    model_inputs={
        "height_or_length_m":(.107,"Derived"),
        "body_mass_kg":("Unspecified for local specimen","ModelAssumption"),
        "cortical_bmd_g_cm3":("Unspecified for nonosseous specimen","ModelAssumption"),
        "kinematic_solver_regime":("SKL2 declarative local compliance anchor registration","ModelAssumption"),
        "joint_swing_twist_limits":([.16,.16,-.16,.16],"ModelAssumption"),
        "musculotendon_actuation_pathways":("Unspecified for alveolar septal tissue","ModelAssumption"),
        "multiscale_strata_l0_l6":(["L0","L1","L2","L3","L4","L5","L6QuantumPhysics"],"Derived"),
    }
    fields=[{"name":key,"value":value,"claim_basis":basis} for key,(value,basis) in model_inputs.items()]
    payload={"subject_class":"HumanAnatomy","asset_10d_path":str(run/"export"/(SLUG+".10d")),
             "fields":fields,"data_ttl":(run/"element.n3").read_text(encoding="utf-8"),
             "shapes_ttl":(run/"element.shacl.ttl").read_text(encoding="utf-8")}
    save(run/"parameter-ledger.json",{"subjectClass":"HumanAnatomy","fields":fields,"measuredGeometry":metrics,
                                     "unknowns":list(CAVEATS)})
    init={"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":PRODUCER,"version":"1"}}
    requests=[
        {"jsonrpc":"2.0","id":1,"method":"initialize","params":init},
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"synth_validate_model","arguments":payload}},
    ]
    env=dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result=subprocess.run([str(SYNTH),"mcp"],cwd=HERE,env=env,input="\n".join(map(json.dumps,requests))+"\n",
                          capture_output=True,encoding="utf-8",timeout=180,check=True)
    (run/"validate.log").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    response=next(row["result"] for row in map(json.loads,result.stdout.splitlines()) if row.get("id")==2)
    data=response.get("structuredContent")
    if data is None:
        data=json.loads(response["content"][0]["text"])
    if response.get("isError") or data.get("status")!="pass" or not data["shacl_extension_validation"]["conforms"]:
        raise RuntimeError("Native HumanAnatomy and SHACL conformance failed")
    return data


def write_handoff(run,attempt,strict,reports,metrics):
    canonical=[p for p in run.rglob("*") if p.is_file() and p.suffix!=".lock" and "strict" not in p.relative_to(run).parts]
    evidence=[p for p in attempt.rglob("*") if p.is_file() and p.suffix not in (".hmc",".lock") and not any(segment.startswith("superseded-canonical") for segment in p.parts)]
    paths=sorted(set(canonical+evidence+[HERE/"author.py",strict,FMA_VAULT,UBERON_VAULT]))
    artifacts=[{"path":path.resolve().as_posix(),"sha256":sha(path)} for path in paths]
    payload={
        "schema":"qualia.anatomy.producer-handoff/v1","job":JOB,"assetId":ASSET,"producer":PRODUCER,
        "candidateRun":"canonical","scope":"Producer engineering verification pending independent anatomical review",
        "geometryAttempt":attempt.name,"hmc":pin(run/(SLUG+".hmc")),
        "candidateMember":f"outputs/{SLUG}.10d","reopenMatch":sha(strict)==sha(run/(SLUG+".hmc")),
        "meshTriangleCount":metrics["meshTriangles"],"sections":reports,
        "observations":[
            "Native two-alveolus tissue model with two through-septum pores, registered two-rail vascular loop, and independent type I / type II and diffusion interface histology.",
            "Full geometry has zero reported proper nonadjacent crossings with coordinate-welded closure and balanced edges.",
            "Both signed resolutions preserve two distinct internal positive regions, two individually patent Kohn pore routes, both capillary junctions, and negative septal tissue bridges with 14-edge renderer adjacency.",
            "Exact axial and sagittal mixed-compartment tissue controls retained as native dissection geometries without lumen picks. The alternative planes isolate an actual blood region.",
            "The selected axial cut y = −28 mm lies 1 mm inferior to the local vascular split and has one blood-only perimeter in both mesh and 48³ native decoder (541.092 mesh and 532.722 field teaching mm², 950 triangles). A superseded −27 mm control at the split seam merged two mesh loops during field interpolation and is archived.",
            "The left/right air tips close locally at X −45.600/+47.600 mm; the inferior/superior capillary sampling boundaries close at Y −39.600/+41.600 mm. Exact axial tissue intercept clearances are 9.514 and 11.608 mm in the enlarged specimen.",
            "Viewed all three native primary PNGs: front shows the two-lobe contour and central groove; side shows the lobulated envelope; three-quarter shows the asymmetric septal ridges with some surface faceting. The registered dissections expose the distinct air, blood and pore rims; the closed outer renders alone do not reveal those structures.",
            "Microscopic inset geometry is authored at micrometre scale and has a separate 10,000× display copy. Source-bound teaching plate carries scale and measured thickness.",
            "Prior attempt A was rejected and retained after the full native mesh crossing screen.",
        ],
        "openScope":CAVEATS,"artifacts":artifacts,
    }
    if len(json.dumps(payload))<2000:
        raise RuntimeError("Producer handoff is incomplete")
    save(HERE/"producer-handoff.json",payload)


def finish(attempt,publish=False):
    run=HERE/"canonical"
    run.mkdir(exist_ok=True)
    cuts=select_cuts(attempt)
    descriptors=descriptor_pass(attempt,cuts)
    detail=dissection(attempt)
    display=dissection(attempt,display=True)
    section_plate(attempt,run,detail)
    prepare_overlay(run,attempt,cuts,confirm_identity(run))
    hmc=produce_overlay(run,attempt,cuts,descriptors,detail,display)
    core=[SLUG+".10d",SLUG+".sdfb","element.q42",SLUG+".q42"]
    core.extend(section_member(scope) for scope in CAVITIES)
    core.extend(f"sections/{key}.json" for key in cuts)
    save(run/"bundle-member-verification.json",verify_hmc_members(hmc,run/"export",core))
    metrics=inspect_leaf(run/"export"/(SLUG+".10d"))
    if not all(metrics[key] for key in ("hasHolo","hasSdfb","hasCbld","hasSkl2")) or metrics["hasAref"] or metrics["meshTriangles"]<4500:
        raise RuntimeError(f"Primary 10D structure gate failed: {metrics}")
    reports=cavity_iri_gate(run,cuts,attempt)
    verify_graphs(run,cuts)
    strict=reopen_overlay(run)
    preview_overlay(run)
    verify_overlay(run)
    validate_overlay(run,metrics)
    if publish:
        write_handoff(run,attempt,strict,reports,metrics)
    print(f"Candidate verified: {hmc}",flush=True)


if __name__=="__main__":
    attempt=HERE/"attempt-b"
    command=sys.argv[1] if len(sys.argv)>1 else "geometry"
    if command=="dissection":
        dissection(attempt)
    elif command=="semantics":
        run=HERE/"canonical"
        run.mkdir(exist_ok=True)
        prepare_overlay(run,attempt,select_cuts(attempt),confirm_identity(run))
    elif command in CAVITIES:
        field_zone(attempt,command)
    elif command=="fields":
        cuts=select_cuts(attempt)
        descriptor_pass(attempt,cuts)
        field_review(attempt)
    elif command in ("finish","publish"):
        finish(attempt,publish=command=="publish")
    else:
        run_metrology(attempt)



