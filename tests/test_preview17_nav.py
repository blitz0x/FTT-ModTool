import unittest
from unittest.mock import patch
from copy import deepcopy
from types import SimpleNamespace as S
from core import World
from interiors import new_cell
from meshes import Mesh
from ftt.navigation.automatic_navigation import prepare
from ftt.navigation.auto_interior_nav import seed
from ftt.navigation.publish_warnings import summary
from ftt.construction.player_home import transform

class Preview17(unittest.TestCase):
    def test_retry_missing_draft(self):
        w=World(size=1);w.draft_anchor=True
        c=new_cell(w,'Room');c['objects']=[dict(slot=0,base=1,x=1024,y=1024,offset=0.,scale=1.,angle=0.),dict(slot=1,base=2,x=1200,y=1200,offset=0.,scale=1.,angle=0.,original_home_link=dict(cell=42,object='1'))];w.interiors.append(c)
        m=S(entries={1:S(id=1,edid='FloorTile',name='',typ='STAT',model='floor.nif'),2:S(id=2,edid='WoodDoor',name='',typ='DOOR',model='door.nif')})
        mesh=Mesh([(0,0,0),(256,0,0),(256,256,0),(0,256,0)],[(0,1,2),(0,2,3)])
        before=deepcopy(vars(w))
        with patch('export_selection.connection_excluded',return_value=False),patch('ftt.navigation.auto_interior_nav.seed',side_effect=lambda c,m,w:seed(c,m,w,load=lambda base:mesh if base==1 else None)):
            result,notes,warnings,count=prepare(w,m)
        self.assertEqual(count,1);self.assertTrue(result.interiors[0]['navigation_export']);self.assertEqual(before,vars(w));self.assertFalse(warnings);self.assertIn('generated missing',notes[0])
        with patch('ftt.navigation.auto_interior_nav.seed',side_effect=AssertionError('must preserve draft')):
            prepare(result,m)
    def test_summary(self):
        s=summary(dict(navigation_door_warnings=['missing','missing'],original_navigation_warnings=['arrival']));self.assertEqual(s.count('missing'),2);self.assertIn('Original-game arrivals',s);self.assertEqual(summary({}),'')
    def test_scale_validation(self):
        p=dict(x=1,y=1,offset=0,angle=0,scale=.75);self.assertEqual(transform(1,p)['scale'],.75)
        for x in (0,11,float('nan')):
            with self.assertRaises(ValueError):transform(1,dict(p,scale=x))
