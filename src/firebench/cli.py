# pylint: disable=too-many-lines
import json
import logging
import os
import re
import tempfile
from collections.abc import Iterator, Mapping
from importlib import import_module
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlretrieve

import click


class _LazyBenchmarkRegistry(Mapping[str, dict]):
    def __init__(self) -> None:
        self._registry = None

    def _load(self) -> dict:
        if self._registry is None:
            self._registry = import_module(".benchmarks", __package__).AVAIL_BENCHMARKS
        return self._registry

    def __getitem__(self, key: str) -> dict:
        return self._load()[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._load())

    def __len__(self) -> int:
        return len(self._load())


AVAIL_BENCHMARKS: Mapping[str, dict] = _LazyBenchmarkRegistry()

logger = logging.getLogger(__name__)


def configure_logging(*args, **kwargs):
    """Load and call the logging configuration helper on demand."""
    return import_module(".tools.logging_config", __package__).configure_logging(*args, **kwargs)


def save_comparison_as_table(*args, **kwargs):
    """Load and call the comparison-table writer on demand."""
    return import_module(".metrics.table", __package__).save_comparison_as_table(*args, **kwargs)


def plot_from_config(*args, **kwargs):
    """Load and call the plotting entry point on demand."""
    return import_module(".plotting", __package__).plot_from_config(*args, **kwargs)


REPORT_PATH = Path("firebench_report.md")
FIGURES_DIR = Path("figures")

FIREBENCH_BANNER = (
    "\b"
    + r"""
 (     (    (                      )            )  
 )\ )  )\ ) )\ )       (        ( /(    (    ( /(  
(()/( (()/((()/( (   ( )\  (    )\())   )\   )\()) 
 /(_)) /(_))/(_)))\  )((_) )\  ((_)\  (((_) ((_)\  
(_))_|(_)) (_)) ((_)((_)_ ((_)  _((_) )\___  _((_) 
| |_  |_ _|| _ \| __|| _ )| __|| \| |((/ __|| || | 
| __|  | | |   /| _| | _ \| _| | .` | | (__ | __ | 
|_|   |___||_|_\|___||___/|___||_|\_|  \___||_||_|                                                                                          
"""
)


@click.group(help=FIREBENCH_BANNER)
def main() -> None:
    pass


def _normalize_case_id(case: str) -> str:
    case_id = str(case).strip()
    if case_id.isdigit():
        return case_id.zfill(3)
    return case_id


def _resolve_case_id(case: str) -> str:
    case_id = _normalize_case_id(case)
    if case_id in AVAIL_BENCHMARKS:
        return case_id

    for registered_case_id, case_info in AVAIL_BENCHMARKS.items():
        if case_id == case_info.get("short_name"):
            return registered_case_id

    return case_id


def _get_case_info(case: str) -> tuple[str, dict]:
    case_id = _resolve_case_id(case)
    try:
        return case_id, AVAIL_BENCHMARKS[case_id]
    except KeyError as exc:
        raise click.UsageError(
            f"Unknown benchmark case '{case}'. Use 'firebench list' to see available cases."
        ) from exc


def _get_default(case_info: dict, key: str):
    return case_info.get("default_options", {}).get(key)


def _get_case_data(case: str) -> tuple[str, dict, dict]:
    case_id, case_info = _get_case_info(case)
    data_versions = case_info.get("data", {})
    if not data_versions:
        raise click.UsageError(f"No data downloads are registered for benchmark case '{case_id}'.")
    return case_id, case_info, data_versions


def _filename_from_url(url: str) -> str:
    filename = Path(urlparse(url).path).name
    if not filename:
        raise click.UsageError(f"Could not infer a file name from download URL: {url}")
    return filename


def _download_with_progress(url: str, output_path: Path) -> None:
    progress_bar = None
    previous_bytes = 0

    def reporthook(block_count: int, block_size: int, total_size: int) -> None:
        nonlocal progress_bar, previous_bytes

        if progress_bar is None:
            progress_length = total_size if total_size > 0 else None
            progress_bar = click.progressbar(
                length=progress_length,
                label=f"Downloading {output_path.name}",
            )
            progress_bar.__enter__()

        downloaded_bytes = block_count * block_size
        if total_size > 0:
            downloaded_bytes = min(downloaded_bytes, total_size)
        delta = downloaded_bytes - previous_bytes
        if delta > 0:
            progress_bar.update(delta)
            previous_bytes = downloaded_bytes

    try:
        urlretrieve(url, output_path, reporthook=reporthook)
    finally:
        if progress_bar is not None:
            progress_bar.__exit__(None, None, None)


def _echo_cases() -> None:
    click.echo("ID   Short name   Documentation")
    for case_id, case_info in sorted(AVAIL_BENCHMARKS.items()):
        short_name = case_info.get("short_name", "")
        click.echo(f"{case_id}  {short_name}  {case_info['url']}")


def _format_target_datetime(value) -> str:
    return value.isoformat(timespec="minutes")


def _format_norm_param_m(kpi: dict) -> str:
    value = kpi.get("value_norm_param_m")
    if value is None:
        return kpi.get("value_norm_param_m_definition") or ""
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def _format_kpi_weight(kpi: dict) -> str:
    weight = kpi.get("weight")
    return "" if weight is None else str(weight)


def _describe_target(target_describer, target: str | None, obs_data: Path | None = None) -> dict:
    if target is None:
        return target_describer()
    if obs_data is None:
        return target_describer(target)
    try:
        return target_describer(target, obs_data=obs_data)
    except TypeError as exc:
        if "obs_data" not in str(exc):
            raise
        return target_describer(target)


def _echo_case_targets(case: str, target: str | None = None, obs_data: Path | None = None) -> None:
    case_id, case_info = _get_case_info(case)
    click.echo(f"ID: {case_id}")
    click.echo(f"Short name: {case_info.get('short_name', '')}")
    click.echo(f"Documentation: {case_info['url']}")

    target_describer = case_info.get("target_describer")
    if target_describer is None:
        click.echo("No benchmark targets are registered.")
        return

    try:
        target_info = _describe_target(target_describer, target, obs_data)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc
    if target is not None:
        click.echo(f"Benchmark target: {target_info['target']}")
        if not target_info.get("aggregated", True):
            click.echo("Aggregation: none (individual KPI scores only)")
        if target_info.get("period"):
            click.echo("")
            click.echo("Temporal period")
            click.echo(f"Target: {target_info['period']['target']}")
            click.echo(f"Start: {_format_target_datetime(target_info['period']['start'])}")
            click.echo(f"End: {_format_target_datetime(target_info['period']['end'])}")

        click.echo("")
        click.echo("KPI groups")
        for flag, description in target_info["kpi_groups"].items():
            click.echo(f"{flag}: {description}")

        if target_info.get("perimeters"):
            click.echo("")
            click.echo("Perimeters")
            click.echo("Time")
            for perimeter in target_info["perimeters"]:
                click.echo(perimeter["time"])

        if target_info.get("weather_stations"):
            click.echo("")
            click.echo("Weather stations")
            click.echo("Variable   Stations   Trusted stations")
            for station_info in target_info["weather_stations"]:
                click.echo(
                    f"{station_info['variable']}  "
                    f"{station_info['stations']}  "
                    f"{station_info['trusted_stations']}"
                )

        click.echo("")
        click.echo("KPIs")
        click.echo("ID   KPI   Weight   value_norm_param_m")
        for kpi in target_info["kpis"]:
            norm_param = _format_norm_param_m(kpi)
            weight = _format_kpi_weight(kpi)
            click.echo(f"{kpi['id']}  {kpi['name']}  {weight}  {norm_param}")
        return

    click.echo("")
    click.echo("Standalone targets")
    for standalone_target, description in target_info["standalone_targets"].items():
        click.echo(f"{standalone_target}: {description}")

    click.echo("")
    click.echo("Period targets")
    click.echo(f"Syntax: {target_info['period_target_syntax']} (for example, H013_BPT or P02_W)")
    click.echo("")
    click.echo("Available periods")
    click.echo("Target   Start   End")
    for period in target_info["periods"]:
        click.echo(
            f"{period['target']}  "
            f"{_format_target_datetime(period['start'])}  "
            f"{_format_target_datetime(period['end'])}"
        )

    click.echo("")
    click.echo("Combinable flags")
    for flag, description in target_info["kpi_groups"].items():
        click.echo(f"{flag}: {description}")


def _get_model_name(model_output: Path, name: str) -> str:
    if name:
        return name
    return model_output.stem


def _render_report_target_information(target: str, target_info: dict | None = None) -> str:
    lines = [
        "## Benchmark target information",
        f"Benchmark target: {target_info['target'] if target_info is not None else target}",
    ]

    if target_info is None:
        return "\n".join(lines)

    if not target_info.get("aggregated", True):
        lines.append("Aggregation: none (individual KPI scores only)")

    if target_info.get("period"):
        lines.extend(
            [
                "",
                "### Temporal period",
                f"Target: {target_info['period']['target']}",
                f"Start: {_format_target_datetime(target_info['period']['start'])}",
                f"End: {_format_target_datetime(target_info['period']['end'])}",
            ]
        )

    lines.extend(["", "### KPI groups"])
    for flag, description in target_info["kpi_groups"].items():
        lines.append(f"- {flag}: {description}")

    if target_info.get("perimeters"):
        lines.extend(["", "### Perimeters", "| Time |", "| --- |"])
        for perimeter in target_info["perimeters"]:
            lines.append(f"| {perimeter['time']} |")

    if target_info.get("weather_stations"):
        lines.extend(
            [
                "",
                "### Weather stations",
                "| Variable | Stations | Trusted stations |",
                "| --- | --- | --- |",
            ]
        )
        for station_info in target_info["weather_stations"]:
            lines.append(
                f"| {station_info['variable']} | "
                f"{station_info['stations']} | "
                f"{station_info['trusted_stations']} |"
            )

    if target_info.get("kpis"):
        lines.extend(
            [
                "",
                "### KPIs",
                "| ID | KPI | Weight | value_norm_param_m |",
                "| --- | --- | --- | --- |",
            ]
        )
        for kpi in target_info["kpis"]:
            norm_param = _format_norm_param_m(kpi)
            weight = _format_kpi_weight(kpi)
            lines.append(f"| {kpi['id']} | {kpi['name']} | {weight} | {norm_param} |")

    return "\n".join(lines)


