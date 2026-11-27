"""ComfyUI nodes for the local idol.cpp reconstruction runtime."""
from io import BytesIO
from comfy_api.latest import Types
from PIL import Image

from .idol_client import reconstruct, extract_mesh


class IdolCppReconstruct:
    CATEGORY = "3d/idol.cpp"
    FUNCTION = "run"
    RETURN_TYPES = ("FILE_3D_PLY", "STRING")
    RETURN_NAMES = ("splat", "reconstruction_id")
    DESCRIPTION = "Reconstruct an image as a Gaussian splat through your local idol.cpp GGUF server."

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "mode": (["real", "synthetic"], {"default": "real"}),
            "seed": ("INT", {"default": 42, "min": 0, "max": 2**32 - 1}),
            "steps": ("INT", {"default": 50, "min": 1, "max": 200}),
            "gaussians": ("INT", {"default": 262144, "min": 1, "max": 262144}),
        }}

    def run(self, image, mode, seed, steps, gaussians):
        if image.ndim != 4 or image.shape[0] != 1 or image.shape[-1] not in (3, 4):
            raise ValueError("Idol.cpp expects one RGB or RGBA image. Select an image from the batch first.")
        pixels = image[0].detach().clamp(0, 1).mul(255).round().byte().cpu().numpy()
        with BytesIO() as image_file:
            Image.fromarray(pixels).convert("RGB").save(image_file, format="PNG")
            ply, result_id = reconstruct(image_file.getvalue(), mode, seed, steps, gaussians)
        return Types.File3D(BytesIO(ply), file_format="ply"), result_id


class IdolCppExtractMesh:
    CATEGORY = "3d/idol.cpp"
    FUNCTION = "run"
    RETURN_TYPES = ("FILE_3D_OBJ",)
    RETURN_NAMES = ("mesh",)
    DESCRIPTION = "Extract an untextured triangle mesh from the local Idol reconstruction."

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "reconstruction_id": ("STRING", {"forceInput": True}),
            "resolution": ("INT", {"default": 176, "min": 32, "max": 256}),
            "sigma": ("FLOAT", {"default": 1.5, "min": 0.01, "max": 8.0, "step": 0.01}),
            "iso": ("FLOAT", {"default": 0.2, "min": 0.01, "max": 1.0, "step": 0.01}),
            "min_piece": ("FLOAT", {"default": 0.05, "min": 0.0, "max": 1.0, "step": 0.01}),
        }}

    def run(self, reconstruction_id, resolution, sigma, iso, min_piece):
        obj = extract_mesh(reconstruction_id, resolution=resolution, sigma=sigma, iso=iso, min_piece=min_piece)
        return (Types.File3D(BytesIO(obj), file_format="obj"),)


NODE_CLASS_MAPPINGS = {"IdolCppReconstruct": IdolCppReconstruct, "IdolCppExtractMesh": IdolCppExtractMesh}
NODE_DISPLAY_NAME_MAPPINGS = {"IdolCppReconstruct": "Idol.cpp Reconstruct", "IdolCppExtractMesh": "Idol.cpp Extract Mesh"}
