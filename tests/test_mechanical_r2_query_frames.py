"""Bounded diagnostics only; no assembly and no alternative production certificate.

Two native tests collect query failures as data. Passing means the diagnostic
scope ran and emitted finite measurements, never that manufacturing gates pass.
Every query uses fresh source geometry; no serialization round trip is used.
"""
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import unittest

from experiments import mechanical_r2_routing_support as rs
from experiments import mechanical_r2_routing as r
from tests.test_mechanical_r2_world_guides import params

ROOT=Path(__file__).resolve().parents[1]
FREEZE='configs/mechanical-r2/system-placement-055-freeze.json'
SHA='b6790901cd051e741b01b738eb16b39fb3c097c951f76f87a17142d412be38ff'
NATIVE=importlib.util.find_spec('build123d')


def source():
    raw=(ROOT/FREEZE).read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=SHA:raise ValueError('Diagnostic requires exact actual draft 055: '+digest)
    return json.loads(raw),dict(source=FREEZE,sha256=digest)


def save(name,value):
    folder=ROOT/'.tools/mechanical-r2-runner'
    folder.mkdir(parents=True,exist_ok=True)
    (folder/name).write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')


def attempt(fn):
    try:return dict(value=fn())
    except Exception as exc:return dict(error=repr(exc))


def finite(value):
    if isinstance(value,float):return math.isfinite(value)
    if isinstance(value,dict):return all(finite(v)for v in value.values())
    if isinstance(value,(list,tuple)):return all(finite(v)for v in value)
    return True


def exact_move(shape,offset,loc=None):
    loc=rs.pose(offset)if loc is None else loc
    moved=rs.move(shape,loc)
    t=loc.Transformation()
    return moved,dict(shared_topology=moved.wrapped.IsPartner(shape.wrapped),
        exact_inverse=moved.wrapped.Moved(loc.Inverted()).IsEqual(shape.wrapped),
        matrix=[[t.Value(i,j)for j in range(1,5)]for i in range(1,4)],
        requested_translation=all(t.Value(i,j)==(offset[i-1]if j==4 else int(i==j))
            for i in range(1,4)for j in range(1,5)))


def bound_query(shape,method):
    if method=='build123d':
        box=shape.bounding_box()
        return [list(box.min),list(box.max)]
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box=Bnd_Box()
    if method=='Add(False)':BRepBndLib.Add_s(shape.wrapped,box,False)
    else:BRepBndLib.AddOptimal_s(shape.wrapped,box,False,method.endswith('True)'))
    # OCP 8's Get() exposes an unregistered Bnd_Box::Limits return type.
    # Corner points use the registered gp_Pnt binding, as build123d does.
    return [list(box.CornerMin().Coord()),list(box.CornerMax().Coord())]


def edge_support(shape):
    """Exact endpoints + coordinate extrema of native lines/circles/ellipses.

    Other edge classes are explicitly reported as unsupported. Even complete
    edge support alone cannot rule out extrema in the interior of a face.
    """
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line,GeomAbs_Circle,GeomAbs_Ellipse
    points=[];kinds={};unsupported=[]
    for vertex in shape.vertices():
        p=BRep_Tool.Pnt_s(vertex.wrapped)
        points.append([p.X(),p.Y(),p.Z()])
    vertices=len(points)
    for i,edge in enumerate(shape.edges()):
        curve=BRepAdaptor_Curve(edge.wrapped)
        lo,hi=curve.FirstParameter(),curve.LastParameter()
        kind=curve.GetType();name=str(kind)
        kinds[name]=kinds.get(name,0)+1
        values=[lo,hi]
        if kind in (GeomAbs_Circle,GeomAbs_Ellipse):
            conic=curve.Circle()if kind==GeomAbs_Circle else curve.Ellipse()
            ax=conic.Position();xd=ax.XDirection();yd=ax.YDirection()
            radii=(conic.Radius(),)*2 if kind==GeomAbs_Circle else (conic.MajorRadius(),conic.MinorRadius())
            for k in (1,2,3):
                u=math.atan2(radii[1]*yd.Coord(k),radii[0]*xd.Coord(k))
                for n in range(math.floor((lo-u)/math.pi)-1,math.ceil((hi-u)/math.pi)+2):
                    t=u+n*math.pi
                    if lo<=t<=hi:values.append(t)
        elif kind!=GeomAbs_Line:unsupported.append(dict(edge=i,type=name))
        for u in values:
            p=curve.Value(u);points.append([p.X(),p.Y(),p.Z()])
    return dict(vertices=vertices,points=len(points),edge_types=kinds,unsupported=unsupported,
        bounds_mm=[[min(p[k]for p in points)for k in range(3)],
                   [max(p[k]for p in points)for k in range(3)]],
        limitation='Interior face extrema not established; absence of support outside bounds does not prove no underbound.')


