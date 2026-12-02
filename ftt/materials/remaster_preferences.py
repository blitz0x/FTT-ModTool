"""Validated last-used remaster controls, separate from project data."""
import math
from texture_remaster import CREATIVE_MODES, CREATIVE_PRESETS
from preferences import read_settings, update_settings

KEY='texture_remaster_last'
CHOICES={
    'target':('Original','1K','2K','4K','8K'),
    'source_kind':('Current texture','Original texture','Installed texture'),
    'mode':CREATIVE_MODES,'preset':CREATIVE_PRESETS,
    'method':('Conventional','AI — Real-ESRGAN'),
    'tile':('64','128','256','512','Auto'),
    'ai_strength':('25%','50%','75%','100%'),
}
RANGES={k:(0,100) for k in ('creativity','preserve','sharpen','denoise')}
RANGES.update({k:(-50,50) for k in ('brightness','contrast','saturation')})

def validated(values):
    if not isinstance(values,dict):return {}
    result={k:values[k] for k,options in CHOICES.items() if isinstance(values.get(k),str) and values[k] in options}
    for k,(lo,hi) in RANGES.items():
        v=values.get(k)
        if type(v) in (int,float) and lo<=v<=hi and math.isfinite(v):result[k]=round(v)
    if isinstance(values.get('prompt'),str):result['prompt']=values['prompt']
    if type(values.get('seed')) is int and 0<=values['seed']<2147483647:result['seed']=values['seed']
    return result

def load(path):return validated(read_settings(path).get(KEY))

def save(path,changes):
    # Merge only changed fields; older modeless windows must not overwrite
    # settings they never touched. Keep other application preferences intact.
    previous=load(path);updated={**previous,**validated(changes)}
    if updated!=previous:update_settings(path,**{KEY:updated})
