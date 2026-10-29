# task_request

This helper module builds request dictionaries for SHOTIME's background worker.

## Usage

```python
from task_request import build_task

request = build_task(
    task="print('Hello, world!')",
    job_id="my_job_01",
    mode="code",
    title="Example"
)
```

The returned dictionary contains the keys `id`, `title`, `mode`, and `task`.

## Validation

* **Job ID** must match `^[a-z0-9][a-z0-9_-]{0,63}$`.
* **Mode** must be either `code` or `report`.
* **Task** must be a string of length 10–8000 characters.

Invalid inputs raise `ValueError`.

## Note

This module only constructs the request payload; it does not execute the job or grant any access.
