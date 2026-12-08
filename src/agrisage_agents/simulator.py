"""APSIM wrapper. The stub runs only when stub=True."""

import json
import os
import sqlite3
import time
from contextlib import contextmanager
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agrisage_agents.schemas import Plan, SimulationResult
from agrisage_agents.soil_scenario import active_scenario_name, apply_to_simulation, scenario_settings
from agrisage_data.site import ROOT, apsimx_path, load_local


def models_exe() -> Path:
    """Models.exe from config/local.yaml apsim_bin. apsim_bin may be the file or its folder."""
    raw = str(load_local().get("apsim_bin") or "").strip()
    if not raw:
        raise RuntimeError(
            "APSIM was not run. config/local.yaml has no apsim_bin. "
            "Set apsim_bin to Models.exe or to the folder that contains it."
        )
    path = Path(raw)
    if path.is_dir():
        path = path / "Models.exe"
    if not path.is_file():
        raise RuntimeError(f"APSIM was not run. apsim_bin does not point to Models.exe ({path}).")
    return path


def _find(node, predicate):
    if isinstance(node, dict):
        if predicate(node):
            return node
        for child in node.get("Children") or []:
            found = _find(child, predicate)
            if found is not None:
                return found
    return None


def _operation(date: str, action: str) -> dict:
    return {
        "$type": "Models.Operation, Models",
        "Enabled": True,
        "Date": date,
        "Action": action,
        "Line": f"{date} {action}",
    }


def _number(value: float) -> str:
    return format(float(value), ".10g")


def write_plan_file(
    source: Path,
    dest: Path,
    plan: Plan,
    met_path: Path,
    *,
    soil_scenario: str | None = None,
    soil_override: dict | None = None,
) -> Path:
    """Copy the Katumani simulation, then set variety, sowing, density, nitrogen, soil, and the .met file."""
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    simulation = _find(
        data,
        lambda node: node.get("Name") == "JMW2Katumani" and "Simulation" in str(node.get("$type")) and "Experiment" not in str(node.get("$type")),
    )
    if simulation is None:
        raise RuntimeError("Maize.apsimx has no JMW2Katumani simulation to edit.")
    weather = _find(simulation, lambda node: node.get("Name") == "Weather")
    clock = _find(simulation, lambda node: node.get("Name") == "clock")
    sowing = _find(simulation, lambda node: node.get("Name") == "Sowing")
    nitrogen = _find(simulation, lambda node: node.get("Name") == "NRate")
    missing = [name for name, node in (("Weather", weather), ("clock", clock), ("Sowing", sowing), ("NRate", nitrogen)) if node is None]
    if missing:
        raise RuntimeError(f"JMW2Katumani is missing {', '.join(missing)}.")
    weather["FileName"] = Path(met_path).as_posix()
    year = int(str(plan.sowing_date)[:4])
    clock["Start"] = f"{year}-01-01T00:00:00"
    clock["End"] = f"{year + 1}-03-31T00:00:00"
    sow = (
        f' [Maize].Sow(population:{_number(plan.density_per_m2)}, cultivar:"{plan.variety}", '
        "depth:50, rowSpacing:750);"
    )
    sowing["OperationsList"] = [_operation(plan.sowing_date, sow)]
    dose = f' [Fertiliser].Apply({_number(plan.fertilizer_n_kg_ha)}, "NH4NO3N", 10);'
    nitrogen["OperationsList"] = [_operation(plan.sowing_date, dose)]
    if soil_override is not None:
        apply_to_simulation(simulation, soil_override)
    else:
        name = soil_scenario if soil_scenario is not None else active_scenario_name()
        apply_to_simulation(simulation, scenario_settings(name))
    datastore = _find(data, lambda node: node.get("Name") == "DataStore")
    if datastore is not None:
        keep = []
        for child in datastore.get("Children") or []:
            type_name = str(child.get("$type", ""))
            if "PostSimulationTools" in type_name or "ExcelInput" in type_name:
                continue
            keep.append(child)
        datastore["Children"] = keep
    children = [node for node in (datastore, simulation) if node is not None]
    edited = {key: value for key, value in data.items() if key != "Children"}
    edited["Children"] = children
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(edited), encoding="utf-8")
    return dest


def _harvest_table(connection: sqlite3.Connection) -> str:
    tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    if "HarvestReport" in tables:
        return "HarvestReport"
    for name in tables:
        columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{name}")')]
        if "GrainWt" in columns:
            return name
    raise RuntimeError(f"No GrainWt table. Tables: {tables}")


def yield_kg_ha(db_path: Path) -> float:
    """GrainWt in the harvest report is g/m2. Kilograms per hectare is that value times 10."""
    return harvest_report(db_path)[1]


def harvest_report(db_path: Path) -> tuple[str, float]:
    """Last harvest date (YYYY-MM-DD) and yield kg/ha from the APSIM database."""
    connection = sqlite3.connect(db_path)
    try:
        table = _harvest_table(connection)
        columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]
        date_col = "Clock.Today" if "Clock.Today" in columns else None
        rows = connection.execute(f'SELECT * FROM "{table}" WHERE GrainWt IS NOT NULL').fetchall()
        col_names = [d[1] for d in connection.execute(f'PRAGMA table_info("{table}")')]
    finally:
        connection.close()
    if not rows:
        raise RuntimeError(f"{Path(db_path).name} has no GrainWt value.")
    last = dict(zip(col_names, rows[-1]))
    harvest = str(last.get(date_col or ""))[:10] if date_col else ""
    return harvest, float(last["GrainWt"]) * 10.0


