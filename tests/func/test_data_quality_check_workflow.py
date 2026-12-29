from pathlib import Path
import runpy
from unittest.mock import patch

import firebench.ros_models as rm
import firebench.tools as ft
import pytest
from firebench import svn, ureg


def test_check_data_quality_ros_model():
    # Prepare test data
    fuel_data = ft.read_fuel_data_file("Anderson13")
    ros_model = rm.Rothermel_SFIRE
    input_vars_info = {
        svn.WIND_SPEED: 3 * ureg.meter / ureg.second,
        svn.SLOPE_ANGLE: 0 * ureg.degree,
        svn.FUEL_MOISTURE_CONTENT: 10 * ureg.percent,
    }
    input_dict = ft.merge_dictionaries(fuel_data, input_vars_info)

    # Run the function
    final_input = ft.check_data_quality_ros_model(input_dict, ros_model)

    # Check the completeness of the final input
    ft.check_input_completeness(input_dict, ros_model.metadata)

    # Check specific values in the final input (example)
    assert final_input[svn.WIND_SPEED] == 3 * ureg.meter / ureg.second, "WIND value mismatch"
    assert final_input[svn.SLOPE_ANGLE] == 0 * ureg.degree, "SLOPE_ANGLE value mismatch"
    assert (
        final_input[svn.FUEL_MOISTURE_CONTENT] == 10 * ureg.percent
    ), "FUEL_MOISTURE_CONTENT value mismatch"


def test_check_data_quality_ros_model_converts_percent_grade_to_angle():
    fuel_data = ft.read_fuel_data_file("Anderson13")
    fuel_data[svn.WIND_SPEED] = 3 * ureg.meter / ureg.second
    fuel_data[svn.SLOPE_ANGLE] = ureg.Quantity([-100, 0, 100], "percent")
    fuel_data[svn.FUEL_MOISTURE_CONTENT] = 10 * ureg.percent

    checked = ft.check_data_quality_ros_model(fuel_data, rm.Rothermel_SFIRE)

    assert checked[svn.SLOPE_ANGLE].units == ureg.degree
    assert checked[svn.SLOPE_ANGLE].magnitude == pytest.approx([-45, 0, 45])


def test_anderson_validation_passes_checked_inputs_to_model(tmp_path, monkeypatch):
    script = (
        Path(__file__).resolve().parents[2]
        / "workflow/rate_of_spread_models_analysis/01_01_Anderson_2015_validation/01_generate_data.py"
    )
    model = rm.Balbi_2022_fixed_SFIRE
    monkeypatch.setattr(rm, "Rothermel_SFIRE", model)
    monkeypatch.setattr(ft.logging_config, "create_file_handler", lambda *_: None)
    monkeypatch.setattr(ft, "set_logging_level", lambda *_: None)
    monkeypatch.chdir(tmp_path)

    with patch.object(model, "compute_ros_with_units", wraps=model.compute_ros_with_units) as compute:
        runpy.run_path(str(script))

    # The second complete row of Table A1 has a 1.5% grade.
    inputs = compute.call_args_list[1].args[0]
    assert inputs[svn.FUEL_DENSITY].units == ureg.kg / ureg.m**3
    assert inputs[svn.FUEL_SURFACE_AREA_VOLUME_RATIO].units == ureg.m**-1
    assert inputs[svn.SLOPE_ANGLE].units == ureg.degree
    assert inputs[svn.SLOPE_ANGLE].magnitude == pytest.approx(0.8593722436)