@unittest.skipUnless(NATIVE,'Pinned native toolchain required')
class BoundQueryDiagnostic(unittest.TestCase):
    def test_one_source_post_fresh_queries(self):
        d,meta=source();rec=d['routing']['retention']['trees']['retainer/494']
        datum=d['instances'][rec['anchor']]['xyz']
        self.assertEqual(rec['anchor'],'frame/deck-1');self.assertEqual(datum,[0,0,71])
        methods=['build123d','Add(False)','AddOptimal(False,False)','AddOptimal(False,True)']
        rows=[]
        for method in methods:
            for frame in ('local','world','inverse_restored'):
                row=dict(method=method,frame=frame);rows.append(row)
                try:
                    blocks,tools=params(rec,datum,{})
                    local=rs.cast(blocks,tools)
                    saved_local=rs.state(local)
                    world,row['placement']=exact_move(local,datum)
                    restored=rs.move(world,rs.pose(datum).Inverted())
                    row['restored_is_equal']=restored.wrapped.IsEqual(local.wrapped)
                    shape=dict(local=local,world=world,inverse_restored=restored)[frame]
                    before=rs.state(shape)
                    row['valid']=shape.is_valid
                    row['raw_state_before']=before
                    row['query']=attempt(lambda:bound_query(shape,method))
                    row['raw_state_after']=rs.state(shape)
                    row['source_unchanged_after_bound']=rs.state(local)==saved_local
                    row['query_operand_unchanged']=before==row['raw_state_after']
                    row['support']=attempt(lambda:edge_support(shape))
                    row['source_unchanged_after_support']=rs.state(local)==saved_local
                    shift=datum if frame=='world' else rs.ZERO
                    row['source_block_outer_bounds_mm']=[
                        [min(b['low'][k]for b in blocks)+shift[k]for k in range(3)],
                        [max(b['high'][k]for b in blocks)+shift[k]for k in range(3)]]
                    if 'value'in row['query']:
                        bb=row['query']['value'];outer=row['source_block_outer_bounds_mm']
                        row['proven_overbound_beyond_stock_mm']=[
                            [max(0.,outer[0][k]-bb[0][k])for k in range(3)],
                            [max(0.,bb[1][k]-outer[1][k])for k in range(3)]]
                        if 'value'in row['support']:
                            sb=row['support']['value']['bounds_mm']
                            row['proven_underbound_from_edge_support_mm']=[
                                [max(0.,bb[0][k]-sb[0][k])for k in range(3)],
                                [max(0.,sb[1][k]-bb[1][k])for k in range(3)]]
                except Exception as exc:row['error']=repr(exc)
        out=dict(meta,scope='One exact bored post only, fresh construction per method and frame; no parent fuse or production acceptance.',
            id=rec['id'],datum_mm=datum,rows=rows,
            interpretation='Stock enclosure proves reported excess is overbounding. Support points can prove underbounding; lack of violations cannot rule out interior face extrema.')
        save('bound-query-diagnostic.json',out)
        self.assertEqual(len(rows),12)
        self.assertTrue(finite(out))
        self.assertTrue(all('query'in row for row in rows),[row for row in rows if 'query'not in row])
        self.assertTrue(all('value'in row['query']for row in rows))


