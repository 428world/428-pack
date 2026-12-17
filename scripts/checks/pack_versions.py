"""Checks that all packs declare the same pack, Minecraft and loader versions."""

from packs import differing_versions
from site_under_test import Site


def run(site: Site) -> list[str]:
    return differing_versions({pack.name: pack.metadata() for pack in site.packs})
