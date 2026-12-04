# Optional AI setup — preview.83

The distributed Windows executable does not require a system Python installation, a command prompt, or separate installation scripts. The development build kit still requires Python to compile the EXE. The optional AI environments are provisioned only after explicit approval inside the editor. The editor and all conventional modding remain usable without AI.

## Sound Studio — optional voice cloning

Voice cloning is optional, installed only on request. You can build, record dialogue, playtest and publish mods without AI voice support.

Use only reference recordings you have the right to use for voice cloning, and obtain the speaker’s explicit consent or other valid authorization. Owning a recording, game or copy of a sound does not grant permission to clone a voice or redistribute the result.

Do not publish, upload, sell or share cloned voices or sounds unless you have all necessary permissions for that use and distribution, including applicable recording, performance and voice rights. Unauthorized distribution can violate copyright, personality/publicity rights, contracts or other laws and is not responsible use. Free mods and private sharing are not automatic exceptions. Clearly disclose AI-generated audio to recipients.

Generated recordings are embedded in project files and may be included in exported mods. Do not share project files or mod packages containing audio you are not authorized to distribute.

FTT does not verify ownership or consent. The author is responsible for obtaining and retaining permissions. If rights are unclear, omit the audio from anything you distribute. The app’s confirmation is not a license or legal clearance.


1. Open Sound Studio → Voice engine setup → **Install voice support**.
2. Approve downloads (allow 10 GiB free; actual transfers depend on existing packages, model cache and selected GPU). FTT checks for a compatible 64-bit Python 3.12, downloads its own private Python when none is available, selects the compatible PyTorch 2.9.1 CUDA wheel automatically using the NVIDIA driver API. No `nvidia-smi` or manual CUDA version choice is required. If no supported NVIDIA GPU/driver is detected, FTT explains why and asks whether to install much slower CPU-only support instead. Declining leaves the existing environment unchanged. A failed GPU installation never switches to CPU automatically.
3. FTT creates a fresh `tts-env-v2` environment, installs PyTorch/audio dependencies and Qwen3-TTS, checks imports and CUDA tensor allocation when selected, and downloads Qwen3-TTS-12Hz-0.6B-Base if not already cached. It locks the Torch wheel versions and verifies them after installing Qwen, then activates the managed model only after validation. Download/installation is cancellable; retry resumes cached weights where supported. A successful setup is not a full inference test.
4. Register a reference voice, select **Test voice**, then replace the character's eligible spoken lines. No voice samples are uploaded. Old voice environment preferences are ignored.

## Texture Remaster Studio / localized AI face editing

- The first creative-model preparation detects a recommended backend using the driver API if no explicit saved backend exists; the selected backend is shown in the confirmation. Detection failure is explained, not silently mapped to CPU. Users can override it. Existing saved preferences are preserved. Select the model family and click **Prepare optional AI**. All creative models share the private Python bootstrap, but their CUDA/CPU environments remain separate from the voice environment. Model-specific license and token prompts still apply (FLUX/Krea). A compatible NVIDIA device is required for FLUX.
- Real-ESRGAN uses its existing portable Vulkan executable and models; it needs no Python. The setup shows download progress. Drivers are not installed by FTT.
- Localized AI face painting reuses the prepared Creative AI runtime. Use Texture Remaster Studio to prepare the desired model.

## Repair and uninstall

Sound Studio has **Install voice support** (rebuilds the voice environment and reuses the model cache). Texture Remaster Studio offers repair actions for installed creative models and Real-ESRGAN. Creative repair rebuilds the selected runtime and clears its preparation markers; other model families on that runtime may need preparation again, but their cached weights are retained. Repairing an upscaler installs the managed portable package, without modifying externally selected files.

Open **AI setup & compatibility → Uninstall component** in Texture Remaster Studio, or **Voice engine setup → Manage optional AI / uninstall** in Sound Studio. Choose a managed voice runtime, voice cache, creative runtimes and cache, Real-ESRGAN, or private Python. Remove voice and creative environments before removing shared private Python. An in-process guard prevents removal during AI inference/setup. External models/environments, registered voice samples, project WAVs and published mods are preserved. Close/reopen a texture editor after uninstalling if it still displays cached setup state. Removing a cache means its weights must be downloaded again unless an external copy exists.

## Storage and trust

Windows root: `%LOCALAPPDATA%\NVFModTool`. Linux uses the existing per-user configuration directory. No changes to PATH, file associations, or system Python are made. All model and environment files survive EXE replacement. The portable Python package is Astral python-build-standalone CPython 3.12.16, release tag `20261201`, with the SHA-256 pinned in `ai_runtime.py` from the upstream release assets: https://github.com/astral-sh/python-build-standalone/releases/expanded_assets/20261201 . The full install-only archive is approximately 45 MB for Windows x64 (65 MB for Linux x64); additional PyTorch and model downloads may be several GiB. The package is verified before unpacking, and archive paths are constrained. FTT uses the official PyTorch wheel index, PyPI, Hugging Face and the Real-ESRGAN GitHub release. It does not bundle AI packages or weights in the EXE. Gated models require accepting their licenses.

## Verification

Targeted source tests cover mocked first-time runtime provision, checksum validation, archive path traversal rejection, cancellation, cache reuse, uninstall safety, operation conflicts, one-click voice setup, creative and Real-ESRGAN regressions, and voice generation/export fixtures. A clean Windows virtual machine without Python must still test the actual packaged EXE, download/extraction, environment creation, GPU selection and real model inference. The native build kit is not a compiled or signed EXE. No real AI model downloads or inference were performed during the automated tests here.