def children(shape):
    """Extract actual direct native children; never build replacement carriers."""
    import build123d as b
    from OCP.TopoDS import TopoDS_Iterator
    iterator=TopoDS_Iterator(shape.wrapped)
    out=[]
    while iterator.More():
        out.append(b.Compound.cast(iterator.Value()))
        iterator.Next()
    return out


def source_intervals(wire):
    out=[];start=0.
    for i,part in enumerate(map(r.arc,wire['path'])):
        stop=start+part['length_mm']
        out.append(dict(index=i,start_mm=start,stop_mm=stop,arc=part))
        start=stop
    return out


def query_sector(material,outer,inner,shell,vo,vi):
    operands=[material,outer,inner,shell]
    before=[rs.state(v)for v in operands]
    row=dict(valid=material.is_valid,outer_expected_mm3=vo,inner_expected_mm3=vi,
             expected_annulus_mm3=vo-vi)
    row['outer_native_mm3']=attempt(lambda:rs.checked_volume(outer.wrapped))
    row['inner_native_mm3']=attempt(lambda:rs.checked_volume(inner.wrapped))
    row['outer_common_mm3']=attempt(lambda:rs.boolean_volume(outer,material,'common'))
    row['inner_common_mm3']=attempt(lambda:rs.boolean_volume(inner,material,'common'))
    row['direct_annulus_common_mm3']=attempt(lambda:rs.boolean_volume(shell,material,'common'))
    row['direct_annulus_missing_mm3']=attempt(lambda:rs.boolean_volume(shell,material,'cut'))
    def deficit():
        if not row['valid']:raise ValueError('Invalid actual material')
        for name,target in [('outer_native_mm3',vo),('inner_native_mm3',vi)]:
            if abs(row[name]['value']-target)>rs.VOLUME_TOL:raise ValueError('Native sweep differs from analytic volume')
        return rs.annular_deficit(vo,vi,row['outer_common_mm3']['value'],row['inner_common_mm3']['value'])
    row['nested_deficit_mm3']=attempt(deficit)
    row['operands_unchanged']=[rs.state(v)==saved for v,saved in zip(operands,before,strict=True)]
    row['raw_state_before']=before
    row['raw_state_after']=[rs.state(v)for v in operands]
    row['eligible']=all(row['operands_unchanged']) and row['valid'] and 'value'in row['nested_deficit_mm3']
    return row


