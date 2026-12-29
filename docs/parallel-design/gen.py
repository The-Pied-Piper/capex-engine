"""Builds a skeleton of the planned layout: one stub module per planned module, real import lines only."""
import pathlib, shutil, sys
P = "capex_engine"
F3 = ("dirac", "weibull", "lognormal", "uniform_rate")
M = {
 # shared base
 "base.values": ["decimal", "dataclasses"],
 "base.kinds": ["enum"],
 "base.distribution": ["typing", ".base.values", ".base.kinds"],
 "base.families.dirac": ["dataclasses", ".base.distribution", ".base.kinds", ".base.values"],
 "base.families.weibull": ["math", ".base.distribution", ".base.kinds", ".base.values"],
 "base.families.lognormal": ["math", ".base.distribution", ".base.kinds", ".base.values"],
 "base.families.uniform_rate": [".base.distribution", ".base.kinds", ".base.values"],
 "base.lookup": [".base.distribution", ".base.families.dirac", ".base.families.weibull", ".base.families.lognormal", ".base.families.uniform_rate"],
 # forecast hexagon
 "forecast.domain.enums": ["enum"],
 "forecast.domain.events": ["dataclasses", "datetime", "decimal", "types", "collections", ".base.values", ".base.distribution", ".forecast.domain.enums", ".forecast.domain.figures"],
 "forecast.domain.inflation": [".base.distribution", ".base.values"],
 "forecast.domain.portfolio": [".forecast.domain.events"],
 "forecast.domain.settings": [".forecast.domain.enums", ".base.values"],
 "forecast.domain.work_units": ["dataclasses", "datetime", ".base.values", ".base.distribution"],
 "forecast.domain.work_breakdown": [".forecast.domain.work_units", ".forecast.domain.portfolio", ".forecast.domain.inflation", ".forecast.domain.settings", ".base.distribution"],
 "forecast.domain.forecast": ["bisect", "dataclasses", "datetime", "decimal", "types", ".base.values", ".forecast.domain.enums"],
 "forecast.domain.assembly": [".forecast.domain.forecast", ".forecast.domain.settings", ".forecast.domain.work_units"],
 "forecast.domain.figures": ["dataclasses", ".base.values"],
 "forecast.domain.presets": [".base.distribution", ".forecast.domain.events", ".forecast.domain.enums"],
 "forecast.domain.fitting": ["typing", ".base.distribution", ".forecast.domain.figures"],
 "forecast.application.inputs": [".forecast.domain.events", ".forecast.domain.settings", ".base.values"],
 "forecast.application.ports.driver.forecasting": ["typing", ".forecast.application.inputs", ".forecast.domain.forecast", ".forecast.domain.settings"],
 "forecast.application.ports.driver.presets": ["typing", ".forecast.application.inputs", ".forecast.domain.presets"],
 "forecast.application.ports.driver.distributions": ["typing", ".base.distribution", ".forecast.domain.figures"],
 "forecast.application.ports.driven.work_computing": ["typing", ".forecast.domain.work_units"],
 "forecast.application.ports.driven.preset_source": ["typing", ".forecast.domain.presets"],
 "forecast.application.services.forecast_service": [".forecast.application.ports.driver.forecasting", ".forecast.application.ports.driven.work_computing", ".forecast.domain.work_breakdown", ".forecast.domain.work_units", ".forecast.application.inputs", ".forecast.domain.forecast", ".forecast.domain.assembly", ".forecast.domain.events", ".forecast.domain.portfolio", ".forecast.domain.settings"],
 "forecast.application.services.preset_catalog": [".forecast.application.ports.driver.presets", ".forecast.application.ports.driven.preset_source", ".forecast.application.inputs", ".forecast.domain.presets"],
 "forecast.application.services.distribution_catalog": [".forecast.application.ports.driver.distributions", ".forecast.domain.fitting", ".forecast.domain.figures", ".base.distribution", ".base.lookup"],
 # compute hexagon
 "compute.domain.requests": ["dataclasses", "datetime", ".base.values", ".base.distribution"],
 "compute.domain.results": ["dataclasses"],
 "compute.domain.grid": ["numpy"],
 "compute.domain.pmf": ["numpy", ".compute.domain.grid"],
 "compute.domain.kernel": ["typing", ".base.distribution", ".compute.domain.pmf", ".compute.domain.grid"],
 "compute.domain.dated": ["collections", "dataclasses", "math", "numpy", ".compute.domain.discretiser", ".compute.domain.portfolio", ".compute.domain.window"],
 "compute.domain.discretiser": ["dataclasses", "numpy", ".base.distribution", ".base.values", ".compute.domain.grid", ".compute.domain.kernel", ".compute.domain.pmf"],
 "compute.domain.dollars": ["collections", "dataclasses", "math", "numpy", ".base.distribution", ".base.values", ".compute.domain.discretiser", ".compute.domain.grid", ".compute.domain.kernel", ".compute.domain.pmf", ".compute.domain.renewal", ".compute.domain.requests", ".compute.domain.window"],
 "compute.domain.keys": ["collections", "dataclasses", "decimal", "enum", "hashlib", "numbers", ".base.distribution", ".base.values", ".compute.domain.requests"],
 "compute.domain.periods": ["calendar", "collections", "dataclasses", "datetime", "math", ".compute.domain.grid", ".compute.domain.requests"],
 "compute.domain.portfolio": ["collections", "dataclasses", "heapq", "math", "numpy", ".compute.domain.dollars", ".compute.domain.grid", ".compute.domain.pmf", ".compute.domain.window"],
 "compute.domain.quadrature": ["collections", "dataclasses", "datetime", "itertools", "math", "numpy", "types", ".base.distribution", ".base.values", ".compute.domain.dollars", ".compute.domain.grid", ".compute.domain.kernel", ".compute.domain.pmf", ".compute.domain.renewal", ".compute.domain.window"],
 "compute.domain.renewal": ["dataclasses", "numpy", ".compute.domain.discretiser", ".compute.domain.grid"],
 "compute.domain.stage_output": ["dataclasses", "numpy", ".compute.domain.requests", ".compute.domain.window"],
 "compute.domain.window": ["bisect", "dataclasses", "numpy", ".compute.domain.grid", ".compute.domain.pmf"],
 "compute.domain.pipeline": ["numpy", ".compute.domain.kernel", ".compute.domain.requests", ".compute.domain.results", ".compute.domain.pmf"],
 "compute.application.ports.driver.stage_computing": ["typing", ".compute.domain.requests", ".compute.domain.results"],
 "compute.application.ports.driven.stage_results": ["typing", "dataclasses"],
 "compute.application.services.compute_service": [".compute.application.ports.driver.stage_computing", ".compute.application.ports.driven.stage_results", ".compute.domain.requests", ".compute.domain.results", ".compute.domain.pipeline", ".compute.domain.kernel"],
 # plugin halves
 **{f"distributions.{f}.forecast": ["math", f".base.families.{f}", ".forecast.domain.fitting", ".forecast.domain.figures", ".base.values"] for f in F3},
 **{f"distributions.{f}.numerics": ["numpy", f".base.families.{f}", ".compute.domain.kernel", ".compute.domain.grid", ".compute.domain.pmf"] for f in F3},
 # packs (data only)
 "packs.general": [], "packs.rental": [], "packs.trucking": [],
 # the compute side's published packets
 "packets.dto": ["dataclasses", "typing"],
 "packets.wire": ["json", ".packets.dto"],
 # the forecast side's plain request and response dataclasses
 "api.dto": ["dataclasses", "datetime", "typing"],
 # adapters and their mappings
 "adapters.forecast.driver.request_adapter": [".api.dto", ".forecast.application.ports.driver.forecasting", ".forecast.application.inputs", ".forecast.domain.events", ".forecast.domain.settings", ".forecast.domain.enums", ".forecast.domain.forecast", ".base.values", ".base.distribution", ".base.kinds", ".base.lookup"],
 "adapters.forecast.driver.preset_adapter": [".api.dto", ".forecast.application.ports.driver.presets", ".forecast.application.inputs", ".forecast.domain.presets", ".forecast.domain.events", ".forecast.domain.enums", ".forecast.domain.figures", ".base.values", ".base.distribution", ".base.kinds"],
 "adapters.forecast.driver.distribution_adapter": [".api.dto", ".forecast.application.ports.driver.distributions", ".forecast.domain.figures", ".base.values", ".base.distribution", ".base.kinds"],
 "adapters.forecast.driven.yaml_preset_source": ["yaml", "importlib", "re", "datetime", "decimal", ".forecast.application.ports.driven.preset_source", ".forecast.domain.presets", ".forecast.domain.events", ".forecast.domain.enums", ".forecast.domain.figures", ".base.lookup", ".base.values"],
 "adapters.forecast.driven.worker_process_dispatcher": ["subprocess", "uuid", ".forecast.application.ports.driven.work_computing", ".forecast.domain.work_units", ".adapters.forecast.packet_mapping", ".packets.wire", ".packets.dto"],
 "adapters.forecast.packet_mapping": [".forecast.application.ports.driven.work_computing", ".forecast.domain.work_units", ".packets.dto", ".base.values", ".base.distribution"],
 "adapters.compute.driver.packet_worker": [".compute.application.ports.driver.stage_computing", ".compute.domain.requests", ".compute.domain.results", ".adapters.compute.packet_mapping", ".packets.wire", ".packets.dto"],
 "adapters.compute.packet_mapping": [".compute.domain.requests", ".compute.domain.results", ".packets.dto", ".base.lookup", ".base.values", ".base.kinds"],
 "adapters.compute.driven.folder_stage_store": ["pathlib", ".compute.application.ports.driven.stage_results"],
 # composition roots
 "composition.preset_packs": ["importlib", "dataclasses", "types"],
 "composition.forecast_registrations": [".composition.preset_packs", ".forecast.application.inputs", ".forecast.application.services.distribution_catalog", ".forecast.domain.fitting", ".packs.general", ".packs.rental", ".base.values"] + [f".distributions.{f}.forecast" for f in F3],
 "composition.compute_registrations": [".compute.domain.kernel"] + [f".distributions.{f}.numerics" for f in F3],
 "composition.forecast_factory": ["os", ".composition.forecast_registrations", ".adapters.forecast.driver.request_adapter", ".adapters.forecast.driver.preset_adapter", ".adapters.forecast.driver.distribution_adapter", ".adapters.forecast.driven.yaml_preset_source", ".adapters.forecast.driven.worker_process_dispatcher", ".forecast.application.services.forecast_service", ".forecast.application.services.preset_catalog", ".forecast.application.services.distribution_catalog"],
 "composition.compute_factory": [".composition.compute_registrations", ".compute.application.services.compute_service", ".compute.application.ports.driven.stage_results"],
 "composition.worker_main": ["sys", ".composition.compute_factory", ".adapters.compute.driver.packet_worker", ".adapters.compute.driven.folder_stage_store"],
}
def build(root, extra=None):
    root = pathlib.Path(root)
    if root.exists(): shutil.rmtree(root)
    mods = {k: list(v) for k, v in M.items()}
    if extra:
        mods[extra[0]].append(extra[1])
    for name, imps in mods.items():
        parts = name.split(".")
        d = root / P
        d.mkdir(parents=True, exist_ok=True); (d / "__init__.py").touch()
        for p in parts[:-1]:
            d = d / p; d.mkdir(exist_ok=True); (d / "__init__.py").touch()
        lines = [f"import {i}" if not i.startswith(".") else f"import {P}{i}" for i in imps]
        (d / (parts[-1] + ".py")).write_text("\n".join(lines) + "\n")
if __name__ == "__main__":
    build(sys.argv[1])