def _render_report_figures(figures: list[dict] | None = None) -> str:
    if not figures:
        return ""

    lines = []
    for figure in figures:
        lines.extend(
            [
                f"### {figure['title']}",
                '<p align="center">',
                f'  <img src="{Path(figure["path"]).as_posix()}" alt="{figure["alt"]}">',
                "</p>",
                "",
            ]
        )
    return "\n".join(lines)


def _render_report_skeleton(
    benchmark_name: str,
    model_name: str,
    target: str,
    target_info: dict | None = None,
    figures: list[dict] | None = None,
) -> str:
    target_information = _render_report_target_information(target, target_info)
    report_figures = _render_report_figures(figures)
    return f"""# Report {benchmark_name} for {model_name}
{target_information}

## Submitters' comments
This section is reserved for the model users who have submitted the model output to this benchmark.
### Short model description and keywords
### Setup/Configuration
### Inputs
### Post-processing
### FireBench adapter used
## FireBench Team comments
This section is reserved to the FireBench team validating this benchmark results
## Results
{report_figures}"""


def _check_report_skeleton_paths(overwrite: bool) -> None:
    if REPORT_PATH.exists() and not overwrite:
        raise click.UsageError(f"Report file already exists: {REPORT_PATH}. Use --overwrite to replace it.")
    if FIGURES_DIR.exists() and not FIGURES_DIR.is_dir():
        raise click.UsageError(f"Figures path exists and is not a directory: {FIGURES_DIR}")


def _write_report_skeleton(
    benchmark_name: str,
    model_name: str,
    target: str,
    target_info: dict | None = None,
    figures: list[dict] | None = None,
) -> None:
    FIGURES_DIR.mkdir(exist_ok=True)
    REPORT_PATH.write_text(
        _render_report_skeleton(benchmark_name, model_name, target, target_info, figures),
        encoding="utf-8",
    )


def _create_report_figures(
    case_info: dict,
    model_output: Path,
    obs_data: Path,
    target: str,
    target_info: dict | None,
) -> list[dict]:
    report_figure_func = case_info.get("report_figure_func")
    if report_figure_func is None:
        return []
    try:
        return report_figure_func(
            model_output=model_output,
            obs_data=obs_data,
            benchmark_target=target,
            target_info=target_info,
            output_dir=FIGURES_DIR,
        )
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc


def _read_multirun_config(config_path: Path) -> dict:
    if config_path.suffix.lower() not in {".yml", ".yaml"}:
        raise click.UsageError("Multirun config must be a .yml or .yaml file.")
    if not config_path.is_file():
        raise click.UsageError(f"Multirun config file does not exist: {config_path}")

    yaml = import_module("yaml")

    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise click.UsageError(f"Invalid YAML config: {exc}") from exc
    if not isinstance(config, dict):
        raise click.UsageError("Multirun config must contain a YAML mapping.")
    return config


def _resolve_config_relative_path(config_dir: Path, value: str | Path | None) -> Path | None:
    if value is None:
        return None
    path = Path(value)
    if path.is_absolute():
        return path
    return config_dir / path


def _slugify_model_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "model"


def _validate_multirun_models(config: dict, config_dir: Path) -> list[dict]:
    models = config.get("models")
    if not isinstance(models, list) or len(models) < 2:
        raise click.UsageError("Multirun config requires at least two models.")

    resolved_models = []
    used_slugs = set()
    for index, model in enumerate(models, start=1):
        if not isinstance(model, dict):
            raise click.UsageError(f"Model entry {index} must be a YAML mapping.")
        name = model.get("name")
        model_output = model.get("model_output")
        if not name:
            raise click.UsageError(f"Model entry {index} requires a name.")
        if not model_output:
            raise click.UsageError(f"Model entry {index} requires model_output.")

        resolved_model_output = _resolve_config_relative_path(config_dir, model_output)
        if not resolved_model_output.is_file():
            raise click.UsageError(f"Model output file does not exist: {resolved_model_output}")

        slug = _slugify_model_name(str(name))
        if slug in used_slugs:
            raise click.UsageError(f"Duplicate model output slug '{slug}'. Use distinct model names.")
        used_slugs.add(slug)
        resolved_models.append(
            {
                "name": str(name),
                "model_output": resolved_model_output,
                "slug": slug,
            }
        )
    return resolved_models


def _resolve_multirun_config(config_path: Path) -> dict:
    config_path = config_path.resolve()
    config = _read_multirun_config(config_path)
    config_dir = config_path.parent

    case = config.get("case")
    target = config.get("target")
    if not case:
        raise click.UsageError("Multirun config requires case.")
    if not target:
        raise click.UsageError("Multirun config requires target.")

    selected_case_id, case_info = _get_case_info(str(case))
    target = str(target)
    target_normalizer = case_info.get("target_normalizer")
    if target_normalizer is not None:
        try:
            target = target_normalizer(target)
        except ValueError as exc:
            raise click.UsageError(str(exc)) from exc

    output_dir = _resolve_config_relative_path(config_dir, config.get("output_dir")) or config_dir
    obs_data = _resolve_config_relative_path(config_dir, config.get("obs_data")) or _get_default(
        case_info, "obs_data"
    )
    comparison_report = config.get("comparison_score_card_report", "comparison_scorecard.pdf")
    comparison_report = Path(comparison_report)
    if not comparison_report.is_absolute():
        comparison_report = output_dir / comparison_report

    return {
        "case_id": selected_case_id,
        "case_info": case_info,
        "target": target,
        "output_dir": output_dir,
        "overwrite": bool(config.get("overwrite", False)),
        "verbose": config.get("verbose", _get_default(case_info, "verbose")),
        "no_console": bool(config.get("no_console", False)),
        "obs_data": obs_data,
        "full_name": bool(config.get("full_name", False)),
        "comparison_include_kpis": bool(config.get("comparison_include_kpis", False)),
        "comparison_score_card_report": comparison_report,
        "run_options": _benchmark_run_options(
            case_info, {key: config.get(key) for key in ("mae_half_score_pp", "event_tolerance_seconds")}
        ),
        "models": _validate_multirun_models(config, config_dir),
    }


def _benchmark_run_options(case_info: dict, values: dict, *, require: bool = True) -> dict:
    """Forward only options declared by the selected benchmark."""
    options = {key: value for key, value in values.items() if value is not None}
    unsupported = options.keys() - set(case_info.get("run_options", ()))
    if unsupported:
        flags = ", ".join("--" + key.replace("_", "-") for key in sorted(unsupported))
        raise click.UsageError(f"{flags} is not supported by this benchmark.")
    if require:
        for key in case_info.get("required_run_options", ()):
            if key not in options:
                raise click.UsageError(f"--{key.replace('_', '-')} is required for this benchmark.")
    return options


@main.command()
@click.argument("case", type=str)
@click.argument("target", type=str)
@click.argument(
    "model_output",
    type=click.Path(dir_okay=False, path_type=Path),
)
@click.option(
    "-n",
    "--name",
    default="",
    help="Name of the evaluated model/configuration.",
)
@click.option(
    "-o",
    "--overwrite",
    is_flag=True,
    help="Overwrite existing results if present.",
)
@click.option(
    "-s",
    "--sign",
    nargs=2,
    metavar="KEYID SIGNER",
    help="Sign with Verification Level (VL) using KEYID and SIGNER.",
)
@click.option(
    "-v",
    "--verbose",
    default=None,
    type=int,
    help="Verbosity 0: critical, 1: error, 2: warning, 3: info, 4+: debug.",
)
@click.option(
    "--log-file",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to log file.",
)
@click.option("--no-console", is_flag=True, help="Disable console logging.")
@click.option(
    "--obs-data",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to the benchmark observational HDF5 file.",
)
@click.option(
    "--output-json",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to write benchmark JSON results.",
)
@click.option(
    "--score-card-report",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to write the score card PDF.",
)
@click.option(
    "--full-name",
    "--full_name",
    is_flag=True,
    help="Use full benchmark IDs and KPI names in the score-card PDF.",
)
@click.option(
    "--no-run",
    is_flag=True,
    help="Build registries and print selected groups/benchmarks without running metrics.",
)
@click.option(
    "--report",
    is_flag=True,
    help="Create firebench_report.md and the figures directory for the benchmark run.",
)
@click.option(
    "--mae-half-score-pp",
    type=float,
    default=None,
    help="FMC: positive MAE in percentage points scoring 50 (required for FMC runs).",
)
@click.option(
    "--event-tolerance-seconds",
    type=float,
    default=None,
    help="FMC: maximum model/sample time offset (default: 3600 seconds).",
)
def run(
    case: str,
    target: str,
    model_output: Path,
    name: str,
    overwrite: bool,
    sign: tuple[str, str] | None,
    verbose: int | None,
    log_file: Path | None,
    no_console: bool,
    obs_data: Path | None,
    output_json: Path | None,
    score_card_report: Path | None,
    full_name: bool,
    no_run: bool,
    report: bool,
    mae_half_score_pp: float | None,
    event_tolerance_seconds: float | None,
) -> None:
    """
    Run a benchmark target against model std HDF5 output.
    """
    selected_case_id, case_info = _get_case_info(case)
    target_normalizer = case_info.get("target_normalizer")
    if target_normalizer is not None:
        try:
            target = target_normalizer(target)
        except ValueError as exc:
            raise click.UsageError(str(exc)) from exc

    run_options = _benchmark_run_options(
        case_info,
        {
            "mae_half_score_pp": mae_half_score_pp,
            "event_tolerance_seconds": event_tolerance_seconds,
        },
        require=not no_run,
    )
    if not no_run and obs_data is None and _get_default(case_info, "obs_data") is None:
        raise click.UsageError("--obs-data is required for this benchmark.")

    verbose = verbose if verbose is not None else _get_default(case_info, "verbose")
    log_file = log_file or _get_default(case_info, "log_file")
    obs_data = obs_data or _get_default(case_info, "obs_data")
    output_json = output_json or _get_default(case_info, "output_json")
    score_card_report = score_card_report or _get_default(case_info, "score_card_report")

    configure_logging(verbose, use_console=not no_console, log_path=log_file)
    logger.info(
        "[CLI] run benchmark case %s target %s with model output: %s",
        selected_case_id,
        target,
        model_output,
    )
    if no_run:
        debug_func = case_info.get("debug_func")
        if debug_func is None:
            raise click.UsageError(f"Benchmark case '{selected_case_id}' does not support --no-run.")
        debug_func(benchmark_target=target)
        return 0

    if not model_output.is_file():
        raise click.UsageError(f"Model output file does not exist: {model_output}")
    if report:
        _check_report_skeleton_paths(overwrite)
        target_describer = case_info.get("target_describer")
        if target_describer is not None:
            try:
                target_info = _describe_target(target_describer, target, obs_data)
            except ValueError as exc:
                raise click.UsageError(str(exc)) from exc
        else:
            target_info = None

    try:
        case_info["func"](
            model_output,
            benchmark_target=target,
            name=name,
            overwrite=overwrite,
            sign=sign,
            obs_data=obs_data,
            output_json=output_json,
            score_card_report=score_card_report,
            score_card_full_name=full_name,
            **run_options,
        )
    except (ValueError, OSError, KeyError) as exc:
        raise click.ClickException(str(exc)) from exc
    if report:
        report_figures = _create_report_figures(
            case_info=case_info,
            model_output=model_output,
            obs_data=obs_data,
            target=target,
            target_info=target_info,
        )
        _write_report_skeleton(
            benchmark_name=case_info["name"],
            model_name=_get_model_name(model_output, name),
            target=target,
            target_info=target_info,
            figures=report_figures,
        )
    return 0


