"""Small plugin contract for reproducible, headless experiments.

The bench owns storage and provenance; experiment modules own parameter
validation, simulation, metrics, and their scientific comparison rules.
"""

from __future__ import annotations

from typing import Any, Callable, Protocol


TrialRecorder = Callable[[dict[str, Any]], None]


class Experiment(Protocol):
    EXPERIMENT_ID: str
    EXPERIMENT_VERSION: str

    def validate_parameters(self, parameters: dict[str, Any]) -> dict[str, Any]:
        """Reject unknown/invalid parameters and return explicit JSON defaults."""
        ...

    def run(
        self, parameters: dict[str, Any], record_trial: TrialRecorder
    ) -> dict[str, Any]:
        """Record each finished trial and return analysis; raise on invalid runs.

        Do not write global files or touch the interactive viewer. The recorder
        persists each trial before the experiment proceeds, preserving partial
        evidence if a later trial fails. A negative scientific result is not an
        execution failure.
        """
        ...
