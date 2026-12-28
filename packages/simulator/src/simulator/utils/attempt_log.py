"""Dataset-external records for a single T004 recording batch."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path


class AttemptLog:
    """Track one active round, retaining completed records by their original keys."""

    def __init__(self, directory: Path, batch: dict):
        self.directory = directory.resolve()
        self.run_id = self.directory.name
        if not self.run_id or "\\" in self.run_id:
            raise ValueError("The attempt log directory must end in a valid run_id")
        self.directory.mkdir(parents=True, exist_ok=True)
        # Exclusive creation prevents two writers from using the same run_id.
        if any((self.directory / name).exists() for name in ("attempts.csv", "scenes.jsonl")):
            raise FileExistsError(f"Attempt records already exist: {self.directory}")
        self.batch = {"schema": "attempt-record/v1", "run_id": self.run_id, **batch, "started_round_count": 0}
        with (self.directory / "batch.json").open("x", encoding="utf-8") as file:
            json.dump(self.batch, file, indent=2)
        self.dataset_ref = batch["dataset_ref"]
        self.round_id = -1
        self.env_count = 0
        self.records: dict[tuple[int, int], dict] = {}
        self.scenes: dict[tuple[int, int], dict] = {}
        self.indices: set[int] = set()

    def start_round(self, reset_scenes: list[dict]) -> None:
        if any(r["end_step"] is None or r["write_status"] == "pending" for r in self.current()):
            raise ValueError("The previous attempt round has unfinished records")
        self.round_id += 1
        self.env_count = len(reset_scenes)
        for env_id, scene in enumerate(reset_scenes):
            key = self.round_id, env_id
            identity = {"run_id": self.run_id, "round_id": self.round_id, "env_id": env_id}
            scene_ref = f"{self.round_id}:{env_id}"
            self.scenes[key] = {**identity, "scene_ref": scene_ref, "reset": scene, "first_frame": None}
            self.records[key] = {
                **identity,
                "manifest_ref": "log.md" if (self.directory / "log.md").is_file() else "batch.json",
                "case_id": None,
                "repeat_id": None,
                "group_id": None,
                "scene_ref": scene_ref,
                "attempt_status": "running",
                "end_reason": None,
                "last_stage": None,
                "failure_stage": None,
                "sm_result": None,
                "sm_result_step": None,
                "sm_result_source": self.batch.get(
                    "end_judgement_source", "ToyBlocksCollectionStateMachine.success_mask"
                ),
                "write_status": "pending",
                "write_reason": None,
                "dataset_ref": self.dataset_ref,
                "saved_episode_index": None,
                "public_geometry": None,
                "release_stable": None,
                "object_results_ref": None,
                "trace_ref": None,
                "video_refs": None,
                "failure_review_ref": None,
                "train_dataset_ref": None,
                "train_episode_index": None,
                "included": None,
                "inclusion_reason": "awaiting_export",
                "start_step": 0,
                "first_success_step": None,
                "end_step": None,
                "valid_frame_count": 0,
                "first_frame_step": None,
                "last_frame_step": None,
                "missing_reasons": {
                    "case_id/repeat_id/group_id": "randomized_recording",
                    "first_success_step": "not_measured_by_attempt_tracking",
                    "public_geometry/release_stable/object_results_ref": "no_separate_review",
                    "trace_ref/video_refs/failure_review_ref": "no_separate_evidence_recorded",
                    "train_dataset_ref/train_episode_index": "training_version_not_assigned",
                    "sm_result": "not_run",
                },
            }
        self.batch["started_round_count"] = self.round_id + 1
        temporary = self.directory / "batch.json.tmp"
        temporary.write_text(json.dumps(self.batch, indent=2), encoding="utf-8")
        temporary.replace(self.directory / "batch.json")
        self.checkpoint()

    def current(self):
        return [self.records[self.round_id, env_id] for env_id in range(self.env_count)]

    def frame(self, env_id: int, step: int, first_scene: dict | None = None) -> None:
        key = self.round_id, env_id
        record = self.records[key]
        if first_scene is not None:
            record["first_frame_step"] = step
            self.scenes[key]["first_frame"] = first_scene
        record["valid_frame_count"] += 1
        record["last_frame_step"] = step

    def finish(
        self,
        env_id: int,
        step: int,
        *,
        status: str,
        reason: str,
        stage: int | None = None,
        failure_stage: int | None = None,
        first_success_step: int | None = None,
        result: bool | None = None,
        judgement_error: str | None = None,
        public_geometry: bool | None = None,
    ) -> None:
        record = self.records[self.round_id, env_id]
        if record["end_step"] is not None:
            raise ValueError(f"Attempt already ended: {self.run_id}/{self.round_id}/{env_id}")
        if first_success_step is not None and (
            type(first_success_step) is not int or not record["start_step"] <= first_success_step <= step
        ):
            raise ValueError("First success must fall within the attempt")
        if status == "success" and not self._has_timely_success(record["start_step"], first_success_step):
            raise ValueError("A successful attempt requires first success within 60 seconds")
        record.update(
            attempt_status=status,
            first_success_step=first_success_step,
            end_reason=reason,
            last_stage=stage,
            failure_stage=failure_stage,
            end_step=step,
            sm_result=result,
            sm_result_step=step if result is not None or judgement_error else None,
            public_geometry=public_geometry,
        )
        missing = record["missing_reasons"]
        if result is not None:
            missing.pop("sm_result", None)
        elif judgement_error:
            missing["sm_result"] = f"judgement_error: {judgement_error}"
        if first_success_step is not None:
            missing.pop("first_success_step", None)
        if public_geometry is not None:
            missing.pop("public_geometry/release_stable/object_results_ref", None)
            missing["release_stable/object_results_ref"] = "no_separate_review"
            if first_success_step is None:
                missing["first_success_step"] = "not_reached"
        if status == "unknown":
            missing["attempt_status"] = "first_success_not_measured"
        if stage is None:
            missing["last_stage"] = "not_observed"
        if failure_stage is None:
            missing["failure_stage"] = "not_observed"
        if record["valid_frame_count"] == 0:
            missing["first_frame_step/last_frame_step"] = "no_valid_frames"

    def finish_round(
        self,
        step: int,
        results: list[bool] | None,
        fallen_envs: set[int],
        stage: int | None = None,
        judgement_error: str | None = None,
        first_success_steps: list[int | None] | None = None,
    ) -> None:
        if first_success_steps is not None and len(first_success_steps) != self.env_count:
            raise ValueError("First success steps must match the number of environments")
        for env_id in range(self.env_count):
            result = None if results is None else results[env_id]
            if env_id in fallen_envs:
                reason, status = "own_object_fell", "unknown"
            elif fallen_envs:
                reason, status = "other_environment_fell", "aborted"
            else:
                # A final mask cannot establish whether the task reached the goal in time.
                reason, status = "completed", "unknown"
            first_success = first_success_steps[env_id] if first_success_steps is not None else None
            if self._has_timely_success(0, first_success):
                status = "success"
            elif first_success_steps is not None and status != "aborted" and judgement_error is None:
                status = "failed"
            self.finish(
                env_id,
                step,
                status=status,
                reason=reason,
                stage=stage,
                failure_stage=stage if env_id in fallen_envs else None,
                first_success_step=first_success,
                result=result,
                judgement_error=judgement_error,
                public_geometry=result if first_success_steps is not None else None,
            )
        self.checkpoint()

    def export(self, env_id: int, status: str, reason: str, index: int | None = None) -> None:
        record = self.records[self.round_id, env_id]
        if record["write_status"] != "pending":
            raise ValueError(f"Attempt already has an export result: {self.run_id}/{self.round_id}/{env_id}")
        if (status == "written") != (index is not None):
            raise ValueError("Only a confirmed write may have a saved episode index")
        if index is not None:
            if index < 0 or index in self.indices:
                raise ValueError(f"Invalid or duplicate saved episode index: {index}")
            self.indices.add(index)
        record.update(write_status=status, write_reason=reason, saved_episode_index=index)
        if status in {"written", "unconfirmed"}:
            record["inclusion_reason"] = "awaiting_quality_review" if status == "written" else "awaiting_readback"
        else:
            record.update(included=False, inclusion_reason=reason)
        self.checkpoint()

    def _has_timely_success(self, start_step: int, first_success_step: int | None) -> bool:
        step_dt = self.batch.get("step_dt_s")
        return (
            type(step_dt) in (int, float) and math.isfinite(step_dt) and step_dt > 0
            and first_success_step is not None and 0 <= (first_success_step - start_step) * step_dt <= 60
        )

    def set_inclusion(self, round_id: int, env_id: int, included: bool, reason: str) -> None:
        record = self.records[round_id, env_id]
        if not reason.strip():
            raise ValueError("An inclusion decision requires a reason")
        if included and reason.strip().startswith("awaiting_"):
            raise ValueError("Adoption requires a completed quality review, not an awaiting state")
        first_success = record["first_success_step"]
        end_step = record["end_step"]
        measured_success = record["attempt_status"] == "success" and self._has_timely_success(
            record["start_step"], first_success
        )
        # A terminal geometry check proves the deadline without identifying the first success step.
        bounded_success = (
            first_success is None
            and record["attempt_status"] in {"success", "unknown"}
            and record["end_reason"] == "completed"
            and record["sm_result_source"] == "ToyBlocksCollectionStateMachine.success_mask"
            and record["sm_result_step"] == end_step
            and record["public_geometry"] is not False
            and self._has_timely_success(record["start_step"], end_step)
        )
        if included and (
            record["write_status"] != "written"
            or not (measured_success or bounded_success)
            or record["sm_result"] is not True
            or record["valid_frame_count"] <= 0
        ):
            raise ValueError("Only a confirmed successful demonstration can be adopted")
        record.update(included=included, inclusion_reason=reason)
        self.checkpoint()

    def abort_unfinished_round(
        self, step: int, reason: str, stage: int | None = None,
        first_success_steps: list[int | None] | None = None,
    ) -> None:
        for record in self.current():
            env_id = record["env_id"]
            if record["end_step"] is None:
                last_step = max(step, record["last_frame_step"] or 0)
                first_success = first_success_steps[env_id] if first_success_steps is not None else None
                status = "success" if self._has_timely_success(record["start_step"], first_success) else "aborted"
                self.finish(
                    env_id, last_step, status=status, reason=reason, stage=stage, first_success_step=first_success,
                )
            if record["write_status"] == "pending":
                status = "discarded" if record["valid_frame_count"] else "no_frames"
                self.export(env_id, status, reason)

    def finalize_failed(self, reason: str) -> None:
        # LeRobot closes its Parquet footers at finalize. This batch's saves
        # need independent readback if that close failed.
        for record in self.records.values():
            if record["write_status"] == "written":
                record.update(
                    write_status="unconfirmed",
                    write_reason=f"finalize_failed: {reason}; writer returned index {record['saved_episode_index']}",
                    saved_episode_index=None,
                    included=None,
                    inclusion_reason="awaiting_readback",
                )
        self.checkpoint()

    def checkpoint(self) -> None:
        """Publish complete files so a read never sees a partially written CSV."""
        if not self.records:
            return
        scenes = self.directory / "scenes.jsonl.tmp"
        with scenes.open("w", encoding="utf-8") as file:
            for record in self.scenes.values():
                file.write(json.dumps(record) + "\n")
        scenes.replace(self.directory / "scenes.jsonl")

        attempts = self.directory / "attempts.csv.tmp"
        with attempts.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(next(iter(self.records.values()))))
            writer.writeheader()
            for record in self.records.values():
                writer.writerow({**record, "missing_reasons": json.dumps(record["missing_reasons"])})
        attempts.replace(self.directory / "attempts.csv")