@main.command()
@click.argument(
    "config",
    type=click.Path(dir_okay=False, path_type=Path),
)
def multirun(config: Path) -> None:
    """
    Run one benchmark target against multiple model outputs from a YAML config.
    """
    resolved_config = _resolve_multirun_config(config)
    case_info = resolved_config["case_info"]
    output_dir = resolved_config["output_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)

    comparison_report = resolved_config["comparison_score_card_report"]
    comparison_report.parent.mkdir(parents=True, exist_ok=True)
    if comparison_report.exists() and not resolved_config["overwrite"]:
        raise click.UsageError(
            f"Comparison score card report already exists: {comparison_report}. "
            "Set overwrite: true to replace it."
        )

    results = []
    for model in resolved_config["models"]:
        output_json = output_dir / f"{model['slug']}_rslt.json"
        score_card_report = output_dir / f"{model['slug']}_scorecard.pdf"
        log_file = output_dir / f"{model['slug']}.log"
        configure_logging(
            resolved_config["verbose"],
            use_console=not resolved_config["no_console"],
            log_path=log_file,
        )
        logger.info(
            "[CLI] multirun benchmark case %s target %s with model output: %s",
            resolved_config["case_id"],
            resolved_config["target"],
            model["model_output"],
        )
        result = case_info["func"](
            model["model_output"],
            benchmark_target=resolved_config["target"],
            name=model["name"],
            overwrite=resolved_config["overwrite"],
            sign=None,
            obs_data=resolved_config["obs_data"],
            output_json=output_json,
            score_card_report=score_card_report,
            score_card_full_name=resolved_config["full_name"],
            **resolved_config["run_options"],
        )
        if not result or "score_card" not in result:
            raise click.UsageError(
                f"Benchmark result for model '{model['name']}' did not include a score card."
            )
        results.append(result)

    save_comparison_as_table(
        comparison_report,
        results,
        include_kpis=resolved_config["comparison_include_kpis"],
        full_name=resolved_config["full_name"],
    )
    click.echo(f"Wrote {comparison_report}")


@main.command("list")
@click.argument("case", required=False, type=str)
@click.argument("target", required=False, type=str)
@click.option(
    "--obs-data",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to the observational HDF5 file for target data summaries.",
)
def list_cases(case: str | None, target: str | None, obs_data: Path | None) -> None:
    """
    List available benchmarks or targets for a benchmark case.
    """
    if case:
        _echo_case_targets(case, target, obs_data)
        return 0
    _echo_cases()
    return 0


@main.command()
@click.argument(
    "config",
    type=click.Path(dir_okay=False, path_type=Path),
)
def plot(config: Path) -> None:
    """
    Generate plots from a TOML configuration file.
    """
    written = plot_from_config(config)
    for output_path in written:
        click.echo(f"Wrote {output_path}")
    return 0


@main.group()
def data() -> None:
    """
    Download benchmark data.
    """
    pass


@data.command("list")
def data_list_cases() -> None:
    """
    List all available benchmarks.
    """
    _echo_cases()
    return 0


@data.command("versions")
@click.argument("case", type=str)
def data_versions(case: str) -> None:
    """
    List available data versions for a benchmark case.
    """
    case_id, case_info, data_by_version = _get_case_data(case)
    click.echo(f"{case_id}  {case_info['name']}")
    for version in data_by_version:
        click.echo(f"  {version}")
    return 0


@data.command("get")
@click.argument("case", type=str)
@click.option("--version", default="latest", show_default=True, help="Data version to download.")
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("."),
    show_default=True,
    help="Directory where the downloaded archive will be saved.",
)
def data_get(case: str, version: str, output_dir: Path) -> None:
    """
    Download data for a benchmark case.
    """
    case_id, _, data_by_version = _get_case_data(case)
    if version not in data_by_version:
        available_versions = ", ".join(data_by_version)
        raise click.UsageError(
            f"Unknown data version '{version}' for benchmark case '{case_id}'. "
            f"Available versions: {available_versions}"
        )

    url = data_by_version[version]
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / _filename_from_url(url)
    click.echo(f"Downloading case {case_id} data version {version} to {output_path}")
    _download_with_progress(url, output_path)
    click.echo(f"Downloaded {output_path}")
    return 0