def evaluate(wire,at,mode,material_wire=None,displacement=None):
    """Fresh carrier per cell, then exact movement of that carrier AND probes."""
    spec=material_wire or wire
    shape=r.tube(spec)
    if displacement:shape=rs.move(shape,rs.pose(displacement))
    saved=rs.state(shape);members=children(shape)
    intervals=source_intervals(spec)
    native_solids=list(shape.solids())
    membership=[dict(index=i,native_shape_type=str(child.wrapped.ShapeType()),valid=child.is_valid,solids=len(child.solids()),
        direct_child_in_compound=any(child.wrapped.IsEqual(s.wrapped)for s in native_solids))
        for i,child in enumerate(members)]
    if len(members)!=len(intervals)or not all(v['valid']and v['solids']==1 and v['direct_child_in_compound']for v in membership):
        raise ValueError('Actual child/source interval membership not established')
    parts=rs.band_parts(wire,at)
    datum=r.arc_point(parts[0][0],parts[0][1])if mode.startswith('local')else rs.ZERO
    transform=rs.pose(r.scale(datum,-1))
    material,placement=exact_move(shape,r.scale(datum,-1),transform)
    moved_members=[rs.move(c,transform)for c in members]
    rows=[]
    expected_parts=source_intervals(wire)
    for sector,(v,a,b)in enumerate(parts):
        # Match using the complete source arc, independently of child assertions.
        source_index=next(item['index']for item in expected_parts if item['arc']==v)
        sa=expected_parts[source_index]['start_mm']+a
        sb=expected_parts[source_index]['start_mm']+b
        candidates=[q['index']for q in intervals if q['stop_mm']>=sa-1e-10 and q['start_mm']<=sb+1e-10]
        row=dict(sector=sector,source_index=source_index,source_interval_mm=[a,b],
            global_station_interval_mm=[sa,sb],candidate_children=candidates,queries=[])
        rows.append(row)
        targets=[(None,material)]if mode.endswith('compound')else [(i,moved_members[i])for i in candidates]
        for child_index,carrier in targets:
            # Independent fresh probes for each actual child comparison.
            od=wire['od_mm'];inner_od=od-.10
            original=[rs.interval_solid(v,a,b,od),rs.interval_solid(v,a,b,inner_od),
                      rs.interval_solid(v,a,b,od,inner_od)]
            original_state=[rs.state(q)for q in original]
            moved=[rs.move(q,transform)for q in original]
            vo,vi=(math.pi*(b-a)*diam*diam/4 for diam in (od,inner_od))
            result=query_sector(carrier,*moved,vo,vi)
            result['child_index']=child_index
            result['probe_exact_inverse']=[q.wrapped.Moved(transform.Inverted()).IsEqual(s.wrapped)
                for q,s in zip(moved,original,strict=True)]
            result['probe_originals_unchanged']=[rs.state(q)==state for q,state in zip(original,original_state,strict=True)]
            row['queries'].append(result)
        good=[q['nested_deficit_mm3']['value']for q in row['queries']if q['eligible']]
        row['minimum_validated_nested_deficit_mm3']=min(good)if good else None
    deficits=[row['minimum_validated_nested_deficit_mm3']for row in rows]
    return dict(mode=mode,datum_mm=datum,placement=placement,membership=membership,
        source_intervals=[{k:v for k,v in q.items()if k!='arc'}for q in intervals],
        actual_material_valid=shape.is_valid,source_unchanged=rs.state(shape)==saved,
        exact_carrier_inverse=material.wrapped.Moved(transform.Inverted()).IsEqual(shape.wrapped),
        sectors=rows,diagnostic_sum_minimum_deficits_mm3=sum(deficits)if all(v is not None for v in deficits)else None,
        warning='Diagnostic comparison only; candidate query errors remain recorded and no production fallback is installed.')


@unittest.skipUnless(NATIVE,'Pinned native toolchain required')
class JacketJoinDiagnostic(unittest.TestCase):
    def test_all_source_join_sites_and_adverse_materials(self):
        d,meta=source();sites=[]
        for tree in d['routing']['retention']['trees'].values():
            for seat in tree['wire_seats']:
                wire=d['instances'][seat['wire']]
                if len(rs.band_parts(wire,seat['at']))>1:sites.append((seat,wire))
        sites.sort(key=lambda item:(item[0]['wire']!='harness/cut-144',item[0]['bond']))
        modes=['world_compound','world_children','local_compound','local_children']
        rows=[]
        for seat,wire in sites:
            row=dict(wire=seat['wire'],bond=seat['bond'],at_mm=seat['at']);rows.append(row)
            baseline=r.tube(wire);before=rs.state(baseline)
            row['production_query']=attempt(lambda:rs.jacket_engaged(baseline,wire,seat['at'],detail=True))
            row['production_source_unchanged']=rs.state(baseline)==before
            row['methods']={mode:attempt(lambda mode=mode:evaluate(wire,seat['at'],mode))for mode in modes}
            print('Join query diagnostic',seat['wire'],seat['bond'],flush=True)
        # Actual native two-child solids provide limiting cases across a seam.
        wire=dict(id='diagnostic/seam',od_mm=1.6,path=[[[156,78,92],[1,0,0],[161,78,92]],[[161,78,92],[1,0,0],[166,78,92]]])
        negatives={}
        for label,material,displacement in [
            ('positive',wire,None),('undersized',dict(wire,od_mm=1.58),None),
            ('displaced',wire,[0,.015,0]),
            ('truncated',dict(wire,path=r.subpath(wire['path'],0,5.2)),None)]:
            negatives[label]={mode:attempt(lambda mode=mode,material=material,displacement=displacement:
                evaluate(wire,5.,mode,material,displacement))for mode in modes}
        out=dict(meta,scope='28 source join sites only; whole actual wire Compound versus its actual native child solids. No assembly or acceptance change.',
            volume_tolerance_mm3=rs.VOLUME_TOL,jacket_thickness_mm=.05,rows=rows,adverse_materials=negatives)
        save('jacket-join-query-diagnostic.json',out)
        self.assertEqual(len(rows),28)
        self.assertEqual(len({row['wire']for row in rows}),25)
        self.assertEqual(len({row['bond']for row in rows}),28)
        self.assertTrue(finite(out))
        self.assertTrue(all('value'in row['methods'][mode]for row in rows for mode in modes),
            [(row['bond'],mode,row['methods'][mode])for row in rows for mode in modes if 'value'not in row['methods'][mode]])


