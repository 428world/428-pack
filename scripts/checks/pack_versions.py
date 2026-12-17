"""Checks that all packs declare the same pack, Minecraft and loader versions."""

from site_under_test import Site


def run(site: Site) -> list[str]:
    declared = {}
    for pack in site.packs:
        metadata = pack.metadata()
        declared[pack.name] = {"pack": metadata.get("version"), **metadata.get("versions", {})}
    problems = []
    for kind in sorted({kind for versions in declared.values() for kind in versions}):
        values = {name: versions.get(kind) for name, versions in declared.items()}
        if len(set(values.values())) > 1:
            listed = ", ".join(f"{name} has {value or 'none'}" for name, value in values.items())
            problems.append(f"{kind} version differs between packs: {listed}")
    return problems
