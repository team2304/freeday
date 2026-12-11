"""Extraction jobs on the queue. The worker task itself arrives in task 3.2."""


def enqueue(job_id: int) -> None:
    """Hand a committed job's id to the worker. Does nothing until task 3.2."""
