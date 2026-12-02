"""Runs inside the optional venv, not the editor. Model weights use safetensors."""
import json, sys
from pathlib import Path
MODEL='stable-diffusion-v1-5/stable-diffusion-v1-5'


from creative_models import DEFAULT, family, source_for


def load(offline,cpu=False,model=MODEL,model_family=DEFAULT):
    import os,torch,diffusers
    spec=family(model_family);cls=getattr(diffusers,spec.pipeline)
    dtype=torch.float32 if cpu else torch.bfloat16 if spec.flux else torch.float16
    opts=dict(torch_dtype=dtype,use_safetensors=True,local_files_only=offline)
    if not offline and spec.gated and model==spec.repo and os.environ.get('HF_TOKEN'):opts['token']=os.environ['HF_TOKEN']
    if model==spec.repo:
        if spec.variant:opts['variant']=spec.variant
        return cls.from_pretrained(model,**opts)
    p=Path(source_for(model,model_family))
    if p.is_file():
        from huggingface_hub import snapshot_download
        patterns=['model_index.json','**/*.json','**/*.txt','**/*.model']
        if model_family==DEFAULT:patterns.append('safety_checker/model.safetensors')
        support=snapshot_download(spec.repo,local_files_only=offline,allow_patterns=patterns)
        if model_family==DEFAULT:
            from diffusers.pipelines.stable_diffusion.safety_checker import StableDiffusionSafetyChecker
            opts['safety_checker']=StableDiffusionSafetyChecker.from_pretrained(support,subfolder='safety_checker',torch_dtype=dtype,use_safetensors=True,local_files_only=True)
        opts['local_files_only']=True
        return cls.from_single_file(str(p),config=support,**opts)
    if (p/'unet'/'diffusion_pytorch_model.fp16.safetensors').is_file() and not (p/'unet'/'diffusion_pytorch_model.safetensors').is_file():opts['variant']='fp16'
    opts['local_files_only']=True
    return cls.from_pretrained(str(p),**opts)


def choose_profile(backend,profile,available,model_family=DEFAULT):
    spec=family(model_family)
    if backend=='CPU only':
        if spec.flux:raise ValueError('FLUX CPU inference is not supported in this release.')
        return 'CPU',spec.edges[0]
    if profile=='Auto':
        low,standard=(4.5,7) if model_family==DEFAULT else (8,14) if not spec.flux else (16,40)
        profile='Very low VRAM' if available<low else 'Low VRAM' if available<standard else 'Standard'
    return profile,dict(zip(('Very low VRAM','Low VRAM','Standard'),spec.edges))[profile]


def generation(src,dst,config):
    import torch
    from PIL import Image
    cfg=json.loads(Path(config).read_text(encoding='utf-8'));cpu=cfg['backend']=='CPU only'
    if not cpu and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable. Install CPU-only runtime or update your NVIDIA driver.')
    free=torch.cuda.mem_get_info()[0]/1024**3 if not cpu else 0
    model_family=cfg.get('family',DEFAULT);spec=family(model_family)
    if spec.flux and (cpu or not torch.cuda.is_bf16_supported()):raise RuntimeError('FLUX requires a BF16-capable NVIDIA GPU. Choose SD 1.5 or SDXL instead.')
    profile,edge=choose_profile(cfg['backend'],cfg['profile'],free,model_family)
    print(f'Using {profile}, {edge}px generation; final DDS size is independent.',flush=True)
    pipe=load(True,cpu,cfg.get('model',spec.repo),model_family)
    masked=bool(cfg.get('masked'));inpaint=masked and not spec.flux
    if inpaint:
        from diffusers import AutoPipelineForInpainting
        pipe=AutoPipelineForInpainting.from_pipe(pipe)
    if cpu:
        pipe.to('cpu');pipe.enable_attention_slicing()
    elif profile=='Very low VRAM':
        pipe.enable_sequential_cpu_offload()
        if not spec.flux:pipe.enable_attention_slicing()
    elif profile=='Low VRAM':pipe.enable_model_cpu_offload()
    else:pipe.to('cuda')
    if hasattr(pipe,'enable_vae_slicing'):pipe.enable_vae_slicing()
    elif hasattr(pipe.vae,'enable_slicing'):pipe.vae.enable_slicing()
    if hasattr(pipe,'enable_vae_tiling'):pipe.enable_vae_tiling()
    elif hasattr(pipe.vae,'enable_tiling'):pipe.vae.enable_tiling()
    with Image.open(src) as im:
        im=im.convert('RGB');im.thumbnail((edge,edge),Image.Resampling.LANCZOS)
        # Pad rather than stretching extreme aspect ratios or non-multiple sizes.
        w,h=im.size;align=16 if spec.flux else 8;pw=max(64,(w+align-1)//align*align);ph=max(64,(h+align-1)//align*align)
        padded=Image.new('RGB',(pw,ph));padded.paste(im,(0,0))
        if pw>w:padded.paste(im.crop((w-1,0,w,h)).resize((pw-w,h)),(w,0))
        if ph>h:padded.paste(padded.crop((0,h-1,pw,h)).resize((pw,ph-h)),(0,h))
    if inpaint:
        with Image.open(Path(src).with_name('mask.png')) as mask:
            mask=mask.convert('L').resize((w,h),Image.Resampling.BILINEAR).point(lambda x:255 if x else 0)
            padded_mask=Image.new('L',(pw,ph),0);padded_mask.paste(mask,(0,0))
    preset={'Auto':'game diffuse texture','Skin':'skin texture','Hair':'hair texture','Cloth / leather':'cloth or leather texture','Metal':'metal texture','Gore / damage':'damaged surface texture'}[cfg['preset']]
    prompt=f'UV mapped game {preset}, same exact layout, same feature positions, flat texture, {cfg["prompt"] or "improved natural surface details"}'
    strength=(.18+.52*cfg['creativity']/100) if not cfg['full'] else (.30+.55*cfg['creativity']/100)
    if masked:strength=.30+.60*cfg['creativity']/100
    steps=24 if profile in ('CPU','Very low VRAM') else 30
    def callback(_pipe,i,_t,kwargs):
        print(f'Denoising step {i+1} of approximately {int(steps*strength)}',flush=True);return kwargs
    with torch.inference_mode():
        kwargs=dict(prompt=prompt,image=padded,strength=strength,num_inference_steps=steps,guidance_scale=3.5 if spec.flux else 6.0,generator=torch.Generator(device='cpu').manual_seed(cfg['seed']),callback_on_step_end=callback)
        if inpaint:kwargs.update(mask_image=padded_mask,height=ph,width=pw)
        if spec.flux:kwargs.update(height=ph,width=pw)
        else:kwargs['negative_prompt']='portrait, perspective, shifted features, changed UV layout, text, watermark, blur'
        output=pipe(**kwargs)
    if getattr(output,"nsfw_content_detected",None) and any(output.nsfw_content_detected):raise RuntimeError("The model declined this generation; source texture unchanged.")
    result=output.images
    result[0].crop((0,0,w,h)).save(dst)
    print('Local generation complete.',flush=True)

if __name__=='__main__':
    if sys.argv[1]=='download':
        name=sys.argv[2] if len(sys.argv)>2 else DEFAULT;load(False,False,family(name).repo,name);print('Model cached successfully.',flush=True)
    elif sys.argv[1]=='prepare':
        load(False,sys.argv[3]=='CPU only',sys.argv[2],sys.argv[4] if len(sys.argv)>4 else DEFAULT);print('Local model prepared.',flush=True)
    elif sys.argv[1]=='generate':generation(*sys.argv[2:])
    else:raise SystemExit('Unknown creative worker action')
