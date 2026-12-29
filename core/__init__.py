from __future__ import annotations

import sys

__version__ = "1.4.1"
__all__ = ["__version__"]


def _keep_imports_eager() -> None:
    set_filter = getattr(sys, "set_lazy_imports_filter", None)
    get_filter = getattr(sys, "get_lazy_imports_filter", None)
    if set_filter is None or get_filter is None:
        return
    if get_filter() is None:
        set_filter(lambda importing, imported, fromlist: False)
    futures = sys.modules.get("concurrent.futures")
    if futures is not None and not callable(futures.__dict__.get("ThreadPoolExecutor")):
        from concurrent.futures.thread import ThreadPoolExecutor

        futures.ThreadPoolExecutor = ThreadPoolExecutor


_keep_imports_eager()
