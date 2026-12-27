"""Per-attempt T040 teacher clock. The recording end mask never supplies a tick."""

import math


class AttemptClock:
    """Create one clock per environment at reset (step 0).

    Feed the simultaneous three-block predicate after every control step, including
    steps skipped by the recorder. Use None for an unobserved predicate. The result
    uses T039's score format, independent of the T004 export and quality decisions.
    """

    def __init__(self, step_dt_s: float):
        if type(step_dt_s) not in (int, float) or not math.isfinite(step_dt_s) or step_dt_s <= 0:
            raise ValueError("Expected a positive finite control period")
        self.dt = step_dt_s
        self.last = 0
        self._gap = False
        self._hit = None
        self._finished = False

    def _in_time(self, step):
        seconds = step * self.dt
        return seconds <= 60 or math.isclose(seconds, 60, rel_tol=1e-12)

    def observe(self, step: int, success: bool | None):
        """Consume one post-step, pre-reset observation for this environment."""
        if self._finished or type(step) is not int or step <= self.last:
            raise ValueError("Expected increasing control steps in the current attempt")
        if success is not None and type(success) is not bool:
            raise ValueError("Expected a boolean or missing observation")
        if self._hit is None:
            if step > self.last + 1 and self._in_time(self.last + 1):
                self._gap = True
            if self._in_time(step):
                if success is None:
                    self._gap = True
                elif success:
                    self._hit = step
        self.last = step

    def finish(self, end_step: int, interrupted: bool = False) -> dict:
        """Mark interruptions explicitly, e.g. manual stop or a different environment falling."""
        if self._finished or type(end_step) is not int or end_step < self.last:
            raise ValueError("Expected one end step at or after the last observation")
        self._finished = True
        gap = self._gap or (self._hit is None and end_step > self.last and self._in_time(self.last + 1))
        missing = {}
        if self._hit is not None:
            status = "succeeded"
            if gap:
                missing["first_success_step"] = "incomplete observations before confirmed success"
        elif (
            interrupted
            and end_step * self.dt < 60
            and not math.isclose(end_step * self.dt, 60, rel_tol=1e-12)
        ):
            status = "aborted"
        elif gap or end_step == 0:
            status = "unknown"
            missing["attempt_status"] = "incomplete goal observations"
        else:
            status = "failed"
        return {
            "start_step": 0,
            "step_dt_s": self.dt,
            "first_success_step": None if gap else self._hit,
            "end_step": end_step,
            "attempt_status": status,
            "missing_reasons": missing,
        }
