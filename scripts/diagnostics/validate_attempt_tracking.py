"""Run and read back the nine controlled T005 attempt-tracking scenarios."""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
from pathlib import Path
from shutil import copyfile
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import traceback


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {
    1: (4, 2, 2, 0), 2: (2, 0, 0, 0), 3: (2, 0, 0, 0),
    4: (4, 2, 2, 0), 5: (4, 1, 1, 0), 6: (4, 1, 1, 0),
    7: (2, 2, 0, 0), 8: (2, 2, 1, 0), 9: (2, 0, 0, 0),
}


# Independent T005 fixture evidence, keyed by (round_id, env_id).
FIXTURE_SUCCESSES = {
    1: {(0, 1): 8, (1, 0): 8},
    4: {(0, 0): 8, (0, 1): 8},
    5: {(1, 0): 8},
    6: {(0, 0): 8},
}


def wait_for_button(app, sim, message: str, button: str) -> bool:
    """Render the scene without advancing physics while waiting for the operator."""
    import omni.ui as ui

    clicked = False

    def on_click():
        nonlocal clicked
        clicked = True

    window = ui.Window("Attempt tracking validation", width=360, height=110)
    with window.frame:
        with ui.VStack(spacing=6):
            ui.Label(message)
            ui.Button(button, height=32, clicked_fn=on_click)
    print(f"{message} Click {button} in Isaac Sim.", flush=True)
    try:
        while not clicked and window.visible and app.is_running() and not app.is_exiting():
            sim.render()
            time.sleep(1 / 30)
    finally:
        window.visible = False
    return clicked


def record(output: Path, case: int, kit_args: str, *, gui: bool = False) -> None:
    from huggingface_hub.constants import HF_HUB_OFFLINE
    from lerobot.utils.constants import HF_LEROBOT_HOME

    if not HF_HUB_OFFLINE:
        raise RuntimeError("Set HF_HUB_OFFLINE=1 for an isolated validation run")

    output.mkdir(parents=True, exist_ok=True)
    dataset_prefix = output.name

    batch = f"{dataset_prefix}-case-{case}"
    batch_path = output / batch
    target = Path(HF_LEROBOT_HOME) / "local" / batch
    if target.exists() or batch_path.exists():
        raise FileExistsError(f"Choose a fresh output directory for case {case}")

    if gui:
        os.environ["HEADLESS"] = "0"
        os.environ["LIVESTREAM"] = "0"
    sys.argv = [
        str(ROOT / "scripts/datagen/generate.py"),
        "--task", "HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0",
        "--num_envs", "2",
        "--num_demos", str(6 if case in (4, 6) else 4 if case in (1, 5) else 2),
        "--seed", "17", "--device", "cuda", "--enable_cameras",
        "--record", "--use_lerobot_recorder", "--lerobot_dataset_repo_id", f"local/{batch}",
        "--attempt-log-dir", str(batch_path),
        f"--kit_args={kit_args}",
        *([] if gui else ["--headless"]),
    ]
    spec = importlib.util.spec_from_file_location("generate", sys.argv[0])
    generate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generate)
    from simulator.utils.episode_buffers import EpisodeBuffers
    from simulator.utils.lerobot_recorder import LeRobotRecorderManager

    cls = generate.ToyBlocksCollectionStateMachine
    original_setup = cls.setup
    original_reset = cls.reset
    original_advance = cls.advance
    original_record = LeRobotRecorderManager.record_post_step
    original_save = EpisodeBuffers.save_index
    app = generate.simulation_app
    outcomes = {
        1: [[False, True], [True, False]], 2: [[False, False]], 3: [],
        4: [[True, True]], 5: [[False, False], [True, False]], 6: [[True, False]],
        7: [[True, True]], 8: [[True, True]], 9: [],
    }

    def setup(self, env):
        self.validation_env = env
        self.validation_round = -1
        original_setup(self, env)

    def reset(self):
        original_reset(self)
        self.validation_round += 1
        if gui and self.validation_round == 0:
            env = self.validation_env
            if not wait_for_button(app, env.sim, f"Case {case} is ready.", "Start validation"):
                raise RuntimeError("Validation window closed before Start validation was pressed.")

            close_environment = env.close

            def close_after_review():
                env.close = close_environment
                try:
                    if app.is_running() and not app.is_exiting():
                        wait_for_button(app, env.sim, f"Case {case} has finished.", "Close case")
                finally:
                    close_environment()

            env.close = close_after_review

    def advance(self):
        original_advance(self)
        step = self._step_count
        round_id = self.validation_round
        if (case, round_id, step) in {(3, 0, 3), (4, 1, 8)}:
            signal.raise_signal(signal.SIGINT)
        if (case, round_id, step) == (6, 1, 8):
            raise RuntimeError("T005 case 6: exception before end judgement")
        if case == 2 and step == 9:
            block = self.validation_env.scene["green_block"]
            pose = block.data.root_pose_w[:1].clone()
            pose[:, 2] = -0.25
            env_ids = generate.torch.tensor([0], device=self.validation_env.device)
            block.write_root_pose_to_sim(pose, env_ids=env_ids)
        elif step == 9:
            self._episode_done = True

    def judge(self, env):
        if case == 9:
            raise RuntimeError("T005 case 9: end judgement exception")
        return generate.torch.tensor(outcomes[case][self.validation_round], dtype=generate.torch.bool, device=env.device)

    def record_frames(self):
        if case == 8:
            self._env_steps_record[0] = 0
        original_record(self)

    def save(self, env_id):
        if case == 7 and env_id == 0:
            raise OSError("T005 case 7: exception before entering dataset writer")
        return original_save(self, env_id)

    cls.setup, cls.reset, cls.advance, cls.success_mask = setup, reset, advance, judge
    LeRobotRecorderManager.record_post_step = record_frames
    EpisodeBuffers.save_index = save
    print(f"=== T005 case {case} ===", flush=True)
    code = 0
    try:
        generate.main()
    except Exception:
        code = 1
        traceback.print_exc()
    batch_path.mkdir(exist_ok=True)
    (batch_path / "fixture-result.json").write_text(json.dumps({"case": case, "case_code": code}), encoding="utf-8")
    if code:
        # Kit's shutdown can exit the process before Python returns its failure code.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    app.close()


