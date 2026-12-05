import unittest
from core import World
from interiors import new_cell
from multiworld import add,switch
from ftt.navigation.interior_navigation import pack_draft,signature
from ftt.navigation.interior_nav_doors import snapshot,inspect,locate,Endpoint
from test_interior_navigation import obj


def room(w,name,faces,slots=(0,)):
    c=new_cell(w,name);c['objects']=[obj(i,x=100,y=100) for i in slots];w.interiors.append(c)
    c['navigation']=pack_draft(dict(step=64,source=signature(c),missing=[],faces=faces));return c

def face(x=0,z=0,state=1):return [[x,0,z],[x+64,0,z],[x,64,z],state]
def pose(x=10,z=8):return dict(x=x,y=10,z=z,angle=0)
def link(a,b,pa=None,pb=None):return dict(a=list(a),b=list(b),distance=160,landing_a=pa or pose(),landing_b=pb or pose())

class InteriorDoorNavigation(unittest.TestCase):
    def test_layers_blocked_height(self):
        w=World(size=1);a=room(w,'A',[face(z=0),face(z=48,state=0)]);b=room(w,'B',[face(z=192)])
        w.door_links=[link((a['slot'],0),(b['slot'],0),pose(z=55),pose(z=200))]
        rows,groups=inspect(snapshot(w));self.assertEqual(rows[0].a.status,'Blocked landing');self.assertEqual(rows[0].b.surface_z,192);self.assertEqual(len(groups),1)
        w.door_links[0]['landing_a']=pose(z=120);self.assertEqual(inspect(snapshot(w))[0][0].a.status,'Height mismatch')
        w.door_links[0]['landing_a']=pose(x=1000);self.assertEqual(inspect(snapshot(w))[0][0].a.status,'No navigation surface')
    def test_cross_world_and_exclusions(self):
        w=World(size=1);a=room(w,'A',[face()]);v=add(w,'Other','OtherWorld');b=room(v,'B',[face(z=192)])
        v.cross_links=[link((0,a['slot'],0),(1,b['slot'],0),pb=pose(z=200))]
        v.export_exclusions=['location:0','location:1'];rows,groups=inspect(snapshot(v));self.assertEqual(rows[0].status,'Both interior landings walkable');self.assertEqual(len(set(groups.values())),1);self.assertEqual(inspect(snapshot(switch(v,0))), (rows,groups))
        v.export_exclusions.append('location:0:0');rows,groups=inspect(snapshot(v));self.assertTrue(rows[0].link.excluded);self.assertEqual(groups,{})
    def test_disconnected_door_regions_and_teleport(self):
        w=World(size=1);a=room(w,'A',[face(),face(128)],slots=(0,1));b=room(w,'B',[face()],slots=(0,1));c=room(w,'C',[face()],slots=(0,1));w.door_links=[link((0,0),(1,0)),link((0,1),(2,0),pa=pose(138))]
        rows,groups=inspect(snapshot(w));self.assertEqual(len(set(groups.values())),2)
        w.door_links.append(link((1,1),(2,1)));self.assertEqual(len(set(inspect(snapshot(w))[1].values())),1)
    def test_stale_missing_cancel_and_snapshot_isolation(self):
        w=World(size=1);a=room(w,'A',[face()]);b=room(w,'B',[face()]);w.door_links=[link((0,0),(1,0))];frozen=snapshot(w)
        a['objects'][0]['x']+=1;b.pop('navigation');rows,_=inspect(snapshot(w));self.assertEqual((rows[0].a.status,rows[0].b.status),('Stale navigation draft','No navigation draft'));self.assertEqual(inspect(frozen)[0][0].status,'Both interior landings walkable');self.assertRaises(InterruptedError,inspect,frozen,lambda:True)
    def test_generated_entrance(self):
        w=World(size=1);a=room(w,'A',[face()]);a['objects'][0].update(x=10,y=170,link=dict(x=2048,y=2048,angle=0,offset=0,distance=160));a['navigation']['source']=signature(a)
        rows,groups=inspect(snapshot(w));self.assertEqual(rows[0].a.endpoint.position,(10,10,8));self.assertEqual(rows[0].status,'Exterior endpoint not assessed');self.assertEqual(len(groups),1)
        w.export_exclusions=['location:0'];self.assertTrue(inspect(snapshot(w))[0][0].link.excluded)
