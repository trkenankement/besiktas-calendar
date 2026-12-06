"""Konsol çıktısı: GitHub Actions açıklamaları, yerelde düz metin."""

from __future__ import annotations

import os


def _in_actions() -> bool:
    return os.environ.get("GITHUB_ACTIONS") == "true"


def _annotation_data(message: str) -> str:
    return message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def log(message: str) -> None:
    if _in_actions():
        visible = message.replace("\r", r"\r").replace("\n", r"\n").replace("##[", r"##\[")
        message = f"LOG: {visible}"
    print(message, flush=True)


def warn(message: str) -> None:
    print(f"::warning::{_annotation_data(message)}" if _in_actions() else f"UYARI: {message}", flush=True)


def error(message: str) -> None:
    print(f"::error::{_annotation_data(message)}" if _in_actions() else f"HATA: {message}", flush=True)