def _artifact_stem(plan: Plan, *, soil_scenario: str, member_tag: str) -> str:
    dens = _number(plan.density_per_m2).replace(".", "p")
    nit = _number(plan.fertilizer_n_kg_ha).replace(".", "p")
    soil = soil_scenario.replace("/", "_").replace(" ", "_")
    return f"katumani_{plan.sowing_date}_d{dens}_n{nit}_s{soil}_{member_tag}"


def simulation_apsimx_path(
    plan: Plan,
    *,
    soil_scenario: str | None = None,
    member_tag: str = "m00",
) -> Path:
    name = soil_scenario if soil_scenario is not None else active_scenario_name()
    stem = _artifact_stem(plan, soil_scenario=name, member_tag=member_tag)
    return ROOT / "outputs" / "apsim" / f"{stem}.apsimx"


def simulation_db_path(
    plan: Plan,
    *,
    soil_scenario: str | None = None,
    member_tag: str = "m00",
) -> Path:
    return simulation_apsimx_path(plan, soil_scenario=soil_scenario, member_tag=member_tag).with_suffix(".db")


def plan_db_path(plan: Plan, *, soil_scenario: str | None = None, member_tag: str = "m00") -> Path:
    """Database path for the single-member scoring run."""
    return simulation_db_path(plan, soil_scenario=soil_scenario, member_tag=member_tag)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


@contextmanager
def _apsim_lock(timeout: float = 7200):
    """One Models.exe run at a time (Windows-friendly lock file)."""
    lock = ROOT / "outputs" / "apsim" / ".models.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.close(fd)
            break
        except FileExistsError:
            if lock.is_file():
                try:
                    holder = int(lock.read_text(encoding="ascii").strip())
                    if holder != os.getpid() and not _pid_alive(holder):
                        lock.unlink(missing_ok=True)
                        continue
                except (ValueError, OSError):
                    pass
            if time.time() - started > timeout:
                raise TimeoutError(f"Timed out waiting for APSIM lock ({lock.name}).")
            time.sleep(1.5)
    try:
        yield
    finally:
        try:
            lock.unlink(missing_ok=True)
        except OSError:
            pass


def _run_one_member(plan: Plan, met_path: Path, *, soil_scenario: str | None, member_tag: str) -> float:
    exe = models_exe()
    met_path = Path(met_path)
    if not met_path.is_file():
        raise RuntimeError(f"APSIM was not run. Season weather file is missing: {met_path}")
    work = ROOT / "outputs" / "apsim"
    soil = soil_scenario if soil_scenario is not None else active_scenario_name()
    dest = simulation_apsimx_path(plan, soil_scenario=soil, member_tag=member_tag)
    write_plan_file(apsimx_path(), dest, plan, met_path, soil_scenario=soil_scenario)
    with _apsim_lock():
        completed = subprocess.run([str(exe), str(dest)], cwd=str(work), capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(f"Models.exe failed ({completed.returncode}). {detail[-500:]}")
    db_path = dest.with_suffix(".db")
    if not db_path.is_file():
        raise RuntimeError(f"Models.exe did not write {db_path.name}.")
    return yield_kg_ha(db_path)


def _percentiles(values: list[float]) -> tuple[float, float, float]:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0], ordered[0], ordered[0]
    import numpy as np

    arr = np.asarray(ordered, dtype=float)
    return float(np.median(arr)), float(np.percentile(arr, 10, method="linear")), float(np.percentile(arr, 90, method="linear"))


def _run_apsim(plan: Plan, met_paths: list[Path], *, soil_scenario: str | None = None) -> SimulationResult:
    if len(met_paths) == 1:
        value = _run_one_member(plan, met_paths[0], soil_scenario=soil_scenario, member_tag="m00")
        return SimulationResult(
            per_member_yields_kg_ha=[value],
            median=value,
            p10=value,
            p90=value,
            notes="APSIM Models.exe single member.",
        )
    workers = int(os.environ.get("AGRISAGE_APSIM_WORKERS", max(1, (os.cpu_count() or 2) - 1)))
    workers = max(1, workers)
    yields: list[float] = [0.0] * len(met_paths)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                _run_one_member,
                plan,
                met,
                soil_scenario=soil_scenario,
                member_tag=f"m{index:02d}",
            ): index
            for index, met in enumerate(met_paths)
        }
        for future in as_completed(futures):
            index = futures[future]
            yields[index] = future.result()
    median, p10, p90 = _percentiles(yields)
    return SimulationResult(
        per_member_yields_kg_ha=yields,
        median=median,
        p10=p10,
        p90=p90,
        notes=f"APSIM Models.exe {len(met_paths)} members, pool size {workers}.",
    )


def _stub(plan: Plan) -> SimulationResult:
    apsimx = apsimx_path()
    if not apsimx.is_file():
        raise FileNotFoundError(f"APSIM file from config/site.yaml apsimx is missing: {apsimx}")
    base = 1500.0 + plan.density_per_m2 * 100.0
    yields = [base + index * 10.0 for index in range(25)]
    ordered = sorted(yields)
    return SimulationResult(
        per_member_yields_kg_ha=yields,
        median=float(statistics.median(ordered)),
        p10=ordered[2],
        p90=ordered[22],
        notes=f"Stub yields. APSIM has not been run. Configured file: {apsimx.name}.",
    )


def run_plan(
    plan: Plan,
    weather_files: list[str] | None = None,
    *,
    stub: bool = False,
    soil_scenario: str | None = None,
) -> SimulationResult:
    """Run the plan in APSIM. stub=True keeps the fixed numbers used by tests."""
    if stub:
        return _stub(plan)
    if not weather_files:
        raise RuntimeError("APSIM was not run. No season .met file was given.")
    paths = [Path(item) for item in weather_files]
    return _run_apsim(plan, paths, soil_scenario=soil_scenario)
