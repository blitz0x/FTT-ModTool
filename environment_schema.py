"""Conservative FNV environment record schemas; exact-size fields only.
Reference: https://tes5edit.github.io/fopdoc/FalloutNV/Records.html
Colors edit RGB only; alpha/padding remains intact. Legacy water DATA is opaque.
"""
import struct

REVERBS=tuple(enumerate(('None','Default','Generic','Padded cell','Room','Bathroom','Living room','Stone room','Auditorium','Concert hall','Cave','Arena','Hangar','Carpeted hallway','Hallway','Stone corridor','Alley','Forest','City','Mountains','Quarry','Plain','Parking lot','Sewer pipe','Underwater','Small room','Medium room','Large room','Medium hall','Large hall','Plate')))
SOUND_TYPES=('Default','Precipitation','Wind','Thunder')
ACOUSTIC_SLOTS=('Dawn / default loop','Afternoon','Dusk','Night','Walla')
TEXT_FIELDS={'WTHR':dict(zip(('DNAM','CNAM','ANAM','BNAM'),('Cloud texture 0','Cloud texture 1','Cloud texture 2','Cloud texture 3'))),'CLMT':{'FNAM':'Sun texture','GNAM':'Sun glare texture'},'WATR':{'NNAM':'Noise map','MNAM':'Material ID'},'SOUN':{'FNAM':'Sound filename'},'MUSC':{'FNAM':'Music filename'},'REGN':{'RDMP':'Map name','ICON':'Large icon','MICO':'Small icon'}}

def register_environment(schemas,Property,num,ref):
    def n(t,s,o,f,k,l,sec,lo=0,hi=1000000):return num(t,s,o,f,k,l,sec,lo,hi,'Engine setting; verify the result in game.')
    def c(t,s,o,k,l,sec):return Property(t+'.'+k,l,sec,'Choose RGB; the original fourth byte is preserved.',t,s,o,'3s')
    def e(t,s,o,f,k,l,sec,opts):return Property(t+'.'+k,l,sec,'Choose a documented value.',t,s,o,f,min(v for v,_ in opts),max(v for v,_ in opts),choices=opts)
    def flag(t,s,o,f,k,l,sec,mask):return Property(t+'.'+k,l,sec,'Other bits are preserved.',t,s,o,f,mask=mask)
    schemas['LGTM']=[c('DATA',40,i*4,k,l,'Lighting colors') for i,(k,l) in enumerate((('ambient','Ambient'),('directional','Directional'),('fog','Fog')))]+[n('DATA',40,o,f,k,l,'Lighting & fog',lo,hi) for o,f,k,l,lo,hi in [(12,'f','near','Fog near',0,10000000),(16,'f','far','Fog far',0,10000000),(20,'i','xy','Directional rotation XY',-360,360),(24,'i','z','Directional rotation Z',-360,360),(28,'f','fade','Directional fade',0,1000000),(32,'f','clip','Fog clip distance',0,10000000),(36,'f','power','Fog power',0,1000000)]]
    schemas['ECZN']=[Property('DATA.owner','Owner','Ownership','Select a faction or NPC.', 'DATA',8,0,'I',types=('NPC_','FACT')),n('DATA',8,4,'b','rank','Minimum owner rank','Ownership',-1,127),n('DATA',8,5,'b','level','Minimum level','Encounter',0,127),flag('DATA',8,6,'B','never_reset','Never resets','Encounter',1),flag('DATA',8,6,'B','match_player','Match player below minimum level','Encounter',2)]
    schemas['ASPC']=[e('ANAM',4,0,'I','environment','Reverb environment','Acoustics',REVERBS),e('INAM',4,0,'I','interior','Interior','Acoustics',((1,'No'),(2,'Yes'))),n('WNAM',4,0,'I','walla','Walla trigger count','Acoustics',0,4294967295),ref('RDAT','Sound from region',('REGN',),'Acoustics')]
    schemas['CLMT']=[e('TNAM',6,i,'B',k,l,'Climate timing',tuple((j,f'{j//6:02}:{j%6*10:02}') for j in range(145))) for i,(k,l) in enumerate((('rise_start','Sunrise start'),('rise_end','Sunrise end'),('set_start','Sunset start'),('set_end','Sunset end')))]+[n('TNAM',6,4,'B','volatility','Volatility (stored units)','Climate timing',0,255)]
    schemas['WTHR']=[n('DATA',15,i,'B',k,l,'Weather dynamics (stored units)',0,255) for i,(k,l) in enumerate((('wind','Wind speed'),('cloud_lower','Lower cloud speed'),('cloud_upper','Upper cloud speed'),('transition','Transition speed'),('glare','Sun glare'),('damage','Sun damage'),('rain_in','Precipitation fade in'),('rain_out','Precipitation fade out'),('thunder_in','Thunder fade in'),('thunder_out','Thunder fade out'),('thunder','Thunder frequency')))]
    schemas['WTHR'] += [e('DATA',15,11,'B','classification','Classification','Weather dynamics (stored units)',((0,'None'),(1,'Pleasant'),(2,'Cloudy'),(4,'Rain'),(8,'Snow'))),c('DATA',15,12,'lightning','Lightning color','Weather dynamics (stored units)')]
    schemas['WTHR'] += [n('FNAM',24,i*4,'f',k,l,'Fog',0,10000000) for i,(k,l) in enumerate((('day_near','Day near'),('day_far','Day far'),('night_near','Night near'),('night_far','Night far'),('day_power','Day power'),('night_power','Night power')))]
    from sky import PHASES,SLOTS
    for i,phase in enumerate(PHASES):
        for label,slot in SLOTS.items():schemas['WTHR'].append(c('NAM0',240,(slot*6+i)*4,f'{slot}_{i}',label,'Sky colors · '+phase))
        for layer in range(4):schemas['WTHR'].append(c('PNAM',96,(layer*6+i)*4,f'{layer}_{i}',f'Cloud layer {layer}','Sky colors · '+phase))
        schemas['WTHR'].append(ref(chr(i)+'IAD',phase+' image-space modifier',('IMAD',),'Image-space modifiers'))
    schemas['WTHR'] += [n('ONAM',4,i,'B',str(i),f'Cloud layer {i} speed','Cloud motion (stored units)',0,255) for i in range(4)]
    schemas['WATR']=[n('ANAM',1,0,'B','opacity','Opacity (0–255)','Water',0,255),flag('FNAM',1,0,'B','damage','Causes damage','Water',1),flag('FNAM',1,0,'B','reflect','Reflective','Water',2),n('DATA',2,0,'H','damage','Damage','Water',0,65535),ref('SNAM','Water sound',('SOUN',),'Water'),ref('XNAM','Contact actor effect',('SPEL',),'Water')]
    # DNAM has 56 bytes through colors and padding, then 35 floats.
    for o,k,l in [(16,'sun','Sun power'),(20,'reflectivity','Reflectivity'),(24,'fresnel','Fresnel'),(32,'above_near','Above-water fog near'),(36,'above_far','Above-water fog far')]:schemas['WATR'].append(n('DNAM',196,o,'f',k,l,'Water visuals',0,10000000))
    for i,k in enumerate(('Shallow','Deep','Reflection')):schemas['WATR'].append(c('DNAM',196,40+i*4,k.lower(),k+' color','Water visuals'))
    names=('Rain force','Rain velocity','Rain falloff','Rain dampener','Displacement starting size','Displacement force','Displacement velocity','Displacement falloff','Displacement dampener','Rain starting size','Normal noise scale','Layer 1 wind direction','Layer 2 wind direction','Layer 3 wind direction','Layer 1 wind speed','Layer 2 wind speed','Layer 3 wind speed','Depth falloff start','Depth falloff end','Above-water fog amount','Normal UV scale','Underwater fog amount','Underwater fog near','Underwater fog far','Distortion','Shininess','Reflection HDR multiplier','Light radius','Light brightness','Layer 1 UV scale','Layer 2 UV scale','Layer 3 UV scale','Layer 1 amplitude','Layer 2 amplitude','Layer 3 amplitude')
    for i,l in enumerate(names):schemas['WATR'].append(n('DNAM',196,56+4*i,'f','visual_'+str(i),l,'Water simulation',-1000000,10000000))
    schemas['SOUN']=[n('RNAM',1,0,'B','chance','Random chance (%)','Playback',0,100),n('HNAM',4,0,'i','priority','Priority','Playback',-2147483648,2147483647),n('GNAM',2,0,'h','reverb','Reverb attenuation','Playback',-32768,32767)]
    for tag,size in [('SNDX',12),('SNDD',36)]:
        for o,f,k,l,lo,hi in [(0,'B','minimum','Minimum attenuation (×5 units)',0,255),(1,'B','maximum','Maximum attenuation (×100 units)',0,255),(2,'b','frequency','Frequency adjustment (%)',-128,127),(8,'h','attenuation','Static attenuation (centidB)',-32768,32767)]:schemas['SOUN'].append(n(tag,size,o,f,k,l,'Playback',lo,hi))
        for i,k in enumerate(('Random frequency','Play at random','Ignore environment','Random location','Loop','Menu sound','2D','360 LFE','Dialogue sound','Fast envelope','Slow envelope','2D radius','Mute submerged','Random start position')):schemas['SOUN'].append(flag(tag,size,4,'I',str(i),k,'Sound flags',1<<i))
    schemas['MUSC']=[n('ANAM',4,0,'f','db','Volume / loop control (stored dB)','Playback',-1000000,1000000)]
    schemas['REGN']=[c('RCLR',4,0,'map','Map color','Region'),ref('RDMO','Region music',('MUSC',),'Region'),e('RDMD',4,0,'I','music','Music type','Region',((0,'Default'),(1,'Public'),(2,'Dungeon')))]