def raw_probe_fields(wrapped):
    """Read all raw native flags/tolerances before serialization/property reads."""
    from OCP.TopAbs import TopAbs_VERTEX,TopAbs_EDGE,TopAbs_FACE
    from OCP.TopoDS import TopoDS_Iterator
    out={}
    def visit(shape,path):
        names=('Free','Modified','Checked','Orientable','Closed','Infinite','Convex','Locked')
        t=shape.Location().Transformation()
        row=dict(type=str(shape.ShapeType()),orientation=str(shape.Orientation()),
                 flags={name:getattr(shape,name)()for name in names},
                 location=[[t.Value(i,j)for j in range(1,5)]for i in range(1,4)])
        if shape.ShapeType()in (TopAbs_VERTEX,TopAbs_EDGE,TopAbs_FACE):
            value=float(shape.TShape().Tolerance())
            row['raw_tolerance_mm']=value;row['raw_tolerance_hex']=value.hex()
        out[path]=row
        iterator=TopoDS_Iterator(shape,True,True);index=0
        while iterator.More():
            visit(iterator.Value(),path+'/'+str(index));iterator.Next();index+=1
    visit(wrapped,'root')
    return out


def field_changes(before,after):
    out=[]
    for path in sorted(set(before)|set(after)):
        if path not in before or path not in after:
            out.append(dict(path=path,field='native_node',before=before.get(path),after=after.get(path)))
            continue
        for key in sorted(set(before[path])|set(after[path])):
            if key=='flags':
                for flag in before[path]['flags']:
                    x,y=before[path]['flags'][flag],after[path]['flags'][flag]
                    if x!=y:out.append(dict(path=path,field='flags.'+flag,before=x,after=y))
            elif before[path].get(key)!=after[path].get(key):
                out.append(dict(path=path,field=key,before=before[path].get(key),after=after[path].get(key)))
    return out


def probe_snapshot(shape):
    from build123d.persistence import serialize_shape,deserialize_shape
    raw=raw_probe_fields(shape.wrapped)
    payload=serialize_shape(shape.wrapped)
    after=raw_probe_fields(shape.wrapped)
    # Copies are diagnostic only. Raw original tolerances remain fully recorded;
    # round-trip floors must never be used to excuse an original tolerance change.
    copied=deserialize_shape(payload)
    copy_raw=raw_probe_fields(copied)
    copied.Free(False)
    normalized=serialize_shape(copied)
    return dict(sha256=hashlib.sha256(payload).hexdigest(),bytes=len(payload),
        raw_before_serialization=raw,raw_after_serialization=after,
        serialization_field_changes=field_changes(raw,after),
        independent_copy_roundtrip_field_changes=field_changes(after,copy_raw),
        independent_copy_root_free_false_sha256=hashlib.sha256(normalized).hexdigest()),payload


