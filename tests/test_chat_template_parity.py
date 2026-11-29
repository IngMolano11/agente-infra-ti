"""Verifica paridad estricta de plantilla ChatML entre entrenamiento, Modelfile base y ajustado."""

from __future__ import annotations

import json
import re
from pathlib import Path


def _strip_from_line(content: str) -> str:
    lines = [
        ln.strip()
        for ln in content.splitlines()
        if ln.strip() and not ln.strip().startswith("#") and not ln.strip().startswith("FROM ")
    ]
    return "\n".join(lines)


def test_modelfiles_base_and_finetuned_have_identical_template_and_params() -> None:
    base_txt = Path("training/configs/Modelfile.base").read_text(encoding="utf-8")
    ft_txt = Path("training/configs/Modelfile.finetuned").read_text(encoding="utf-8")

    assert "qwen2.5-3b-base-q4_k_m.gguf" in base_txt
    assert "qwen2.5-3b-infra-ft-q4_k_m.gguf" in ft_txt
    assert _strip_from_line(base_txt) == _strip_from_line(ft_txt)
    assert "<|im_start|>" in ft_txt
    assert "<|im_end|>" in ft_txt


def test_colab_notebook_valid_json_and_matches_chatml_tokens() -> None:
    nb_path = Path("training/notebooks/finetune_qlora_colab.ipynb")
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    full_src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "Qwen2.5-3B-Instruct" in full_src
    assert "<|im_start|>user\\n" in full_src
    assert "<|im_start|>assistant\\n" in full_src
    assert "train_on_responses_only" in full_src
    assert "q4_k_m" in full_src
    # Garantiza ausencia de secretos embebidos en el notebook
    assert not re.search(r"AIza[0-9A-Za-z\-_]{20,}", full_src)
    assert not re.search(r"\bhf_[A-Za-z0-9]{20,}\b", full_src)