@data.command("synoptic")
@click.option("--bbox", required=True, help="Domain as lon_min,lat_min,lon_max,lat_max (degrees).")
@click.option(
    "--start", required=True, help="Window start, ISO 8601 with time zone (e.g. 2021-08-01T00:00Z)."
)
@click.option("--end", required=True, help="Window end, ISO 8601 with time zone.")
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("synoptic.json"),
    show_default=True,
    help="JSON file to write.",
)
@click.option("--overwrite", is_flag=True, help="Replace an existing output file.")
def data_synoptic(bbox: str, start: str, end: str, output: Path, overwrite: bool) -> None:
    """
    Download the Synoptic weather-station time series of a domain and window as one JSON file.

    The file is the raw Synoptic payload that the weather QC pipeline reads ('firebench wx-qc
    process', or the 'synoptic_json' source of a wx setup). The download uses your own Synoptic
    token: see 'firebench keys set synoptic'.
    """
    if output.exists() and not overwrite:
        raise click.UsageError(f"{output} already exists; use --overwrite to replace it")
    setup_module = _wx_setup_module()
    try:
        start_time = setup_module.parse_utc(start, "--start")
        end_time = setup_module.parse_utc(end, "--end")
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc
    domain = _parse_bbox_option(bbox)
    keys_module = _keys_module()
    resolution = keys_module.resolve_key("synoptic")
    if resolution.value is None:
        raise click.ClickException(keys_module.missing_key_message(resolution))
    synoptic = import_module(".acquisition.synoptic", __package__)
    # The client reports its station count and chunks at info level: the download can take minutes.
    configure_logging(3)
    try:
        payload = synoptic.SynopticTimeseriesClient(resolution.value).fetch(domain, start_time, end_time)
    except (synoptic.SynopticError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    stations = payload.get("STATION") or []
    if not stations:
        raise click.ClickException("No weather station observed inside the domain during the window.")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Compact separators: a payload of a hundred stations over weeks is tens of megabytes.
    output.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    click.echo(f"Wrote {output}: {len(stations)} stations, {output.stat().st_size / 1e6:.1f} MB.")
    return 0


def _parse_window_options(start: str, end: str):
    setup_module = _wx_setup_module()
    try:
        return setup_module.parse_utc(start, "--start"), setup_module.parse_utc(end, "--end")
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc


def _parse_list_option(value: str | None, option: str, known) -> list[str] | None:
    if value is None:
        return None
    items = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [item for item in items if item not in known]
    if unknown or not items:
        raise click.UsageError(f"{option} takes a comma-separated list of: {', '.join(known)}")
    return items


@data.command("firms")
@click.option("--bbox", required=True, help="Domain as lon_min,lat_min,lon_max,lat_max (degrees).")
@click.option(
    "--start", required=True, help="Window start, ISO 8601 with time zone (e.g. 2021-08-01T00:00Z)."
)
@click.option("--end", required=True, help="Window end, ISO 8601 with time zone.")
@click.option(
    "--streams",
    default=None,
    help="Comma-separated satellites: viirs_snpp, viirs_noaa20, viirs_noaa21, modis_terra, modis_aqua. "
    "Default: all.",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("firms.json"),
    show_default=True,
    help="Bundle file to write.",
)
@click.option("--overwrite", is_flag=True, help="Replace an existing output file.")
def data_firms(bbox: str, start: str, end: str, streams: str | None, output: Path, overwrite: bool) -> None:
    """
    Download the VIIRS and MODIS fire detections of a domain and window from NASA FIRMS as one bundle.

    The bundle keeps the CSV FIRMS returned for each request, the overpasses of each satellite
    found in NASA CMR, and every request that failed. It never holds your key. The download uses
    your own FIRMS MAP_KEY: see 'firebench keys set firms'.
    """
    if output.exists() and not overwrite:
        raise click.UsageError(f"{output} already exists; use --overwrite to replace it")
    start_time, end_time = _parse_window_options(start, end)
    domain = _parse_bbox_option(bbox)
    firms = import_module(".acquisition.firms", __package__)
    selected = _parse_list_option(streams, "--streams", list(firms.STREAMS)) or list(firms.STREAMS)
    keys_module = _keys_module()
    resolution = keys_module.resolve_key("firms")
    if resolution.value is None:
        raise click.ClickException(keys_module.missing_key_message(resolution))
    configure_logging(3)
    try:
        bundle = firms.download_firms_bundle(domain, start_time, end_time, selected, resolution.value)
    except ValueError as exc:
        raise click.ClickException(keys_module.redact(str(exc), (resolution.value,))) from exc
    if not any(request["status"] == "ok" for request in bundle["requests"]):
        raise click.ClickException("FIRMS answered no request; nothing was written.")
    firms.write_firms_bundle(bundle, output)
    rows: dict[str, int] = {}
    for request in bundle["requests"]:
        if request["status"] == "ok":
            count = max(0, len(request["csv"].strip().splitlines()) - 1)
            rows[request["product"]] = rows.get(request["product"], 0) + count
    for product, count in rows.items():
        click.echo(f"{product}: {count} detections")
    for stream in selected:
        record = bundle["overpasses"].get(stream, {})
        passes = (
            f"{len(record.get('items', []))} overpasses"
            if record.get("status") == "ok"
            else "no overpasses"
        )
        click.echo(f"{stream}: {passes}")
    for request in bundle["requests"]:
        if request["status"] != "ok":
            click.echo(
                f"failed: {request['product']} from {request['day']}, {request['n_days']} days: "
                f"{request['error']}"
            )
    click.echo(f"Wrote {output}, {output.stat().st_size / 1e6:.1f} MB.")
    return 0


@data.command("goes-fdc")
@click.option("--bbox", required=True, help="Domain as lon_min,lat_min,lon_max,lat_max (degrees).")
@click.option(
    "--start", required=True, help="Window start, ISO 8601 with time zone (e.g. 2021-08-01T00:00Z)."
)
@click.option("--end", required=True, help="Window end, ISO 8601 with time zone.")
@click.option("--platforms", default="east,west", show_default=True, help="Comma-separated: east, west.")
@click.option(
    "--step",
    type=click.Choice(["5", "10", "15", "30", "60"]),
    default="30",
    show_default=True,
    help="Keep one scan per step, in minutes. 5 keeps every scan.",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("goes_fdc"),
    show_default=True,
    help="Directory to write the scans to, laid out like the buckets.",
)
@click.option("--dry-run", is_flag=True, help="List the scans and their size; download nothing.")
def data_goes_fdc(
    bbox: str, start: str, end: str, platforms: str, step: str, output: Path, dry_run: bool
) -> None:
    """
    Download GOES ABI fire detection scans (FDC, CONUS) of a window from the NOAA archive on AWS.

    The bbox only checks the domain; FDCC files cover the continental United States and are kept
    whole. No key is needed. Each platform is resolved to the satellite that served it at the time.
    """
    start_time, end_time = _parse_window_options(start, end)
    _parse_bbox_option(bbox)
    goes = import_module(".acquisition.goes_fdc", __package__)
    selected = _parse_list_option(platforms, "--platforms", list(goes.SWITCHES))
    configure_logging(3)
    try:
        segments = goes.goes_segments(start_time, end_time, selected)
        plan = [
            (segment, goes.select_scans(goes.list_fdc_scans(segment), int(step))) for segment in segments
        ]
    except (ValueError, ConnectionError, FileNotFoundError) as exc:
        raise click.ClickException(str(exc)) from exc
    for segment, scans in plan:
        size = sum(scan.size or 0 for scan in scans) / 1e6
        click.echo(f"{segment.bucket}: {len(scans)} scans, {size:.0f} MB")
    if dry_run:
        return 0
    failed = 0
    for _, scans in plan:
        for fetched in goes.fetch_fdc_scans(scans, output, keep=True):
            failed += fetched.path is None
    click.echo(f"Wrote the scans under {output}" + (f"; {failed} failed" if failed else "") + ".")
    if failed:
        raise click.ClickException(f"{failed} scans could not be downloaded")
    return 0


@data.command("nexrad")
@click.option("--bbox", required=True, help="Domain as lon_min,lat_min,lon_max,lat_max (degrees).")
@click.option(
    "--start", required=True, help="Window start, ISO 8601 with time zone (e.g. 2021-08-17T00:00Z)."
)
@click.option("--end", required=True, help="Window end, ISO 8601 with time zone.")
@click.option(
    "--site",
    "sites",
    default=None,
    help="Comma-separated WSR-88D identifiers (e.g. KDAX,KRGX). Default: list the sites in range and stop.",
)
@click.option(
    "--step",
    type=click.Choice(["0", "5", "10", "15", "30", "60"]),
    default="10",
    show_default=True,
    help="Keep one volume per step, in minutes. 0 keeps every volume.",
)
@click.option(
    "--fields",
    default="DBZH,RHOHV,ZDR,VRADH",
    show_default=True,
    help="Comma-separated Level II moments: DBZH, RHOHV, ZDR, VRADH.",
)
@click.option(
    "--max-height",
    type=click.FloatRange(min=1.0, max=30.0),
    default=20.0,
    show_default=True,
    help="Ceiling of the crop, in km above mean sea level.",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("nexrad.h5"),
    show_default=True,
    help="Standard file to write.",
)
@click.option("--overwrite", is_flag=True, help="Replace an existing output file.")
@click.option("--dry-run", is_flag=True, help="List the volumes and their size; download nothing.")
def data_nexrad(  # pylint: disable=too-many-arguments,too-many-locals
    bbox: str,
    start: str,
    end: str,
    sites: str | None,
    step: str,
    fields: str,
    max_height: float,
    output: Path,
    overwrite: bool,
    dry_run: bool,
) -> None:
    """
    Download NEXRAD Level II volumes of a window from the NOAA archive on AWS into a standard file.

    Each volume is downloaded, cropped to the cells over the domain below the ceiling, written as
    polar sweeps under /spatial_3d/radar/<SITE>, and deleted. No key is needed. Without --site, the
    command lists the sites within 230 km of the domain. Reading needs the 'radar' extra:
    pip install 'firebench[radar]'.
    """
    start_time, end_time = _parse_window_options(start, end)
    domain = _parse_bbox_option(bbox)
    nexrad = import_module(".acquisition.nexrad", __package__)
    if sites is None:
        in_range = nexrad.sites_in_range(domain)
        if not in_range:
            raise click.ClickException("No WSR-88D site is within 230 km of the domain.")
        for site, distance in in_range:
            click.echo(f"{site.icao}  {site.name}, {site.state or site.country}: {distance:.0f} km")
        return 0
    selected = _parse_list_option(sites, "--site", list(nexrad.nexrad_sites()))
    radar = import_module(".standardize.radar", __package__)
    moments = _parse_list_option(fields, "--fields", list(radar.FIELDS))
    if output.exists() and not overwrite and not dry_run:
        raise click.UsageError(f"{output} already exists; use --overwrite to replace it")
    configure_logging(3)
    try:
        plan = [
            (icao, nexrad.select_volumes(nexrad.list_volumes(icao, start_time, end_time), int(step)))
            for icao in selected
        ]
    except (ValueError, ConnectionError, FileNotFoundError) as exc:
        raise click.ClickException(str(exc)) from exc
    for icao, volumes in plan:
        size = sum(volume.size or 0 for volume in volumes) / 1e6
        click.echo(f"{icao}: {len(volumes)} volumes, {size:.0f} MB")
    if dry_run:
        return 0
    files = import_module(".standardize.files", __package__)
    h5 = files.new_std_file(str(output), "FireBench data nexrad", overwrite=True)
    try:
        with tempfile.TemporaryDirectory(prefix="nexrad-") as scratch:
            for icao, volumes in plan:
                if not volumes:
                    click.echo(f"{icao}: no volume in the window")
                    continue
                group = radar.standardize_nexrad_level2(
                    nexrad.fetch_volumes(volumes, Path(scratch)),
                    h5,
                    site=icao,
                    bbox=domain,
                    start=start_time,
                    end=end_time,
                    fields=moments,
                    max_height=max_height * 1000.0,
                    time_step_min=int(step),
                )
                failed = json.loads(group.attrs["failed"])
                click.echo(
                    f"{icao}: {len(group['volumes']['time'])} volumes read, {len(group['time'])} sweeps"
                    + (f", {len(failed)} failed" if failed else "")
                )
    except (ValueError, ImportError) as exc:
        h5.close()
        output.unlink(missing_ok=True)
        raise click.ClickException(str(exc)) from exc
    h5.close()
    click.echo(f"Wrote {output}, {output.stat().st_size / 1e6:.1f} MB.")
    return 0


@main.group("wx-qc", invoke_without_command=True, no_args_is_help=False)
@click.pass_context
def wx_qc(context: click.Context) -> None:
    """
    Launch the weather-station quality-control GUI.

    Review a FireBench weather-station HDF5 file, record station and
    observation decisions, restore JSON sessions, and export cleaned data.
    A graphical desktop and Tk support are required.
    """
    if context.invoked_subcommand is not None:
        return
    from .tools.wx_qc.app import App

    App().mainloop()


@wx_qc.command("process")
@click.argument("input_json", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--policy", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--candidate", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--manifest", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--log", "log_path", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--overwrite", is_flag=True, help="Replace existing QC artifacts.")
def wx_qc_process(
    input_json: Path,
    policy: Path | None,
    candidate: Path,
    manifest: Path,
    log_path: Path,
    overwrite: bool,
) -> None:
    """Process Synoptic INPUT_JSON into an auditable candidate HDF5."""
    from .tools.wx_qc.pipeline import process_synoptic_json

    try:
        result = process_synoptic_json(
            input_json,
            policy,
            candidate,
            manifest,
            log_path,
            overwrite=overwrite,
        )
    except (OSError, TypeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"Created {candidate} in {result['policy']['normalized'].get('mode', 'review')} mode "
        f"with {result['summary']['actions']} actions "
        f"({result['summary']['pending']} pending of "
        f"{result['summary'].get('review_actions', result['summary']['actions'])} human-review actions, "
        f"{result['summary']['pending_fraction']:.1%}; "
        f"target <{result['summary']['target_pending_fraction']:.1%})."
    )
    click.echo(f"Manifest: {manifest}")
    click.echo(f"Log: {log_path}")


@wx_qc.command("review")
@click.argument("manifest", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def wx_qc_review(manifest: Path) -> None:
    """Open a QC MANIFEST and its candidate HDF5 in the GUI."""
    from .tools.wx_qc.app import App

    App(manifest_path=manifest).mainloop()


@wx_qc.command("finalize")
@click.argument("manifest", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--reviewer", required=True, help="Identity recorded for finalization.")
@click.option("--overwrite", is_flag=True, help="Replace an existing final HDF5.")
def wx_qc_finalize(manifest: Path, output: Path, reviewer: str, overwrite: bool) -> None:
    """Build the final HDF5 after every manifest action is decided."""
    from .tools.wx_qc.pipeline import finalize_manifest

    try:
        result = finalize_manifest(manifest, output, reviewer, overwrite=overwrite)
    except (OSError, TypeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Final HDF5: {result['artifacts']['final_h5']}")


@main.group("case")
def case_group() -> None:
    """
    Benchmark cases defined outside FireBench, by a definition document (schema fb-case-v1).

    'propose' writes a definition for a standard file, 'check' lists what a definition gets wrong
    about a file, and 'run' scores a model output on it. 'template' and 'requirements' write what a
    modeller needs to prepare a model output without the observed values. A definition can be a JSON file, or a
    standard file that holds one (/benchmark_case/definition).
    """


def _case_modules():
    return import_module(".benchmarks.fire_case_definition", __package__), import_module(
        ".benchmarks.fire_case", __package__
    )


def _read_definition(path: Path) -> dict:
    definition_module, _ = _case_modules()
    if path.suffix.lower() in {".h5", ".hdf5"}:
        try:
            definition = definition_module.read_case_definition(path)
        except definition_module.CaseDefinitionError as exc:
            raise click.ClickException(str(exc)) from exc
        if definition is None:
            raise click.ClickException(f"{path} holds no case definition.")
        return definition
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise click.ClickException(f"{path} is not a JSON file: {exc}") from exc


@case_group.command("propose")
@click.argument("std_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--start", help="Start of the case window, ISO 8601 with time zone (default: the data's).")
@click.option("--end", help="End of the case window, ISO 8601 with time zone.")
@click.option("--name", help="Name of the case (default: the file's description).")
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    help="JSON file to write the definition to (default: print it).",
)
def case_propose(
    std_file: Path, start: str | None, end: str | None, name: str | None, output: Path | None
) -> None:
    """Propose a case definition with every family of KPIs STD_FILE allows."""
    definition_module, _ = _case_modules()
    if (start is None) != (end is None):
        raise click.UsageError("Give both --start and --end, or neither.")
    window = _parse_window_options(start, end) if start else None
    try:
        proposal = definition_module.propose_case(std_file, window=window, name=name)
    except definition_module.CaseDefinitionError as exc:
        raise click.ClickException(str(exc)) from exc
    text = json.dumps(proposal["definition"], indent=2, ensure_ascii=False)
    if output is None:
        click.echo(text)
    else:
        output.write_text(text + "\n", encoding="utf-8")
        click.echo(f"Wrote {output}: {len(proposal['definition']['periods'])} periods.")
    for item in proposal["left_out"]:
        click.echo(f"Left out {item['family']}: {item['reason']}", err=True)


@case_group.command("check")
@click.argument("definition", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("std_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def case_check(definition: Path, std_file: Path) -> None:
    """List the problems of DEFINITION against the standard file STD_FILE."""
    definition_module, _ = _case_modules()
    problems = definition_module.check_case(_read_definition(definition), std_file)
    if problems:
        for problem in problems:
            click.echo(f"- {problem}")
        raise click.ClickException(f"{len(problems)} problem(s).")
    click.echo("The definition can be run on this file.")


def _definition_for(definition: str, std_file: Path) -> dict:
    """The definition of DEF, or the one STD_FILE holds when DEF is `-`."""
    if definition == "-":
        return _read_definition(std_file)
    path = Path(definition)
    if not path.is_file():
        raise click.BadParameter(f"{definition} is not a file.", param_hint="DEF")
    return _read_definition(path)


@case_group.command("template")
@click.argument("definition", metavar="DEF", type=str)
@click.argument("std_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("-o", "--output", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--overwrite", is_flag=True, help="Replace an existing template.")
def case_template(definition: str, std_file: Path, output: Path, overwrite: bool) -> None:
    """
    Write the model-output template of the case DEF on the observation file STD_FILE.

    DEF is a JSON file or a standard file holding a definition; `-` reads it from STD_FILE. The
    template has the layout a model output is written on, and no observed value.
    """
    definition_module, _ = _case_modules()
    template_module = import_module(".benchmarks.fire_case_template", __package__)
    try:
        template_module.write_model_output_template(
            std_file, _definition_for(definition, std_file), output, overwrite=overwrite
        )
    except FileExistsError as exc:
        raise click.ClickException(f"{output} exists; give --overwrite to replace it.") from exc
    except (definition_module.CaseDefinitionError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {output}.")


@case_group.command("requirements")
@click.argument("definition", metavar="DEF", type=str)
@click.argument("std_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    help="JSON file to write the requirement list to (default: print it).",
)
def case_requirements(definition: str, std_file: Path, output: Path | None) -> None:
    """
    List what a model output must hold for the case DEF on the observation file STD_FILE.

    DEF is a JSON file or a standard file holding a definition; `-` reads it from STD_FILE.
    """
    definition_module, _ = _case_modules()
    template_module = import_module(".benchmarks.fire_case_template", __package__)
    try:
        document = template_module.case_requirements(_definition_for(definition, std_file), std_file)
    except (definition_module.CaseDefinitionError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False)
    if output is None:
        click.echo(text)
    else:
        output.write_text(text + "\n", encoding="utf-8")
        click.echo(f"Wrote {output}: {len(document['requirements'])} requirements.")


@case_group.command("run")
@click.argument("definition", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("model_output", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--obs",
    "obs_data",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Observation standard file (default: DEFINITION, when it is a standard file).",
)
@click.option(
    "-t", "--target", default="A", show_default=True, help="Benchmark target, for example P02_PW."
)
@click.option("-n", "--name", default="", help="Name of the evaluated model.")
@click.option(
    "--output-json", type=click.Path(dir_okay=False, path_type=Path), default=Path("case_rslt.json")
)
@click.option("--score-card", type=click.Path(dir_okay=False, path_type=Path), default=Path("case.pdf"))
@click.option("-o", "--overwrite", is_flag=True, help="Overwrite existing results if present.")
def case_run(
    definition: Path,
    model_output: Path,
    obs_data: Path | None,
    target: str,
    name: str,
    output_json: Path,
    score_card: Path,
    overwrite: bool,
) -> None:
    """Score MODEL_OUTPUT on the case of DEFINITION."""
    definition_module, case_module = _case_modules()
    if obs_data is None:
        if definition.suffix.lower() not in {".h5", ".hdf5"}:
            raise click.UsageError("Give the observation file with --obs.")
        obs_data = definition
    try:
        case = case_module.load_case(_read_definition(definition), obs_data)
        result = case.run_benchmark(
            model_output,
            target,
            name=name,
            overwrite=overwrite,
            obs_data=obs_data,
            output_json=output_json,
            score_card_report=score_card,
        )
    except (definition_module.CaseDefinitionError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    if result:
        click.echo(
            f"Total score {result['score_card'].get('Score Total')}; wrote {output_json} and {score_card}."
        )


def _thresholds(text: str) -> list[float]:
    try:
        values = [float(item) for item in text.split(",") if item.strip()]
    except ValueError as exc:
        raise click.BadParameter(f"not a list of numbers: {text}") from exc
    if not values:
        raise click.BadParameter("give at least one threshold")
    return values


def _cell(value, digits: int) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


@case_group.command("plume-sweep")
@click.argument("definition", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("model_output", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--obs",
    "obs_data",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Observation standard file (default: DEFINITION, when it is a standard file).",
)
@click.option(
    "--thresholds",
    default="0.01,0.03,0.1,0.3,1,3,10,30,100,300,1000",
    show_default=True,
    help="Tracer thresholds to try, in ug/m^3, separated by commas.",
)
@click.option(
    "--min-dbz",
    type=float,
    default=None,
    help="Reflectivity of the radar's plume mask for the sweep (default: radar.toml's).",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, path_type=Path),
    help="JSON file to write the sweep to.",
)
def case_plume_sweep(
    definition: Path,
    model_output: Path,
    obs_data: Path | None,
    thresholds: str,
    min_dbz: float | None,
    output: Path | None,
) -> None:
    """
    Score the radar plume sections of MODEL_OUTPUT on the case of DEFINITION at each tracer threshold.

    It prints the IoU of both plume masks pooled over every section and volume, and the threshold where
    it is largest. Scores use the fixed `tracer_threshold` of fire_case.toml: a threshold far from it
    says how much the model's plume concentration is off, for example its emissions.
    """
    definition_module, case_module = _case_modules()
    if obs_data is None:
        if definition.suffix.lower() not in {".h5", ".hdf5"}:
            raise click.UsageError("Give the observation file with --obs.")
        obs_data = definition
    import h5py  # pylint: disable=import-outside-toplevel

    try:
        case = case_module.load_case(_read_definition(definition), obs_data)
        with h5py.File(model_output, "r") as model_h5, h5py.File(obs_data, "r") as obs_h5:
            sweep = case.radar_plume_threshold_sweep(
                model_h5, obs_h5, _thresholds(thresholds), min_dbz=min_dbz
            )
    except (definition_module.CaseDefinitionError, ValueError, KeyError) as exc:
        raise click.ClickException(str(exc)) from exc
    if sweep is None:
        raise click.ClickException("The case has no radar plume family.")
    click.echo(f"Radar plume mask at {sweep['min_dbz']:g} dBZ; tracer thresholds in {sweep['units']}.")
    for item in sweep["items"]:
        click.echo(f"\n{item['section']} {item['period']}: {item['n_volumes']} volumes")
        if item["problem"]:
            click.echo(f"  {item['problem']}")
            continue
        values = item["values"]
        click.echo(f"  {'threshold':>10} {'IoU':>6} {'top m':>8} {'centroid m':>11} {'rank rho':>9}")
        for index, threshold in enumerate(sweep["thresholds"]):
            click.echo(
                f"  {threshold:>10g} {_cell(values['Plume Mask IoU'][index], 3):>6} "
                f"{_cell(values['Plume Top Error'][index], 0):>8} "
                f"{_cell(values['Plume Centroid Error'][index], 0):>11} "
                f"{_cell(values['Concentration Rank Correlation'][index], 3):>9}"
            )
    click.echo("\nPooled IoU of every section and volume:")
    for threshold, value in zip(sweep["thresholds"], sweep["pooled_iou"]):
        click.echo(f"  {threshold:>10g} {_cell(value, 3):>6}")
    click.echo(
        f"Best: {sweep['best']} {sweep['units']}" if sweep["best"] is not None else "No mask has a node."
    )
    if output is not None:
        output.write_text(json.dumps(sweep, indent=2) + "\n", encoding="utf-8")
        click.echo(f"Wrote {output}.")


@main.group("catalogue")
def catalogue_group() -> None:
    """
    Benchmark cases over an event catalogue (schema fb-catalogue-case-v1): many fires, one score card.

    'template' writes the per-event templates a model is run on, 'check' lists what a bundle of model
    outputs (one directory per event ID) gets wrong, and 'run' scores the bundle and writes the
    collection score card, its PDF, and the per-event table. DEF is a JSON file.
    """


def _catalogue_modules():
    return (
        import_module(".benchmarks.catalogue_case", __package__),
        import_module(".benchmarks.catalogue_run", __package__),
        import_module(".benchmarks.catalogue_template", __package__),
    )


def _event_id_list(path: Path | None) -> list[str] | None:
    """The IDs of a text file, one per line (blank lines left out), or None without a file."""
    if path is None:
        return None
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _catalogue_definition(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise click.ClickException(f"{path} is not a JSON file: {exc}") from exc


_CATALOGUE_FILE = click.Path(exists=True, dir_okay=False, path_type=Path)
_EVENT_IDS_OPTION = click.option(
    "--event-ids",
    "event_ids_file",
    type=_CATALOGUE_FILE,
    help="Text file of the event IDs the definition selects, one per line (a subset of the catalogue).",
)


@catalogue_group.command("template")
@click.argument("catalogue", type=_CATALOGUE_FILE)
@click.argument("outdir", type=click.Path(file_okay=False, path_type=Path))
@click.option("--event", "events", multiple=True, help="Event ID to write a template for (default: all).")
@click.option("--definition", type=_CATALOGUE_FILE, help="Definition (JSON) to record in each template.")
@click.option("--window-days", type=float, help="Days of the window when the catalogue has no containment.")
@click.option("--overwrite", is_flag=True, help="Replace existing templates.")
def catalogue_template(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    catalogue: Path, outdir: Path, events: tuple[str, ...], definition: Path | None, window_days, overwrite
) -> None:
    """Write `<event_id>/template.h5` under OUTDIR for events of CATALOGUE."""
    case_module, _, template_module = _catalogue_modules()
    try:
        document = _catalogue_definition(definition) if definition else None
        paths = template_module.write_event_templates(
            catalogue, outdir, list(events) or None, document, window_days, overwrite
        )
    except FileExistsError as exc:
        raise click.ClickException("A template exists; give --overwrite to replace it.") from exc
    except (case_module.CaseDefinitionError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {len(paths)} template(s) under {outdir}.")


@catalogue_group.command("check")
@click.argument("definition", metavar="DEF", type=_CATALOGUE_FILE)
@click.argument("catalogue", type=_CATALOGUE_FILE)
@click.argument("bundle_dir", type=click.Path(exists=True, file_okay=False, path_type=Path))
@_EVENT_IDS_OPTION
@click.option("--workers", type=click.IntRange(min=1), help="Processes (default: the CPU count).")
def catalogue_check(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    definition: Path, catalogue: Path, bundle_dir: Path, event_ids_file: Path | None, workers
) -> None:
    """Print, as JSON, the report on the bundle BUNDLE_DIR for the case DEF over CATALOGUE."""
    case_module, run_module, _ = _catalogue_modules()
    try:
        report = run_module.check_catalogue_bundle(
            _catalogue_definition(definition),
            catalogue,
            bundle_dir,
            _event_id_list(event_ids_file),
            workers,
        )
    except (case_module.CaseDefinitionError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))


@catalogue_group.command("run")
@click.argument("definition", metavar="DEF", type=_CATALOGUE_FILE)
@click.argument("catalogue", type=_CATALOGUE_FILE)
@click.argument("bundle_dir", type=click.Path(exists=True, file_okay=False, path_type=Path))
@_EVENT_IDS_OPTION
@click.option("--family", "families", multiple=True, help="Family to score (default: all of DEF).")
@click.option("-n", "--name", default="", help="Name of the evaluated model (default: the bundle's).")
@click.option(
    "-o",
    "--output-json",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("catalogue_rslt.json"),
)
@click.option(
    "-r", "--score-card", type=click.Path(dir_okay=False, path_type=Path), default=Path("catalogue.pdf")
)
@click.option(
    "-t",
    "--event-table",
    type=click.Path(dir_okay=False, path_type=Path),
    default=Path("catalogue_events.csv"),
    help="CSV of the per-event values and scores.",
)
@click.option("--workers", type=click.IntRange(min=1), help="Processes (default: the CPU count).")
@click.option("--sign", nargs=2, metavar="KEY SIGNER", help="Certify the score card with a key.")
@click.option("--overwrite", is_flag=True, help="Overwrite existing results if present.")
def catalogue_run(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    definition: Path,
    catalogue: Path,
    bundle_dir: Path,
    event_ids_file: Path | None,
    families: tuple[str, ...],
    name: str,
    output_json: Path,
    score_card: Path,
    event_table: Path,
    workers,
    sign: tuple[str, str] | None,
    overwrite: bool,
) -> None:
    """Score the bundle BUNDLE_DIR on the case DEF over CATALOGUE."""
    case_module, run_module, _ = _catalogue_modules()
    try:
        result = run_module.run_catalogue_benchmark(
            _catalogue_definition(definition),
            catalogue,
            bundle_dir,
            event_ids=_event_id_list(event_ids_file),
            families=list(families) or None,
            name=name,
            output_json=output_json,
            score_card_report=score_card,
            event_table=event_table,
            sign=tuple(sign) if sign else None,
            overwrite=overwrite,
            workers=workers,
        )
    except (case_module.CaseDefinitionError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    if result:
        card = result["score_card"]
        total = card.get("Score Total")
        click.echo(
            f"Total score {'none: ' + card['no_total_reason'] if total is None else total}; "
            f"wrote {output_json}, {score_card}, and {event_table}."
        )


@main.group("experiment")
def experiment_group() -> None:
    """
    Sensors and soundings of a field experiment in the FireBench standard file.

    'template' writes a sensor table and a sensor sheet to fill; 'convert' writes a FireBench file
    from a sheet and the sensors' files, so a lab checks its files before uploading them.
    """


def _experiment_module():
    return import_module(".standardize.experiment", __package__)


@experiment_group.command("template")
@click.option(
    "--kind",
    type=click.Choice(["fixed", "array", "moving"]),
    default="fixed",
    show_default=True,
    help="A sensor at one height, several heights on one time axis, or a position per sample.",
)
@click.option("-o", "--output", type=click.Path(file_okay=False, path_type=Path), required=True)
def experiment_template(kind: str, output: Path) -> None:
    """Write a sensor table of KIND and a sensor sheet to fill into OUTPUT."""
    table, sheet = _experiment_module().write_templates(kind, output)
    click.echo(f"Wrote {table} and {sheet}.")


@experiment_group.command("convert")
@click.argument(
    "files", nargs=-1, required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
@click.option(
    "--sheet",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Sensor sheet (CSV or YAML) that names each file in its `file` column.",
)
@click.option(
    "--recipe",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Recipe (JSON or YAML) for every file; without it, each file is a sensor table read as proposed.",
)
@click.option("-o", "--output", type=click.Path(dir_okay=False, path_type=Path), required=True)
@click.option("--authors", default="unknown", show_default=True, help="Authors the file names.")
@click.option("--overwrite", is_flag=True, help="Replace OUTPUT if it exists.")
def experiment_convert(  # pylint: disable=too-many-arguments
    files: tuple[Path, ...], sheet: Path, recipe: Path | None, output: Path, authors: str, overwrite: bool
) -> None:
    """Write the sensors of FILES into the FireBench file OUTPUT, and validate it."""
    experiment = _experiment_module()
    standardize = import_module(".standardize", __package__)
    if output.exists() and not overwrite:
        raise click.ClickException(f"{output} exists: give --overwrite to replace it.")
    try:
        sensor_sheet = experiment.read_sensor_sheet(sheet)
        given = experiment.TableRecipe.load(recipe) if recipe else None
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    h5 = standardize.new_std_file(str(output), authors, overwrite=True)
    try:
        for path in files:
            try:
                row = sensor_sheet.row_for_file(path.name)
                file_recipe = given
                if file_recipe is None:
                    sniff = experiment.sniff_table(path)
                    if sniff.time_problem:
                        raise ValueError(f"{sniff.time_problem} Give a recipe with --recipe.")
                    file_recipe = sniff.recipe
                table = experiment.read_sensor_table(path, file_recipe)
                groups = experiment.write_sensor(h5, row, table, sensor_sheet)
            except ValueError as exc:
                raise click.ClickException(f"{path.name}: {exc}") from exc
            for group in groups:
                click.echo(f"{path.name} -> {group.name}: {len(table.time)} samples")
        standardize.validate_h5_std(h5)
    finally:
        h5.close()
    click.echo(f"Wrote {output}.")


@main.group()
def keys() -> None:
    """
    Manage API keys for data providers (for example the Synoptic token).

    A key is looked up in an explicit key file, then in the service environment
    variable (SYNOPTIC_TOKEN), then in the key stored by 'firebench keys set'.
    Key values are never printed, only a fingerprint.
    """


def _keys_module():
    return import_module(".acquisition.keys", __package__)


def _key_status(resolution) -> tuple[str, str]:
    keys_module = _keys_module()
    if resolution.value is not None:
        return "set", keys_module.fingerprint(resolution.value)
    if resolution.anonymous:
        return "not needed", ""
    return "missing", ""


@keys.command("set")
@click.argument("service")
@click.option("--stdin", "from_stdin", is_flag=True, help="Read the key from standard input.")
@click.option(
    "--origin", "origins", multiple=True, help="Allowed HTTP origin; repeat for multiple origins."
)
def keys_set(service: str, from_stdin: bool, origins: tuple[str, ...]) -> None:
    """Store the API key of SERVICE (file mode 0600)."""
    keys_module = _keys_module()
    try:
        info = keys_module.service_info(service)
    except keys_module.KeyConfigError as exc:
        raise click.UsageError(str(exc)) from exc
    if info.anonymous:
        raise click.UsageError(f"'{info.name}' needs no key: {info.description}.")
    if origins and info.name != "synoptic":
        raise click.UsageError("--origin is only supported for synoptic")
    if from_stdin:
        value = click.get_text_stream("stdin").readline()
    else:
        value = click.prompt(f"{info.name} key", hide_input=True, confirmation_prompt=True)
    try:
        origin_values = keys_module.normalize_origins(origins) if origins else None
        if info.name == "synoptic" and not from_stdin and not origins:
            if click.confirm("Does this token have HTTP Origin restrictions?", default=False):
                entered = []
                while True:
                    origin = click.prompt("HTTP Origin (empty to finish)", default="", show_default=False)
                    if not origin:
                        if entered:
                            break
                        click.echo("Enter at least one origin.")
                        continue
                    try:
                        entered.append(keys_module.normalize_origin(origin))
                    except keys_module.KeyConfigError as exc:
                        click.echo(str(exc))
                origin_values = keys_module.normalize_origins(entered)
        path = keys_module.set_key(info.name, value)
        if origin_values is not None:
            keys_module.set_origins(origin_values)
    except keys_module.KeyConfigError as exc:
        raise click.UsageError(str(exc)) from exc
    click.echo(f"Stored {info.name} key in {path} ({keys_module.fingerprint(value.strip())}).")
    if info.env_var and os.environ.get(info.env_var):
        click.echo(f"Note: {info.env_var} is set and takes precedence over the stored key.")


@keys.group("origins")
def keys_origins() -> None:
    """Manage HTTP origins linked locally to a stored Synoptic token."""


def _manage_origins(service: str, action: str, values=()) -> None:
    module = _keys_module()
    try:
        if module.service_info(service).name != "synoptic":
            raise module.KeyConfigError("HTTP origins are only supported for synoptic")
        path = module.key_path("synoptic")
        resolution = module.resolve_key("synoptic", explicit_file=path)
        current = module.stored_origins(resolution.value)
        if action == "add":
            current = module.set_origins((*current, *module.normalize_origins(values)))
        elif action == "remove":
            removed = module.normalize_origins(values)
            current = module.set_origins([value for value in current if value not in removed])
    except module.KeyConfigError as exc:
        raise click.UsageError(str(exc)) from exc
    click.echo("Saved Synoptic origins: " + (", ".join(current) or "none"))
    if module.service_info("synoptic").env_var in os.environ:
        click.echo("Note: SYNOPTIC_TOKEN takes precedence; these origins belong to the stored token.")


@keys_origins.command("list")
@click.argument("service")
def keys_origins_list(service: str) -> None:
    """List the stored token's origins."""
    _manage_origins(service, "list")


@keys_origins.command("add")
@click.argument("service")
@click.argument("origins", nargs=-1, required=True)
def keys_origins_add(service: str, origins: tuple[str, ...]) -> None:
    """Append origins without re-entering the stored token."""
    _manage_origins(service, "add", origins)


@keys_origins.command("remove")
@click.argument("service")
@click.argument("origins", nargs=-1, required=True)
def keys_origins_remove(service: str, origins: tuple[str, ...]) -> None:
    """Remove origins from the stored token."""
    _manage_origins(service, "remove", origins)


@keys.command("list")
def keys_list() -> None:
    """List known services and the status of their keys."""
    rows = [("SERVICE", "STATUS", "SOURCE", "FINGERPRINT")]
    for resolution in _keys_module().list_keys():
        status, key_fingerprint = _key_status(resolution)
        rows.append((resolution.service, status, resolution.source or "", key_fingerprint))
    widths = [max(len(row[column]) for row in rows) for column in range(3)]
    for row in rows:
        click.echo("  ".join(value.ljust(width) for value, width in zip(row, widths)) + "  " + row[3])


@keys.command("check")
@click.argument("service", required=False)
@click.option(
    "--online",
    is_flag=True,
    help="Also validate the Synoptic token with one tiny request to the Synoptic API.",
)
@click.option("--origin", default=None, help="HTTP origin override for Synoptic checks.")
def keys_check(service: str | None, online: bool, origin: str | None) -> None:
    """Show where the key of SERVICE (default: all known services) is looked up."""
    keys_module = _keys_module()
    if origin is not None and service not in (None, "synoptic"):
        raise click.UsageError("--origin is only supported for synoptic")
    try:
        resolutions = [keys_module.resolve_key(service)] if service else keys_module.list_keys()
    except keys_module.KeyConfigError as exc:
        raise click.UsageError(str(exc)) from exc
    for resolution in resolutions:
        status, key_fingerprint = _key_status(resolution)
        click.echo(f"{resolution.service}: {status}" + (f" ({key_fingerprint})" if key_fingerprint else ""))
        for place in resolution.searched:
            marker = "->" if place == resolution.source else "  "
            click.echo(f"  {marker} {place}")
        if resolution.anonymous:
            click.echo("  -> anonymous access")
        elif resolution.value is None:
            for line in keys_module.missing_key_message(resolution).splitlines():
                if line.startswith(("Add one", "Get a key")):
                    click.echo(f"  {line}")
        resolved_origins = ()
        if resolution.service == "synoptic" and resolution.value is not None:
            try:
                resolved_origins, origin_source = keys_module.resolve_origins(resolution.value, origin)
                saved = keys_module.stored_origins(resolution.value)
            except keys_module.KeyConfigError as exc:
                raise click.UsageError(str(exc)) from exc
            if saved:
                click.echo(f"  saved origins: {', '.join(saved)}")
            click.echo(f"  HTTP origins ({origin_source}): {', '.join(resolved_origins) or 'none'}")
        if online and resolution.service == "synoptic" and resolution.value is not None:
            synoptic = import_module(".acquisition.synoptic", __package__)
            try:
                message = synoptic.SynopticTimeseriesClient(
                    resolution.value, **({"origins": resolved_origins} if resolved_origins else {})
                ).check_token()
            except synoptic.SynopticError as exc:
                raise click.ClickException(f"Synoptic rejected the token: {exc}") from exc
            click.echo(f"  online check: OK ({message})")


@keys.command("remove")
@click.argument("service")
def keys_remove(service: str) -> None:
    """Delete the stored key of SERVICE."""
    keys_module = _keys_module()
    try:
        removed = keys_module.remove_key(service)
    except keys_module.KeyConfigError as exc:
        raise click.UsageError(str(exc)) from exc
    click.echo(f"Removed stored {service} key." if removed else f"No stored {service} key.")


@main.group()
def wx() -> None:
    """
    Automated weather-forecast benchmark from a YAML setup.

    A setup gives a bounding box and a UTC window (or a case preset such as
    2021_Caldor H012). 'firebench wx run' fetches and QCs the weather-station
    observations, downloads HRRR, GFS, NAM or RRFS forecasts in parallel, samples them at
    the stations, and scores every forecast cycle on an hourly cadence.
    """


def _wx_setup_module():
    return import_module(".workflows.wx_setup", __package__)


def _load_wx_setup(setup_path: Path):
    setup_module = _wx_setup_module()
    try:
        return setup_module.load_setup(setup_path)
    except setup_module.SetupError as exc:
        raise click.ClickException(str(exc)) from exc


def _parse_bbox_option(value: str | None):
    if value is None:
        return None
    try:
        bbox = tuple(float(item) for item in value.split(","))
    except ValueError:
        bbox = ()
    if len(bbox) != 4:
        raise click.UsageError("--bbox must be lon_min,lat_min,lon_max,lat_max")
    return bbox


@wx.command("init")
@click.argument("setup_path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--case", default=None, help="Case preset, e.g. 2021_Caldor.")
@click.option("--period", default=None, help="Preset period, e.g. H012 (HRRR cycle window) or P02.")
@click.option("--bbox", default=None, help="Domain as lon_min,lat_min,lon_max,lat_max (degrees).")
@click.option(
    "--start", default=None, help="Window start, ISO 8601 with time zone (e.g. 2026-09-25T00:00Z)."
)
@click.option("--end", default=None, help="Window end, ISO 8601 with time zone.")
@click.option("--synoptic-json", default=None, help="Saved Synoptic JSON to use instead of downloading.")
@click.option("--overwrite", is_flag=True, help="Replace an existing setup file.")
def wx_init(
    setup_path: Path,
    case: str | None,
    period: str | None,
    bbox: str | None,
    start: str | None,
    end: str | None,
    synoptic_json: str | None,
    overwrite: bool,
) -> None:
    """Write a commented setup template to SETUP_PATH."""
    if setup_path.exists() and not overwrite:
        raise click.UsageError(f"{setup_path} already exists; use --overwrite to replace it")
    text = _wx_setup_module().setup_template(
        setup_path.stem,
        case=case,
        period=period,
        bbox=_parse_bbox_option(bbox),
        start=start,
        end=end,
        synoptic_json=synoptic_json,
    )
    setup_path.parent.mkdir(parents=True, exist_ok=True)
    setup_path.write_text(text)
    _load_wx_setup(setup_path)
    click.echo(f"Wrote {setup_path}. Review it, then run: firebench wx plan {setup_path}")


@wx.command("plan")
@click.argument("setup_path", type=click.Path(dir_okay=False, path_type=Path))
def wx_plan(setup_path: Path) -> None:
    """Show what 'firebench wx run' would do, without touching the network."""
    workflow_module = import_module(".workflows.wx_forecast", __package__)
    workflow = workflow_module.WxForecastWorkflow(_load_wx_setup(setup_path))
    for line in workflow.plan_lines():
        click.echo(line)


@wx.command("run")
@click.argument("setup_path", type=click.Path(dir_okay=False, path_type=Path))
@click.option(
    "--steps",
    default="obs,model,adapt,score",
    show_default=True,
    help="Comma-separated stages to run: obs, model (alias: hrrr), adapt, score.",
)
@click.option("--force", is_flag=True, help="Re-run the selected stages even if they are up to date.")
@click.option(
    "-v",
    "--verbose",
    default=3,
    show_default=True,
    type=int,
    help="Verbosity 0: critical, 1: error, 2: warning, 3: info, 4+: debug.",
)
def wx_run(setup_path: Path, steps: str, force: bool, verbose: int) -> None:
    """Run the weather-forecast benchmark of SETUP_PATH (cached stages are skipped)."""
    workflow_module = import_module(".workflows.wx_forecast", __package__)
    requested = tuple(step.strip() for step in steps.split(",") if step.strip())
    unknown = sorted(set(requested) - set(workflow_module.STAGES) - set(workflow_module.STAGE_ALIASES))
    if unknown:
        raise click.UsageError(
            f"unknown stage(s): {', '.join(unknown)} (expected: obs, model, adapt, score)"
        )
    setup = _load_wx_setup(setup_path)
    setup.output_dir.mkdir(parents=True, exist_ok=True)
    configure_logging(verbose, log_path=setup.output_dir / "wx_workflow.log", file_level=logging.INFO)
    workflow = workflow_module.WxForecastWorkflow(setup, force=force)
    try:
        result = workflow.run(requested)
    except (workflow_module.WorkflowError, OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    for record in result.records:
        click.echo(f"{record.name:<16} {record.status:<8} {record.detail}")
    if result.summary_path is not None:
        click.echo(f"Summary: {result.summary_path}")


@wx.command("score")
@click.argument("setup_path", type=click.Path(dir_okay=False, path_type=Path))
@click.argument("model_output", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--cycle", "cycle", required=True, help="Forecast cycle, e.g. 2021-08-20T00:00Z.")
@click.option("-n", "--name", required=True, help="Name of the evaluated model.")
def wx_score(setup_path: Path, model_output: Path, cycle: str, name: str) -> None:
    """Score another model file of one cycle against the observations of SETUP_PATH."""
    workflow_module = import_module(".workflows.wx_forecast", __package__)
    setup = _load_wx_setup(setup_path)
    try:
        cycle_time = _wx_setup_module().parse_utc(cycle, "--cycle")
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc
    if not model_output.is_file():
        raise click.UsageError(f"Model output file does not exist: {model_output}")
    configure_logging(3, log_path=setup.output_dir / "wx_workflow.log")
    workflow = workflow_module.WxForecastWorkflow(setup)
    try:
        result = workflow.score_model(model_output, f"{cycle_time:%Y%m%d%H}", name)
    except (workflow_module.WorkflowError, OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    total = result.get("score_card", {}).get("Score Total")
    click.echo(
        f"{name} {cycle_time:%Y-%m-%d %HZ}: total score "
        + ("not scored" if total is None else f"{total:.2f}")
    )


def _parse_hours_option(value: str) -> tuple[int, ...]:
    try:
        return tuple(int(item) for item in value.split(",") if item.strip())
    except ValueError:
        raise click.UsageError("--cycle-hours must be comma-separated UTC hours, e.g. 0,6,12,18") from None


def _parse_leads_option(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", value)
    if match is None:
        raise click.UsageError("--leads must be FIRST-LAST in hours, e.g. 1-6")
    return int(match.group(1)), int(match.group(2))


@wx.command("stitch")
@click.argument("model_name")
@click.argument("output", type=click.Path(dir_okay=False, path_type=Path))
@click.option(
    "--obs-data",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Observation file whose stations and times the series is written at.",
)
@click.option("--case", default=None, help="Case preset, e.g. 2021_Caldor (with --period).")
@click.option("--period", default=None, help="Preset period, e.g. P01 (Caldor's W1) or H012.")
@click.option("--start", default=None, help="Period start, ISO 8601 with time zone (without --case).")
@click.option("--end", default=None, help="Period end, ISO 8601 with time zone (without --case).")
@click.option(
    "--cycle-hours", default="0,6,12,18", show_default=True, help="UTC hours of the cycles of the rule."
)
@click.option(
    "--leads", default="1-6", show_default=True, help="Leads each cycle gives, FIRST-LAST (hours)."
)
@click.option(
    "--workdir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory of the station file of each cycle (default: OUTPUT's name + _segments).",
)
@click.option(
    "--cache-dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Download cache (default: FireBench's cache).",
)
@click.option("--keep-grib", is_flag=True, help="Keep the downloaded GRIB files in the cache.")
@click.option("--plan-only", is_flag=True, help="Print the cycles, leads and download, and stop.")
@click.option("-n", "--name", default=None, help="Model name written in the file.")
@click.option("-v", "--verbose", default=3, show_default=True, type=int, help="Verbosity 0 to 4+.")
def wx_stitch(  # pylint: disable=too-many-arguments,too-many-locals
    model_name: str,
    output: Path,
    obs_data: Path,
    case: str | None,
    period: str | None,
    start: str | None,
    end: str | None,
    cycle_hours: str,
    leads: str,
    workdir: Path | None,
    cache_dir: Path | None,
    keep_grib: bool,
    plan_only: bool,
    name: str | None,
    verbose: int,
) -> None:
    """
    Stitch MODEL_NAME's forecasts over a long period into one station file, OUTPUT.

    Each valid hour comes from the cycle of --cycle-hours with the shortest lead within --leads,
    and the hourly series is interpolated to the observation times of the period, so that a case
    target such as 2021_Caldor P01_T can score it:

        firebench wx stitch HRRR hrrr_W1.h5 --obs-data Caldor.h5 --case 2021_Caldor --period P01

        firebench run 2021_Caldor P01_T hrrr_W1.h5 --obs-data Caldor.h5
    """
    setup_module = _wx_setup_module()
    stitch_module = import_module(".workflows.wx_stitch", __package__)
    if case or period:
        if start or end:
            raise click.UsageError("give --case and --period, or --start and --end, not both")
        problems: list[str] = []
        preset = setup_module._parse_case(  # pylint: disable=protected-access
            {"id": case or "2021_Caldor", "period": period or ""}, problems
        )
        if preset is None:
            raise click.UsageError("; ".join(problems))
        period_start, period_end = preset["start"], preset["end"]
    else:
        if not (start and end):
            raise click.UsageError("give --case and --period, or --start and --end")
        try:
            period_start = setup_module.parse_utc(start, "--start")
            period_end = setup_module.parse_utc(end, "--end")
        except ValueError as exc:
            raise click.UsageError(str(exc)) from exc
    configure_logging(verbose)
    try:
        plan = stitch_module.stitch_plan(
            model_name,
            period_start,
            period_end,
            _parse_hours_option(cycle_hours),
            _parse_leads_option(leads),
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"{plan.model} over {plan.start:%Y-%m-%d %H:%M}Z to {plan.end:%Y-%m-%d %H:%M}Z: "
        f"{len(plan.segments)} cycles, about {plan.download_mb:.0f} MB to download"
    )
    for segment in plan.segments:
        click.echo(f"  {segment.cycle:%Y-%m-%d %HZ}  leads {segment.first_lead}-{segment.last_lead} h")
    if plan_only:
        return
    workdir = workdir or output.with_name(f"{output.stem}_segments")
    files = {}
    for segment in plan.segments:
        path = workdir / f"{plan.model.lower()}_{segment.label}.h5"
        try:
            stitch_module.fetch_segment(
                plan.model, segment, obs_data, path, cache_root=cache_dir, keep_grib=keep_grib
            )
        except (ValueError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        files[segment.label] = path
        click.echo(f"  {segment.label} sampled")
    try:
        summary = stitch_module.stitch_station_files(plan, files, obs_data, output, name=name)
    except (ValueError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc
    missing = ", ".join(f"{var} ({count} stations)" for var, count in summary["not_forecast"].items())
    click.echo(
        f"Wrote {output}: {summary['stations']} stations, {summary['samples']} samples"
        + (f"; NaN, not forecast: {missing}" if missing else "")
    )


CACHE_SOURCES = ("hrrr", "gfs", "nam", "rrfs", "synoptic")


@main.group()
def cache() -> None:
    """
    Inspect or clean the FireBench download cache.

    The cache lives in FIREBENCH_CACHE_DIR when set, otherwise in the platform
    cache directory (~/.cache/firebench on Linux).
    """


@cache.command("info")
def cache_info() -> None:
    """Show the cache location and its size per data source."""
    cache_module = import_module(".acquisition.cache", __package__)
    cache_dir = cache_module.get_cache_dir(create=False)
    click.echo(f"Cache directory: {cache_dir} ({cache_module.cache_dir_source()})")
    for source in CACHE_SOURCES:
        n_files, n_bytes = cache_module.directory_usage(cache_dir / source)
        click.echo(f"  {source:<10} {n_files:>7} files  {cache_module.format_bytes(n_bytes):>10}")


@cache.command("clean")
@click.option(
    "--source",
    type=click.Choice(CACHE_SOURCES),
    multiple=True,
    help="Data source to clean (repeatable). Default: all sources.",
)
@click.option("--yes", is_flag=True, help="Do not ask for confirmation.")
def cache_clean(source: tuple[str, ...], yes: bool) -> None:
    """Delete cached downloads."""
    import shutil

    cache_module = import_module(".acquisition.cache", __package__)
    cache_dir = cache_module.get_cache_dir(create=False)
    targets = [cache_dir / name for name in (source or CACHE_SOURCES) if (cache_dir / name).is_dir()]
    if not targets:
        click.echo("Nothing to clean.")
        return
    for target in targets:
        n_files, n_bytes = cache_module.directory_usage(target)
        click.echo(f"{target}: {n_files} files, {cache_module.format_bytes(n_bytes)}")
    if not yes:
        click.confirm("Delete these cached files?", abort=True)
    for target in targets:
        shutil.rmtree(target)
    click.echo("Cache cleaned.")


@main.group()
def fmc() -> None:
    """Standardize NFMDB fuel-moisture observations."""


@fmc.command("standardize")
@click.option(
    "--input", "input_path", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path)
)
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--timezone", "source_timezone", help="IANA zone required for date-only live samples.")
@click.option("--created-by", default="FireBench NFMDB CSV converter", show_default=True)
@click.option("--description")
@click.option("--project-name")
@click.option("--license", "data_license", default="nfmdb.org", show_default=True)
@click.option("--data-source", default="NFMDB download", show_default=True)
@click.option("--overwrite", is_flag=True)
def fmc_standardize(
    input_path,
    output,
    source_timezone,
    created_by,
    description,
    project_name,
    data_license,
    data_source,
    overwrite,
):
    """Convert an NFMDB CSV to a raw standard HDF5 file, without QC."""
    from .standardize import new_std_file, standardize_nfmdb_csv, validate_h5_std

    output = output or input_path.with_suffix(".h5")
    if output.resolve() == input_path.resolve():
        raise click.UsageError("input and output paths must differ")
    if output.exists() and not overwrite:
        raise click.UsageError(f"{output} already exists; use --overwrite")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as directory:
            temporary = Path(directory) / "fmc.h5"
            with new_std_file(str(temporary), created_by) as handle:
                handle.attrs.update(license=data_license, data_source=data_source)
                if description:
                    handle.attrs["description"] = description
                if project_name:
                    handle.attrs["project_name"] = project_name
                standardize_nfmdb_csv(input_path, handle, timezone=source_timezone)
                validate_h5_std(handle)
            os.replace(temporary, output)
    except (ValueError, OSError, KeyError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Standardized FMC: {output}")


if __name__ == "__main__":
    main()
