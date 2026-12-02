"""Built-in model registry, shared by editor and isolated inference worker.
No torch imports here; adding a family does not change editor dependencies.
"""
from dataclasses import dataclass
import json
from pathlib import Path

@dataclass(frozen=True)
class ModelFamily:
    name: str
    repo: str
    pipeline: str
    classes: tuple
    checkpoint: bool
    disk_gib: int
    edges: tuple
    gated: bool=False
    variant: str=''
    @property
    def url(self):return 'https://huggingface.co/'+self.repo
    @property
    def flux(self):return self.pipeline=='FluxImg2ImgPipeline'

FAMILIES={m.name:m for m in (
    ModelFamily('SD 1.5','stable-diffusion-v1-5/stable-diffusion-v1-5','StableDiffusionImg2ImgPipeline',('StableDiffusionPipeline','StableDiffusionImg2ImgPipeline'),True,12,(384,512,768),variant='fp16'),
    ModelFamily('SDXL','stabilityai/stable-diffusion-xl-base-1.0','StableDiffusionXLImg2ImgPipeline',('StableDiffusionXLPipeline','StableDiffusionXLImg2ImgPipeline'),True,22,(512,768,1024),variant='fp16'),
    ModelFamily('FLUX.1 dev','black-forest-labs/FLUX.1-dev','FluxImg2ImgPipeline',('FluxPipeline','FluxImg2ImgPipeline'),False,50,(512,768,1024),True),
    ModelFamily('FLUX.1 Krea dev','black-forest-labs/FLUX.1-Krea-dev','FluxImg2ImgPipeline',('FluxPipeline','FluxImg2ImgPipeline'),False,50,(512,768,1024),True),
)}
DEFAULT='SD 1.5'

def family(name=DEFAULT):
    try:return FAMILIES[name]
    except KeyError:raise ValueError('Unknown creative model family: '+str(name)) from None

def source_for(path='',name=DEFAULT):
    spec=family(name)
    if not path:return spec.repo
    p=Path(path).expanduser().resolve()
    if p.is_dir() and (p/'model_index.json').is_file():
        config=json.loads((p/'model_index.json').read_text(encoding='utf-8'))
        if config.get('_class_name') not in spec.classes:raise ValueError(f'Model folder architecture does not match {name}. Select the correct family and a complete base pipeline.')
        # Reject quantized and special-purpose FLUX variants until adapters exist.
        if spec.flux and (p/'transformer'/'config.json').is_file():
            cfg=json.loads((p/'transformer'/'config.json').read_text(encoding='utf-8'))
            if cfg.get('guidance_embeds') is False or cfg.get('in_channels',64)!=64 or cfg.get('quantization_config'):raise ValueError('Select a complete, unquantized FLUX.1 dev / Krea dev base pipeline, not Schnell, Fill, Kontext or quantized weights.')
        return str(p)
    if spec.checkpoint and p.is_file() and p.suffix.lower()=='.safetensors':return str(p)
    raise ValueError(f'Select a complete {name} Diffusers folder (model_index.json)'+(' or full .safetensors checkpoint.' if spec.checkpoint else '. Single-file FLUX weights are not supported yet.'))
