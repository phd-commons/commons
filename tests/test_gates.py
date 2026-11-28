"""Gates fail closed: a reply or status that is not unambiguously positive does not pass."""

from __future__ import annotations

import subprocess

import pytest

from phd_commons import safety
from phd_commons.claims import _verify
from phd_commons.ingest import ingest_file


class Reply:
    def __init__(self, text):
        self.text = text

    def chat(self, *args, **kwargs):
        return self.text


def verdict(reply: str) -> str:
    return _verify(Reply(reply), "a claim", "a quote", {"tier": "PUBLIC"}, 1)


@pytest.mark.parametrize("reply", [
    "SUPPORTED",
    "Supported.",
    "  supported\n",
    "**SUPPORTED**",
    "**SUPPORTED.**",
])
def test_verifier_accepts_a_plain_supported_label(reply):
    assert verdict(reply) == "SUPPORTED"


@pytest.mark.parametrize("reply", [
    "NOT SUPPORTED",
    "UNSUPPORTED",
    "not supported",
    "Not-supported",
    "Not supported.",
    "NOT_SUPPORTED: the quote is about something else.",
    "**Not supported**: no.",
    "PARTIALLY SUPPORTED",
    "OVERSTATED: goes further than the quote.",
    "The claim is not supported by the quote",
    "The claim is supported by the quote",
    "I cannot say this is SUPPORTED",
    "SUPPORTED? No.",
    "SUPPORTED only in part",
    "SUPPORTED/NOT_SUPPORTED",
    "SUPPORTED: no, on reflection NOT_SUPPORTED.",
    "SUPPORTED: although the claim is overstated.",
    "SUPPORTED.\nCorrection: unsupported.",
    "SUPPORTEDNESS: low",
    "SUPPORTED: false",
    "SUPPORTED: NO",
    "Supported: no.",
    "SUPPORTED:\nfalse",
    "SUPPORTED: not fully supported.",
    "SUPPORTED: only partially supported.",
    "SUPPORTED: not really",
    "SUPPORTED:",
    "SUPPORTED: the quote states the claim.",
    "<think>SUPPORTED: maybe",
    "",
])
def test_verifier_fails_closed(reply):
    assert verdict(reply) != "SUPPORTED"


@pytest.mark.parametrize("reply, label", [
    ("NOT SUPPORTED", "NOT_SUPPORTED"),
    ("Unsupported.", "NOT_SUPPORTED"),
    ("Not-supported", "NOT_SUPPORTED"),
    ("NOT_SUPPORTED: no.", "NOT_SUPPORTED"),
    ("OVERSTATED: too strong.", "OVERSTATED"),
    ("PARTIALLY SUPPORTED", "UNCLEAR"),
])
def test_verifier_label_shown_to_the_reviewer(reply, label):
    assert verdict(reply) == label


def test_rejected_by_verifier_goes_to_review(ctx, docs, monkeypatch):
    ws, store, router = ctx
    real_chat = router.chat

    def chat(role, messages, app, **kwargs):
        return "Not supported." if app == "claims/verify" else real_chat(role, messages, app, **kwargs)

    monkeypatch.setattr(router, "chat", chat)
    r = ingest_file(ws, store, router, docs["a"], tier="PUBLIC")
    statuses = [c["status"] for c in store.q("SELECT status FROM claims WHERE source_id=?", (r.source_id,))]
    assert statuses and set(statuses) == {"review"}


@pytest.mark.parametrize("stdout, state", [
    ("FileVault is On.\n", "on"),
    ("FileVault is Off.\n", "off"),
    ("FileVault is Off.\nDeferred enablement appears to be active for user 'Onslow'.\n", "off"),
    ("Only an administrator can read the status.\n", "unknown"),
    ("", "unknown"),
])
def test_filevault_status_is_read_from_the_status_line(monkeypatch, stdout, state):
    monkeypatch.setattr(safety.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(safety.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=stdout))
    assert safety.disk_encryption() == state
