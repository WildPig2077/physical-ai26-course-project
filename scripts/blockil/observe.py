"""Count actions until each environment's first termination, including the last step."""

import json
from pathlib import Path


class Observer:
    def __init__(self, start, batch):
        self.start = start
        self.batch = batch
        self.steps = None

    def before(self, env, obs, actions, done):
        # done is the latched mask *before* env.step. Already finished lanes do
        # not count another step while waiting for the other lanes in the batch.
        active = (~done[:self.batch]).long()
        self.steps = active if self.steps is None else self.steps + active

    def finish(self, done, success):
        if self.steps is None or not done[:self.batch].all().item():
            raise RuntimeError("Incomplete batch. No valid success rate.")
        with Path("steps.jsonl").open("a", encoding="utf-8") as f:
            for i, steps in enumerate(self.steps.tolist()):
                row = dict(episode=self.start + i, steps=steps, success=bool(success[i]))
                print(json.dumps(row), file=f)
