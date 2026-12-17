"""Bounded JSON reads for transient Windows/OneDrive sharing conflicts.

Only PermissionError is retried. Persistent permission failures, malformed JSON
and missing files remain real errors. No permissions or stored bytes are changed.
"""
import json,time
from pathlib import Path

PERMISSION_READ_DELAYS=(.01,.03,.1,.2,.4)

def read_json(path):
    path=Path(path)
    for attempt in range(len(PERMISSION_READ_DELAYS)+1):
        try:return json.loads(path.read_text(encoding='utf-8'))
        except PermissionError:
            if attempt==len(PERMISSION_READ_DELAYS):raise
            time.sleep(PERMISSION_READ_DELAYS[attempt])
