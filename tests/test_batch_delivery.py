"""批次门禁回归，只在临时目录中生成合成模型和报告。"""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import run_batch as batch


class BatchDeliveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.item = dict(item="demo", size_mm=40, relief_mm=2, mode="raise",
                         mirror=True, target_base=str(self.root), order="sample")
        self.plan = self.root / "plan.json"
        self.plan.write_text(json.dumps(dict(items=[self.item])), encoding="utf-8")
        (self.root / "manifest.json").write_text(
            json.dumps(dict(items=[self.item.copy()])), encoding="utf-8")
        self.models = self.root / "打印模型"
        self.models.mkdir()
        self.records = self.root / "_记录"
        self.records.mkdir()
        self.delivery = self.root / "_交付"
        self.delivery.mkdir()
        self.old = self.delivery / "demo_base.stl"
        self.old.write_bytes(b"previous batch")
        self.archive = self.root / "sample_STL.zip"
        self.archive.write_bytes(b"previous archive")
        self.bad_mirror = False
        self.omit = None

    def pipeline(self, item, base, args):
        report = dict(vectorize=dict(engine="potrace"), frame=dict(reason="frame_mode"),
                      mirrored=not self.bad_mirror, cutter=dict(wall_mm=1.6, edge_mm=.8,
                      height_mm=15, inner_size_mm=[40, 40]))
        (self.records / "report.json").write_text(json.dumps(report), encoding="utf-8")
        dest = self.records / "print" / "jobs" / item["item"]
        dest.mkdir(parents=True, exist_ok=True)
        box = trimesh.creation.box()
        other = box.copy()
        other.apply_translation([3, 0, 0])
        for kind, mesh in zip(batch.MODEL_KINDS, [box, other, box + other]):
            if kind != self.omit:
                mesh.export(dest / (kind + ".stl"))
        return dict(item=item["item"], ok=True, seconds=0)

    def run_batch(self, profile=None):
        argv = ["batch", "--plan", str(self.plan), "--no-petals"]
        if profile is None:
            argv.append("--skip-profile")
        with patch.object(sys, "argv", argv), patch.object(batch, "run_pipeline", self.pipeline), \
                patch.object(batch, "run_profile", return_value=profile):
            return batch.main()

    def assert_blocked(self):
        self.assertEqual(self.old.read_bytes(), b"previous batch")
        self.assertEqual(self.archive.read_bytes(), b"previous archive")
        self.assertFalse((self.delivery / "demo_cutter.stl").exists())
        self.assertTrue(any(self.root.glob("batch-failure-*.txt")))

    def test_audit_failure_preserves_previous_delivery(self):
        self.bad_mirror = True
        self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_stale_pipeline_model_cannot_supply_missing_output(self):
        self.omit = "base"
        jobs = self.records / "print" / "jobs" / "demo"
        jobs.mkdir(parents=True)
        trimesh.creation.box().export(jobs / "base.stl")
        self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_old_hardlink_safe_during_generation(self):
        jobs = self.records / "print" / "jobs" / "demo"
        jobs.mkdir(parents=True)
        os.link(self.old, jobs / "base.stl")
        self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_required_profile_does_not_fall_back_to_report(self):
        self.assertNotEqual(self.run_batch(dict(item="demo", ok=True, seconds=0)), 0)
        self.assert_blocked()

    def test_failed_profile_blocks_delivery(self):
        self.assertNotEqual(self.run_batch(dict(item="demo", ok=False, seconds=0, tail="error")), 0)
        self.assert_blocked()

    def test_missing_plate_rejects_entire_batch(self):
        self.omit = "plate"
        self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_unreadable_mesh_rejects_entire_batch(self):
        generate = self.pipeline
        def invalid(*args):
            result = generate(*args)
            path = self.records / "print" / "jobs" / "demo" / "cutter.stl"
            path.write_bytes(b"not a mesh")
            return result
        with patch.object(self, "pipeline", invalid):
            self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_unreadable_report_rejects_entire_batch(self):
        generate = self.pipeline
        def invalid(*args):
            result = generate(*args)
            (self.records / "report.json").write_text("{", encoding="utf-8")
            return result
        with patch.object(self, "pipeline", invalid):
            self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_publish_failure_restores_replaced_files(self):
        original_rename = Path.rename
        index = self.root / "INDEX.md"
        index.write_text("previous index", encoding="utf-8")
        def deny_staged_zip(path, target):
            if path.name == self.archive.name and path.parent.name.startswith(".batch-stage-"):
                raise PermissionError("simulated file lock")
            return original_rename(path, target)
        with patch.object(Path, "rename", deny_staged_zip):
            self.assertNotEqual(self.run_batch(), 0)
        self.assertEqual(index.read_text(encoding="utf-8"), "previous index")
        self.assert_blocked()

    def test_zip_io_failure_keeps_previous_delivery(self):
        with patch.object(zipfile.ZipFile, "write", side_effect=OSError("zip failed")):
            self.assertNotEqual(self.run_batch(), 0)
        self.assert_blocked()

    def test_pass_publishes_exact_set_and_independent_snapshot(self):
        (self.delivery / "stale.stl").write_bytes(b"stale")
        self.assertEqual(self.run_batch(), 0)
        names = {f"demo_{kind}.stl" for kind in batch.MODEL_KINDS}
        self.assertEqual({f.name for f in self.delivery.iterdir()}, names)
        with zipfile.ZipFile(self.archive) as zf:
            self.assertEqual(set(zf.namelist()), names)
            expected = zf.read(self.old.name)
        (self.models / self.old.name).write_bytes(b"later change")
        self.assertEqual(self.old.read_bytes(), expected)


if __name__ == "__main__":
    unittest.main()
