"""Small date- and job-scoped sprint extension; no recurring budget change."""
BASE_DAILY_JOBS = 8
MAX_SPRINT_JOBS = 4


def sprint_ids(control, today):
    sprint = control.get('sprint_allowance', {})
    if sprint.get('utc_date') != today:
        return set()
    values = sprint.get('job_ids', [])
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_SPRINT_JOBS:
        return set()
    if any(not isinstance(x,str) or not x.startswith('family-intent-sprint-v1-') for x in values) or len(set(values)) != len(values):
        return set()
    return set(values)


def used_today(files, today):
    return sum(f.get('type') == 'file' and f.get('name','').startswith(today+'_') and f.get('name','').endswith('.json') for f in files)


def can_run(control, files, job_id, today):
    used = used_today(files,today)
    extras = sprint_ids(control,today)
    return used < BASE_DAILY_JOBS or (job_id in extras and used < BASE_DAILY_JOBS+len(extras))


def remaining(control, files, today):
    return max(0,BASE_DAILY_JOBS+len(sprint_ids(control,today))-used_today(files,today))
