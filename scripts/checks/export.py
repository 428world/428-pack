"""Exports the Client pack as an .mrpack, as a release does, and discards the file."""

import tempfile
from pathlib import Path

from export_client import export_mrpack
from packs import PackError
from site_under_test import Site


def run(site: Site) -> list[str]:
    with tempfile.TemporaryDirectory() as temporary:
        try:
            mrpack = export_mrpack(site.folder, Path(temporary))
        except PackError as error:
            return [str(error)]
        print(f"{mrpack.name}: ok", flush=True)
    return []
