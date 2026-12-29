"""The local model is loaded once, with stand-ins for torch and transformers."""

import argparse
import sys
import threading
import time
import types

import pytest

from rhino_ai_mods.voice import server
from rhino_ai_mods.voice.llm import HFLocal


@pytest.fixture
def loads(monkeypatch):
    seen = []

    class Model:
        def to(self, device):
            return self

        def eval(self):
            return self

    def load_model(model_id, torch_dtype):
        seen.append(model_id)
        time.sleep(0.05)                       # long enough for the other thread to arrive
        return Model()

    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(float32="float32"))
    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(
        AutoTokenizer=types.SimpleNamespace(from_pretrained=lambda model_id: object()),
        AutoModelForCausalLM=types.SimpleNamespace(from_pretrained=load_model)))
    return seen


def test_warm_up_and_first_request_load_one_model(loads):
    backend = HFLocal("m", device="cuda")
    threads = [threading.Thread(target=backend._ensure_loaded) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert loads == ["m"]


@pytest.mark.parametrize("gh_model,shared", [(None, True), ("bigger-model", False)])
def test_commands_and_scripts_share_the_same_local_model(gh_model, shared, tmp_path):
    p = server.build_pipeline(argparse.Namespace(
        llm="hf-local", model=None, gh_llm="hf-local", gh_model=gh_model, dry_run=True, auto_run=False,
        llm_in_dictate=False, no_confirm_builds=False, aliases=str(tmp_path / "none.json")))
    assert (p.planner.backend is p.llm.backend) is shared
