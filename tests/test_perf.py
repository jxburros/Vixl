"""Time budgets for the paths that used to grow with the size of the document (``pytest -m perf``).

Each budget is several times what the current code needs on a loaded CI runner, and far below what the old,
pathological code took, so a regression to it fails without the test being flaky."""

import time

import pytest

from vixl import Project

pytestmark = pytest.mark.perf


@pytest.mark.parametrize('format_,workers', [('frames', 1), ('frames', 3), ('mp4', 1), ('mp4', 3)])
def test_fading_animation_export_budget(tmp_path, monkeypatch, format_, workers):
    import shutil

    from vixl.timeline import export_timeline

    if format_ == 'mp4' and not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg is optional')
    monkeypatch.setenv('VIXL_FRAME_WORKERS', str(workers))
    p = Project(640, 360, '#162030')
    p.apply([{'type': 'shape', 'shape': 'ellipse', 'name': f'dot{i}', 'width': 80, 'height': 80,
              'x': i % 8 * 78, 'y': i // 8 * 115, 'fill': '#e98040'} for i in range(24)] +
            [{'type': 'timeline-set', 'duration': 2400, 'fps': 30, 'loop': 1},
             {'type': 'animate', 'targets': [f'dot{i}' for i in range(24)], 'property': 'opacity',
              'from': 0.2, 'to': 1, 'duration': 2400, 'easing': 'linear'}], detail='brief')
    path = tmp_path / ('fade.zip' if format_ == 'frames' else 'fade.mp4')
    elapsed, report = timed(lambda: export_timeline(p, path, format=format_))
    assert report['frames'] == 72 and report['bytes'] == path.stat().st_size
    # Includes process startup and encoder work; leave room for several exports sharing a CI runner.
    assert elapsed < (12 if workers == 1 else 20), (format_, workers, elapsed)


def timed(function):
    start = time.perf_counter()
    result = function()
    return time.perf_counter() - start, result


def test_one_move_on_4096_layers():  # #284, #300
    p = Project(4000, 4000, "white")
    ops = []
    for i in range(4096):
        x, y = (i % 64) * 60, (i // 64) * 60
        if i % 4 == 0:
            ops.append({"type": "text", "name": f"t{i}", "text": f"Label {i}", "size": 14, "x": x, "y": y,
                        "color": "black"})
        else:
            ops.append({"type": "shape", "shape": "rectangle", "name": f"s{i}", "x": x, "y": y, "width": 40,
                        "height": 40, "fill": "#336699"})
    p.apply(ops, detail="brief")
    # Before 0.23: about 9 s (now under 1 s). Every apply re-measured each text layer several times, each time
    # scanning every layer for form fields, and inspected the whole document twice.
    elapsed, result = timed(lambda: p.apply({"type": "move", "target": "s1", "x": 5, "y": 5}, detail="brief"))
    assert set(result["changes"]["layers"]) == {p.layer("s1")["id"]}
    assert elapsed < 4


def test_a_batch_of_moves_costs_no_full_layout_per_operation():  # #284
    p = Project(4000, 4000, "white")
    ops = [{"type": "shape", "shape": "rectangle", "name": f"s{i}", "x": (i % 64) * 60, "y": (i // 64) * 60,
            "width": 40, "height": 40} for i in range(1000)]
    ops += [{"type": "move", "target": f"s{i % 1000}", "x": i % 3000, "y": 7} for i in range(3000)]
    # Before 0.23: about 50 s, each move resolving all 1,000 layers (now about 1 s).
    elapsed, _ = timed(lambda: p.apply(ops, detail="brief"))
    assert elapsed < 8


def test_overlap_check_on_dense_text():  # #327
    p = Project(6000, 6000, "white")
    p.apply([{"type": "text", "name": f"t{i}", "text": f"Overlapping label {i}", "size": 20, "color": "black",
              "x": (i % 15) * 100, "y": (i // 15) * 18} for i in range(300)], detail="brief")
    # Before 0.23: about 30 s, a 6000×6000 surface for every text layer (now about 1 s).
    elapsed, report = timed(lambda: p.check(checks=["overlap"]))
    assert any(issue["check"] == "overlap" for issue in report["issues"])
    assert elapsed < 6


def test_composition_check_on_scattered_labels():
    import random

    rng = random.Random(1)
    p = Project(4000, 4000, "white")
    p.apply([{"type": "text", "name": f"t{i}", "text": "Label", "size": 14, "color": "black",
              "x": rng.randint(0, 3800), "y": rng.randint(0, 3900)} for i in range(1500)], detail="brief")
    # The first version took over 10 minutes: free rectangles split by every scattered label, and every pair of
    # labels compared for drift (now under half a second, with at most 12 findings of each kind).
    elapsed, report = timed(lambda: p.check(checks=["composition"]))
    drift = [x for x in report["issues"] if x.get("code") == "margin_drift"]
    assert len(drift) == 12 and drift[-1].get("omitted", 0) > 0
    assert elapsed < 8


def test_a_100k_character_text_flow():  # #335
    p = Project(1900, 1900, "white")
    # Before 0.23: about 5 minutes for one 100,000-character word (now about 6 s).
    elapsed, _ = timed(lambda: p.apply({"type": "text-flow", "name": "s", "text": "a" * 100000, "size": 8,
                                         "x": 0, "y": 0, "width": 1900, "height": 1900, "columns": 4},
                                        detail="brief"))
    assert len(p.state["layers"]) == 4
    assert elapsed < 40


def test_poster_design_check_budget():  # #504
    p = Project(1080, 1920, 'white')
    p.apply({'type': 'layout-apply', 'name': 'quiet-editorial', 'seed': 1,
             'title': 'One useful idea to share', 'subtitle': 'A clear explanation of the main point',
             'body': 'Supporting information for everyone. ' * 8})
    elapsed, report = timed(p.check)
    assert 'contrast' in report['checked']['checks']
    assert elapsed < 4


def test_rendering_styled_layers_on_a_large_canvas_after_a_move():
    p = Project(4000, 4000, "white")
    p.apply([{"type": "shape", "shape": "ellipse", "name": f"c{i}", "x": (i % 10) * 380 + 100,
              "y": (i // 10) * 380 + 100, "width": 120, "height": 120, "fill": "#e63"} for i in range(80)],
            detail="brief")
    p.apply({"type": "look", "look": "soft-shadow", "targets": [f"c{i}" for i in range(80)]}, detail="brief")
    p.render()
    p.apply({"type": "move", "target": "c0", "x": 140, "y": 150}, detail="brief")
    # Before this change: about 3 s, a canvas-sized tile styled again for every styled layer (now under 0.1 s: the
    # styled pixels are cached and only the moved layer's neighbourhood is composited again).
    elapsed, _ = timed(p.render)
    assert elapsed < 1


def test_full_canvas_opaque_multiply():
    from PIL import Image
    from vixl.render import composite

    bottom = Image.new('RGBA', (2048, 2048), (210, 130, 20, 255))
    top = Image.new('RGBA', bottom.size, (130, 200, 240, 255))
    elapsed, results = timed(lambda: [composite(bottom, top, 'multiply') for _ in range(4)])
    assert all(result.getpixel((0, 0))[3] == 255 for result in results)
    assert elapsed < 1.5


def test_full_canvas_dithered_linear_gradient():
    from vixl.design_render import gradient_image

    p = Project(2400, 2400, "white")
    for direction in ("vertical", "horizontal"):
        layer = {"type": "gradient", "direction": direction, "start": "#20242a", "end": "#2c3138"}
        # Dithering every pixel took about 0.1 s; a linear ramp is one row of colours and a 64 px dither period,
        # now under 10 ms.
        elapsed, image = timed(lambda: gradient_image(p, layer, (2400, 2400)))
        assert image.size == (2400, 2400)
        assert elapsed < 0.1


def test_small_edit_on_2000_layers_through_session(tmp_path, monkeypatch):  # #630
    import hashlib
    from pathlib import Path

    from vixl.interfaces import Session

    p = Project(4000, 3000)
    p.apply([{"type": "shape", "shape": "rectangle", "name": f"r{i}", "x": i % 400 * 10, "y": i // 400 * 10,
              "width": 8, "height": 8, "fill": "red"} for i in range(2000)], detail="brief")
    import io

    from PIL import Image

    noise = io.BytesIO()
    Image.effect_noise((64, 64), 60).convert("RGB").save(noise, format="PNG")
    p.import_image(data=noise.getvalue(), name="logo")
    p.save(tmp_path / "big.vixl")
    session = Session(workspace=tmp_path)
    move = [{"type": "move", "target": "r5", "x": 1, "relative": True}]
    session.apply(move, document="big.vixl", detail="brief")
    reads, hashed = [], []
    real_read, real_sha = Path.read_bytes, hashlib.sha256

    def read_bytes(self):
        reads.append(self.name)
        return real_read(self)

    def sha256(data=b"", **kwargs):
        hashed.append(len(data))
        return real_sha(data, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    monkeypatch.setattr(hashlib, "sha256", sha256)
    elapsed, _ = timed(lambda: session.apply(move, document="big.vixl", detail="brief"))
    # The save neither reads the file back to hash it nor re-hashes the unchanged image asset.
    assert "big.vixl" not in reads and not any(size > 1000 for size in hashed)
    assert elapsed < 2.5  # About 0.5 s; before #630 about 0.9 s.


def test_one_move_on_a_large_lit_scene():  # #595
    p = Project(4000, 4000, "white")
    p.apply([{"type": "shape", "shape": "ellipse", "name": f"c{i}", "x": (i % 10) * 380 + 100,
              "y": (i // 10) * 380 + 100, "width": 120, "height": 120, "fill": "#e63"} for i in range(80)],
            detail="brief")
    p.apply({"type": "lighting", "ambient": 0.9, "vignette": 0.4,
             "lights": [{"x": 2000, "y": 1500, "radius": 900, "intensity": 0.4}]}, detail="brief")
    p.render()
    from vixl.profiling import profile

    # Lighting made every render composite and light the whole 16-megapixel canvas (about 6 s); now only the moved
    # layer's neighbourhood is composited and lit again (about 0.15 s; a loaded macOS runner took 0.9 s). The
    # profile shows that for every move, which runner load cannot change; the time budget takes the best of three
    # moves, since one render on a shared runner has stalled for over 3 s.
    times = []
    for x, y in ((140, 150), (160, 170), (120, 130)):
        p.apply({"type": "move", "target": "c0", "x": x, "y": y}, detail="brief")
        with profile(isolated=True) as run:
            times.append(timed(p.render)[0])
        (rendered,) = run.renders
        assert rendered["incremental"] and rendered["changed_layers"] == 1, rendered
        assert rendered["dirty_pixels"] < 40_000, rendered  # about 300 × 300 of the 4000 × 4000 canvas
        assert run.report()["layers_drawn"] <= 1
    assert min(times) < 2.5


def test_object_check_on_many_declared_objects_over_animation_frames():  # #378
    from vixl.objects import merged

    example = merged("dog")["build"]["example"]
    p = Project(4000, 3000, "white")
    batch = []
    for i in range(24):
        dx, dy = (i % 6) * 600, (i // 6) * 600
        names = {op["name"]: f"{op['name']}-{i}" for op in example if op["type"] in ("shape", "group")}
        for op in example:
            op = {**op, **({"x": op["x"] + dx, "y": op["y"] + dy} if "x" in op else {})}
            op.update({key: names.get(op[key], op[key]) for key in ("name", "target") if key in op})
            if "targets" in op:
                op["targets"] = [names.get(ref, ref) for ref in op["targets"]]
            batch.append(op)
    p.apply(batch, detail="brief")
    p.apply([{"type": "timeline-set", "duration": 2000, "fps": 24},
             {"type": "keyframe", "target": "tail-0", "property": "rotation", "time": 0, "value": -25},
             {"type": "keyframe", "target": "tail-0", "property": "rotation", "time": 1000, "value": 10}], detail="brief")
    # 240 parts at three sampled frames: about 1.7 s. Each part is drawn once per frame onto a tile the size of its
    # object; drawn on canvas-sized tiles, as the connected check draws them, it took over 15 s.
    elapsed, report = timed(lambda: p.check(checks=["object"]))
    assert report["passed"] and "object" in report["checked"]["checks"]
    assert elapsed < 8


def test_adapting_a_poster_to_three_sizes_with_arrangements(tmp_path):  # #519
    from PIL import Image

    Image.new("RGB", (1200, 800), "#3a86ff").save(tmp_path / "photo.png")
    master = Project(1080, 1080, "#fdf6ec")
    master.apply([{"type": "add", "path": str(tmp_path / "photo.png"), "name": "photo", "x": 80, "y": 80,
                   "width": 920, "height": 520},
                  {"type": "text", "name": "headline", "text": "Tide Pool Nights", "size": 96, "x": 80, "y": 640,
                   "color": "#1d3557"},
                  {"type": "text", "name": "body", "text": "Live music by the water every Friday in June", "size": 40,
                   "x": 80, "y": 770, "color": "#1d3557"},
                  *({"type": "shape", "shape": "ellipse", "name": f"dot{i}", "width": 12, "height": 12,
                     "x": 40 + i * 25, "y": 1040, "fill": "#3a86ff"} for i in range(40))], detail="brief")
    copies = [master.clone() for _ in range(3)]
    sizes = ({"size": "story"}, {"size": "leaderboard"}, {"width": 1920, "height": 1080})
    arrangements = ["stack-vertical", "side-by-side", "hero-top", "proportional"]

    def adapt():
        return [copy.apply({"type": "adapt-layout", **size, "arrangements": arrangements}, detail="brief")
                ["adapt_layout"][0] for copy, size in zip(copies, sizes)]

    # Each size builds and checks four candidates: about 0.8 s for all three on a developer machine.
    elapsed, reports = timed(adapt)
    assert all(len(report["candidates"]) == 4 for report in reports)
    assert elapsed < 8


def test_a_new_hold_of_a_300_layer_cut_paper_scene():  # #754
    from vixl.timeline import render_at

    p = Project(960, 540, "#dfeaf2")
    names = [f"piece{i}" for i in range(299)]
    p.apply([{"type": "shape", "name": "sky", "shape": "rectangle", "width": 980, "height": 560, "x": -10, "y": -10,
              "fill": "#93cbe6", "stroke_width": 0}] +
            [{"type": "shape", "name": name, "shape": ("ellipse", "triangle", "rounded-rectangle", "rectangle")[i % 4],
              "width": 34 + i * 7 % 90, "height": 30 + i * 11 % 80, "x": i * 37 % 900, "y": i * 53 % 470,
              "fill": ("#e76f51", "#2a9d8f", "#e9c46a", "#8d6cab", "#f4a261")[i % 5]}
             for i, name in enumerate(names)], detail="brief")
    p.apply([{"type": "pattern-fill", "targets": names, "pattern": "paper", "opacity": 0.5},
             {"type": "cut-paper", "targets": ["sky", *names], "grain": 0.06, "roughness": 0.4, "thickness": 2,
              "seed": 3, "jitter": 0.35},
             {"type": "timeline-set", "duration": 2000, "fps": 12}] +
            [{"type": "keyframes", "target": name, "property": "x",
              "keys": [{"time": 0, "value": 10}, {"time": 2000, "value": 500}]} for name in names[:20]],
            detail="brief")
    assert len(p.state["layers"]) == 300  # texturing a piece adds no layer
    render_at(p, 0)
    render_at(p, 90)
    # Each new stop-motion hold drew every piece again (its jitter moved it by a fraction of a pixel, missing
    # the raster cache): about 1.5 s a frame here. Now the drawn pieces are reused and only composited at
    # their new offsets: about 0.25 s. The budget is three times that.
    elapsed = min(timed(lambda t=t: render_at(p, t))[0] for t in (170, 250, 340))
    assert elapsed < 0.8
    # Inside a hold nothing changes at all: the frame before is reused whole, with no layer drawn or composited.
    # That is asserted from the render profile, which a busy runner cannot change; the time budget takes the best
    # of three like the hold check above, since one call on a shared runner can stall for a second.
    from vixl.profiling import profile

    with profile(isolated=True) as run:
        render_at(p, 350)
    assert run.renders == [{"incremental": True, "dirty_box": [0, 0, 0, 0], "dirty_pixels": 0,
                            "canvas_pixels": 960 * 540, "changed_layers": 0}]
    assert run.report()["layers_drawn"] == 0
    assert min(timed(lambda t=t: render_at(p, t))[0] for t in (350, 360, 400)) < 0.5


LARGE_CANVAS = r'''
import hashlib, io, json, random, re, sys, time
from PIL import Image
from vixl import Project
from vixl import render as R

kind, tiled, output = sys.argv[1], sys.argv[2] == "tiled", sys.argv[3]
if not tiled:
    R.TILED_PIXELS = 10 ** 12  # the single-canvas path
rng = random.Random(7)
if kind == "shapes":
    W = H = 6000
    p = Project(W, H, "white")
    ops = [{"type": "gradient", "name": "bg", "x": 0, "y": 0, "width": W, "height": H, "direction": "radial",
            "start": "#f4efe6", "end": "#c9d6e8"}]
    for i in range(2000):
        w, h = rng.randrange(60, 260), rng.randrange(60, 260)
        ops.append({"type": "shape", "shape": ("ellipse", "rectangle", "rounded-rectangle")[i % 3], "name": f"s{i}",
                    "x": rng.randrange(0, W - w), "y": rng.randrange(0, H - h), "width": w, "height": h,
                    "fill": "#%06x" % rng.randrange(0xFFFFFF), "opacity": 0.8})
else:
    W, H = 3600, 3000
    p = Project(W, H, "white")
    ops = [{"type": "gradient", "name": f"g{i}", "x": 0, "y": 0, "width": W, "height": H, "opacity": 0.6,
            "direction": ("radial", "vertical")[i], "start": ("#fde68a", "#1e3a8a")[i], "end": ("#be123c", "#ecfeff")[i]}
           for i in range(2)]
    ops += [{"type": "blend", "target": "g0", "value": "overlay"}, {"type": "blend", "target": "g1", "value": "multiply"}]
p.apply(ops, detail="brief")
started = time.perf_counter()
data = p.export() if output == "export" else p.render().tobytes()
elapsed = time.perf_counter() - started
# The high-water mark of this process's own memory: ru_maxrss would start from the parent's at the fork.
peak = int(re.search(r"VmHWM:\s+(\d+) kB", open("/proc/self/status").read()).group(1))
Image.MAX_IMAGE_PIXELS = None
pixels = Image.open(io.BytesIO(data)).convert("RGBA").tobytes() if output == "export" else data
print(json.dumps({"seconds": elapsed, "peak_kib": peak, "pixels": hashlib.sha256(pixels).hexdigest()}))
'''


def large_canvas(kind, path, output):
    """Seconds, peak resident memory (KiB) and a digest of the pixels of one large render or export, measured in
    its own process (Pillow's image memory is outside ``tracemalloc``; the peak RSS of a fresh process is not)."""
    import json
    import subprocess
    import sys

    result = subprocess.run([sys.executable, "-c", LARGE_CANVAS, kind, path, output], capture_output=True, text=True,
                            timeout=600)
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


linux_only = pytest.mark.skipif(not __import__("sys").platform.startswith("linux"),
                                reason="peak RSS is read as Linux reports it")


@linux_only
def test_a_print_canvas_of_2000_shapes_exports_in_bounded_memory():  # #588
    # 6000 x 6000 with 2,000 shapes at 80% opacity. One canvas: the canvas, its snapshot for the next edit and the
    # RGB copy for the encoder, 396 MB on top of the layer cache. Streamed: a few 4 MB strips in flight.
    single = large_canvas("shapes", "single", "export")
    tiled = large_canvas("shapes", "tiled", "export")
    assert tiled["pixels"] == single["pixels"]
    assert tiled["peak_kib"] <= 0.7 * single["peak_kib"], (tiled, single)
    assert tiled["seconds"] < 90, tiled


@linux_only
def test_large_blended_layers_render_in_tiles_without_canvas_sized_working_memory():  # #588
    # Two full-canvas gradients blended over a 3600 x 3000 canvas. The blend equation works in float: on one canvas
    # that is several float copies of the whole canvas per layer; a tile holds them for 1024 x 1024 pixels.
    single = large_canvas("blends", "single", "render")
    tiled = large_canvas("blends", "tiled", "render")
    assert tiled["pixels"] == single["pixels"]
    assert tiled["peak_kib"] <= 0.6 * single["peak_kib"], (tiled, single)
    assert tiled["seconds"] < max(30, 2 * single["seconds"]), (tiled, single)


def test_labels_that_differ_by_a_few_characters_reuse_their_glyphs(monkeypatch):  # #584
    from vixl import glyph_cache, vector_raster
    from vixl import render as R

    p = Project(3000, 2000, "white")
    p.apply([{"type": "text", "name": f"t{i}", "text": f"Label {i}", "size": 14, "x": (i % 20) * 145 + 10,
              "y": (i // 20) * 70 + 10, "color": "black"} for i in range(500)], detail="brief")

    def cold(switch):
        monkeypatch.setenv("VIXL_GLYPH_CACHE", switch)
        best, pixels = None, None
        for _ in range(3):
            p._cache = None
            vector_raster.CACHE.clear()
            vector_raster.CACHE.bytes = 0
            glyph_cache.CACHE.reset()
            elapsed, image = timed(lambda: R.render(p))
            best, pixels = min(best or elapsed, elapsed), image.tobytes()
        return best, pixels

    cold("on")  # fonts and shaping, which both paths share
    whole, expected = cold("off")
    cached, pixels = cold("on")
    assert pixels == expected
    # One rasteriser call per label (about 0.4 ms each) was over half of this render: about 390 ms as whole-layer
    # SVGs, about 120 ms with 64 calls for the 35 glyphs-at-a-place the labels share.
    assert cached < 0.7 * whole, (cached, whole)
