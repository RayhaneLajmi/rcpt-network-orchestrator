"""Where RCPT keeps its private state (vault key, session secret, SSH known_hosts, backups)."""
from __future__ import annotations

import os
from pathlib import Path


def rcpt_home() -> Path:
    """`RCPT_HOME` if set (the Docker image uses /data/.rcpt), else ~/.rcpt. Resolved on every call so env changes apply."""
    return Path(os.environ.get("RCPT_HOME") or (Path.home() / ".rcpt"))
