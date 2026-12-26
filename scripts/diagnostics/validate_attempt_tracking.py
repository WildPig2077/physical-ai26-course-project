"""Run and read back the nine controlled T005 attempt-tracking scenarios."""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import time
import traceback


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {
    1: (4, 2, 2, 2), 2: (2, 0, 0, 0), 3: (2, 0, 0, 0),
    4: (4, 2, 2, 2), 5: (4, 1, 1, 1), 6: (4, 1, 1, 1),
    7: (2, 2, 0, 0), 8: (2, 2, 1, 0), 9: (2, 0, 0, 0),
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


def record(output: Path, cases: list[int], kit_args: str, *, gui: bool = False) -> int:
    from huggingface_hub.constants import HF_HUB_OFFLINE
    from lerobot.utils.constants import HF_LEROBOT_HOME

    if not HF_HUB_OFFLINE:
        raise RuntimeError("Set HF_HUB_OFFLINE=1 for an isolated validation run")

    output.mkdir(parents=True, exist_ok=True)
    dataset_prefix = output.name

    def arguments(case):
        batch = f"{dataset_prefix}-case-{case}"
        return [
            str(ROOT / "scripts/datagen/generate.py"),
            "--task", "HCIS-ToyBlocksCollection-BridgeCompound-SingleArm-v0",
            "--num_envs", "2",
            "--num_demos", str(6 if case in (4, 6) else 4 if case in (1, 5) else 2),
            "--seed", "17", "--device", "cuda", "--enable_cameras",
            "--record", "--use_lerobot_recorder", "--lerobot_dataset_repo_id", f"local/{batch}",
            "--attempt-log-dir", str(output / batch),
            f"--kit_args={kit_args}",
            *([] if gui else ["--headless"]),
        ]

    for case in cases:
        target = Path(HF_LEROBOT_HOME) / "local" / f"{dataset_prefix}-case-{case}"
        if target.exists() or (output / f"{dataset_prefix}-case-{case}").exists():
            raise FileExistsError(f"Choose a fresh output directory for case {case}")

    if gui:
        os.environ["HEADLESS"] = "0"
        os.environ["LIVESTREAM"] = "0"
    sys.argv = arguments(cases[0])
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
    generate.simulation_app = type("ValidationApp", (), {
        "is_running": staticmethod(app.is_running),
        "is_exiting": staticmethod(app.is_exiting),
        "close": staticmethod(lambda: None),
    })()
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
    try:
        for case in cases:
            print(f"=== T005 case {case} ===", flush=True)
            sys.argv = arguments(case)
            generate.args_cli = generate.parser.parse_args()
            code = 0
            try:
                generate.main()
            except Exception:
                code = 1
                traceback.print_exc()
            batch_path = output / f"{dataset_prefix}-case-{case}"
            batch_path.mkdir(exist_ok=True)
            (batch_path / "fixture-result.json").write_text(json.dumps({"case": case, "exit_code": code}), encoding="utf-8")
    finally:
        app.close()
    return code


def review(output: Path, cases: list[int], dataset_home: Path | None = None) -> None:
    import numpy as np
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    sys.path.insert(0, str(ROOT / "scripts" / "analysis"))
    from summarize_attempts import summarize

    reports = []
    for case in cases:
        batch = output / f"{output.name}-case-{case}"
        metadata = json.loads((batch / "batch.json").read_text(encoding="utf-8"))
        dataset_root = (dataset_home / metadata["dataset_repo_id"] if dataset_home is not None
                        else Path(metadata["dataset_ref"]))
        assert json.loads((batch / "fixture-result.json").read_text())["exit_code"] == int(case in (6, 7))
        with (batch / "attempts.csv").open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            rows = list(reader)
            fields = reader.fieldnames
        scenes = {row["scene_ref"]: row for row in map(json.loads, (batch / "scenes.jsonl").read_text().splitlines())}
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
                scene = scenes[row["scene_ref"]]["first_frame"]
                for name, pose in scene["objects"].items():
                    np.testing.assert_allclose(first[f"object_position.{name}"], pose["pos"], atol=1e-6)
                row["included"] = str(case != 8)
                row["inclusion_reason"] = "fixture_quality_rejected" if case == 8 else "fixture_readback_passed"

        assert all(scenes[row["scene_ref"]]["reset"]["step"] == 0 for row in rows)
        if case == 1:
            assert [(r["round_id"], r["env_id"], r["saved_episode_index"]) for r in confirmed] == [
                ("0", "1", "0"), ("1", "0", "1"),
            ]
        if case == 2:
            assert [r["end_reason"] for r in rows] == ["own_object_fell", "other_environment_fell"]
            assert [r["attempt_status"] for r in rows] == ["failed", "aborted"]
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

        temporary = batch / "attempts.review.csv"
        with temporary.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(batch / "attempts.csv")
        report = summarize(batch, dataset_root)
        counts = report["counts"]
        actual = tuple(counts[key] for key in ("attempted", "judged_success", "written", "included"))
        assert actual == EXPECTED[case] and not report["issues"], report
        assert counts["judgement_unknown"] == (2 if case == 9 else 0)
        report["case"] = case
        report["attempts"] = [
            {key: row[key] for key in (
                "round_id", "env_id", "attempt_status", "end_reason", "sm_result",
                "write_status", "write_reason", "saved_episode_index", "included", "valid_frame_count",
            )} for row in rows
        ]
        (batch / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        reports.append(report)
        print(f"case {case}: {actual}", flush=True)
    (output / "summary.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["record", "review"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", action="append", type=int, choices=EXPECTED)
    parser.add_argument("--kit-args", default="")
    parser.add_argument("--gui", action="store_true", help="Open Isaac Sim and wait for buttons to start and close each case")
    parser.add_argument("--dataset-home", type=Path, help="Review datasets after moving HF_LEROBOT_HOME")
    args = parser.parse_args()
    cases = args.case or list(EXPECTED)
    if args.mode == "record":
        if len(cases) != 1:
            parser.error("record requires exactly one --case; start a fresh Isaac Sim process for each case")
        sys.exit(record(args.output.resolve(), cases, args.kit_args, gui=args.gui))
    else:
        review(args.output.resolve(), cases, args.dataset_home)


if __name__ == "__main__":
    main()
