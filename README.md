# Idol.cpp Bridge for ComfyUI

Run your exact [Idol GGUF](https://huggingface.co/TimeLordRaps/Idol-GGUF) in [idol.cpp](https://github.com/TimeLordRaps/idol.cpp) and use the result directly in ComfyUI. This is a local client, not a ComfyUI-GGUF loader or an alternate implementation of Idol. It bundles no model weights or runtime binaries.

## Install and run

1. Use ComfyUI 0.42.0 or newer. Put this repository folder under the active ComfyUI installation's `custom_nodes` directory and restart ComfyUI. No additional Python packages are needed beyond ComfyUI.
2. Build and configure idol.cpp using its README, including access to the separate DINOv3 and FLUX.2 autoencoder weights. From that repository, run:

   ```sh
   python tools/idol_server.py --host 127.0.0.1 --repo TimeLordRaps/Idol-GGUF --file Idol-Q8_0.gguf
   ```

   The default API is on port 8127. If you change the server port, set `IDOL_CPP_PORT` in the ComfyUI process environment before starting ComfyUI. Both processes must share the same host/network namespace. This node sends images to IPv4 loopback only.
3. Import `workflows/idol-splat.json`, pick a local image in **Load Image**, and queue. Or connect `Load Image → Idol.cpp Reconstruct → Preview Splat` or `Save Splat` yourself. Use **real** mode for photos and try **synthetic** for generated inputs. One image per call; select an item of a batch first.
4. Optional: wire **reconstruction_id** to **Idol.cpp Extract Mesh**, then connect the result to a compatible OBJ preview or save node. The Idol server must have its mesh executable configured. The OBJ is untextured.

You can replace **Load Image** with the decoded image from an image-generation graph. If both models cannot stay resident on the same GPU, render/save first, free the image generator, then run Idol separately. The node doesn't unload or restart other applications.

## Registry release

Manual installs have no registration requirement. For a searchable release in current ComfyUI Manager:

1. Create or select your publisher in the [Comfy Registry](https://registry.comfy.org/), and check the unique package ID `idol-cpp-bridge`.
2. Fill `PublisherId` in `pyproject.toml` using that publisher's exact ID. Confirm that the Repository URL matches the published GitHub repository.
3. Publish the version with `comfy node publish` once signed in with a Registry publishing token, or configure the official publishing action using the `REGISTRY_ACCESS_TOKEN` GitHub Actions secret. Do not commit the token.

[Registry metadata](https://docs.comfy.org/registry/specifications) · [Publish a custom node](https://docs.comfy.org/registry/publishing)

Tests use a loopback mock for idol.cpp and real ComfyUI File3D types. They do not qualify reconstruction quality or shared-GPU memory use. License: Apache-2.0; runtime and model assets retain their own terms.

[![Sponsor TimeLordRaps](https://img.shields.io/badge/Sponsor-TimeLordRaps-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/TimeLordRaps)
