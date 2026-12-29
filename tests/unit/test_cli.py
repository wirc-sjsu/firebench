import json
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

from click.testing import CliRunner
import pytest

from firebench.cli import main


def test_cli_import_does_not_load_heavy_runtime_dependencies():
    heavy_dependencies = {
        "geopandas",
        "h5py",
        "matplotlib",
        "numpy",
        "pandas",
        "rasterio",
        "reportlab",
        "scipy",
    }
    script = (
        "import sys; import firebench.cli; "
        f"print(','.join(sorted({heavy_dependencies!r}.intersection(sys.modules))))"
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        cwd=Path(__file__).resolve().parents[2],
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


@pytest.mark.parametrize(
    "args",
    (
        ["list"],
        ["list", "001"],
        ["list", "FMC"],
        ["list", "FMC", "ALL"],
        ["data", "list"],
        ["data", "versions", "001"],
        ["keys", "list"],
        ["cache", "info"],
        ["wx", "--help"],
        ["wx", "run", "--help"],
    ),
)
def test_static_list_commands_start_quickly_without_heavy_runtime_dependencies(args):
    heavy_dependencies = {
        "geopandas",
        "h5py",
        "matplotlib",
        "numpy",
        "pandas",
        "rasterio",
        "reportlab",
        "scipy",
    }
    script = "\n".join(
        (
            "import sys",
            "from firebench.cli import main",
            f"main.main(args={args!r}, standalone_mode=False)",
            f"print('LOADED:' + ','.join(sorted({heavy_dependencies!r}.intersection(sys.modules))))",
        )
    )

    start = time.perf_counter()
    result = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        cwd=Path(__file__).resolve().parents[2],
        text=True,
    )
    elapsed = time.perf_counter() - start

    assert result.returncode == 0, result.stderr
    assert "LOADED:\n" in result.stdout
    assert elapsed < 2.0, f"{' '.join(args)} took {elapsed:.3f} seconds"


def test_wx_qc_is_registered_with_useful_help():
    runner = CliRunner()

    main_help = runner.invoke(main, ["--help"])
    command_help = runner.invoke(main, ["wx-qc", "--help"])

    assert main_help.exit_code == 0, main_help.output
    assert "wx-qc" in main_help.output
    assert command_help.exit_code == 0, command_help.output
    assert "weather-station quality-control GUI" in command_help.output
    assert "HDF5" in command_help.output
    assert "Tk support" in command_help.output
    assert "process" in command_help.output
    assert "review" in command_help.output
    assert "finalize" in command_help.output


def _fake_registry(tmp_path, call):
    def fake_runner(model_output, **kwargs):
        call["model_output"] = model_output
        call.update(kwargs)
        return {"ok": True}

    def fake_debug_func(benchmark_target):
        call["debug_benchmark_target"] = benchmark_target

    def fake_target_describer(target=None, obs_data=None):
        if target is not None:
            call["target_describer_obs_data"] = obs_data
            if target in {"A", "short_all", "0"}:
                return {
                    "target": target,
                    "period": None,
                    "aggregated": target != "0",
                    "kpi_groups": {
                        "B": "Building Damage",
                        "P": "Fire Perimeters",
                        "W": "Weather Stations",
                    },
                    "perimeters": [],
                    "weather_stations": [],
                    "kpis": [
                        {
                            "id": "FB001_FP01",
                            "name": "Average Jaccard Index",
                            "group": "Fire Perimeters",
                            "weight": None if target == "0" else 2,
                            "value_norm_param_m": None,
                        },
                    ],
                }
            if target in {"B", "H013_B"}:
                return {
                    "target": target,
                    "period": (
                        None
                        if target == "B"
                        else {
                            "target": "H013",
                            "start": datetime(2021, 8, 19, 23, 0, tzinfo=timezone.utc),
                            "end": datetime(2021, 8, 21, 23, 0, tzinfo=timezone.utc),
                        }
                    ),
                    "kpi_groups": {
                        "B": "Building Damage",
                    },
                    "perimeters": [],
                    "weather_stations": [],
                    "kpis": [
                        {
                            "id": "FB001_BD01",
                            "name": "",
                            "group": "Building Damage",
                            "weight": 1,
                            "value_norm_param_m": None,
                        },
                        {
                            "id": "FB001_BD06",
                            "name": "",
                            "group": "Building Damage",
                            "weight": 1,
                            "value_norm_param_m": None,
                        },
                    ],
                }
            if target == "H013_W":
                return {
                    "target": "H013_W",
                    "period": {
                        "target": "H013",
                        "start": datetime(2021, 8, 19, 23, 0, tzinfo=timezone.utc),
                        "end": datetime(2021, 8, 21, 23, 0, tzinfo=timezone.utc),
                    },
                    "kpi_groups": {
                        "W": "Weather Stations",
                    },
                    "perimeters": [],
                    "weather_stations": [
                        {
                            "variable": "air_temperature",
                            "label": "Air temp",
                            "stations": 103,
                            "trusted_stations": 14,
                        },
                        {
                            "variable": "wind_speed",
                            "label": "Wind Speed",
                            "stations": 87,
                            "trusted_stations": 10,
                        },
                    ],
                    "kpis": [
                        {
                            "id": "FB001_WX343",
                            "name": "Air temp MAE min WH13 TSO",
                            "group": "Weather Stations",
                            "weight": 1,
                            "value_norm_param_m": 5,
                        },
                    ],
                }
            return {
                "target": "H013_P",
                "period": {
                    "target": "H013",
                    "start": datetime(2021, 8, 19, 23, 0, tzinfo=timezone.utc),
                    "end": datetime(2021, 8, 21, 23, 0, tzinfo=timezone.utc),
                },
                "kpi_groups": {
                    "P": "Fire Perimeters",
                },
                "perimeters": [
                    {
                        "time": "2021-08-20T20:20-07:00",
                        "path": "/polygons/Caldor_2021-08-20T20:20-07:00",
                    },
                    {
                        "time": "2021-08-21T21:15-07:00",
                        "path": "/polygons/Caldor_2021-08-21T21:15-07:00",
                    },
                ],
                "kpis": [
                    {
                        "id": "FB001_FPH097",
                        "name": "Average Jaccard Index",
                        "group": "Fire Perimeters",
                        "weight": 2,
                        "value_norm_param_m": None,
                    },
                    {
                        "id": "FB001_FPH103",
                        "name": "Final Burn Area Bias",
                        "group": "Fire Perimeters",
                        "weight": 1,
                        "value_norm_param_m": None,
                        "value_norm_param_m_definition": "20% of final observed area",
                    },
                ],
            }
        return {
            "standalone_targets": {
                "B": "Building Damage",
                "S": "Burn Severity",
                "CC": "Canopy Cover Loss",
                "FP": "Fire Perimeters (all curated periods)",
            },
            "period_target_syntax": "PERIOD_FLAGS",
            "periods": [
                {
                    "target": "H000",
                    "start": datetime(2021, 8, 17, 12, 0, tzinfo=timezone.utc),
                    "end": datetime(2021, 8, 19, 12, 0, tzinfo=timezone.utc),
                },
                {
                    "target": "P01",
                    "start": datetime(2021, 8, 17, 20, 20, tzinfo=timezone.utc),
                    "end": datetime(2021, 9, 10, 23, 34, tzinfo=timezone.utc),
                },
            ],
            "kpi_groups": {
                "B": "Building Damage",
                "P": "Fire Perimeters",
                "T": "Weather Stations (TSO only)",
                "W": "Weather Stations (TSO and all sources)",
            },
        }

    def fake_report_figure_func(model_output, obs_data, benchmark_target, target_info, output_dir):
        figure_path = output_dir / f"perimeters_{benchmark_target}.png"
        output_dir.mkdir(exist_ok=True)
        figure_path.write_text("fake figure")
        call["report_figure_model_output"] = model_output
        call["report_figure_obs_data"] = obs_data
        call["report_figure_target"] = benchmark_target
        call["report_figure_target_info"] = target_info
        return [
            {
                "title": "Fire perimeter comparison",
                "path": figure_path,
                "alt": "Observed and modeled fire perimeter contours",
            }
        ]

    return {
        "001": {
            "name": "2021 Caldor Fire",
            "short_name": "2021_Caldor",
            "url": "https://example.test/caldor",
            "func": fake_runner,
            "debug_func": fake_debug_func,
            "target_describer": fake_target_describer,
            "report_figure_func": fake_report_figure_func,
            "default_options": {
                "verbose": 3,
                "log_file": tmp_path / "default.log",
                "obs_data": tmp_path / "default_obs.h5",
                "output_json": tmp_path / "default_rslt.json",
                "score_card_report": tmp_path / "default.pdf",
            },
            "data": {
                "latest": "https://example.test/files/latest.zip?download=1",
                "2026.1": "https://example.test/files/v2026.1.zip?download=1",
            },
        }
    }