def record_in_subprocess(output: Path, case: int, kit_args: str, *, gui: bool) -> int:
    batch = output / f"{output.name}-case-{case}"
    if batch.exists():
        raise FileExistsError(f"Choose a fresh output directory for case {case}")
    result = subprocess.run([
        sys.executable, str(Path(__file__).resolve()), "record", str(output), "--case", str(case),
        f"--kit-args={kit_args}", "--worker", *(["--gui"] if gui else []),
    ])
    batch.mkdir(parents=True, exist_ok=True)
    (batch / "process-result.json").write_text(json.dumps({"case": case, "returncode": result.returncode}), encoding="utf-8")
    expected_code = int(case in (6, 7))
    fixture = batch / "fixture-result.json"
    if (
        result.returncode != expected_code or not fixture.is_file()
        or json.loads(fixture.read_text(encoding="utf-8"))["case_code"] != expected_code
    ):
        raise SystemExit(f"Case {case}: process returned {result.returncode}, expected {expected_code} with matching fixture evidence")
    return result.returncode


def review(output: Path, cases: list[int], dataset_home: Path | None = None) -> None:
    import numpy as np
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    sys.path.insert(0, str(ROOT / "scripts" / "analysis"))
    from summarize_attempts import summarize

    reports = []
    fixture_reports = []
    for case in cases:
        batch = output / f"{output.name}-case-{case}"
        metadata = json.loads((batch / "batch.json").read_text(encoding="utf-8"))
        dataset_root = (dataset_home / metadata["dataset_repo_id"] if dataset_home is not None
                        else Path(metadata["dataset_ref"]))
        case_code = json.loads((batch / "fixture-result.json").read_text(encoding="utf-8"))["case_code"]
        process_code = json.loads((batch / "process-result.json").read_text(encoding="utf-8"))["returncode"]
        assert case_code == process_code == int(case in (6, 7))
        with (batch / "attempts.csv").open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            rows = list(reader)
            fields = reader.fieldnames
        scenes = {row["scene_ref"]: row for row in map(json.loads, (batch / "scenes.jsonl").read_text(encoding="utf-8").splitlines())}
        confirmed = [row for row in rows if row["write_status"] == "written"]
        if confirmed:
            dataset = LeRobotDataset(metadata["dataset_repo_id"], root=dataset_root, video_backend="pyav")
            assert set(dataset.meta.video_keys) == {"observation.images.front", "observation.images.wrist"}
            for row in confirmed:
                index = int(row["saved_episode_index"])
                ep = dataset.meta.episodes[index]
                first = dataset[ep["dataset_from_index"]]
                last = dataset[ep["dataset_to_index"] - 1]
                for camera in dataset.meta.video_keys:
                    assert first[camera].ndim == last[camera].ndim == 3
                assert first["episode_index"].item() == last["episode_index"].item() == index
                assert first["frame_index"].item() == 0
                assert last["frame_index"].item() + 1 == int(row["valid_frame_count"])
                if case == 8:
                    row["included"] = "False"
                    row["inclusion_reason"] = "fixture_quality_rejected"

        for row in rows:
            scene = scenes[row["scene_ref"]]
            assert scene["reset"]["step"] == 0
            first = scene["first_frame"]
            if int(row["valid_frame_count"]):
                box = first["storage_box"]
                assert len(box["pos"]) == 3 and np.isfinite(box["pos"]).all()
                np.testing.assert_allclose(np.linalg.norm(box["rot"]), 1, atol=1e-5)
                assert len(box["rot"]) == 4
            else:
                assert first is None
                assert json.loads(row["missing_reasons"])["first_frame_step/last_frame_step"] == "no_valid_frames"
            if row["end_reason"] != "own_object_fell":
                assert not row["failure_stage"]
        if case == 1:
            assert [(r["round_id"], r["env_id"], r["saved_episode_index"]) for r in confirmed] == [
                ("0", "1", "0"), ("1", "0", "1"),
            ]
        if case == 2:
            assert [r["end_reason"] for r in rows] == ["own_object_fell", "other_environment_fell"]
            assert [r["attempt_status"] for r in rows] == ["unknown", "aborted"]
            assert rows[0]["failure_stage"] == rows[0]["last_stage"] != ""
        if case in (3, 4, 6):
            assert [(r["attempt_status"], r["sm_result"], json.loads(r["missing_reasons"])["sm_result"])
                    for r in rows[-2:]] == [("aborted", "", "not_run")] * 2
        if case == 3:
            assert [(r["valid_frame_count"], r["write_status"]) for r in rows] == [("0", "no_frames")] * 2
        if case == 5:
            assert [(r["round_id"], r["env_id"], r["saved_episode_index"]) for r in confirmed] == [("1", "0", "0")]
        if case == 7:
            assert [r["write_status"] for r in rows] == ["write_failed", "discarded"]
            assert "exception" in rows[1]["write_reason"]
        if case == 8:
            assert rows[0]["valid_frame_count"] == "0" and rows[0]["write_status"] == "no_frames"
        if case == 9:
            assert all(r["attempt_status"] == "unknown" for r in rows)

        with TemporaryDirectory(prefix="t005-") as directory:
            copy = Path(directory) / batch.name
            copy.mkdir()
            for name in ("batch.json", "scenes.jsonl", "log.md"):
                if (batch / name).is_file():
                    copyfile(batch / name, copy / name)

            for use_fixture in (False, True):
                reviewed_rows = [row.copy() for row in rows]
                success_steps = FIXTURE_SUCCESSES.get(case, {}) if use_fixture else {}
                if use_fixture and case == 2:
                    fallen, affected = reviewed_rows
                    fallen["attempt_status"] = "failed"
                    missing = json.loads(fallen["missing_reasons"])
                    missing.pop("attempt_status", None)
                    missing["first_success_step"] = "fixture_observed_no_success_before_fall"
                    fallen["missing_reasons"] = json.dumps(missing)
                    assert affected["attempt_status"] == "aborted"
                for row in reviewed_rows:
                    key = int(row["round_id"]), int(row["env_id"])
                    if key in success_steps:
                        missing = json.loads(row["missing_reasons"])
                        for field in ("attempt_status", "first_success_step"):
                            missing.pop(field, None)
                        row.update(
                            attempt_status="success", first_success_step=str(success_steps[key]),
                            included="True", inclusion_reason="fixture_timed_success_and_quality_passed",
                            missing_reasons=json.dumps(missing),
                        )

                with (copy / "attempts.csv").open("w", encoding="utf-8", newline="") as file:
                    writer = csv.DictWriter(file, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(reviewed_rows)
                report = summarize(copy, dataset_root, verify_first_frame=True)
                counts = report["counts"]
                actual = tuple(counts[key] for key in ("attempted", "judged_success", "written", "included"))
                assert actual == (*EXPECTED[case][:3], len(success_steps)) and not report["issues"], report
                assert counts["judgement_unknown"] == (2 if case == 9 else 0)
                if use_fixture and case == 2:
                    assert report["outcomes"] == {"failed": 1, "aborted": 1}
                report.update(case=case, case_code=case_code, process_returncode=process_code, reconciliation_code=0)
                report["attempts"] = [
                    {key: row[key] for key in (
                        "round_id", "env_id", "attempt_status", "end_reason", "sm_result", "first_success_step",
                        "write_status", "write_reason", "saved_episode_index", "included", "valid_frame_count",
                    )} for row in reviewed_rows
                ]
                if use_fixture:
                    fixture_reports.append(report)
                else:
                    (batch / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
                    reports.append(report)
                print(f"case {case} ({'fixture outcomes' if use_fixture else 'recorded outcomes'}): {actual}", flush=True)
    (output / "summary.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
    (output / "summary-fixture-outcomes.json").write_text(json.dumps(fixture_reports, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["record", "review"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", action="append", type=int, choices=EXPECTED)
    parser.add_argument("--kit-args", default="")
    parser.add_argument("--gui", action="store_true", help="Open Isaac Sim and wait for buttons to start and close each case")
    parser.add_argument("--dataset-home", type=Path, help="Review datasets after moving HF_LEROBOT_HOME")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    cases = args.case or list(EXPECTED)
    if args.mode == "record":
        if len(cases) != 1:
            parser.error("record requires exactly one --case; start a fresh Isaac Sim process for each case")
        if args.worker:
            record(args.output.resolve(), cases[0], args.kit_args, gui=args.gui)
        else:
            sys.exit(record_in_subprocess(args.output.resolve(), cases[0], args.kit_args, gui=args.gui))
    else:
        review(args.output.resolve(), cases, args.dataset_home)


if __name__ == "__main__":
    main()
