import importlib.util
import json
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import torch
from PIL import Image
from comfy_api.latest import Types
from comfy_extras.nodes_save_3d import SaveGaussianSplat
import folder_paths

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("idolcpp_test_extension", ROOT / "__init__.py",
                                              submodule_search_locations=[str(ROOT)])
node = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = node
spec.loader.exec_module(node)

ID = "1" * 32
PLY = (b"ply\nformat binary_little_endian 1.0\nelement vertex 1\nproperty float x\nproperty float y\n"
       b"property float z\nend_header\n" + struct.pack("<3f", 0, 0, 1))
OBJ = b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"


class TestIdolBridge(unittest.TestCase):
    def setUp(self):
        self.requests = []
        objects = self.requests
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                req = self.rfile.read(int(self.headers["Content-Length"]))
                contents = self.headers["Content-Type"]
                objects.append((self.path, contents, req))
                if self.path.endswith("/mesh"):
                    self.send_response(200)
                    data = OBJ
                elif req.find(b"\r\nbusy\r\n") >= 0:
                    self.send_response(409)
                    data = b'{"detail":"server is busy"}'
                elif req.find(b"\r\nredirect\r\n") >= 0:
                    self.send_response(307)
                    self.send_header("Location", "/not-allowed")
                    data = b"redirect"
                else:
                    self.send_response(200)
                    header = "https://invalid.test/external" if b"\r\ninsecure\r\n" in req else f"/v1/reconstructions/{ID}/metadata"
                    self.send_header("X-Idol-Metadata",header)
                    data = PLY
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(t.join, 2)
        self.addCleanup(server.shutdown)
        self.enterContext(patch.dict(os.environ, IDOL_CPP_PORT=str(server.server_port)))

    def test_actual_comfy_splat_save_and_mesh(self):
        splat, code = node.IdolCppReconstruct().run(torch.zeros(1, 8, 12, 3), "real", 42, 50, 262144)
        self.assertIsInstance(splat, Types.File3D)
        self.assertEqual((splat.format, splat.get_bytes(), code), ("ply", PLY, ID))
        path, typ, body = self.requests[0]
        self.assertEqual(path, "/v1/reconstructions")
        msg = BytesParser(policy=default).parsebytes(("Content-Type: " + typ + "\r\n\r\n").encode()+body)
        fields = {part.get_param("name",header="content-disposition"):part.get_payload(decode=True) for part in msg.iter_parts()}
        self.assertEqual({k:fields[k] for k in ("mode","seed","steps","gaussians")},
                         {"mode":b"real","seed":b"42","steps":b"50","gaussians":b"262144"})
        with Image.open(BytesIO(fields["image"])) as image:
            self.assertEqual(image.size,(12,8))
        with tempfile.TemporaryDirectory() as out, patch.object(folder_paths,"get_output_directory",return_value=out):
            SaveGaussianSplat.execute(splat, {}, 256, 256, "smoke")
            files = list(Path(out).rglob("*.ply"))
            self.assertEqual(len(files),1)
            self.assertEqual(files[0].read_bytes(),PLY)
        mesh, = node.IdolCppExtractMesh().run(code,176,1.5,.2,.05)
        self.assertEqual((mesh.format,mesh.get_bytes()),("obj",OBJ))
        self.assertEqual(self.requests[1][0],f"/v1/reconstructions/{ID}/mesh")
        self.assertEqual(json.loads(self.requests[1][2]),{"resolution":176,"sigma":1.5,"iso":.2,"min_piece":.05})

    def test_batches_and_injected_result_paths_rejected(self):
        with self.assertRaisesRegex(ValueError,"one RGB"):
            node.IdolCppReconstruct().run(torch.zeros(2,8,12,3),"real",42,50,262144)
        with self.assertRaisesRegex(ValueError,"reconstruction ID"):
            node.IdolCppExtractMesh().run("../unexpected",176,1.5,.2,.05)
        self.assertEqual(self.requests,[])

    def test_http_busy_and_redirect_are_not_silently_retried(self):
        client=sys.modules[spec.name+".idol_client"]
        for mark, error in [(b"busy","HTTP 409"),(b"redirect","HTTP 307"),(b"insecure","reconstruction ID")]:
            with self.subTest(mark=mark):
                with self.assertRaisesRegex(RuntimeError,error):
                    client.reconstruct(b"\x89PNG\r\n\x1a\n\r\n"+mark+b"\r\n","real",42,50,262144)
        self.assertEqual(len(self.requests),3)

    def test_workflow_types_and_links(self):
        data=json.loads((ROOT/"workflows"/"idol-splat.json").read_text(encoding="utf-8"))
        first, bridge, save=data["nodes"]
        self.assertEqual(bridge["outputs"][0]["type"],node.IdolCppReconstruct.RETURN_TYPES[0])
        self.assertIn(bridge["outputs"][0]["type"],save["inputs"][0]["type"].split(","))
        self.assertEqual(data["links"],[[1,first["id"],0,bridge["id"],0,"IMAGE"],[2,bridge["id"],0,save["id"],0,"FILE_3D_PLY"]])

unittest.main()
