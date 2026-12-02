"""Resolution-preserving, local texture remastering."""
import io
from dataclasses import dataclass
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from ftt.materials.texture_import import MAX_DIM, MAX_TEXTURE_BYTES, encode_dds

@dataclass(frozen=True)
class Settings:
    target: int=0
    sharpen: int=0
    denoise: int=0
    contrast: int=0
    saturation: int=0
    brightness: int=0
    data_map: bool=False
    ai: bool=False
    engine: str=""
    tile: int=256
    ai_strength: int=75
    mode: str='Standard Upscale'
    preset: str='Auto'
    creativity: int=35
    preserve: int=70
    prompt: str=''
    creative_backend: str='NVIDIA CUDA 12.8'
    creative_profile: str='Auto'
    seed: int=42
    creative_model: str=''
    upscale_model: str=''
    creative_family: str='SD 1.5'



CREATIVE_MODES=('Standard Upscale','Creative Remaster','Full Retexture')
CREATIVE_PRESETS=('Auto','Skin','Hair','Cloth / leather','Metal','Gore / damage')


def _creative_remaster(im,settings,cancel=None,progress=None):
    if settings.mode=='Standard Upscale' or not settings.creativity or settings.preserve==100:return im
    from creative_ai import generate,composite
    generated=generate(im,settings,cancel,progress)
    return composite(im,generated,settings.preserve,cancel)


def output_size(size,target):
    w,h=size
    if not 0<w<=MAX_DIM or not 0<h<=MAX_DIM:raise ValueError('Unsupported texture dimensions')
    if target not in (0,1024,2048,4096,8192):raise ValueError('Unsupported target')
    if not target or target<=max(size):return size
    return (max(1,round(w*target/max(size))),max(1,round(h*target/max(size))))


def uses_upscaler(settings,source_size):
    # Creative generation does not require Real-ESRGAN at the original size.
    # Standard mode explicitly selecting Real-ESRGAN requests enhancement even
    # when no enlargement is possible (e.g. an existing 8K texture).
    return bool(settings.ai and settings.ai_strength and not settings.data_map and
                (settings.mode=='Standard Upscale' or output_size(source_size,settings.target)!=source_size))


def decode(raw):
    if not raw or len(raw)>MAX_TEXTURE_BYTES:raise ValueError('Missing or oversized source texture')
    with Image.open(io.BytesIO(raw)) as im:
        output_size(im.size,0)
        return im.convert('RGBA')


def remaster(raw,settings,cancel=None,progress=None):
    from ai_upscale import check_cancel
    check_cancel(cancel)
    for k in ('sharpen','denoise','contrast','saturation','brightness','creativity','preserve'):
        lo=-100 if k in ('contrast','saturation','brightness') else 0
        if not lo<=getattr(settings,k)<=100:raise ValueError('Adjustment outside range')
    if settings.mode not in CREATIVE_MODES:raise ValueError('Unsupported remaster mode')
    if settings.preset not in CREATIVE_PRESETS:raise ValueError('Unsupported creative preset')
    source=decode(raw);size=output_size(source.size,settings.target)
    # Keep alpha independent: color corrections never modify mask/specular data.
    if settings.data_map:
        return Image.merge('RGBA',tuple(c.resize(size,Image.Resampling.LANCZOS) if c.size!=size else c for c in source.split()))
    alpha=source.getchannel('A');im=source.convert('RGB');del source
    if settings.denoise>0:
        filtered=im.filter(ImageFilter.MedianFilter(3));im=Image.blend(im,filtered,settings.denoise/100);del filtered
    if uses_upscaler(settings,im.size):
        from ai_upscale import upscale
        im=upscale(im,size,settings.engine,settings.tile,settings.ai_strength,cancel,progress,model_path=settings.upscale_model)
    elif im.size!=size:im=im.resize(size,Image.Resampling.LANCZOS)
    if alpha.size!=size:alpha=alpha.resize(size,Image.Resampling.LANCZOS)
    check_cancel(cancel)
    for cls,value in ((ImageEnhance.Brightness,settings.brightness),(ImageEnhance.Contrast,settings.contrast),(ImageEnhance.Color,settings.saturation)):
        if value:im=cls(im).enhance(1+value/100)
    if progress and settings.mode!='Standard Upscale':progress('Generating creative material detail…')
    im=_creative_remaster(im,settings,cancel,progress)
    if settings.sharpen>0:im=im.filter(ImageFilter.UnsharpMask(radius=1.4,percent=settings.sharpen*2,threshold=3))
    im.putalpha(alpha);return im


def bake(raw,settings,cancel=None,progress=None,prepared=None):
    from ai_upscale import check_cancel
    check_cancel(cancel)
    source_size=decode_size(raw)
    creative=settings.mode!='Standard Upscale' and settings.creativity>0 and settings.preserve<100
    if output_size(source_size,settings.target)==source_size and (settings.data_map or (not creative and not uses_upscaler(settings,source_size) and not any((settings.sharpen,settings.denoise,settings.brightness,settings.contrast,settings.saturation)))):
        # No-op must not recompress an existing texture.
        from ftt.materials.texture_import import validate_dds
        return validate_dds(raw)
    image=prepared if prepared is not None else remaster(raw,settings,cancel,progress)
    check_cancel(cancel)
    if progress:progress("Encoding DDS and mipmaps…")
    return encode_dds(image)


def decode_size(raw):
    with Image.open(io.BytesIO(raw)) as im:return im.size


def comparison_tile(image,center,zoom,size=(380,380)):
    # Shared normalized crop for both sides, even when dimensions differ.
    if zoom>1:
        w,h=image.size;cw=w/zoom;ch=h/zoom
        x=max(0,min(w-cw,center[0]*w-cw/2));y=max(0,min(h-ch,center[1]*h-ch/2))
        image=image.crop((round(x),round(y),round(x+cw),round(y+ch)))
    image=ImageOps.contain(image,size,Image.Resampling.LANCZOS)
    bg=Image.new('RGB',image.size,(50,54,60));bg.paste(image,mask=image.getchannel('A'));return bg
