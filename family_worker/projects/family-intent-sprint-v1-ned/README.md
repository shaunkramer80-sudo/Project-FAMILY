# FAMILY Build Plan (≤260 words)

## 1. Q1 Opportunity Evidence
**Goal:** Verify that the Q1 validator can process a synthetic player‑stat set and return a score > 0.
**Test:** Run `q1_validator.py` with a 5‑row CSV; assert the output score is numeric and >0.
**Module:** `q1_validator.py` – reads CSV, sums a numeric column, prints the sum.

## 2. Human‑Benefit/Service Workflow
**Goal:** Demonstrate a simple workflow that turns a raw schedule into a printable agenda.
**Test:** `agenda_generator.py` reads a JSON schedule, outputs a text file; check file exists and contains the first event title.
**Module:** `agenda_generator.py` – loads JSON, writes plain‑text agenda.

## 3. Cost‑Aware Personal Operations
**Goal:** Show a lightweight cost‑tracker that logs hourly usage and warns when a threshold is exceeded.
**Test:** `cost_tracker.py` simulates 3 hours; assert the warning flag is set after 2 hours.
**Module:** `cost_tracker.py` – simple counter, prints warning.

## 4. Adjacent Direction – Knowledge Tree Sync
**Goal:** Sync a local “Tree of Knowledge” JSON with a remote mock API (simulated via file). Verify that new entries are appended.
**Test:** `tree_sync.py` reads `tree.json`, appends a dummy node, writes back; check node count increased.
**Module:** `tree_sync.py` – loads, appends, writes JSON.

### Next Build Priority
Based on available evidence, **Q1 Opportunity Evidence** is the most actionable. It relies only on synthetic data, has a clear success metric, and directly supports the current sprint goal of establishing a reproducible Q1 baseline.

---

### Minimal Modules

**q1_validator.py**
```python
import csv, sys

def main():
    if len(sys.argv) != 2:
        print("Usage: q1_validator.py <csv>")
        sys.exit(1)
    total = 0
    with open(sys.argv[1], newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += float(row.get("score", 0))
    print(f"Q1 Score: {total}")

if __name__ == "__main__":
    main()
```

**agenda_generator.py**
```python
import json, sys

def main():
    if len(sys.argv) != 3:
        print("Usage: agenda_generator.py <schedule.json> <output.txt>")
        sys.exit(1)
    with open(sys.argv[1]) as f:
        schedule = json.load(f)
    with open(sys.argv[2], "w") as out:
        for event in schedule.get("events", []):
            out.write(f"{event['time']}: {event['title']}\n")
    print("Agenda written.")

if __name__ == "__main__":
    main()
```

**cost_tracker.py**
```python
import time

THRESHOLD = 2  # hours

def simulate(hours):
    for h in range(1, hours + 1):
        time.sleep(0.01)  # simulate work
        if h >= THRESHOLD:
            print(f"Warning: {h} hours exceeded threshold.")

if __name__ == "__main__":
    simulate(3)
```

**tree_sync.py**
```python
import json, sys

def main():
    if len(sys.argv) != 2:
        print("Usage: tree_sync.py <tree.json>")
        sys.exit(1)
    with open(sys.argv[1]) as f:
        tree = json.load(f)
    tree.setdefault("nodes", []).append({"id": len(tree.get("nodes", [])) + 1, "name": "dummy"})
    with open(sys.argv[1], "w") as f:
        json.dump(tree, f, indent=2)
    print("Tree synced.")

if __name__ == "__main__":
    main()
```
