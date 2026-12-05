"""Agent Gym pipe runtime frozen for the checkpoint-recovery task."""
from dataclasses import asdict, dataclass
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import sys
import tempfile
import time

BASELINE = "radius-hill-climb-v1"


class RunLockedError(RuntimeError):
    """Another writer or an interrupted writer owns the run directory."""


@contextmanager
def run_writer(run_dir):
    directory = Path(run_dir)
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / ".run.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as error:
        raise RunLockedError(
            f"Run is locked: {lock}. Stop any active writer; if it has exited, "
            "inspect the checkpoint and remove this lock manually before retrying."
        ) from error
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "created_unix": time.time()}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        yield
    finally:
        lock.unlink()

@dataclass(frozen=True)
class PipeTask:
    length_m: float = 1.0
    viscosity_pa_s: float = 0.001
    density_kg_m3: float = 1000.0
    flow_m3_s: float = 1e-6
    target_drop_pa: float = 4.0
    min_radius_m: float = 0.003
    max_radius_m: float = 0.02
    initial_radius_m: float = 0.012

    def __post_init__(self):
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) or v <= 0 for v in asdict(self).values()):
            raise ValueError("Task values must be finite and positive")
        if not self.min_radius_m <= self.initial_radius_m <= self.max_radius_m:
            raise ValueError("Initial radius must be within bounds")

    def evaluate(self, radius):
        if (isinstance(radius, bool) or not isinstance(radius, (int, float))
                or not math.isfinite(radius)
                or not self.min_radius_m <= radius <= self.max_radius_m):
            return {"valid": False, "reason": "radius outside finite bounds", "reward": -1.0}
        try:
            drop = 8 * self.viscosity_pa_s * self.length_m * self.flow_m3_s / (math.pi * radius**4)
            reynolds = 2 * self.density_kg_m3 * self.flow_m3_s / (math.pi * self.viscosity_pa_s * radius)
            ratio = drop / self.target_drop_pa
        except (OverflowError, ZeroDivisionError):
            return {"valid": False, "reason": "outside finite numerical range", "reward": -1.0}
        if not all(math.isfinite(v) and v > 0 for v in (drop, reynolds, ratio)):
            return {"valid": False, "reason": "outside finite numerical range", "reward": -1.0}
        if reynolds >= 2000:
            return {"valid": False, "reason": "outside conservative laminar regime", "reward": -1.0}
        error = abs(math.log(ratio))
        return {"valid": True, "pressure_drop_pa": drop, "reynolds": reynolds,
                "log_error": error, "reward": 1 / (1 + error)}

def task_hash(task):
    return hashlib.sha256(json.dumps(asdict(task), sort_keys=True).encode()).hexdigest()

def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".checkpoint-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        # Windows sync/indexing software can briefly lock the destination.
        for attempt in range(7):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 6:
                    raise
                time.sleep(0.02 * 2**attempt)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

class PipeEnv:
    """Small reset/step contract. Not a Gymnasium subclass."""
    def __init__(self, task=None, budget=40):
        if type(budget) is not int or budget < 1:
            raise ValueError("Budget must be a positive integer")
        self.task = task or PipeTask()
        self.budget = budget
        self.reset()

    def reset(self):
        self.steps = 0
        self.radius = self.task.initial_radius_m
        self.metrics = self.task.evaluate(self.radius)
        return self.observe()

    def observe(self):
        return {"radius_m": self.radius, "metrics": dict(self.metrics),
                "steps": self.steps, "remaining": self.budget - self.steps,
                "target_drop_pa": self.task.target_drop_pa,
                "bounds_m": [self.task.min_radius_m, self.task.max_radius_m]}

    def step(self, radius):
        if self.steps >= self.budget:
            raise RuntimeError("Episode budget exhausted")
        candidate = self.task.evaluate(radius)
        accepted = candidate["valid"] and candidate["reward"] > self.metrics["reward"]
        if accepted:
            self.radius, self.metrics = radius, candidate
        self.steps += 1
        return self.observe(), candidate["reward"], self.steps == self.budget, {
            "accepted": accepted, "candidate": candidate}

