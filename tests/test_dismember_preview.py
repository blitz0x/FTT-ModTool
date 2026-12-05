import struct, unittest
from meshes import parse_nif, Reader, intact_partition_faces, character_gore_texture, character_gore_name
from test_meshes import fixture_nif, P
from test_gpu import textured_nif


def unpack_fixture(raw, n):
    r=Reader(raw);r.skip(raw.index(b'\n')+1);r.get('IBIII')
    for _ in range(3):r.skip(r.get('B'))
    types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(n)];sizes=[r.get('I') for _ in range(n)];r.skip(12)
    return types,ids,[r.take(x) for x in sizes]


def pack_fixture(types,ids,blocks,roots):
    return b'Gamebryo File Format, Version 20.2.0.7\n'+P('IBIII',0x14020007,1,11,len(blocks),34)+b'\0\0\0'+P('H',len(types))+b''.join(P('I',len(t))+t for t in types)+P(f'{len(ids)}H',*ids)+P(f'{len(blocks)}I',*map(len,blocks))+P('III',0,0,0)+b''.join(blocks)+P('I',len(roots))+P(f'{len(roots)}i',*roots)


def part(mapping, triangles, strip=False):
    # Use a nontrivial vertex map, bone list, weights and indices.
    nv=len(mapping);nt=len(triangles)-2 if strip else len(triangles)
    return (P('5H',nv,nt,1,int(strip),4)+P('H',0)+P('B',1)+P(f'{nv}H',*mapping)+P('B',1)+P(f'{nv*4}f',*([1.,0.,0.,0.]*nv))+(P('H',len(triangles)) if strip else b'')+P('B',1)+(P(f'{len(triangles)}H',*triangles) if strip else b''.join(P('3H',*t) for t in triangles))+P('B',1)+bytes(nv*4))


def skin_fixture(flags=(257,256),ids=(0,201),bad=False,strip=False,overlap=False):
    types,kinds,blocks=unpack_fixture(fixture_nif(),3)
    shape=bytearray(blocks[1]);struct.pack_into('<i',shape,len(shape)-4,3);blocks[1]=bytes(shape)
    skin=P('iiiI',-1,4,0,1)+P('i',0)+P('I',2)+b''.join(P('2H',a,b) for a,b in zip(flags,ids))
    mapping=[2,0,1] if overlap else [3,2,0]
    partition=P('I',2)+part([2,1,0],[(2,1,0)])+part(mapping,[0,1,2] if strip else [(0,1,2)],strip)
    if bad:partition=partition[:-1]
    return pack_fixture(types+[b'BSDismemberSkinInstance',b'NiSkinPartition'],kinds+[3,4],blocks+[skin,partition],[0])

class DismemberPreviewTests(unittest.TestCase):
    def test_visibility_and_cap_ids_in_mixed_mesh(self):
        for flags,ids in [((257,256),(0,3)),((257,257),(1000,201)),((257,257),(0,103))]:
            for strip in (False,True):
                raw=skin_fixture(flags,ids,strip=strip);full=parse_nif(raw);clean=parse_nif(raw,True,False)
                self.assertEqual(clean.faces,full.faces[:1]);self.assertEqual(clean.parts,[(0,1,None)])
                self.assertEqual(clean.vertices,full.vertices);self.assertIn('Hidden 1 dismemberment partition triangles',clean.preview_notes[0]);self.assertEqual(len(parse_nif(raw).faces),2)
    def test_ordinary_torso_sections_stay(self):
        raw=skin_fixture((257,257),(1000,3000));self.assertEqual(parse_nif(raw,True,False).faces,parse_nif(raw).faces)
    def test_bad_partition_retains_geometry(self):
        raw=skin_fixture(bad=True);m=parse_nif(raw,True,False);self.assertEqual(m.faces,parse_nif(raw).faces);self.assertIn('visibility unavailable',m.preview_notes[0])
    def test_overlap_preserves_visible_triangles(self):
        raw=skin_fixture(overlap=True);self.assertEqual(parse_nif(raw,True,False).faces,parse_nif(raw).faces)
    def test_real_cap_texture_path_filters_shape_not_other_material(self):
        types,ids,blocks=unpack_fixture(textured_nif(),4)
        shape=bytearray(blocks[0]);struct.pack_into('<i',shape,len(shape)-16,5) # property ref immediately before collision/data/skin
        prop=bytearray(blocks[2]);struct.pack_into('<i',prop,len(prop)-4,6)
        path=b'textures\\gore\\meatcapgore01.dds';tex=P('II',1,len(path))+path
        raw=pack_fixture(types,ids+[0,2,3],blocks+[bytes(shape),bytes(prop),tex],[0,4])
        full=parse_nif(raw);self.assertEqual([p[2] for p in full.parts],['textures/rock.dds','textures/gore/meatcapgore01.dds'])
        clean=parse_nif(raw,True);self.assertEqual(clean.parts,[(0,1,'textures/rock.dds')]);self.assertEqual(len(clean.faces),1)
    def test_names(self):
        self.assertTrue(character_gore_name('MeatCap01'));self.assertTrue(character_gore_texture('textures/gore/meatcapgore01.dds'));self.assertFalse(character_gore_texture('textures/armor/redleather.dds'))