def test_run_command_uses_registry_defaults(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(main, ["run", "001", "H013_P", str(model_output)])

    assert result.exit_code == 0, result.output
    assert call == {
        "model_output": Path(model_output),
        "benchmark_target": "H013_P",
        "name": "",
        "overwrite": False,
        "sign": None,
        "obs_data": tmp_path / "default_obs.h5",
        "output_json": tmp_path / "default_rslt.json",
        "score_card_report": tmp_path / "default.pdf",
        "score_card_full_name": False,
    }
    assert (tmp_path / "default.log").exists()


def test_run_command_accepts_unpadded_case_id(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(main, ["run", "1", "H013_P", str(model_output)])

    assert result.exit_code == 0, result.output
    assert call["model_output"] == Path(model_output)
    assert call["benchmark_target"] == "H013_P"


def test_run_command_accepts_padded_case_id(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(main, ["run", "001", "H013_P", str(model_output)])

    assert result.exit_code == 0, result.output
    assert call["model_output"] == Path(model_output)
    assert call["benchmark_target"] == "H013_P"


def test_run_command_accepts_short_name(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(main, ["run", "2021_Caldor", "H013_P", str(model_output)])

    assert result.exit_code == 0, result.output
    assert call["model_output"] == Path(model_output)
    assert call["benchmark_target"] == "H013_P"


def test_run_command_requires_case(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(main, ["run", "001", str(model_output)])

    assert result.exit_code != 0
    assert "Missing argument 'MODEL_OUTPUT'" in result.output
    assert call == {}


def test_run_command_overrides_registry_defaults(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    obs_data = tmp_path / "custom_obs.h5"
    log_file = tmp_path / "custom.log"
    output_json = tmp_path / "custom_rslt.json"
    score_card_report = tmp_path / "custom.pdf"
    model_output.write_text("model")
    obs_data.write_text("obs")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(
        main,
        [
            "run",
            "001",
            "H013_P",
            str(model_output),
            "-n",
            "demo",
            "-o",
            "-s",
            "KEYID",
            "Signer",
            "-v",
            "4",
            "--log-file",
            str(log_file),
            "--no-console",
            "--obs-data",
            str(obs_data),
            "--output-json",
            str(output_json),
            "--score-card-report",
            str(score_card_report),
            "--full_name",
        ],
    )

    assert result.exit_code == 0, result.output
    assert call == {
        "model_output": Path(model_output),
        "benchmark_target": "H013_P",
        "name": "demo",
        "overwrite": True,
        "sign": ("KEYID", "Signer"),
        "obs_data": Path(obs_data),
        "output_json": Path(output_json),
        "score_card_report": Path(score_card_report),
        "score_card_full_name": True,
    }
    assert log_file.exists()


def test_run_command_no_run_prints_registry_without_model_file(monkeypatch, tmp_path):
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(
        main,
        ["run", "001", "H013_P", str(tmp_path / "missing_model.h5"), "--no-run"],
    )

    assert result.exit_code == 0, result.output
    assert call == {"debug_benchmark_target": "H013_P"}


def test_run_command_rejects_legacy_agg_scheme_option(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    result = CliRunner().invoke(main, ["run", "001", "H013_P", str(model_output), "-a", "B"])

    assert result.exit_code != 0
    assert "No such option" in result.output
    assert "-a" in result.output
    assert call == {}


def test_run_command_report_creates_report_skeleton(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path) as cwd:
        result = runner.invoke(
            main, ["run", "001", "H013_P", str(model_output), "--report", "-n", "Demo Model"]
        )

        report_path = Path(cwd) / "firebench_report.md"
        figures_dir = Path(cwd) / "figures"

        assert result.exit_code == 0, result.output
        assert figures_dir.is_dir()
        assert (figures_dir / "perimeters_H013_P.png").is_file()
        assert call["report_figure_model_output"] == model_output
        assert call["report_figure_obs_data"] == tmp_path / "default_obs.h5"
        assert call["report_figure_target"] == "H013_P"
        assert call["report_figure_target_info"]["target"] == "H013_P"
        assert call["target_describer_obs_data"] == tmp_path / "default_obs.h5"
        assert report_path.read_text(encoding="utf-8") == (
            "# Report 2021 Caldor Fire for Demo Model\n"
            "## Benchmark target information\n"
            "Benchmark target: H013_P\n"
            "\n"
            "### Temporal period\n"
            "Target: H013\n"
            "Start: 2021-08-19T23:00+00:00\n"
            "End: 2021-08-21T23:00+00:00\n"
            "\n"
            "### KPI groups\n"
            "- P: Fire Perimeters\n"
            "\n"
            "### Perimeters\n"
            "| Time |\n"
            "| --- |\n"
            "| 2021-08-20T20:20-07:00 |\n"
            "| 2021-08-21T21:15-07:00 |\n"
            "\n"
            "### KPIs\n"
            "| ID | KPI | Weight | value_norm_param_m |\n"
            "| --- | --- | --- | --- |\n"
            "| FB001_FPH097 | Average Jaccard Index | 2 |  |\n"
            "| FB001_FPH103 | Final Burn Area Bias | 1 | 20% of final observed area |\n"
            "\n"
            "## Submitters' comments\n"
            "This section is reserved for the model users who have submitted the model output "
            "to this benchmark.\n"
            "### Short model description and keywords\n"
            "### Setup/Configuration\n"
            "### Inputs\n"
            "### Post-processing\n"
            "### FireBench adapter used\n"
            "## FireBench Team comments\n"
            "This section is reserved to the FireBench team validating this benchmark results\n"
            "## Results\n"
            "### Fire perimeter comparison\n"
            '<p align="center">\n'
            '  <img src="figures/perimeters_H013_P.png" '
            'alt="Observed and modeled fire perimeter contours">\n'
            "</p>\n"
        )


@pytest.mark.parametrize("target", ["A", "short_all"])
def test_run_command_report_describes_retained_targets(monkeypatch, tmp_path, target):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path) as cwd:
        result = runner.invoke(main, ["run", "001", target, str(model_output), "--report"])

        assert result.exit_code == 0, result.output
        report = (Path(cwd) / "firebench_report.md").read_text(encoding="utf-8")
        assert f"Benchmark target: {target}" in report
        assert "### Temporal period" not in report
        assert "- B: Building Damage" in report
        assert call["report_figure_target_info"]["target"] == target


def test_run_command_report_describes_unaggregated_target_zero(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path) as cwd:
        result = runner.invoke(main, ["run", "001", "0", str(model_output), "--report"])

        assert result.exit_code == 0, result.output
        report = (Path(cwd) / "firebench_report.md").read_text(encoding="utf-8")
        assert "Benchmark target: 0" in report
        assert "Aggregation: none (individual KPI scores only)" in report
        assert "| FB001_FP01 | Average Jaccard Index |  |  |" in report


def test_run_command_report_does_not_overwrite_existing_report(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path) as cwd:
        report_path = Path(cwd) / "firebench_report.md"
        report_path.write_text("existing report", encoding="utf-8")

        result = runner.invoke(main, ["run", "001", "H013_P", str(model_output), "--report"])

        assert result.exit_code != 0
        assert "Report file already exists: firebench_report.md" in result.output
        assert report_path.read_text(encoding="utf-8") == "existing report"
        assert call == {}


def test_run_command_unknown_case_fails(monkeypatch, tmp_path):
    model_output = tmp_path / "model.h5"
    model_output.write_text("model")
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["run", "999", "H013_P", str(model_output)])

    assert result.exit_code != 0
    assert "Unknown benchmark case '999'" in result.output
    assert "firebench list" in result.output


def test_multirun_command_creates_four_model_comparison_scorecard(monkeypatch, tmp_path):
    config_dir = tmp_path / "case"
    config_dir.mkdir()
    obs_data = config_dir / "obs.h5"
    model_a = config_dir / "model_a.h5"
    model_b = config_dir / "model_b.h5"
    model_c = config_dir / "model_c.h5"
    model_d = config_dir / "model_d.h5"
    obs_data.write_text("obs")
    model_a.write_text("model-a")
    model_b.write_text("model-b")
    model_c.write_text("model-c")
    model_d.write_text("model-d")
    calls = []

    # Use two representative H013_P metric families to exercise the comparison's group rows.
    model_scores = {
        "WRF-SFIRE Baseline": {
            "total": 75.0,
            "overlap": 80.0,
            "burn_area": 70.0,
            "jaccard": 78.0,
            "dice": 82.0,
            "burn_bias": 68.0,
            "burn_rmse": 72.0,
        },
        "WRF-SFIRE Calibrated": {
            "total": 87.0,
            "overlap": 92.0,
            "burn_area": 82.0,
            "jaccard": 91.0,
            "dice": 93.0,
            "burn_bias": 80.0,
            "burn_rmse": 84.0,
        },
        "QUIC-Fire": {
            "total": 76.5,
            "overlap": 74.0,
            "burn_area": 79.0,
            "jaccard": 72.0,
            "dice": 76.0,
            "burn_bias": 78.0,
            "burn_rmse": 80.0,
        },
        "FARSITE": {
            "total": 76.25,
            "overlap": 86.5,
            "burn_area": 66.0,
            "jaccard": 85.0,
            "dice": 88.0,
            "burn_bias": 64.0,
            "burn_rmse": 68.0,
        },
    }

    def fake_runner(model_output, **kwargs):
        calls.append({"model_output": model_output, **kwargs})
        scores = model_scores[kwargs["name"]]
        return {
            "case_id": "FB001",
            "benchmark_short_name": "2021_Caldor",
            "evaluated_model_name": kwargs["name"],
            "firebench_version": "test",
            "case_version": "test",
            "benchmarks": {
                "FB001_FPH097": {
                    "Average Jaccard Index WH13": scores["jaccard"] / 100,
                    "Score": scores["jaccard"],
                },
                "FB001_FPH100": {
                    "Average Dice-Sorensen Index WH13": scores["dice"] / 100,
                    "Score": scores["dice"],
                },
                "FB001_FPH103": {
                    "Final Burn Area Bias WH13": 10_000 * (1 - scores["burn_bias"] / 100),
                    "Score": scores["burn_bias"],
                },
                "FB001_FPH104": {
                    "Burn Area RMSE WH13": 10_000 * (1 - scores["burn_rmse"] / 100),
                    "Score": scores["burn_rmse"],
                },
            },
            "score_card": {
                "Scheme": {
                    "Perimeter Overlap": {
                        "weight": 1,
                        "benchmarks": {
                            "FB001_FPH097": 2,
                            "FB001_FPH100": 0,
                        },
                    },
                    "Burn Area Accuracy": {
                        "weight": 1,
                        "benchmarks": {
                            "FB001_FPH103": 1,
                            "FB001_FPH104": 1,
                        },
                    },
                },
                "Score Total": scores["total"],
                "Score Perimeter Overlap": scores["overlap"],
                "Score Burn Area Accuracy": scores["burn_area"],
                "aggregation_scheme_name": "H013_P",
                "group_display_names": {
                    "Perimeter Overlap": "Perimeter Overlap",
                    "Burn Area Accuracy": "Burn Area Accuracy",
                },
            },
        }

    monkeypatch.setattr(
        "firebench.cli.AVAIL_BENCHMARKS",
        {
            "001": {
                "name": "2021 Caldor Fire",
                "short_name": "2021_Caldor",
                "url": "https://example.test/caldor",
                "func": fake_runner,
                "default_options": {
                    "verbose": 3,
                    "obs_data": tmp_path / "default_obs.h5",
                },
            }
        },
    )

    config_path = config_dir / "multirun.yml"
    config_path.write_text(
        "\n".join(
            [
                "case: 2021_Caldor",
                "target: H013_P",
                "output_dir: out",
                "overwrite: true",
                "obs_data: obs.h5",
                "comparison_include_kpis: true",
                "models:",
                "  - name: WRF-SFIRE Baseline",
                "    model_output: model_a.h5",
                "  - name: WRF-SFIRE Calibrated",
                "    model_output: model_b.h5",
                "  - name: QUIC-Fire",
                "    model_output: model_c.h5",
                "  - name: FARSITE",
                "    model_output: model_d.h5",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(main, ["multirun", str(config_path)])

    output_dir = config_dir / "out"
    assert result.exit_code == 0, result.output
    assert calls == [
        {
            "model_output": model_a,
            "benchmark_target": "H013_P",
            "name": "WRF-SFIRE Baseline",
            "overwrite": True,
            "sign": None,
            "obs_data": obs_data,
            "output_json": output_dir / "wrf-sfire-baseline_rslt.json",
            "score_card_report": output_dir / "wrf-sfire-baseline_scorecard.pdf",
            "score_card_full_name": False,
        },
        {
            "model_output": model_b,
            "benchmark_target": "H013_P",
            "name": "WRF-SFIRE Calibrated",
            "overwrite": True,
            "sign": None,
            "obs_data": obs_data,
            "output_json": output_dir / "wrf-sfire-calibrated_rslt.json",
            "score_card_report": output_dir / "wrf-sfire-calibrated_scorecard.pdf",
            "score_card_full_name": False,
        },
        {
            "model_output": model_c,
            "benchmark_target": "H013_P",
            "name": "QUIC-Fire",
            "overwrite": True,
            "sign": None,
            "obs_data": obs_data,
            "output_json": output_dir / "quic-fire_rslt.json",
            "score_card_report": output_dir / "quic-fire_scorecard.pdf",
            "score_card_full_name": False,
        },
        {
            "model_output": model_d,
            "benchmark_target": "H013_P",
            "name": "FARSITE",
            "overwrite": True,
            "sign": None,
            "obs_data": obs_data,
            "output_json": output_dir / "farsite_rslt.json",
            "score_card_report": output_dir / "farsite_scorecard.pdf",
            "score_card_full_name": False,
        },
    ]
    comparison_scorecard = output_dir / "comparison_scorecard.pdf"
    assert comparison_scorecard.read_bytes().startswith(b"%PDF")
    assert comparison_scorecard.stat().st_size > 1_000
    assert f"Wrote {comparison_scorecard}" in result.output


def test_multirun_command_rejects_duplicate_output_slugs(monkeypatch, tmp_path):
    config_dir = tmp_path / "case"
    config_dir.mkdir()
    model_a = config_dir / "model_a.h5"
    model_b = config_dir / "model_b.h5"
    model_a.write_text("model-a")
    model_b.write_text("model-b")
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))
    config_path = config_dir / "multirun.yml"
    config_path.write_text(
        "\n".join(
            [
                "case: 001",
                "target: H013_P",
                "models:",
                "  - name: Model A",
                "    model_output: model_a.h5",
                "  - name: Model-A",
                "    model_output: model_b.h5",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(main, ["multirun", str(config_path)])

    assert result.exit_code != 0
    assert "Duplicate model output slug 'model-a'" in result.output


def test_list_command_prints_case_ids_short_names_and_docs(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["list"])

    assert result.exit_code == 0, result.output
    assert result.output == (
        "ID   Short name   Documentation\n" "001  2021_Caldor  https://example.test/caldor\n"
    )
    assert "func" not in result.output
    assert "{" not in result.output


def test_list_command_prints_case_targets(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["list", "001"])

    assert result.exit_code == 0, result.output
    assert result.output == (
        "ID: 001\n"
        "Short name: 2021_Caldor\n"
        "Documentation: https://example.test/caldor\n"
        "\n"
        "Standalone targets\n"
        "B: Building Damage\n"
        "S: Burn Severity\n"
        "CC: Canopy Cover Loss\n"
        "FP: Fire Perimeters (all curated periods)\n"
        "\n"
        "Period targets\n"
        "Syntax: PERIOD_FLAGS (for example, H013_BPT or P02_W)\n"
        "\n"
        "Available periods\n"
        "Target   Start   End\n"
        "H000  2021-08-17T12:00+00:00  2021-08-19T12:00+00:00\n"
        "P01  2021-08-17T20:20+00:00  2021-09-10T23:34+00:00\n"
        "\n"
        "Combinable flags\n"
        "B: Building Damage\n"
        "P: Fire Perimeters\n"
        "T: Weather Stations (TSO only)\n"
        "W: Weather Stations (TSO and all sources)\n"
    )


def test_list_command_accepts_case_short_name(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["list", "2021_Caldor"])

    assert result.exit_code == 0, result.output
    assert "ID: 001" in result.output
    assert "H000" in result.output
    assert "B: Building Damage" in result.output
    assert "P: Fire Perimeters" in result.output
    assert "W: Weather Stations" in result.output


def test_list_command_prints_target_details(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["list", "2021_Caldor", "H013_P"])

    assert result.exit_code == 0, result.output
    assert result.output == (
        "ID: 001\n"
        "Short name: 2021_Caldor\n"
        "Documentation: https://example.test/caldor\n"
        "Benchmark target: H013_P\n"
        "\n"
        "Temporal period\n"
        "Target: H013\n"
        "Start: 2021-08-19T23:00+00:00\n"
        "End: 2021-08-21T23:00+00:00\n"
        "\n"
        "KPI groups\n"
        "P: Fire Perimeters\n"
        "\n"
        "Perimeters\n"
        "Time\n"
        "2021-08-20T20:20-07:00\n"
        "2021-08-21T21:15-07:00\n"
        "\n"
        "KPIs\n"
        "ID   KPI   Weight   value_norm_param_m\n"
        "FB001_FPH097  Average Jaccard Index  2  \n"
        "FB001_FPH103  Final Burn Area Bias  1  20% of final observed area\n"
    )


def test_list_command_prints_weather_target_details(monkeypatch, tmp_path):
    call = {}
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, call))

    obs_data = tmp_path / "obs.h5"
    result = CliRunner().invoke(main, ["list", "2021_Caldor", "H013_W", "--obs-data", str(obs_data)])

    assert result.exit_code == 0, result.output
    assert call["target_describer_obs_data"] == obs_data
    assert result.output == (
        "ID: 001\n"
        "Short name: 2021_Caldor\n"
        "Documentation: https://example.test/caldor\n"
        "Benchmark target: H013_W\n"
        "\n"
        "Temporal period\n"
        "Target: H013\n"
        "Start: 2021-08-19T23:00+00:00\n"
        "End: 2021-08-21T23:00+00:00\n"
        "\n"
        "KPI groups\n"
        "W: Weather Stations\n"
        "\n"
        "Weather stations\n"
        "Variable   Stations   Trusted stations\n"
        "air_temperature  103  14\n"
        "wind_speed  87  10\n"
        "\n"
        "KPIs\n"
        "ID   KPI   Weight   value_norm_param_m\n"
        "FB001_WX343  Air temp MAE min WH13 TSO  1  5\n"
    )


def test_list_command_prints_building_damage_target_details(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["list", "2021_Caldor", "H013_B"])

    assert result.exit_code == 0, result.output
    assert result.output == (
        "ID: 001\n"
        "Short name: 2021_Caldor\n"
        "Documentation: https://example.test/caldor\n"
        "Benchmark target: H013_B\n"
        "\n"
        "Temporal period\n"
        "Target: H013\n"
        "Start: 2021-08-19T23:00+00:00\n"
        "End: 2021-08-21T23:00+00:00\n"
        "\n"
        "KPI groups\n"
        "B: Building Damage\n"
        "\n"
        "KPIs\n"
        "ID   KPI   Weight   value_norm_param_m\n"
        "FB001_BD01    1  \n"
        "FB001_BD06    1  \n"
    )


def test_list_command_prints_standalone_building_damage_target_details(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["list", "2021_Caldor", "B"])

    assert result.exit_code == 0, result.output
    assert result.output == (
        "ID: 001\n"
        "Short name: 2021_Caldor\n"
        "Documentation: https://example.test/caldor\n"
        "Benchmark target: B\n"
        "\n"
        "KPI groups\n"
        "B: Building Damage\n"
        "\n"
        "KPIs\n"
        "ID   KPI   Weight   value_norm_param_m\n"
        "FB001_BD01    1  \n"
        "FB001_BD06    1  \n"
    )


@pytest.mark.parametrize(
    "target",
    [
        "A",
        "S",
        "CC",
        "FP",
        "CDI",
        "BS3",
        "WX1",
        "WX2",
        "WX3",
        "WX4",
        "short_all",
        "WX_short",
        "0",
    ],
)
def test_list_command_describes_retained_caldor_targets(target):
    result = CliRunner().invoke(main, ["list", "001", target])

    assert result.exit_code == 0, result.output
    assert f"Benchmark target: {target}\n" in result.output


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ("H999_P", "Unknown HRRR period selector"),
        ("P99_P", "Unknown curated period selector"),
        ("H013_X", "Unsupported analysis flags"),
        ("bad", "Expected format"),
    ],
)
def test_list_command_reports_invalid_targets_without_tracebacks(target, message):
    result = CliRunner().invoke(main, ["list", "001", target])

    assert result.exit_code == 2
    assert "Error:" in result.output
    assert message in result.output
    assert "Traceback" not in result.output


def test_data_list_matches_top_level_list(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    top_level = CliRunner().invoke(main, ["list"])
    data_level = CliRunner().invoke(main, ["data", "list"])

    assert top_level.exit_code == 0, top_level.output
    assert data_level.exit_code == 0, data_level.output
    assert data_level.output == top_level.output


def test_data_versions_prints_available_versions(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["data", "versions", "001"])

    assert result.exit_code == 0, result.output
    assert result.output == "001  2021 Caldor Fire\n  latest\n  2026.1\n"


def test_data_versions_accepts_unpadded_case_id(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["data", "versions", "1"])

    assert result.exit_code == 0, result.output
    assert "001  2021 Caldor Fire" in result.output


def test_data_get_downloads_latest_by_default(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))
    downloads = []

    def fake_urlretrieve(url, output_path, reporthook=None):
        downloads.append((url, output_path))
        if reporthook is not None:
            reporthook(0, 8192, 16384)
            reporthook(1, 8192, 16384)
            reporthook(2, 8192, 16384)
        output_path.write_text("downloaded")
        return output_path, None

    monkeypatch.setattr("firebench.cli.urlretrieve", fake_urlretrieve)

    result = CliRunner().invoke(main, ["data", "get", "001", "--output-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert downloads == [("https://example.test/files/latest.zip?download=1", tmp_path / "latest.zip")]
    assert (tmp_path / "latest.zip").read_text() == "downloaded"


def test_data_get_downloads_selected_version(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))
    downloads = []

    def fake_urlretrieve(url, output_path, reporthook=None):
        downloads.append((url, output_path))
        if reporthook is not None:
            reporthook(0, 8192, 16384)
            reporthook(1, 8192, 16384)
            reporthook(2, 8192, 16384)
        output_path.write_text("downloaded")
        return output_path, None

    monkeypatch.setattr("firebench.cli.urlretrieve", fake_urlretrieve)

    result = CliRunner().invoke(
        main, ["data", "get", "1", "--version", "2026.1", "--output-dir", str(tmp_path)]
    )

    assert result.exit_code == 0, result.output
    assert downloads == [("https://example.test/files/v2026.1.zip?download=1", tmp_path / "v2026.1.zip")]


def test_data_get_accepts_short_name(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))
    downloads = []

    def fake_urlretrieve(url, output_path, reporthook=None):
        downloads.append((url, output_path))
        output_path.write_text("downloaded")
        return output_path, None

    monkeypatch.setattr("firebench.cli.urlretrieve", fake_urlretrieve)

    result = CliRunner().invoke(main, ["data", "get", "2021_Caldor", "--output-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert downloads == [("https://example.test/files/latest.zip?download=1", tmp_path / "latest.zip")]
    assert "Downloading case 001 data version latest" in result.output


def test_data_get_unknown_version_fails(monkeypatch, tmp_path):
    monkeypatch.setattr("firebench.cli.AVAIL_BENCHMARKS", _fake_registry(tmp_path, {}))

    result = CliRunner().invoke(main, ["data", "get", "001", "--version", "missing"])

    assert result.exit_code != 0
    assert "Unknown data version 'missing'" in result.output
    assert "latest, 2026.1" in result.output


@pytest.fixture
def origin_config(monkeypatch, tmp_path):
    monkeypatch.setenv("FIREBENCH_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.delenv("SYNOPTIC_TOKEN", raising=False)
    monkeypatch.delenv("SYNOPTIC_ORIGIN", raising=False)
    from firebench.acquisition import keys

    return keys


def test_cli_interactive_multiple_origins(origin_config):
    result = CliRunner().invoke(
        main,
        ["keys", "set", "synoptic"],
        input="token\ntoken\ny\nhttps://one.example\nhttps://two.example\n\n",
    )
    assert result.exit_code == 0, result.output
    assert origin_config.stored_origins("token") == ("https://one.example", "https://two.example")


def test_cli_add_remove_origins_without_reentering_token(origin_config):
    runner = CliRunner()
    result = runner.invoke(
        main, ["keys", "set", "synoptic", "--stdin", "--origin", "https://one.example"], input="token\n"
    )
    assert result.exit_code == 0, result.output
    assert "HTTP Origin restrictions?" not in result.output
    result = runner.invoke(
        main, ["keys", "origins", "add", "synoptic", "https://two.example", "https://one.example/"]
    )
    assert result.exit_code == 0, result.output
    assert origin_config.stored_origins("token") == ("https://one.example", "https://two.example")
    result = runner.invoke(main, ["keys", "origins", "remove", "synoptic", "https://one.example"])
    assert result.exit_code == 0, result.output
    assert origin_config.resolve_key("synoptic").value == "token"
    result = runner.invoke(main, ["keys", "origins", "list", "synoptic"])
    assert result.exit_code == 0 and "https://two.example" in result.output


def test_cli_check_origin_override(origin_config, monkeypatch):
    from firebench.acquisition import synoptic

    origin_config.set_key("synoptic", "token")
    origin_config.set_origins(["https://saved.example"])
    calls = []

    class Client:
        def __init__(self, token, **kwargs):
            calls.append(kwargs["origins"])

        def check_token(self):
            return "OK"

    monkeypatch.setattr(synoptic, "SynopticTimeseriesClient", Client)
    result = CliRunner().invoke(
        main, ["keys", "check", "synoptic", "--online", "--origin", "https://explicit.example"]
    )
    assert result.exit_code == 0, result.output
    assert calls == [("https://explicit.example",)]


@pytest.fixture
def _fire_cli(monkeypatch, tmp_path):
    # pylint: disable-next=import-outside-toplevel
    from firebench.acquisition import firms, goes_fdc, http

    monkeypatch.setenv("FIREBENCH_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(http.time, "sleep", lambda seconds: None)
    csv = (
        "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,"
        "bright_ti5,frp,daynight,type\n38.55,-120.46,327.2,0.54,0.51,2021-08-20,918,N,VIIRS,n,2,289.8,4.3,N,0\n"
    )
    urls = []

    class _Response:
        def __init__(self, body):
            self.body, self.status = body, 200

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        urls.append(request.full_url)
        if "cmr.earthdata" in request.full_url:
            return _Response(b'{"feed": {"entry": []}}')
        if "data_availability" in request.full_url:
            return _Response(b"data_id,min_date,max_date\nVIIRS_SNPP_SP,2012-01-20,2026-06-30\n")
        return _Response(csv.encode())

    download = firms.download_firms_bundle
    monkeypatch.setattr(
        firms, "download_firms_bundle", lambda *args, **kwargs: download(*args, opener=opener, **kwargs)
    )
    start = datetime(2021, 8, 20, 9, 1, 17, tzinfo=timezone.utc)
    scans = [
        goes_fdc.FdcScan(
            "noaa-goes17",
            f"ABI-L2-FDCC/2021/232/09/OR_ABI-L2-FDCC-M6_G17_s20212320{minute:02d}1170_e20212320{minute:02d}3550_c0.nc",
            start.replace(minute=minute),
            start.replace(minute=minute),
            500_000,
        )
        for minute in (1, 31)
    ]
    monkeypatch.setattr(
        goes_fdc, "list_fdc_scans", lambda segment, **kwargs: scans if segment.satellite == 17 else []
    )
    fetch = goes_fdc.fetch_fdc_scans
    monkeypatch.setattr(
        goes_fdc, "fetch_fdc_scans", lambda *args, **kwargs: fetch(*args, opener=opener, **kwargs)
    )
    return urls


FIRE_WINDOW = [
    "--bbox",
    "-120.8,38.4,-119.7,39",
    "--start",
    "2021-08-20T00:00Z",
    "--end",
    "2021-08-21T00:00Z",
]


def test_cli_data_firms_writes_a_bundle_without_the_key(_fire_cli, monkeypatch, tmp_path):
    monkeypatch.setenv("FIRMS_MAP_KEY", "secret-map-key-42")
    output = tmp_path / "firms.json"

    result = CliRunner().invoke(
        main, ["data", "firms", *FIRE_WINDOW, "--streams", "viirs_snpp", "-o", str(output)]
    )

    assert result.exit_code == 0, result.output
    assert "VIIRS_SNPP_SP: 1 detections" in result.output and "viirs_snpp: 0 overpasses" in result.output
    assert json.loads(output.read_text())["streams"] == ["viirs_snpp"]
    assert "secret-map-key-42" not in output.read_text() and "secret-map-key-42" not in result.output
    assert any("/secret-map-key-42/VIIRS_SNPP_SP/" in url for url in _fire_cli)


def test_cli_data_firms_without_a_key_or_over_an_existing_file_is_refused(_fire_cli, monkeypatch, tmp_path):
    monkeypatch.delenv("FIRMS_MAP_KEY", raising=False)
    output = tmp_path / "firms.json"

    missing = CliRunner().invoke(main, ["data", "firms", *FIRE_WINDOW, "-o", str(output)])
    output.write_text("{}")
    monkeypatch.setenv("FIRMS_MAP_KEY", "k")
    existing = CliRunner().invoke(main, ["data", "firms", *FIRE_WINDOW, "-o", str(output)])
    unknown = CliRunner().invoke(
        main, ["data", "firms", *FIRE_WINDOW, "--streams", "goes16", "-o", str(tmp_path / "x")]
    )

    assert missing.exit_code == 1 and "firebench keys set firms" in missing.output
    assert existing.exit_code != 0 and "already exists" in existing.output
    assert unknown.exit_code != 0 and "--streams" in unknown.output
    assert _fire_cli == []


def test_cli_data_goes_fdc_dry_run_lists_the_scans_and_writes_nothing(_fire_cli, tmp_path):
    output = tmp_path / "goes"

    result = CliRunner().invoke(
        main, ["data", "goes-fdc", *FIRE_WINDOW, "--step", "30", "-o", str(output), "--dry-run"]
    )

    assert result.exit_code == 0, result.output
    assert "noaa-goes17: 2 scans, 1 MB" in result.output and "noaa-goes16: 0 scans" in result.output
    assert not output.exists() and _fire_cli == []


def test_cli_data_goes_fdc_keeps_the_scans_in_the_bucket_layout(_fire_cli, tmp_path):
    output = tmp_path / "goes"

    result = CliRunner().invoke(
        main, ["data", "goes-fdc", *FIRE_WINDOW, "--platforms", "west", "-o", str(output)]
    )

    assert result.exit_code == 0, result.output
    assert len(list((output / "noaa-goes17" / "ABI-L2-FDCC").rglob("*.nc"))) == 2


@pytest.fixture
def _nexrad_cli(monkeypatch, tmp_path):
    # pylint: disable-next=import-outside-toplevel
    from firebench.acquisition import nexrad

    sample = Path(__file__).resolve().parents[2] / "data" / "test" / "KDAX20210817_000309_V06_cut"
    key = "2021/08/17/KDAX/KDAX20210817_000309_V06"
    archive = tmp_path / "archive"
    (archive / nexrad.BUCKET / key).parent.mkdir(parents=True)
    (archive / nexrad.BUCKET / key).write_bytes(sample.read_bytes())
    volumes = [
        nexrad.NexradVolume(nexrad.BUCKET, key, "KDAX", nexrad.volume_time(key), sample.stat().st_size)
    ]
    listed = []

    def list_volumes(icao, start, end, **kwargs):
        listed.append(icao)
        return volumes if icao == "KDAX" else []

    monkeypatch.setattr(nexrad, "list_volumes", list_volumes)
    monkeypatch.setattr(
        nexrad,
        "fetch_volumes",
        lambda items, directory, **kwargs: nexrad.local_fetched_volumes(items, archive),
    )
    return listed


NEXRAD_WINDOW = [
    "--bbox",
    "-120.8,38.4,-119.7,39",
    "--start",
    "2021-08-17T00:00Z",
    "--end",
    "2021-08-17T01:00Z",
]


def test_cli_data_nexrad_without_a_site_lists_the_sites_in_range(_nexrad_cli):
    result = CliRunner().invoke(main, ["data", "nexrad", *NEXRAD_WINDOW])

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("KDAX  Sacramento, CA: 76 km") and lines[1].startswith("KRGX")
    assert _nexrad_cli == []


def test_cli_data_nexrad_dry_run_lists_the_volumes_and_writes_nothing(_nexrad_cli, tmp_path):
    output = tmp_path / "radar.h5"

    result = CliRunner().invoke(
        main, ["data", "nexrad", *NEXRAD_WINDOW, "--site", "KDAX,KRGX", "-o", str(output), "--dry-run"]
    )

    assert result.exit_code == 0, result.output
    assert "KDAX: 1 volumes, 0 MB" in result.output and "KRGX: 0 volumes" in result.output
    assert not output.exists() and _nexrad_cli == ["KDAX", "KRGX"]


def test_cli_data_nexrad_refuses_an_unknown_site_or_field(_nexrad_cli, tmp_path):
    site = CliRunner().invoke(main, ["data", "nexrad", *NEXRAD_WINDOW, "--site", "KXXX"])
    field = CliRunner().invoke(
        main, ["data", "nexrad", *NEXRAD_WINDOW, "--site", "KDAX", "--fields", "KDP"]
    )

    assert site.exit_code != 0 and "--site" in site.output
    assert field.exit_code != 0 and "--fields" in field.output
    assert _nexrad_cli == []


def test_cli_data_nexrad_writes_a_standard_file(_nexrad_cli, tmp_path):
    pytest.importorskip("xradar")
    output = tmp_path / "radar.h5"

    result = CliRunner().invoke(
        main,
        ["data", "nexrad", *NEXRAD_WINDOW, "--site", "KDAX", "--fields", "DBZH,RHOHV", "-o", str(output)],
    )
    again = CliRunner().invoke(
        main, ["data", "nexrad", *NEXRAD_WINDOW, "--site", "KDAX", "-o", str(output)]
    )

    assert result.exit_code == 0, result.output
    assert "KDAX: 1 volumes read, 2 sweeps" in result.output
    import h5py  # pylint: disable=import-outside-toplevel

    with h5py.File(output) as h5:
        assert sorted(h5["/spatial_3d/radar/KDAX"]) == [
            "azimuth",
            "azimuth_resolution",
            "elevation",
            "nyquist_velocity",
            "radar_correlation_coefficient",
            "radar_reflectivity",
            "range",
            "time",
            "volume_index",
            "volumes",
        ]
    assert again.exit_code != 0 and "already exists" in again.output


@pytest.mark.parametrize("kind", ["fixed", "array", "moving"])
def test_experiment_template_converts_without_a_recipe(tmp_path, kind):
    runner = CliRunner()
    templates = tmp_path / "templates"
    written = runner.invoke(main, ["experiment", "template", "--kind", kind, "-o", str(templates)])
    assert written.exit_code == 0, written.output
    output = tmp_path / "experiment.h5"
    arguments = [
        "experiment",
        "convert",
        "--sheet",
        str(templates / "sensor_sheet.csv"),
        str(templates / f"sensor_{kind}.csv"),
        "-o",
        str(output),
    ]
    result = runner.invoke(main, arguments)
    assert result.exit_code == 0, result.output
    assert f"/main_tower/sensor_{kind}: 2 samples" in result.output
    again = runner.invoke(main, arguments)
    assert again.exit_code != 0 and "--overwrite" in again.output


def test_experiment_convert_names_the_file_it_cannot_read(tmp_path):
    runner = CliRunner()
    templates = tmp_path / "templates"
    runner.invoke(main, ["experiment", "template", "-o", str(templates)])
    table = templates / "sensor_fixed.csv"
    table.write_text("time,wind_speed_u[m/s]\n2026-02-23T12:00:00,1.0\n", encoding="utf-8")
    result = runner.invoke(
        main,
        [
            "experiment",
            "convert",
            "--sheet",
            str(templates / "sensor_sheet.csv"),
            str(table),
            "-o",
            str(tmp_path / "x.h5"),
        ],
    )
    assert result.exit_code != 0
    assert "sensor_fixed.csv: The file's times state no UTC offset" in result.output


def test_fmc_standardize_and_score(tmp_path):
    from click.testing import CliRunner
    from firebench.cli import main

    source = tmp_path / "fmc.csv"
    source.write_text(
        "STID,DATE,FUEL_TYPE,FUEL_VARIATION,PERCENT,NAME,GACC,GROUP,LAT,LON,ELE\n"
        "2,2024-01-01,Pine,None,100,Station,NOCC,Tahoe,39,-120,7600\n"
    )
    runner = CliRunner()
    result = runner.invoke(main, ["fmc", "standardize", "--input", str(source)])
    assert result.exit_code != 0
    assert "timezone" in result.output
    assert not source.with_suffix(".h5").exists()
    args = ["fmc", "standardize", "--input", str(source), "--timezone", "America/Los_Angeles"]
    result = runner.invoke(main, args)
    assert result.exit_code == 0, result.output
    assert runner.invoke(main, args).exit_code != 0
    args = [
        "run",
        "FMC",
        "ALL",
        str(source.with_suffix(".h5")),
        "--obs-data",
        str(source.with_suffix(".h5")),
        "--log-file",
        str(tmp_path / "run.log"),
        "--mae-half-score-pp",
        "10",
        "--output-json",
        str(tmp_path / "results.json"),
        "--score-card-report",
        str(tmp_path / "card.pdf"),
    ]
    result = runner.invoke(main, args)
    assert result.exit_code == 0, result.output
    import json

    assert json.loads((tmp_path / "results.json").read_text())["score_card"]["Score Total"] == 100
    assert runner.invoke(main, args).exit_code != 0


def test_fmc_uses_shared_run_interface(tmp_path):
    runner = CliRunner()
    assert runner.invoke(main, ["fmc", "score"]).exit_code == 2
    listed = runner.invoke(main, ["list"])
    assert listed.exit_code == 0
    assert "Fuel_Moisture" in listed.output
    args = [
        "run",
        "Fuel_Moisture",
        "A",
        str(tmp_path / "model.h5"),
        "--log-file",
        str(tmp_path / "fmc.log"),
    ]
    dry_run = runner.invoke(main, args + ["--no-run"])
    assert dry_run.exit_code == 0, dry_run.output
    assert "FMC target: ALL" in dry_run.output
    missing_scale = runner.invoke(main, args)
    assert missing_scale.exit_code == 2
    assert "--mae-half-score-pp is required" in missing_scale.output
    missing_observations = runner.invoke(main, args + ["--mae-half-score-pp", "10"])
    assert missing_observations.exit_code == 2
    assert "--obs-data is required" in missing_observations.output
    invalid_target = runner.invoke(main, ["run", "FMC", "UNKNOWN", "missing.h5"])
    assert invalid_target.exit_code == 2
    assert "Unknown FMC target" in invalid_target.output


def test_fmc_multirun(tmp_path):
    from firebench.standardize import new_std_file, standardize_nfmdb_csv

    csv_path = tmp_path / "obs.csv"
    csv_path.write_text(
        "STID,DATE,FUEL_TYPE,FUEL_VARIATION,PERCENT,NAME,GACC,GROUP,LAT,LON,ELE\n"
        "2,2024-01-01,Pine,None,100,Station,NOCC,Tahoe,39,-120,7600\n"
    )
    with new_std_file(str(tmp_path / "obs.h5"), "test") as handle:
        standardize_nfmdb_csv(csv_path, handle, timezone="America/Los_Angeles")
    config = tmp_path / "models.yaml"
    config.write_text(
        """case: FMC
target: ALL
obs_data: obs.h5
mae_half_score_pp: 10
event_tolerance_seconds: 3600
output_dir: results
models:
  - name: first
    model_output: obs.h5
  - name: second
    model_output: obs.h5
"""
    )
    result = CliRunner().invoke(main, ["multirun", str(config)])
    assert result.exit_code == 0, result.output
    for model in ("first", "second"):
        payload = json.loads((tmp_path / "results" / f"{model}_rslt.json").read_text())
        assert payload["score_card"]["Score Total"] == 100
        assert payload["parameters"]["mae_half_score_pp"] == 10
    assert (tmp_path / "results" / "comparison_scorecard.pdf").exists()