@unittest.skipUnless(NATIVE,'Pinned native toolchain required')
class ProbeStateDiagnostic(unittest.TestCase):
    def test_curved_canonical_probe_query_phases(self):
        from tests.test_mechanical_r2_routing_support import curve
        from experiments.mechanical_r2_system_cad import properties
        _,meta=source();rows=[]
        for radius in (17.416,175.525,5155.256):
            wire=dict(path=curve(radius),od_mm=1.6256);at=18.765
            carrier=r.tube(wire)
            child=children(carrier)[0]
            objects=dict(source_compound=carrier,source_child=child)
            phases=[];initial={}
            def capture():
                records={};payloads={}
                for name,shape in objects.items():
                    records[name],payloads[name]=probe_snapshot(shape)
                    if name not in initial:initial[name]=records[name]
                return records,payloads
            def phase(name,action):
                before,bytes_before=capture()
                result=attempt(action)
                after,bytes_after=capture()
                changes={}
                for key in before:
                    x,y=before[key],after[key]
                    raw=field_changes(x['raw_before_serialization'],y['raw_before_serialization'])
                    a,b=bytes_before[key],bytes_after[key]
                    changes[key]=dict(binary_equal=a==b,byte_length_delta=len(b)-len(a),
                        changed_byte_offsets=[i for i,(u,v)in enumerate(zip(a,b))if u!=v],
                        raw_field_changes=raw,
                        root_free_normalized_copy_equal=x['independent_copy_root_free_false_sha256']==y['independent_copy_root_free_false_sha256'],
                        original_raw_tolerances_equal=all(
                            'raw_tolerance'not in item['field']for item in raw))
                phases.append(dict(phase=name,result=result,before=before,after=after,changes=changes))
            # Observe pristine source reads before the production child validator.
            phase('source_repeated_state',lambda:[rs.state(carrier)[0],rs.state(child)[0]])
            phase('validate_actual_child',lambda:len(rs._jacket_children(carrier,1)))
            [(v,a,b)]=rs.band_parts(wire,at)
            def make(name,od,inner=0.):
                objects[name]=rs.interval_solid(v,a,b,od,inner)
                return name
            phase('construct_outer',lambda:make('outer',wire['od_mm']))
            phase('construct_inner',lambda:make('inner',wire['od_mm']-.10))
            phase('probe_repeated_state',lambda:[rs.state(objects[k])[0]for k in ('outer','inner')])
            phase('validity_outer',lambda:objects['outer'].is_valid)
            phase('validity_inner',lambda:objects['inner'].is_valid)
            phase('checked_volume_outer',lambda:rs.checked_volume(objects['outer'].wrapped))
            phase('checked_volume_inner',lambda:rs.checked_volume(objects['inner'].wrapped))
            phase('common_outer',lambda:rs.boolean_volume(objects['outer'],child,'common'))
            phase('common_inner',lambda:rs.boolean_volume(objects['inner'],child,'common'))
            phase('construct_annular',lambda:make('shell',wire['od_mm'],wire['od_mm']-.10))
            phase('annular_repeated_state',lambda:rs.state(objects['shell'])[0])
            phase('direct_annular_cut',lambda:rs.boolean_volume(objects['shell'],child,'cut'))
            # These additional property reads are separately phased, never hidden
            # inside the raw snapshots or used to excuse native state changes.
            phase('geometry_properties',lambda:{name:properties(shape)for name,shape in objects.items()})
            final,_=capture()
            source_unchanged={key:initial[key]==final[key]for key in ('source_compound','source_child')}
            rows.append(dict(radius_mm=radius,wire=wire,at_mm=at,source_unchanged=source_unchanged,
                phases=phases,initial=initial,final=final))
        out=dict(meta,scope='Exactly three existing curved source fixtures and their freshly generated probes. Raw state diagnostic only; no acceptance exception or production change.',
            warning='Independent root-Free-normalized copy hashes are diagnostic. Original raw tolerances/flags and any serialization roundtrip changes remain recorded; no source state is normalized.',rows=rows)
        save('probe-state-diagnostic.json',out)
        self.assertEqual(len(rows),3)
        self.assertTrue(all(len(row['phases'])==15 for row in rows))
        self.assertTrue(finite(out))
        self.assertTrue(all(all(row['source_unchanged'].values())for row in rows))
