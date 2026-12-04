"""Remove only application-owned optional components, never projects or external models."""
from pathlib import Path
import os
import shutil
from ai_runtime import exclusive, private_folder
from preferences import settings_path,read_settings,update_settings


def components():
    base=settings_path().parent
    return {'Voice runtime':base/'tts-env-v2','Legacy voice runtime':base/'tts-env','Voice model cache':base/'VoiceAI'/'models',
            'Creative runtimes and downloaded models':base/'CreativeAI'/'v1',
            'Real-ESRGAN upscaler':base/'UpscaleAI'/'v1','Private Python':private_folder()}


def contained(value,path):
    if not value:return False
    try:return Path(value).resolve().is_relative_to(path.resolve())
    except (ValueError,OSError,TypeError):return False


def safe_remove(path):
    path=Path(path);base=settings_path().parent.resolve()
    if path.is_symlink() or not path.resolve().is_relative_to(base) or path.resolve()==base:raise ValueError('Refusing to remove an external or linked folder.')
    for part in (path,*path.parents):
        if part.resolve()==base:break
        if part.is_symlink() or getattr(part,'is_junction',lambda:False)():raise ValueError('Refusing to remove a linked folder.')
    if path.exists():shutil.rmtree(path)


@exclusive
def uninstall(component):
    paths=components()
    if component not in paths:raise ValueError('Unknown AI component')
    path=paths[component];prefs=settings_path();settings=read_settings(prefs)
    if component=='Private Python':
        base=prefs.parent
        if (base/'tts-env').exists() or (base/'tts-env-v2').exists() or any((base/'CreativeAI'/'v1'/name).exists() for name in ('cuda128','cuda118','cpu')):
            raise ValueError('Remove managed voice and creative runtimes first; they may depend on private Python.')
    safe_remove(path)
    if component=='Voice model cache' and contained(settings.get('voice_clone_model'),path):update_settings(prefs,voice_clone_model='')
    if component in ('Voice runtime','Legacy voice runtime') and contained(settings.get('voice_clone_python'),path):update_settings(prefs,voice_clone_python='')
    if component=='Real-ESRGAN upscaler' and contained(settings.get('ai_upscale_engine'),path):update_settings(prefs,ai_upscale_engine='')
    return component+' removed. Projects, generated voice files and external AI installations are unchanged.'
