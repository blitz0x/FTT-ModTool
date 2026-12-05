from unittest.mock import patch
from types import SimpleNamespace
from copy import deepcopy
from core import Master,record,group,z,fid,U,walk,fields,export
from ftt.actors.companion_setup import kit,merge_kit,profile
from test_companion_wizard import CompanionWizardTests as Fixture


def add_gear(f):
    path=f.m.path
    path.write_bytes(path.read_bytes()+group(0,'WEAP',record('WEAP',0xA01,[('EDID',z('WeapNV9mmPistol')),('FULL',z('9mm pistol')),('AMMO',fid(0xA02))]),record('WEAP',0xA03,[('EDID',z('WeapNVCombatKnife')),('FULL',z('Combat knife'))]))+group(0,'AMMO',record('AMMO',0xA02,[('EDID',z('Ammo9mm')),('FULL',z('9mm round'))]))+group(0,'ALCH',record('ALCH',0xA04,[('EDID',z('Stimpak')),('FULL',z('Stimpak'))]))+group(0,'CSTY',record('CSTY',0xA05,[('EDID',z('FollowersCombatStyleRanged'))])))
    f.m=Master(path)


def test_presets_and_missing_records():
    assert profile('Ranged protector',{})[-1]
    assert kit(SimpleNamespace(npc_items={}), 'Sidearm + supplies')[0]==[]
    existing=[{'item':1,'count':2},{'item':2,'count':200}]
    additions=[{'item':2,'count':120},{'item':3,'count':5}]
    merged=merge_kit(existing,additions)
    assert merged==[{'item':1,'count':2},{'item':2,'count':200},{'item':3,'count':5}]
    assert merge_kit(merged,additions)==merged and len(existing)==2


def test_companion_profile_kit_review_and_export():
    t=Fixture();t.setUp()
    try:
        add_gear(t.f);a,p=t.app();old=deepcopy(a.world.narrative);d=p.new_companion();a.update()
        assert d.npc_tabs.tab(d.guided_tabs[10],'text')=='Review'
        assert d.npc_tabs.tab(d.guided_tabs[11],'text')=='Records'
        d.vars['name'].set('Scout')
        d.guide_show(d.guide_indices.index(6));d.profile_name.set('Ranged protector');d.apply_profile()
        assert d.roles_panel.distance.get()=='384'
        assert d.behavior_panel.value()['style']==0xA05
        assert d.behavior_panel.value()['confidence']==3
        d.jump_to(3);d.kit_name.set('Sidearm + supplies')
        with patch('ftt.actors.companion_wizard_ui.messagebox.askyesno',return_value=True):d.apply_kit();d.apply_kit()
        assert d.inventory_panel.custom()
        assert {r['item']:r['count'] for r in d.inventory_panel.rows}=={0xA01:1,0xA02:120,0xA04:5}
        d.jump_to(10);a.update();assert d.npc_tabs.select()==d.guided_tabs[10];assert 'Placement:' in d.readiness.get();assert 'no starting clothing' in d.readiness.get()
        d.jump_to(2);d.vars['location'].set(next(k for k,v in d.locations.items() if v==(0,-1)));d.jump_to(10);a.update();assert 'Placement:' not in d.readiness.get()
        assert a.world.narrative==old
        d.save();a.update();key=next(k for k,v in a.world.narrative['npcs'].items() if v['name']=='Scout');n=a.world.narrative['npcs'][key];assert n['behavior']['style']==0xA05
        out=t.f.root/'scout.esp';export(a.world,t.f.m,out);rs={r.id:r for r in walk(out.read_bytes())};actor=rs[0x1000000|int(key)];assert actor.fields()['ZNAM']==fid(0xA05);assert {U('<Ii',b)[0]:U('<Ii',b)[1] for k,b in fields(actor.data()) if k=='CNTO'}=={0xA01:1,0xA02:120,0xA04:5}
    finally:t.doCleanups()
