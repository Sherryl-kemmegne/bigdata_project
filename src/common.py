"""Shared helper: the header printed at the top of every step.

The evaluation only counts a screenshot if it shows the Onyxia identifier (namespace) AND the
date and time, so every script prints both first: `ns=<namespace> | <date time> | <step>`.
Inside an Onyxia service the namespace is read from the pod itself.
"""
import os
import socket
from datetime import datetime
from pathlib import Path

NS_FILE = Path("/var/run/secrets/kubernetes.io/serviceaccount/namespace")


def namespace():
    for var in ("KUBERNETES_NAMESPACE", "NAMESPACE"):
        if os.environ.get(var):
            return os.environ[var]
    if NS_FILE.exists():
        return NS_FILE.read_text().strip()
    return "local-" + socket.gethostname()


def banner(step):
    line = f"ns={namespace()} | {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z} | {step}"
    print(line)
    print("-" * len(line))