# Reference-bearing compound fields, including unedited global-driven weather rows.
def reference_layout(typ,tag,b):
    if typ=='ECZN' and tag=='DATA' and len(b)==8:return [(0,('NPC_','FACT'))]
    if typ in ('CLMT','REGN') and tag==('WLST' if typ=='CLMT' else 'RDWT') and len(b)%12==0:return [(i+off,t) for i in range(0,len(b),12) for off,t in ((0,('WTHR',)),(8,('GLOB',)))]
    if typ=='WTHR' and tag=='SNAM' and len(b)==8:return [(0,('SOUN',))]
    if typ=='ASPC' and tag=='SNAM' and len(b)==4:return [(0,('SOUN',))]
    if typ=='WATR' and tag=='GNAM' and len(b)==12:return [(i,('WATR',)) for i in (0,4,8)]
    return None

def validate_environment(typ,parts,changes):
    data=dict(parts)
    pairs={'LGTM':[('DATA',40,12,16,'near','far')],'WTHR':[('FNAM',24,0,4,'day_near','day_far'),('FNAM',24,8,12,'night_near','night_far')],'WATR':[('DNAM',196,32,36,'above_near','above_far'),('DNAM',196,144,148,'visual_22','visual_23')]}
    for tag,size,a,b,k,l in pairs.get(typ,[]):
        blob=data.get(tag,b'')
        if len(blob)==size and any(tag+'.'+x in changes for x in (k,l)) and struct.unpack_from('<f',blob,a)[0]>struct.unpack_from('<f',blob,b)[0]:raise ValueError('Fog near distance must not exceed far distance.')
