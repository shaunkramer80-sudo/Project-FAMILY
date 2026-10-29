"""Utility for building task requests for SHOTIME background worker.

The :func:`build_task` function validates input parameters and returns a
dictionary containing the request data.
"""

import re

# Regular expression for a valid job ID: starts with a lowercase letter or digit,
# followed by up to 63 characters of lowercase letters, digits, underscores or
# hyphens.
_JOB_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

# Allowed modes.
_ALLOWED_MODES = {"code", "report"}


def _validate_job_id(job_id: str) -> None:
    """Validate the job ID against :data:`_JOB_ID_RE`.

    Raises
    ------
    ValueError
        If the job ID does not match the required pattern.
    """
    if not isinstance(job_id, str) or not _JOB_ID_RE.match(job_id):
        raise ValueError(f"Invalid job_id: {job_id!r}")


def _validate_mode(mode: str) -> None:
    """Validate the mode.

    Raises
    ------
    ValueError
        If the mode is not one of the allowed values.
    """
    if mode not in _ALLOWED_MODES:
        raise ValueError(f"Invalid mode: {mode!r}")


def _validate_task(task: str) -> None:
    """Validate the task text length.

    Raises
    ------
    ValueError
        If the task is not a string or its length is outside 10–8000.
    """
    if not isinstance(task, str):
        raise ValueError("Task must be a string")
    length = len(task)
    if length < 10 or length > 8000:
        raise ValueError(f"Task length {length} out of bounds (10–8000)")


def build_task(task: str, job_id: str, mode: str = "code", title: str = "") -> dict:
    """Build a validated task request dictionary.

    Parameters
    ----------
    task : str
        The task description. Must be 10–8000 characters.
    job_id : str
        Identifier for the job. Must match ``^[a-z0-9][a-z0-9_-]{0,63}$``.
    mode : str, optional
        Either ``"code"`` or ``"report"``. Defaults to ``"code"``.
    title : str, optional
        Optional title for the job. Defaults to an empty string.

    Returns
    -------
    dict
        Dictionary with keys ``id``, ``title``, ``mode`` and ``task``.

    Raises
    ------
    ValueError
        If any argument fails validation.
    """
    _validate_job_id(job_id)
    _validate_mode(mode)
    _validate_task(task)

    return {
        "id": job_id,
        "title": title,
        "mode": mode,
        "task": task,
    }


__all__ = ["build_task"]