def _advance(env, rng):
    # Decay by absolute episode index so split and uninterrupted runs agree.
    scale = 0.35 / math.sqrt(1 + env.steps / 10)
    radius = env.radius * math.exp(rng.uniform(-scale, scale))
    _, reward, _, info = env.step(radius)
    return {"step": env.steps, "radius_m": radius, "reward": reward, **info}


def _matches(actual, expected):
    """JSON comparison that does not let booleans masquerade as numbers."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(_matches(actual[key], value) for key, value in expected.items()))
    if isinstance(expected, (list, tuple)):
        return (isinstance(actual, (list, tuple)) and len(actual) == len(expected)
                and all(_matches(a, b) for a, b in zip(actual, expected)))
    if isinstance(expected, (bool, int)):
        return type(actual) is type(expected) and actual == expected
    if isinstance(expected, float):
        # libm can differ by a few ulps across the Windows and Linux runners.
        return type(actual) in (int, float) and math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-14)
    return type(actual) is type(expected) and actual == expected


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key: {key}")
        result[key] = value
    return result


def _load_checkpoint(path, task, steps, seed):
    try:
        state = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        if not isinstance(state, dict):
            raise ValueError("root must be an object")
        configuration = {"schema_version": 1, "task": asdict(task),
                         "task_hash": task_hash(task), "baseline": BASELINE, "seed": seed}
        if any(key not in state or not _matches(state[key], value)
               for key, value in configuration.items()):
            raise ValueError("configuration mismatch")
        completed = state.get("steps")
        history = state.get("history")
        if type(completed) is not int or completed < 0:
            raise ValueError("steps must be a nonnegative integer")
        if steps < completed:
            raise ValueError("cannot reduce budget below completed steps")
        if not isinstance(history, list) or len(history) != completed:
            raise ValueError("history length must match completed steps")
        if not all(isinstance(state.get(key), dict) for key in ("provenance", "runtime")):
            raise ValueError("missing provenance or runtime object")
        # Replay before any save: a plausible radius or valid RNG state alone
        # cannot establish that a checkpoint represents this baseline's history.
        env, rng = PipeEnv(task, steps), random.Random(seed)
        for row in history:
            if not _matches(row, _advance(env, rng)):
                raise ValueError("history does not match deterministic baseline")
        for key, value in {"radius_m": env.radius, "metrics": env.metrics,
                           "rng_state": rng.getstate()}.items():
            if key not in state or not _matches(state[key], value):
                raise ValueError(f"{key} does not match deterministic history")
        return state, env, rng
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as error:
        raise ValueError(f"Invalid checkpoint {path}: {error}. "
                         "Preserve this file and restore a verified checkpoint or use a new run directory.") from error


def run(run_dir, steps=40, seed=0, resume=False, task=None):
    if type(steps) is not int or steps < 1:
        raise ValueError("Steps must be a positive integer")
    if type(seed) is not int:
        raise ValueError("Seed must be an integer")
    task = task or PipeTask()
    if not task.evaluate(task.initial_radius_m)["valid"]:
        raise ValueError("Initial state must be within the model's finite laminar regime")
    with run_writer(run_dir):
        path = Path(run_dir) / "checkpoint.json"
        if resume:
            state, env, rng = _load_checkpoint(path, task, steps, seed)
        else:
            if path.exists():
                raise FileExistsError("Run exists; use --resume or a new directory")
            env = PipeEnv(task, steps)
            rng = random.Random(seed)
            state = {"schema_version": 1, "task": asdict(task), "task_hash": task_hash(task),
                     "baseline": BASELINE, "seed": seed,
                     "provenance": {"source": "deterministic_baseline",
                                    "training_eligibility": "unreviewed"},
                     "runtime": {"python": sys.version, "platform": platform.platform()},
                     "history": []}

        def save():
            state.update(steps=env.steps, radius_m=env.radius, metrics=env.metrics,
                         rng_state=rng.getstate())
            atomic_json(path, state)

        save()
        while env.steps < steps:
            state["history"].append(_advance(env, rng))
            save()
        return {"run_dir": str(run_dir), "steps": env.steps,
                "radius_m": env.radius, **env.metrics}
