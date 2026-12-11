"""Headless stand-in for gradio used by GPT-SoVITS training utilities.

``tools/my_utils.py`` imports gradio only to raise UI toasts (``gr.Warning`` /
``gr.Info``). Training is headless, so the real package is unnecessary. The
parent process injects an in-memory stub, but ``multiprocessing`` spawn workers
start with a fresh interpreter and re-import the module, so this file must
exist on ``sys.path`` as well. It lives next to the sidecar sources, which are
part of the embedded runtime's path.
"""

from __future__ import annotations

from typing import Any


class _Noop:
    def __call__(self, *args: Any, **kwargs: Any) -> None:
        return None

    def __getattr__(self, name: str) -> "_Noop":
        return _Noop()


def __getattr__(name: str) -> Any:
    return _Noop()
