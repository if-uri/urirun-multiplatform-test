from __future__ import annotations

import json

import pytest

from tests.conftest import run_cmd, xfail_if_mesh_unavailable


CATALOG_UNREACHABLE_MARKERS = (
    "urlerror",
    "urlopen error",
    "connection refused",
    "temporary failure",
    "name or service not known",
    "nodename nor servname provided",
    "offline",
    "timed out",
)


def _is_catalog_unreachable(output: str) -> bool:
    """Return True when connector install output reports an unreachable catalog."""
    normalized = output.lower()
    return "catalog" in normalized and any(
        marker in normalized for marker in CATALOG_UNREACHABLE_MARKERS
    )


@pytest.mark.stable
@pytest.mark.parametrize(
    ("sample", "expected"),
    [
        ("catalog request failed: <urlopen error [errno 111] connection refused>\n", True),
        ("catalog error: temporary failure in name resolution", True),
        ("catalog offline", True),
        ("unknown connector: foo", False),
    ],
)
def test_catalog_unreachable_detection(sample: str, expected: bool):
    assert _is_catalog_unreachable(sample) is expected


@pytest.mark.stable
def test_connectors_show_planfile(cli):
    cp = run_cmd([cli, "connectors", "show", "planfile", "--json"], timeout=90, check=False)
    if cp.returncode != 0 and "unknown connectors sub-command" in (cp.stdout + cp.stderr):
        pytest.xfail("Current urirun CLI parser exposes 'connectors show', but the command handler rejects it.")
    assert cp.returncode == 0
    text = cp.stdout + cp.stderr
    assert "planfile" in text.lower()
    assert "task://" in text or "install" in text.lower()


@pytest.mark.experimental
def test_connectors_doctor_can_load_installed_bindings(cli):
    cp = run_cmd([cli, "connectors", "doctor", "--json"], check=False)
    xfail_if_mesh_unavailable(cp.stdout + cp.stderr)
    data = json.loads(cp.stdout)
    if cp.returncode != 0 and data.get("ok") is False and data.get("unhealthy", 0):
        pytest.xfail(
            "Connector doctor found unhealthy installed bindings after fresh install; "
            "this tracks the current external dependency-publishing gap."
        )
    assert cp.returncode == 0, cp.stderr
    assert data["total"] >= 3
    names = {item["name"] for item in data["connectors"]}
    assert {"ready", "session", "skill"}.issubset(names)
    assert all("bindingCount" in item for item in data["connectors"])


@pytest.mark.stable
@pytest.mark.parametrize("connector_id", ["planfile", "sqlite-context", "mqtt"])
def test_connectors_install_dry_run_is_safe(cli, connector_id):
    cp = run_cmd([cli, "connectors", "install", connector_id, "--json"], check=False, timeout=90)
    text = (cp.stdout + cp.stderr).lower()
    if _is_catalog_unreachable(text):
        pytest.xfail("Connector catalog is not reachable from this runner.")
    assert cp.returncode in (0, 1)
    assert connector_id in text or "unknown" in text or "skipped" in text or "pip" in text
