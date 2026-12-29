# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Add NFMDB FMC CSV standardization and station fuel-moisture scorecards with sampling-event,
  daily, hourly, and native KPIs through `firebench run FMC ALL`, based on Abtin Olaee's converter.
- Add the event-catalogue benchmark: a catalogue case (`fb-catalogue-case-v1`, `propose_catalogue_case`,
  `check_catalogue_case`, `load_catalogue_case`), the per-event template of an adapter
  (`write_event_template`, `firebench catalogue template`), and the scoring of a bundle of model
  outputs, one directory per event ID (`check_catalogue_bundle`, `run_catalogue_benchmark`,
  `firebench catalogue check` and `run`). Each event is scored on its final perimeter (Jaccard,
  Dice-Sorensen, area bias and ratio) and its structure loss (error of the lost count), in a process
  pool; the collection score card holds, per KPI and per stratum (NWCG size class, year), the median,
  interquartile range, and bootstrap interval of the events' values and scores, the coverage of each
  family, and a total only when every family reaches the coverage threshold. Every number is in the
  new parameter file `event_catalogue.toml`. The card has a catalogue layout in the PDF
  (`save_as_table(..., catalogue_scores=)`), a per-event CSV, and can be signed. 1,000 synthetic
  events score in 2.5 s and 10,000 in 19 s on 32 cores. Nothing else changes.
- Add `max_distance_from_dins_m` to `standardize_dins_building_damage`: keep only the footprints whose
  centroid is within that distance of a DINS record of the incident, instead of every footprint of the
  box. Far lines of the footprint file are skipped before their geometry is built, and the group gets
  the attributes `mbf_max_distance_from_dins_m` and `mbf_footprints_in_box`. Without it, nothing changes.
  The Accuracy, Specificity and NPV of the Binary Structure Loss count true negatives, so scores with
  and without the distance are not comparable.
- Add `firebench.acquisition.mbf_tiles.fetch_mbf_footprints`, which writes the Microsoft Global ML
  Building Footprints that touch a box as line-delimited GeoJSON, the input of
  `standardize_dins_building_damage`. It reads Microsoft's tile index, downloads the zoom 9 tiles
  the box touches, keeps them in the FireBench cache, and leaves out the footprints outside the box.
- Add `firebench.standardize.join_std_files`, which joins fragments of observations (one file per hour
  of weather stations or of satellite passes, one per perimeter) along time into one standard file:
  station series and fire-detection streams are appended in time order with their indices shifted,
  perimeters go side by side, and the same fragments in any order give the same content. The quality
  control is not run again.
- Add the scoring of a forecast window (`firebench.benchmarks.fire_window_scoring`). Once observations
  exist, `prepare_window_model` writes from a model output and the observation file the file the KPIs
  read (report schema `fb-window-prepared-v1`): the model's station series interpolated linearly to
  the times each station was observed in the window so far (the wind direction along the shortest
  arc), made only where the model's samples bracket every observed time with no step over
  `max_step_minutes`, and the burnt area of its arrival-time field, cut by `burnt_area_polygons`
  (the contour at 0.5 of the cells that arrived by then, as the WRF-SFIRE adapter does), at the time
  of each observed perimeter after the reception of the forecast (`after`). What cannot be made is
  left out with its reason, never filled with NaN. `score_window` runs the KPIs of a generic case on
  that file, with `P01` from the opening to the last observation and `P02` from `after`, and writes an
  ordinary score card (JSON and PDF, signable) with a `window` block: the target perimeters, the
  starting state (the last perimeter at or before `after`, used by no KPI), the stations given of
  those asked, and the observations used. A family with nothing to score is null with its reason.
  `FireCase.run_benchmark` takes `stations_given` (the stations a model gives, by variable; the
  others are excluded as "not in the model output") and `extra` (merged into the result before it is
  signed; it can also be a function of the result so far); without them nothing changes. In the
  `window` block each family has `groups` and `scores` by period: the card's groups of that family
  and their mean weighted as the total is (`wx_common.weighted_group_mean`), empty for a null
  family. A new table `[window_preparation]` of `fire_case.toml` holds `interpolation`,
  `max_step_minutes` (60), and `min_perimeters` (1), added without raising the version: no case
  score changes. See "Score a Forecast Window" in the how-to guides.
- Add forecast windows (`firebench.benchmarks.fire_window`, schema `fb-window-v1`): what a model
  output must hold before the observations exist. A window definition has one period, the frame it
  is scored on, the frame of the fire at the opening, and two families: `fire_arrival_time` (the
  field on the model's own grid) and `weather_stations` (station series at a fixed cadence on round
  times). `propose_window` proposes one with the stations of the observation files known so far
  (names, positions, variables, and sensor heights only), `check_window` lists the problems of a
  document, `check_model_for_window` reports which families a model output can enter from the
  definition alone (schema `fb-window-check-v1`), and `write_window_template` writes the layout a
  model output is written on. Nothing is scored yet. See "Define a Forecast Window" in the how-to
  guides.
- Add `firebench wx stitch` and `firebench.workflows.wx_stitch` to score a forecast model over a
  period longer than a cycle, such as Caldor's `P01`-`P04`. A stitch rule names the UTC hours of the
  cycles and the leads each gives (`--cycle-hours 0,6,12,18 --leads 1-6`: the freshest forecast at
  each hour; `--cycle-hours 0 --leads 25-48`: the forecast of the day before). `stitch_plan` takes
  every valid hour from the cycle with the shortest lead in the range, and refuses a rule that
  leaves an hour without a cycle, a cycle the archive does not hold, or a lead beyond its horizon.
  `fetch_segment` downloads forecast hour 0 and the leads only, and samples them with the model's
  adapter. `stitch_station_files` joins the cycles and interpolates them linearly to the
  observation times of the period (the wind direction through its sine and cosine), so that a case
  target that pairs samples one by one scores the file; an observed variable the model does not
  forecast is NaN with the attribute `not_forecast`. The rule, the cycles, the model version of each
  cycle and the interpolation are root attributes of the file. See "Score a Forecast Model over a
  Long Period" in the how-to guides.
- Add `counted_only`, `one_page` and `event_name` to `save_comparison_as_table`. `counted_only`
  shows only the groups, and with `include_kpis` the KPIs, that count in the total (weight above 0:
  no analysis, no `(info)` lead bin, no family shown for information). `one_page` fits one page
  (`comparison_rows_per_page`): the total, the counted groups, and their counted KPIs; when more
  KPIs count than fit, the best and the worst by mean score across the models (`"extremes"`) or the
  largest differences between them (`"spread"`), each under its group. The header says what is
  shown, after `event_name` (the fire the runs were scored on).
- Add the event catalogue (`firebench.standardize`): `read_mtbs_boundaries`, `read_fpa_fod`
  (SQLite, 6th edition, or Julian dates of earlier ones) and `read_wfigs_perimeters` read the
  sources of a catalogue into GeoDataFrames in EPSG:4326, each time with its precision (`day`,
  `hour`, `minute`, `second`; a date-only time stays a date, and FPA FOD's local times are converted
  with the state's zone, `STATE_TIME_ZONES`), filtered by state, years, smallest area, and box; they
  only read, and joining them is the caller's. `write_event_catalogue`, `read_event_catalogue` and
  `validate_event_catalogue` write many events in one standard file under `/events` (a sorted table
  of fixed-length fields, final perimeters as WKB, optional DINS structures and their counts per
  damage class, licence attributes per group, `event_ids_sha256`), and refuse duplicate or unsorted
  IDs, bad perimeters, times without a precision, and missing licences, with a warning for an
  ignition point far outside its perimeter. Event IDs are the caller's opaque strings. See
  "Event catalogue" in `docs/standard_format.md`.
- `read_mtbs_boundaries` takes the ignition point from the MTBS event ID (`mtbs_ignition_point`,
  to 0.001 degree), not from `BurnBndLat`/`BurnBndLon`, which are the perimeter's centroid (kept as
  `centroid_lat`/`centroid_lon`); `read_wfigs_perimeters` reads the RFC 1123 dates of an ArcGIS
  GeoJSON export. Checked on MTBS of 2026-11 and FPA FOD 7th edition.
- Add `read_dins_records` (`firebench.standardize`): the records of a CAL FIRE DINS table, one row
  per inspected structure, with its incident, start date, position, and damage label.
- Add the spread of the model's plume top over a radar's frame to `radar_plume_values`, for figures:
  each item of `tops` gives `modelled_band`, the 75th and 95th percentiles of the heights of the
  model's plume cells per volume (`TOP_BAND`, NaN when none counts), and the values give `top_band`.
  No KPI uses it.
- Add the sensors and soundings of a field experiment (`firebench.standardize.experiment`, extra
  `firebench[experiment]` for `.xls` and `.xlsx`): a sensor sheet (CSV or YAML, `read_sensor_sheet`)
  lists the experiment's reference points and its sensors, each at a platform whose position is
  geographic or relative to a reference point (x east, y north, z up, unless the point's
  `position_axes_azimuth` turns them); a `TableRecipe` says how to read one file (delimited text or a
  workbook sheet, each column's variable and Pint unit, the time from an ISO column, a format, date
  parts, a date and decimal hours, a year, day of year, and HHMM, or a counter from a start, and a
  fixed UTC offset), `sniff_table` proposes one and gives the first and last times it yields in UTC,
  and `read_sensor_table` applies it, refusing times that go back, a unit of the wrong kind, or a
  variable given twice. `write_sensor` writes a platform's location group and a sensor's data group:
  `fixed` under `time_series`, `array` as `(time, z)` under `spatial_1d`, `moving` with a position
  per sample, the winds of a file signed `u_west_v_south` turned to eastward and northward, and
  refuses a platform whose sensors give it two positions or two conventions. `experiment_geographic`
  gives the longitude, latitude, and altitude of a group in either convention through a local
  tangent plane. A file in the *sensor table* standard (a `time` column in ISO 8601 with its
  offset, columns named `<variable>[<unit>]`, `<variable>@<height>m[<unit>]` in an array) needs no
  recipe: `firebench experiment template` writes one with a sensor sheet, and `firebench experiment
  convert` writes and validates a FireBench file from them. `table_recipe_schema` and
  `experiment_variables` describe the recipe and the variables a column maps to.
- Add `ABSOLUTE_HUMIDITY`, `AIR_PRESSURE`, `CO2_MASS_CONCENTRATION`, `DEW_POINT_TEMPERATURE`,
  `POTENTIAL_TEMPERATURE`, `SONIC_TEMPERATURE`, `SPECIFIC_HUMIDITY`, and `WATER_VAPOR_MIXING_RATIO` to
  the standard namespace, and document relative Cartesian axes (`position_axes_azimuth`,
  `position_origin_name`), experiment sensors, soundings, and sensor arrays in the standard format.
- Add `radar_plume_threshold_sweep` (`fire_case_radar`, `FireCase.radar_plume_threshold_sweep`) and the
  command `firebench case plume-sweep DEFINITION MODEL_OUTPUT --thresholds ...`: the section KPIs of the
  `radar_plume` family at each tracer threshold, with the IoU of both masks pooled over every section
  and volume and the threshold that maximises it, to see how far a model's plume concentration is from
  the radar's plume mask at the fixed `tracer_threshold` (whose reflectivity `--min-dbz` replaces for the sweep). Each section is read
  once; the frames are left out, since a model counts its plume cells over a frame at one threshold.
- Add RRFS to the models of `firebench wx` (`model.name: RRFS`): the RRFS v1.0 3 km CONUS product
  (`2dfld.3km.conus`) downloaded as byte-range subsets from NOAA's RRFS bucket on AWS
  (`noaa-rrfs-ops-pds`; `firebench.acquisition.rrfs`, cache `rrfs/`, extra `firebench[rrfs]`), at 00,
  06, 12, and 18 UTC, hourly up to f084, from the 2026-08-13 06Z cycle: the bucket holds NCEP's
  parallel feed from 2026-08-12 20Z until RRFS goes into operations, and the 2026-08-13 00Z cycle has
  no index for f000 to f022 (an older cycle is refused with that bound). It is sampled at the stations
  by `firebench.adapters.rrfs_weather` with the same declared adjustments as HRRR, on HRRR's grid,
  which every message is checked against to 0.0001 degree; its grid-relative winds are rotated to
  earth-relative components. NAM's reader moves to `firebench.acquisition.lambert_read`
  (`read_lambert_fields`), which RRFS shares, and every model's cached subset gets its sidecar from
  `hrrr.forecast.write_sidecar`, which now records each message's number for HRRR and GFS too.
- Add NAM to the models of `firebench wx` (`model.name: NAM`): the NAM 3 km CONUS nest
  (`conusnest.hiresf`) downloaded as byte-range subsets from the NOAA Open Data bucket on AWS
  (`firebench.acquisition.nam`, cache `nam/`, extra `firebench[nam]`), at 00, 06, 12, and 18 UTC,
  hourly up to f60, from the 2021-09-16 00Z cycle, the first of the archive (an older cycle is
  refused with that bound). It is sampled at the stations by `firebench.adapters.nam_weather` with
  the same declared adjustments as HRRR, on a shared Lambert grid with the parameters its messages
  give, which every message is checked against to 0.001 degree; its grid-relative winds are rotated
  to earth-relative components. NAM packs its 10 m U and V in one GRIB message: `select_messages`
  takes `shared=True` to select fields of one message (in sub-message order), the download fetches a
  shared message once (`coalesce_ranges`), and the reader decodes both with eccodes' multi-field
  support and checks each field's eccodes short name.
- Add the log error to the `fire_radiative_power` family: per observing system, the mean of how far
  each observation lies outside the model's band, in decades (`log10(observed / upper)` above it,
  `log10(lower / observed)` below it), each counted up to `log_error_cap` (1), scored 100 at 0 and 0 at
  the cap, with weight `log_error_weight` (1) beside the share inside the band. Its KPI ids follow
  those of the family's other KPIs, so theirs do not change. `frp_values` gives each observation's
  `log_error` and `limit`.
- Add detection limits to the `fire_radiative_power` family (`detection_limits`: ABI 50 MW, MODIS
  10 MW, VIIRS 5 MW): an observation and both bounds are raised to its instrument's limit before they
  are compared, so an observation of 0 is inside a band whose lower bound is under it. Every
  instrument of an observing system needs a limit.
- Add `band_log_errors` and `mean_band_log_error` to `firebench.metrics.stats`, and an optional
  detection `limit` to `band_position` and the three band fractions (0 by default: no change).

- Add the plume over a radar's frame on the radar's map grid to the `radar_plume` family: the group of
  a site of `echo_top` is now "Radar Plume Frame {SITE} {period}" and adds the IoU of both plume
  footprints (weight 2), the MAE (weight 1) and bias (weight 0) of the plume top where both have one,
  and the distance between the footprints' centroids weighted by the top (weight 1, 5000 m at score
  50). The model is judged where the radar sees: its plume cells and its plume top over the frame are
  those between the lowest and highest beam over their map cell, for the plume top series too.
  `[radar_plume]` gains `map_resolution` (0.01 degree), `footprint_centroid_at_score_50`, and the
  weights, without raising `version`. The model output's `frame/<SITE>` gains `plume_top` on the
  radar's map grid, and the template the beam band over each map cell (`lowest_beam`,
  `highest_beam`); a template without them is refused, saying to download the kit again.
- Add `radar_map_axes`, `radar_plume_top_maps` (the highest plume gate over each map cell of each
  volume), and `radar_beam_bands` (the lowest and highest beam over each map cell) to
  `firebench.standardize`, and `visible_cells`, `beam_band_at`, `column_tops`, `tops_on_map`, and
  `model_top_maps` to `fire_case_radar_model`. `radar_plume_values` gives each site's maps per volume.

- Add the plume top over a radar's frame to the `radar_plume` family: a site listed in the optional
  key `echo_top` of the family's entry gets one group per period, "Radar Plume Top {SITE} {period}",
  with the error (weight 1) and the bias (weight 0) of the 90th percentile of the heights of the
  model's plume cells over the site's frame against that of the radar's plume gates
  (`radar_echo_top_series`), per volume. `propose_case` lists every site with a cross section, the
  requirement is `R_RT`, and its KPI ids follow those of the sections, so a definition without
  `echo_top` keeps its groups and ids. `[radar_plume]` gains `top_bin` (100 m), the bins of height the
  model counts its cells in, and the two weights, without raising `version`.
- Add `fire_case_radar_model`, what a model output gives the `radar_plume` family and the helpers an
  adapter writes it with: `ColumnSampler` and `sample_columns` (one model output time on the nodes of a
  section, the nearest column then linear in height, as before), `plume_cell_mask`, `plume_cell_counts`
  (with optional weights, a cell's area on grids of several resolutions), `histogram_quantile`,
  `write_plume_section`, `write_plume_frame`, `write_plume_points` (the model's plume cells for figures,
  never scored), and the targets of a case (`targets_from_observations`, `targets_from_template`, and
  `fire_case_template.plume_targets`, which reads either file).
- Add `FireCase.radar_plume_values`, what the `radar_plume` KPIs compare, for figures (None for a case
  without the family): for each section, both sides on its nodes per volume with the observed and
  model radial velocity, and the per-volume IoU, plume tops, and centroids the KPIs average; for each
  site of `echo_top`, both plume tops per volume; and the model's points, if it gave some.
- Add `FireCase.frp_values` and `FireCase.canopy_cover_values`, what the `fire_radiative_power` and
  `canopy_cover_loss` KPIs compare, for figures (None for a case without the family). `frp_values`
  (`fire_case_frp.frp_values`) gives every observation of the entry's streams over its periods with
  the model's band at its start, whether it is scored and why not (`frp_observations`), its position
  against the band, the band at the model's own times, and the observations each period scores, so a
  period's fraction KPIs are the shares of its positions. `canopy_cover_values` gives both class
  grids on the RAVG grid, the canopy, observed, and scored masks (`cc_cells`), and the confusion
  matrix of the KPIs. Add `band_position` to `firebench.metrics.stats`, which the three band fractions
  now count. `frp_pairs` and `cc_pairs` return what they did.
- Add the forecast hours a model outputs to the models of `firebench wx` (`output_hours` of each
  forecast module, every hour for HRRR and GFS): a cycle downloads those hours only, a complete cycle
  is one that holds them all (`CycleFiles.hours`, `expected_hours`), and a setup whose cadence needs
  an hour the model does not output is refused with the missing hours rather than scored with
  penalties. Add `firebench.acquisition.lambert`, the Lambert conformal grids of NCEP's
  limited-area models built from their GRIB2 grid parameters (tangent or secant cone, orientation
  longitude taken in -180..180, `LambertParameters.from_message` and `mismatch`), on which
  `HRRRGrid` now rests with unchanged values, and `check_archive`, which refuses a cycle before the
  first or after the last cycle of a model's archive with the bound.
- Add GFS to the models of `firebench wx` (`model.name: GFS`): GFS v16 0.25 degree forecasts
  downloaded as byte-range subsets from the NOAA Open Data bucket on AWS (`firebench.acquisition.gfs`,
  cache `gfs/`, extra `firebench[gfs]`), hourly up to f120, and sampled at the stations by the
  embedded adapter `firebench.adapters.gfs_weather` with the same declared adjustments as HRRR. Only
  GFS v16 is read: a cycle before 2021-03-22 12Z is refused with that reason. The models are listed
  in `firebench.acquisition.forecast_models` (`get_model`, `download_mb_per_cycle`), and the station
  sampling shared by both adapters is `firebench.adapters.nwp_weather`.
- Add the `fire_radiative_power` family of generic cases (`fire_case_frp`): the satellite FRP totals
  of each overpass or scan in the case's frame (`frp_time_series`) against the band of FRP a model
  gives at its own times (`/time_series/fire_total`, namespace variables `FIRE_RADIATIVE_POWER_LOWER`
  and `FIRE_RADIATIVE_POWER_UPPER`, and `HEAT_RELEASE_RATE_SENSIBLE` for the heat it came from). Per
  period: the share of observations inside the band for each observing system of
  `[fire_radiative_power.systems]` (geostationary: ABI; polar orbiters: VIIRS and MODIS), pooled over
  every stream, and above and below the band. An observation is scored when it saw most of its frame
  and a model output time is near it; one where neither side has fire is left out. `[fire_radiative_power]`
  in `fire_case.toml` holds its parameters, without raising its `version`. `propose_case` offers it on
  a file whose streams saw fire, `data_span` counts fire detections, the target `FR` and the flag `F`
  select it, and the template holds the empty group with the case's frame.
- Add multi-class confusion matrix metrics to `firebench.metrics.confusion_matrix`: `multiclass_cm`,
  `multiclass_accuracy`, `within_k_accuracy`, `quadratic_weighted_kappa`, `macro_f1`,
  `mean_absolute_class_error`, and `mean_class_bias`.
- Add `fraction_in_band`, `fraction_above_band`, and `fraction_below_band` to `firebench.metrics.stats`.
- Add `start` and `end` to `standardize_firms_bundle`: a part of the bundle's window to write, its rows,
  overpasses, and failed days alone, recorded as the window of the group.
- Add the `radar_plume` family of generic cases (`fire_case_radar`): a model's passive tracer and wind
  (`/spatial_3d/plume`, namespace variable `PASSIVE_TRACER`) against the radar cross sections, per
  section and period: the IoU of the plume masks, the errors on the plume top and centroid, the rank
  correlation of reflectivity and log tracer, and the RMSE and bias of radial velocity folded into the
  Nyquist interval. `[radar_plume]` in `fire_case.toml` holds its parameters, without raising its
  `version`. `propose_case` offers it on a file with cross sections, `data_span` counts radar volumes,
  the target `RP` and the flag `R` select it, and a KPI with nothing to score is left out of its group.
- Add radar cross sections: `RadarPlane.from_points` (a rectangle of a plane given by three points,
  latitude, longitude, and altitude), `radar_cross_section` (every volume of a site read on its nodes,
  linear in elevation between the tilts that bracket a node, reflectivity in linear units, radial
  velocity from the nearest tilt only), `beam_elevation_range` (the inverse of the beam geometry),
  and `write_radar_sections`, `list_radar_sections`, and `read_radar_section`, which store sections
  under `/spatial_3d/radar/<SITE>/sections/<name>`.
- Add `radar_points` to `firebench.standardize`: the plume gates of a radar volume with their position
  and the value of every field.
- Add `resources/radar.toml` and `radar_parameters`: the plume mask (the defaults of
  `radar_echo_top_series`, unchanged) and the limits of a cross section.
- Add the ground elevation of a box to the standard format, `/spatial_2d/terrain_elevation`, from
  LANDFIRE's elevation where it has a value and the Copernicus DEM GLO-30 elsewhere, with the source
  of each cell, and the namespace variable `TERRAIN_ELEVATION`. Add `terrain_elevation_grid`,
  `ground_elevation`, `standardize_terrain_elevation`, and `read_terrain_elevation` to
  `firebench.standardize`, and `firebench.acquisition.copernicus_dem` (tiles of the open archive on AWS).
- Make a Doppler lidar static in `standardize_halo_lidar`: one position, entered or the median of the
  GPS fixes around its scans, and an `altitude` given apart (`altitude_source`), recorded with
  `position_source`, `position_fixes`, and `position_spread`.
- Add Doppler wind lidar scans to the standard format: `/spatial_3d/lidar/<INSTRUMENT>`, one row per
  ray with its time, recorded azimuth, elevation, pitch, and roll, a fixed axis of gate ranges, a
  `scans` table with the position of each scan, the heading as `azimuth_offset`, and the namespace
  variables `LIDAR_RADIAL_VELOCITY`, `LIDAR_INTENSITY`, and `LIDAR_ATTENUATED_BACKSCATTER`.
- Add `read_halo_hpl` (a raw Halo Photonics StreamLine scan, `.hpl`), `read_halo_time_sync` (the GPS
  fixes of its `Time_Sync` file), `halo_file_kind`, `standardize_halo_lidar`,
  `list_lidar_instruments`, `lidar_scans`, `lidar_points`, and `lidar_parameters` to
  `firebench.standardize`. The quality thresholds of `lidar_points` and the longest gap to a GPS fix
  are in `resources/lidar.toml`.
- Add benchmark cases defined outside FireBench: a definition document (schema `fb-case-v1`) names
  the periods and the families of KPIs a standard file is scored on, and the parameter set it uses.
  `propose_case`, `check_case`, `edit_case`, `write_case_definition`, and `read_case_definition`
  (`firebench.benchmarks.fire_case_definition`) propose, check, edit, and keep it in the file at
  `/benchmark_case/definition`; `load_case` (`firebench.benchmarks.fire_case`) runs it with the
  interface of a case module. The families are fire perimeters (in EPSG:5070), building damage,
  burn severity from RAVG's composite burn index (high is CBI ≥ 2.25), and weather stations.
- Add the family `canopy_cover_loss` to these cases: FB001's six binary metrics of high canopy cover
  loss (RAVG class 5), on the cells of the RAVG grid where the LANDFIRE canopy height, base height,
  and bulk density are all above 0. Unlike FB001's mask, a LANDFIRE fill value is not canopy.
  `propose_case` offers it when the file holds `/spatial_2d/ravg_cc` and the three
  `/spatial_2d/landfire_*` layers. The parameter file gains `[canopy_cover_loss]` and its group
  weight; its version stays `2026.1`, as no score of an earlier definition changes.
- Add `standardize_landfire_canopy` and `LANDFIRE_CANOPY_PRODUCTS` to `firebench.standardize`: a
  LANDFIRE canopy product (CC, CH, CBH, CBD) of a national mosaic, cut to a box, in
  `/spatial_2d/landfire_<product>`. `standardize_landfire_from_geotiff` takes optional
  `lower_left_corner` and `upper_right_corner` to read only the window of the box, and stores a
  negative value (LANDFIRE's -9999) as the fill value. Add the namespace variable `CANOPY_COVER`.
- Add the parameter file of these cases, `resources/benchmarks/fire_case.toml` (set `fire_case`,
  version `2026.1`), with FB001's normalizations and weights and the CBI classes.
- Add `firebench case propose`, `firebench case check`, and `firebench case run`.
- Add `write_model_output_template` and `case_requirements`
  (`firebench.benchmarks.fire_case_template`), and `firebench case template` and
  `firebench case requirements`: the layout a model output for a case is written on, with no
  observed value (root attribute `firebench_template`), and what `FireCase` will check in it
  (schema `fb-requirements-v1`), with the stations it selects in each period and station set. A
  case refuses a template as its observation file. See the guide "Prepare a model output for a
  benchmark case".
- Add the optional `/benchmark_case` group to the standard format.
- Add `perimeter_values` to FB001 (`c001_caldor`) and to `FireCase`: per perimeter both files hold,
  the Jaccard and Dice-Sorensen indices and the observed and model burnt areas (acres) that the
  perimeter KPIs aggregate, computed in the projections of those KPIs. `common_perimeters` lists
  the perimeters a model output and an observation file share, in time order.

- Add cloud-to-ground lightning to the standard format: `/unstructured/lightning/<stream>`, one
  `strikes` table of records with a start, an end, a position, and a strike count, and the namespace
  variables `LIGHTNING_STROKE_COUNT` and `LIGHTNING_PEAK_CURRENT`.
- Add `firebench.acquisition.nldn_tiles`: NOAA NCEI's daily counts of Vaisala NLDN cloud-to-ground
  strikes per 0.1° cell (SWDI `nldn-tiles`), the cells of a box on the days of a window, from the
  annual file of a year or the monthly files of the year in progress.
- Add `standardize_nldn_tiles`, `standardize_lightning_strokes` (the cloud-to-ground strokes of a
  network's CSV file; a file without a stroke type is refused), `list_lightning_streams`, and
  `lightning_time_series` to `firebench.standardize`.
- Add weather radar to the standard format: `/spatial_3d/radar/<SITE>`, polar sweeps cropped to the
  frame with a `volumes` table, and the namespace variables `RADAR_REFLECTIVITY`,
  `RADAR_CORRELATION_COEFFICIENT`, `RADAR_DIFFERENTIAL_REFLECTIVITY`, and `RADAR_RADIAL_VELOCITY`.
- Add `firebench.acquisition.nexrad`: the WSR-88D sites (from NOAA NCEI's list, kept with
  FireBench), the sites within reach of a box, and the NEXRAD Level II volumes of a site and window
  from the NOAA archive on AWS (`unidata-nexrad-level2`), one per time step, downloaded in parallel.
- Add `standardize_nexrad_level2`, `read_level2_volume`, `list_radar_sites`, `radar_echo_top_series`,
  and `radar_composite` to `firebench.standardize`, and `firebench data nexrad`. Split cuts are merged
  into one sweep; a sweep the archive left unfinished is skipped. Reading Level II needs the new
  optional extra `radar` (`xradar`).
- Add satellite fire detections to the standard format: `/unstructured/fire_detections/<stream>`,
  one group per satellite with a `detections` table and an `observations` table, and the namespace
  variables `FIRE_RADIATIVE_POWER`, `FIRE_DETECTION_CONFIDENCE`, `FIRE_TEMPERATURE`,
  `BRIGHTNESS_TEMPERATURE_MIR`, `BRIGHTNESS_TEMPERATURE_TIR`, `PIXEL_SIZE_SCAN`, `PIXEL_SIZE_TRACK`,
  `FOOTPRINT_LAT`, `FOOTPRINT_LON`, `DAY_NIGHT_FLAG`, and `OBSERVED_FRACTION`.
- Add the key services `firms` (`FIRMS_MAP_KEY`), `goes`, and `cmr` (anonymous). `redact` also
  removes a FIRMS key from a URL path.
- Add `firebench.acquisition.cmr`: the granules of a fire product over a box from NASA CMR, merged
  into overpasses with the share of the box each one covered.
- Add `firebench.acquisition.firms` and `firebench data firms`: the VIIRS and MODIS detections of a
  domain and window from NASA FIRMS, with the CMR overpasses, as one JSON bundle that keeps every
  CSV verbatim and never holds the key.
- Add `firebench.acquisition.goes_fdc` and `firebench data goes-fdc`: the GOES ABI fire product
  (`ABI-L2-FDCC`) scans of a window, with the satellite of each platform resolved by date, one scan
  per time step, downloaded in parallel.
- Add `standardize_firms_bundle`, `standardize_goes_fdc`, `read_fdc_file` (h5py, no netCDF4),
  `list_fire_detection_streams`, `confidence_class`, and `frp_time_series` to
  `firebench.standardize`. `frp_time_series` gives the FRP total of each observation: 0 when the
  sensor saw no fire, NaN when no detection has FRP, and no entry when the sensor did not look.
- Add `placemark` to `read_kml_layer` and `standardize_perimeter_from_kml`: only the polygons of the
  placemarks of that name are read, and the name is stored in the group attribute `placemark`.
  `list_kml_layers` lists the named polygon placemarks of each layer (`placemarks`). The NIROPS files of
  2026 put `Heat Perimeter`, `Intense Heat`, and `Scattered Heat` in one document with no folder, so
  the perimeter is told apart by its placemark, not by its layer.
- Add score cards composed of chosen KPI groups to the Caldor benchmark. `describe_composable_groups`
  lists every group with its kind, period, weather variable, weight, and KPIs;
  `compose_target(group_names)` registers an aggregation scheme of those groups with their own
  weights and returns its name (`C-` and 12 hex digits of the hash of the sorted names, so the same
  selection gives the same target); `run_caldor_benchmark(..., groups=[...])` scores it.
- Add `firebench data synoptic`, which downloads the Synoptic weather-station time series of a
  domain and a UTC window with the user's own token and writes them as one raw Synoptic JSON file,
  the file the weather QC pipeline reads.
- Add `read_kml_layer` to `firebench.standardize`: the polygons of one layer of a KML or KMZ file,
  read as `standardize_perimeter_from_kml` reads them, every hole kept, without writing anything. It
  lets a tool show a layer before a perimeter is standardized from it.
- Add `exclude_polygons` to the RAVG standardization functions, beside `exclude_boxes`: the cells
  strictly inside geographic polygons, given as (lat, lon) vertices, are set to the fill value, and
  the polygons are recorded in the group attribute `excluded_polygons`. A polygon that crosses
  itself is refused.
- Add optional fire-weather diagnostics to the weather-forecast benchmark (`benchmark.diagnostics` in
  the setup file, `WxForecastSpec.diagnostics`): the vapour pressure deficit and the Fosberg fire
  weather index, scored like a variable, and the events low RH, strong wind, and critical fire
  weather, scored with POD, FAR, and CSI counted over every station and hour of a lead bin. Their
  groups have weight 0, so the total score is unchanged. `wx_forecast.kpi_table` lists every KPI of
  a cycle with its variable, metric, station set, lead bin, group, and family.
- Move every parameter of the weather-forecast benchmark to one file of the package,
  `resources/benchmarks/wx_forecast.toml`, read by `firebench.benchmarks.wx_parameters`: setup
  defaults, the penalty for missing model data, station-set and family weights, the unit and
  normalization of each variable and index, and the event thresholds. The file is read from the
  installed package only, so a FireBench version identifies the parameters of a result, and a
  result records the SHA-256 of the file as `benchmark_parameters`. Scores are unchanged.
- Add `firebench.metrics.fire_weather` (saturation vapour pressure, vapour pressure deficit,
  equilibrium moisture content, Fosberg fire weather index) and the confusion-matrix metrics
  `binary_false_alarm_ratio` and `binary_critical_success_index`.
- Add `exclude_boxes` to the RAVG standardization functions, to set the cells inside geographic
  boxes to the fill value and record the boxes in the group attribute `excluded_boxes`.
- Add `list_dins_incidents` and `standardize_dins_building_damage` to `firebench.standardize`, to
  match the building damage of a CAL FIRE DINS incident to building footprints and write the
  buildings under `/points`. An incident is a name and an incident number: a name that covers
  several incident numbers is refused until the numbers are given.
- Add `list_kml_layers` and `standardize_perimeter_from_kml` to `firebench.standardize`, to list
  the layers of a KML or KMZ file and register one fire perimeter under `/polygons` with its KML
  file, checksum, time, and burnt area. Every hole of a polygon is kept, also in files that put
  several rings in one inner boundary.
- Add the `fbf-reviewed-obs-dataset` certificate name, export `hdf5_subject_digest_sha256` from
  `firebench.signing`, and document the certificate format so another signer can write a
  certificate that FireBench verifies. A registered key whose public key file is missing is now
  reported as a failed verification instead of raising `FileNotFoundError`.
- Support token-linked Synoptic HTTP origins, interactive setup, origin management commands,
  explicit overrides, and ordered fallback on authorization errors.
- Add `firebench keys` to store, list, check, and remove data-provider API keys (for example the
  Synoptic token) with private file permissions, an explicit lookup order, and fingerprints instead
  of printed values, plus `firebench cache info/clean` for the local download cache.
- Add a cached HRRR surface-forecast downloader (`firebench.acquisition.hrrr`) that fetches only the
  needed GRIB2 messages from the NOAA Open Data bucket through `.idx` byte ranges, knows each HRRR
  version's forecast horizon, and decodes files with the optional `firebench[hrrr]` extra.
- Add a Synoptic station time-series client that sizes time chunks under the 100,000 station-hour
  request cap, merges and caches them, drops stations the standardizer cannot read, never logs the
  token, and a `firebench keys check synoptic --online` token test.
- Add hourly and 3-hourly cadence weather scoring (`firebench.benchmarks.wx_cadence`) that joins
  model and observations on mandatory UTC top-of-hour marks, matching the nearest finite
  observation within a tolerance, penalizing missing model marks, and excluding stations below an
  observation-coverage floor.
- Add an embedded HRRR weather-station adapter that writes one standard model file per forecast
  cycle at HRRR's native hourly valid times, rotates grid-relative winds to earth, brings 10 m wind
  to each station's sensor height with the neutral log law and HRRR roughness, declares every
  sensor height, and records the per-station terrain-height difference.
- Add a generic weather-forecast benchmark (`firebench.benchmarks.wx_forecast`) that scores one
  forecast cycle on cadence tiers and lead-time bins with semantic benchmark IDs such as
  `WX-AT-MAE-MEAN-TSO-1H-F0148`, keeps the analysis hour in a weight-0 informational group, and
  reports variables without model data or observations as excluded instead of scoring them.
- Show the observation `data_tier` in the score-card footer when the dataset records one.
- Add `firebench wx init/plan/run/score`, an automated weather-forecast benchmark driven by a YAML
  setup (bounding box and window, or a case preset such as `2021_Caldor` `H012`): Synoptic
  observations are fetched or read from a saved payload, quality controlled in `conservative_auto`
  mode and tagged `data_tier: provisional`, HRRR forecasts are downloaded in parallel, adapted to
  the stations and scored per cycle, and every stage is cached so an unchanged re-run does nothing.
- Add verification level D for benchmark runs whose observational dataset lacks a valid
  `fb-verified-obs-dataset` certificate or cannot be verified with GPG.
- Add an auditable Synoptic weather-QC pipeline with versioned TOML policies, deterministic action
  IDs, candidate and final HDF5 stages, JSON manifests, text logs, and CLI process/review/finalize
  commands.
- Add a weather-QC GUI Actions tab for reviewer-attributed accept, reject, acknowledge, reset, edit,
  navigation, filtering, inline optional decision comments, and finalization workflows.
- Add an audited Station Detail control for omitting a complete station-variable dataset from the
  finalized weather HDF5 while retaining the station and its other variables.
- Add resolution-aware, elapsed-time frozen-sensor checks that require changing-neighbor evidence,
  report quantization uncertainty, and retain low-confidence findings without proposing removal.
- Add policy version 3 frozen-sensor triage, grouped sensor reviews, conservative near-certain
  automatic corrections, contextual zero-wind handling, and a visible review-queue target.
- Add policy version 4 risk gates for extreme and elevated zero-wind stations and required review
  of gap, dropout, and outage findings, with structured selectors in manifest schema version 2.
- Add policy version 5 review and conservative-auto modes, with fixed-point station or variable
  exclusions that leave no doubtful datasets pending in unattended workflows.
- Add policy version 6 conservative scoping, with configurable variable groups and audit-only
  availability findings that preserve otherwise usable station measurements.
- Add policy version 7 local-context jump detection, with configurable change, rate, and deviation
  thresholds and range-level corrections for implausible sensor excursions.
- Extend policy version 8 jump detection to high-confidence relative-humidity and 10-hour
  fuel-moisture excursions while rejecting non-finite boundary evidence.
- Add a policy version 9 neighbour-consistency check that excludes air temperature from stations
  whose hour-paired, lapse-adjusted median bias against stations within 20 km reaches 10 °C,
  catching biased sensors that pass bounds, frozen, and jump checks in short evaluation windows.
- Add an Actions-to-Detail review queue with issue-period zoom, highlighted samples, grouped-range
  navigation, in-place decisions, automatic advancement, live selection/sort synchronization, and
  read-only audit findings.

### Changed
- `check_model_for_window` accepts a station series of a forecast window when its finite values cover
  the period (first at or before the start, last at or after the end) with no step over
  `max_step_minutes` (60), instead of a value at every round time of the cadence; a finer series
  enters, and a gap or an early stop is named in the reason. A window's `cadence_minutes` longer than
  `max_step_minutes` is a problem of `check_window`. The report keeps its shape.
- The `fire_radiative_power` family leaves out every observation with an FRP total of 0 ("no fire
  detected") or under its instrument's detection limit ("under the detection limit of ABI (50 MW)"),
  and `observation_ok` is False for them: the KPIs ask how right the model's FRP is where a satellite
  detected fire, no longer whether the model burns where none was detected. `min_observed_fraction`
  and the rule "no detectable fire on either side" go, with nothing left to decide. This raises the
  FRP scores of a model that burns where satellites saw none; `version` stays 2026.1, as for the
  earlier FRP changes, since FireBench refuses a published definition naming an older version.
- The model's plume of the `radar_plume` family is now where its tracer, a mass concentration, reaches
  `tracer_threshold` of `[radar_plume]` (1 ug/m^3, units in `tracer_threshold_units`), on the sections
  and over the frames alike, instead of a share (0.01) of the tracer's largest value on the section or
  frame at that time: a fixed detection limit, the same for every model and case. `fire_case.toml` keeps
  version 2026.1, as for the earlier changes of the family. `passive_tracer` must be given in Pint
  units of mass per volume, which FireBench converts (`concentration_factor`); a tracer in other units
  (`1`, or a mixing ratio such as `ug/kg`) gives no plume, and its mask, top, centroid, and rank
  KPIs are not computed, with the reason. `plume_cell_mask` and `plume_cell_counts` take an absolute
  threshold; `plume_cells` of a frame records it as `tracer_threshold` (with
  `tracer_threshold_units`), a frame counted at another threshold or at a share is not scored (its
  map KPIs now check it too), and a template that holds the share is refused with "download the kit
  again". `write_plume_section` and `write_plume_points` write the tracer in `ug/m^3` by default.
  `radar_plume_values` gives `tracer_threshold` and `tracer_threshold_units` instead of
  `tracer_relative_threshold`, and the tracer of its sections and of the model's points in `ug/m^3`.
- The `fire_radiative_power` family scores every observation that reports fire, whatever share of its
  frame it saw; `min_observed_fraction` now applies to observations of 0 only ("no fire seen, and it
  saw ..."). An observation of 0 is left out when the model's upper bound is at most the detection
  limit ("no detectable fire on either side"), where it was left out at an upper bound of exactly 0.
  These changes and the two above change FRP scores; `[fire_radiative_power]` gains
  `detection_limits`, `log_error_cap`, and `log_error_weight` without raising `version` (2026.1).
- Lower the reflectivity of the radar plume mask (`min_dbz` of `resources/radar.toml`) from 10 to
  5 dBZ and raise the file's version to 2026.2. The plume of a weak, smoky column was cut at its
  edges: on the Hawk Fire's KRGX cross sections most cells where the model saw a plume and the radar
  mask did not were below 10 dBZ, and the section mask IoU of a WRF-SFIRE run rises from
  0.19 to 0.26. The mask's other bounds are unchanged; plume composites, echo tops, plume top maps,
  and every `radar_plume` KPI follow it.

- The `radar_plume` family reads the model at the radar's own times and places, not on its own grid:
  `/spatial_3d/plume/sections/<SITE>/<name>` holds `passive_tracer`, `wind_u`, `wind_v`, and `wind_w`
  on the nodes of each section at the start of each volume, which the model-output template lists
  with NaN values. The raw output of a model stays where it ran; its adapter interpolates between its
  output times. `model_requirements` takes the family's entry; the 4D group of `position_lat`,
  `position_lon`, `position_z`, and the fields is no longer read.

- `firebench wx run`: the stage that downloads forecasts is named `model` (it was `hrrr`, still
  accepted as an alias by `--steps` and `WxForecastWorkflow.run`), and its records and model files are
  named after the setup's model (`gfs 2021082000`, `models/gfs_2021082000.h5`).
- The family `canopy_cover_loss` scores RAVG's five classes, on the cells with canopy where both the
  observations and the model give a class from 1 to 5: a cell the model leaves unburnt (9) or without
  a value (0) is left out, so the family scores how much canopy a model consumes where it burns, and
  the perimeters score where it burns. Its KPIs are the class accuracy, the accuracy within one class,
  the quadratic weighted kappa, the macro F1, the mean absolute class error, the mean class bias, the
  precision, recall, and F1 of high loss (class 5), and the share of observed cells evaluated;
  `[canopy_cover_loss]` gains their weights and scales. Its six binary KPIs are gone. The parameter
  set keeps `version = "2026.1"`: no definition of that version holding the family was published.
- A radar cross section's name may hold upper-case letters and underscores (`Plume_1`): 1 to 40
  letters, digits, hyphens, and underscores.
- The KPI functions of FB001 take the dataset path of building damage, the projection of the
  perimeter indices and areas, and the relative area error at score 50 as keyword arguments, with
  FB001's values as defaults, so that generic cases reuse them. FB001's results do not change.
- Read the CAL FIRE DINS tables exported since 2026: column names may start with the `*` that marks a
  required column (`* Damage`, `* Incident Name`), and the renamed classes `Affected (>0-10%)` and
  `Major (25-50%)` rank as `Affected (1-9%)` and `Major (26-50%)` and fall in the same binary class
  of the Caldor benchmark.
- `standardize_landfire_from_geotiff` writes the licence terms of the group, as the Synoptic
  standardization does: `license` (`/DATA_LICENSES/LANDFIRE.txt`), `redistribution_allowed`
  (true), `public_access_level` (`Public`), and `data_use_restrictions`. The data package must ship
  `DATA_LICENSES/LANDFIRE.txt`.
- Treat every fuel-moisture sensor as a trusted source: 10 h FMC stations enter the TSO station set
  regardless of their sensor-height confidence and skip the model/observation height match.
- Move the weather-station selection, requirement, run-loop, and aggregation helpers of the Caldor
  benchmark to `firebench.benchmarks.wx_common` so other cases can reuse them; Caldor benchmark IDs
  and results are unchanged.
- Store weather-QC manifest references and reviewer identity in version 3 GUI sessions, add
  version 4 frozen-sensor settings, and add version 5 triage settings while retaining older readers.
- Keep policy-v3 weather outages, gaps, and dropouts as audit-only diagnostics for reproducibility;
  policy v4 requires their review by default. Zero-wind range corrections affect only wind speed.
- Compute the pending fraction from human-review actions instead of all automatic operations, use
  contiguous finite-data coverage for neighbor evidence, and rerun zero-wind diagnostics after
  finalization.
- Group wind speed, direction, and gust exclusions in policy version 6 while reserving complete
  station exclusion for source-wide, structural, time-axis, and empty-data failures.

### Fixed
- Use model-specific input units in the Anderson 2015 rate-of-spread workflow and convert percent
  grade to a slope angle before running the model.
- Fix ambiguous API documentation links in the Halo lidar parameter types so strict documentation
  builds complete without cross-reference warnings.
- Keep perimeter-area tests compatible with Pint's survey and international acre definitions by
  using FireBench's unit registry for the conversion, while retaining strict geometry checks.
- Fix Python 3.10 test collection and execution by using the existing `tomli` fallback in radar
  and catalogue tests when `tomllib` is unavailable.
- `read_mtbs_boundaries` repairs a perimeter that is not a valid geometry in the file (a ring that
  crosses itself: 48 of the 31,514 MTBS perimeters of November 2026, among them Detwiler 2017 and
  North 2020) with `shapely.make_valid`, keeping its polygons, and marks it in the new column
  `perimeter_repaired`. `validate_event_catalogue` refused a catalogue holding one. The repaired
  areas match MTBS' `BurnBndAc` (Detwiler: 83,298 acres repaired, 83,375 recorded).
- Name a composed target by its KPI groups in the title of the score card and the comparison
  score card (`Air Temp, RH, Wind Direction, Wind Speed W2`, the shared period once; their count
  beyond four) instead of its digest (`C-9f3363914dbe`). The result file keeps the digest.
- Show a group's own name in the score card and the comparison score card when another group of
  the card shares its display name: every weather group of a Caldor period (FB001) read
  "Group: Weather Stations".
- Correct nearest-grid-point lookup on regular latitude/longitude grids by scaling longitude
  distances with latitude and comparing squared distances with a squared early-exit threshold.
- Compute wind-direction circular bias from paired angular differences rather than the
  difference of circular means, and report exact antipodal bias as +180 degrees to match
  the documented range.
- Give `RELATIVE_HUMIDITY` its unit, `%`, in the namespace page, which read `[m s-1]`.
- A VIIRS or MODIS detection timed up to one granule before the overpass CMR lists for the box now
  belongs to that overpass (`standardize_firms_bundle`); it got an observation of its own, with an
  unknown share of the frame, and the overpass counted as one without fire. `frp_time_series` counts
  such an observation of a file written before in the overpass whose span it overlaps.

- Store the positions of gridded data standardized from a GeoTIFF (RAVG, MTBS, LANDFIRE) at the
  center of each pixel. They were at its upper-left corner, half a pixel off on both axes (15 m
  for 30 m pixels). The RAVG `exclude_boxes` option tests the corrected positions.
- Penalize a missing model `wind_direction` value as the observed direction rotated 180 degrees
  instead of a fixed out-of-range constant, which wrapped modulo 360 and could land close to the
  true direction instead of maximizing the circular error used by the wind-direction KPI.
- Interpret all Synoptic timestamp clock values as UTC regardless of station timezone or explicit
  timestamp offset, preventing station-timezone shifts during standardization and weather QC.
- Prevent Detail review advancement from failing when Matplotlib has already detached the previous
  issue highlight during a time-series redraw.
- Let Synoptic standardization bind provenance to an original source hash and write UTC time origins
  while retaining each station's source timezone.
- Hash variable-length strings and sequences in `hdf5_subject_digest_sha256` by their content,
  each preceded by its length, not by the pointers h5py reads them as. The digest of a file holding
  them (the GOES and FIRMS fire detections) changed at every read, so a certificate written on it
  never verified. The digest of every other file is unchanged.

## [0.10.0] - 2026 / 08 / 27

### Added

- Add standalone and period-based Caldor targets, including combinable building, perimeter, and
  weather flags discoverable through `firebench list`.
- Add the `T` period-target flag for TSO-only Caldor weather runs while retaining `W` for TSO plus
  zero-weight all-sources diagnostics.
- Integrate the `firebench-adapter-common` source code into FireBench as `firebench.adapter_common`.
- Allow `firebench data get` to resolve benchmark registry short names such as `2021_Caldor`.
- Add verified PG&E station wind sensor-height fallback data.
- Add task-oriented documentation, complete CLI and API references, executable examples, and strict
  documentation CI.
- Document the weather-station QC GUI workflow, assertion semantics, JSON sessions, and exports,
  and include `wx-qc` in the CLI reference.
- Add an adaptive OpenStreetMap road basemap with an offline fallback to the weather-station QC map.
- Define the Caldor weather sensor-height, confidence-level, TSO, all-sources, and model-height
  contract.
- Add versioned, provenance-bearing weather sensor-height resources, semantic validation, a
  source-precedence resolver, and an explicit Synoptic proposal workflow.
- Add a deterministic Caldor weather release inventory bound to the observation-file hash,
  FireBench and benchmark-data versions, and trusted-height resource hashes.

### Changed

- Require `firebench run CASE TARGET MODEL_OUTPUT` and replace `-a` with benchmark targets such as `H013_P`.
- Use explicit TSO and all-sources station selection, canonical numeric sensor-height confidence,
  and shared selection logic for Caldor weather execution and CLI station counts.
- Preserve selected sensor-height provenance in standardized Synoptic variables and replace the
  temporary trusted-history side effect with reviewed proposal exports.
- Require prepared TSO model weather variables to record a sensor height matching the trusted
  observation within 0.01 m after unit conversion.
- Give TSO and all-sources weather KPIs explicit names, weight TSO at 1, and retain all sources as
  zero-weight diagnostics. This changes weather aggregation, so FireBench 0.10 weather and total
  scores are not directly comparable with FireBench 0.9 or earlier 0.10 development builds.
- Revise Caldor perimeter weights and normalization; FireBench 0.10 scores are not directly
  comparable with FireBench 0.9 scores.
- Expand benchmark discovery and target details in `firebench list` and generated reports.
- Improve score-card labels, group names, and colorblind-safe score visualization.
- Add observed-versus-modeled perimeter contours and KPI annotations to generated reports.

### Fixed

- Allow a downloaded legacy observation package to serve as both model and observation input for
  a TSO smoke test without relaxing numeric sensor-height requirements for separate model files.
- Keep static benchmark listing below half a second by deferring Caldor scientific, geospatial,
  plotting, and PDF imports until runtime functionality is requested.
- Pin the Hatchling build backend below 1.32 so built distributions declare a metadata
  version that Twine and PyPI accept.
- Install the `docs` extra when building on Read the Docs, so the Sphinx extensions that
  `docs/conf.py` loads are present, and drop the duplicate `docs/requirements.txt` that had
  drifted from it.
- Read the pre-0.10 combined `"<level> - <description>"` sensor-height confidence strings, so
  observational packages standardized before the canonical numeric attribute keep their verified
  stations in TSO instead of falling back to level 0. Only the exact historical values written by
  FireBench are recognized.
- Read the pre-0.10 decimal-string `sensor_height` attribute for observational weather data, which
  those releases wrote for exactly the provider-supplied heights that carry verified confidence.
  Model output must still record a numeric height.
- Report the period, and therefore the weather-station counts, for retained benchmark target
  aliases such as `WX1`, `WX_WH13`, and `FP_H13` in `firebench list` and generated reports.
- Render score cards and comparison score cards for runs where aggregation ignored a KPI or
  dropped a group with no eligible weighted KPI, reporting them as not scored instead of failing
  with a `KeyError`.
- Treat missing or malformed sensor-height confidence as level 0 with one contextual warning, and
  ignore empty weather station sets without adding a KPI value or aggregation contribution.
- Exclude and report only the affected TSO station when model sensor-height metadata is missing,
  dimensionally incompatible, or mismatched.
- Reject unsupported HDF5 standard versions and verify referenced polygon files by path, size, and
  SHA-256 before benchmarks run.
- Record verified observational and model referenced-file metadata in benchmark result provenance.
- Bundle runtime datasets in installed distributions and resolve default data through package
  resources instead of repository-relative paths.
- Avoid loading scientific, geospatial, plotting, and PDF dependencies when displaying CLI help.
- Resolve external polygon paths relative to their HDF5 file during benchmark requirement checks.
- Preserve established Caldor weather KPI identifiers and canonicalize combined target flags.
- Support UTC and extended ISO 8601 `date_time` values when standardizing Synoptic observations.
- Correct weather-station QC handling for contiguous frozen/dropout runs, invalid time axes, and
  longest and cumulative outage metrics.
- Apply weather-station QC issue filters consistently and prevent conflicting skipped and greenlit
  station decisions.
- Make weather-station QC exports atomic and safely serialized, and apply skipped stations and
  record removals to cleaned H5 copies.
- Replace weather-station QC pickle sessions with validated, atomic, versioned JSON sessions that
  recompute station statistics from the referenced H5 when restored.
- Support Contextily 1.6 when loading wx-QC road tiles and show complete basemap errors in a dialog
  and terminal log.

## [0.9.0] - 2026 / 05 / 18
### Added
- Add the `firebench` command line interface for benchmark discovery, data download, and benchmark execution:
  - `firebench list` lists available benchmark cases.
  - `firebench data versions` lists available data versions for a benchmark case.
  - `firebench data get` downloads benchmark data.
  - `firebench run` runs a benchmark case against a model output in FireBench standard HDF5 format.
- Add regression tests covering import, CLI, benchmark discovery, and deprecated environment-variable behavior without requiring local environment configuration.
- Added official PyPI/TestPyPI packaging and distribution support for firebench.
- Python 3.14 support

### Benchmarks
- Add the FB001 2021 Caldor Fire benchmark to the benchmark registry.
- Add Caldor benchmark data version metadata for CLI downloads.

### Documentation
- Add a CLI tutorial showing how to download the Caldor Fire case and run it.
- Update setup instructions to describe default FireBench data and local database paths instead of requiring environment variables.

### Changed
- Remove the mandatory dependency on `FIREBENCH_DATA_PATH` and `FIREBENCH_LOCAL_DB` for import, installation, CLI usage, tests, and benchmark discovery.
- Use default paths when legacy environment variables are not set:
  - FireBench data is resolved from the package or repository `data` directory.
  - The local database defaults to `~/.firebench/local_db`.
- Add explicit `data_path` and `local_db_path` arguments where local paths are needed.
- Stop using Git LFS for repository-managed files.

### Deprecated
- Deprecate `FIREBENCH_DATA_PATH`. Use the FireBench data configuration or pass `data_path` explicitly instead.
- Deprecate `FIREBENCH_LOCAL_DB`. Use the FireBench local database configuration or pass `local_db_path` explicitly instead.
- Legacy environment-variable support remains available temporarily and now emits `DeprecationWarning`.

## [0.8.1] - 2026 / 03 / 15
### Fixes
- bias metric: computes x1 mean only where x2 is not Nan

### Miscellaneous
- FireBench Standard file format 1.0
- litting
- add tests for metrics
- fix security warnings

## [0.8.0] - 2026 / 01 / 14
### Added
- 2021 Caldor case FB001 documentation and benchmarks (See Zenodo FireBench for release)
- package `metrics`: contains kpi functions, metrics functions for perimeters, 1D datasets, confusion matrix.
- package `standardize`: contains standardization functions for landfire, mtbs, ravg, synoptic, geotiff.
- package `signing`: contains functions for certification (hardware encryption) and verification of certificates (`verify_certificate_in_dict`, `verify_certificates_in_h5`). Verification functions require `gpg` (not needed for benchmarking functions).
- Public Key for certificates verification

### Documentation
- FireBench Standard file format
- Add Key Performance Indicators, Metrics, Score and Normalization information

## [0.7.0] - 2025 / 08 / 09
### Added
- `anderson_2015_stats`: Plot statistics from the Anderson 2015 dataset.
- `array_to_geopolygons`: Convert an array field into geospatial polygons at a given iso-value, preserving holes.
- `auto_bins`: Automatically generate histogram bin edges for plotting, based on data range.
- `CS505_cl`: Compute the half-width of the confidence interval for measurement error of the Campbell Scientific CS505 Fuel Moisture Sensor.
- `CS506_cl`: Compute the half-width of the confidence interval for measurement error of the Campbell Scientific CS506 Fuel Moisture Sensor.
- `current_datetime_iso8601`: Get the current datetime as an ISO 8601 formatted string (YYYY-MM-DDTHH:MM[:SS]±HH:MM).
- `datetime_to_iso8601`: Convert a given datetime to an ISO 8601 formatted string (YYYY-MM-DDTHH:MM[:SS]±HH:MM).
- `jaccard_binary`: Compute the IoU, i.e. Jaccard Index, between two fire perimeters described as 2D binary masks.
- `jaccard_polygon`: Compute the Intersection over Union (IoU), i.e. Jaccard Index, between two fire perimeters described as geospatial polygons.
- `sorensen_dice_binary`: Compute the Sorensen-Dice index between two fire perimeters described as 2D binary masks.
- `sorensen_dice_polygon`: Compute the Sorensen-Dice index between two fire perimeters described as geospatial polygons.
- `read_quantity_from_fb_dataset`: Read a dataset from an HDF5 file, group, or dataset node and return it as a Pint Quantity according to the FireBench I/O standard.
- `rmse`: Compute the Root Mean Square Error (RMSE) between two arrays, ignoring NaNs.
- `nmse_range`: Compute the Normalized Mean Square Error (NMSE) between two arrays, using the range of the reference signal as normalization.
- `nmse_power`: Compute the Normalized Mean Square Error (NMSE) between two arrays, using the product of their mean values as normalization.

### Documentation
- Updated developer documentation
- Refactoring of Benchmarks page. Benchmarks are now sorted by model context instead of metric context.
- Tags have a colorful badge.
- Add documentation for FireBench standard file format version 0.1.

### Benchmarks
- Improve Anderson 2015 Validation benchmark document.
- Refactoring of `ROS validation using Anderson 2015 dataset` to use the FireBench I/O standard.

### Miscellaneous
- Support Python 3.13
- Support numpy version >= 2.0
- Dependency to matplotlib > 3.8

### Fix
- Comma missing in two row of Anderson 2015 dataset.

## [0.6.1] - 2025 / 05 / 20
### Added
- Add citation metadata in CITATION.cff file

## [0.6.0] - 2025 / 05 / 08
### Documentation
- Add benchmark proposal and run templates
- Add Call for Benchmarks section in the main page

## [0.5.0] - 2025 / 04 / 10
### Documentation
- Remove legacy GitHub Pages & Jekyll documentation.
- Move the documentation to ReadTheDocs.
- Add API documentation using Sphinx

## [0.4.0] - 2025 / 04 / 03
### Added 
- Urban canyon vertical wind interpolation Masson_canyon
- Fuel load per element size in Anderson Fuel Model (1h, 10h, 100h, live)
- Implementation of the `Santoni_2011` rate of spread model

## [0.3.2] - 2024 / 12 / 16
### Added 
- import_scott_burgan_40_fuel_model wrapper function to simplify import of Scott and Burgan fuel model
- import_anderson_13_fuel_model wrapper function to simplify import of Anderson fuel model
- import_wudapt_fuel_model wrapper function to simplify import of WUDAPT urban fuel model
- Sensitivity workflow scripts for rate of spread models using WUDAPT urban fuel model.

### Fixed
- Fuel moisture of extinction unit is `dimensionless` instead of `percent` in Anderson13.json

### Documentation
- Add benchmark results for:
  - Rate of spread model sensitivity using WUDAPT urban fuel model:
    - Hamada 1
    - Hamada 2
  - Rate of spread model sensitivity using Scott and Burgan 40 fuel model:
    - Rothermel_SFIRE
    - Balbi 2022
  - Rate of spread model execution time:
    - Hamada 1
    - Hamada 2
- Update benchmark results for:
  - Rate of spread model sensitivity using Anderson 13 fuel model:
    - Rothermel_SFIRE

## [0.3.1] - 2024 / 12 / 03
### Added
- Efficiency workflow scripts for rate of spread model performance evaluation using Anderson fuel model.

### Documentation
- Add benchmark results for:
  - Rate of spread model execution time:
    - Rothermel_SFIRE
    - Balbi 2022

## [0.3.0] - 2024 / 11 / 24
### Added
- `ScottandBurgan40` fuel model
- Scott and Burgan utility function
  - `add_scott_and_burgan_total_fuel_load`: aggregate the fuel load per element size to the total fuel load
  - `add_scott_and_burgan_total_savr`: calculate the total surface area to volume ratio as weighted average of the savr of the fuel elements described in SB40.
- Fuel model utility functions:
  - `find_closest_fuel_class_by_properties`: retrieve the fuel class having the closest properties to a target set of properties.
- Wind reduction factor functions
  - `use_wind_reduction_factor` from value, fuel model dictionary, or list
  - `Baughman_20ft_wind_reduction_factor_unsheltered` from Baughman, R. G., & Albini, F. A. (1980) 
  - `Baughman_generalized_wind_reduction_factor_unsheltered`: Generalized wind reduction factor derived from Albini (1979)
- Add hash of file when copying to record
- Modify the date in report automatically with copying to record

### Changed
- External management of wind reduction factor (no more present in rate of spread models)
- Management of units for rate of spread model simplified using `compute_ros_with_units`
- Record management to save workflow

### Documentation
- Add Fire Models information and Dataset and fire experiment information sections
- Add pages for:
  - Rothermel_SFIRE
  - Balbi_2022_fixed_SFIRE
  - Hamada 1
  - Hamada 2
  - Anderson13
  - ScottandBurgan40
  - WUDAPT_urban
  - Wind reduction factor methods
- Add benchmark results for:
  - Validation Anderson 2015:
    - Rotherme_SFIRE
    - Balbi 2022
  - Sensitivity to environmental variable for Anderson 13 fuel model:
    - Rotherme_SFIRE
    - Balbi 2022

## [0.2.0] - 2024 / 10 / 17
### Added
- Hamada_1 urban rate of spread
- Hamada_2 urban rate of spread
- Balbi 2022 vegetation rate of spread model
- WUDAPT_urban fuel database

### Changed
- License APACHE 2.0 is used instead of MIT

### Documentation
- Add dependencies, developers guide, and license pages
- minor fixes to fuel models tutorial

## [0.1.0] - 2024 / 07 / 09
### Added
- Documentation for the rate of spread sensitivity workflow
- Add changelog to documentation
- Archive for the rate of spread sensitivity workflow with the `Rothermel_SFIRE` model
- Change output filename for the rate of spread sensitivity workflow

### Fixes
- unit issues in the rate of spread sensitivity workflow

## [0.0.1] - 2024 / 07 / 08
### Added
- Initial release of the FireBench library.
- Implementation of the `Rothermel_SFIRE` rate of spread model.
- Fuel model `Anderson13` corresponding to Anderson 13 fuel categories
- Basic tools and utilities for fire modeling.
- Sensitivity analysis workflow for environmental variables.
  - Workflow scripts `03_01_sensitivity_env_var` for performing sensitivity analysis.
- Integration with GitHub Actions for continuous integration.
- Documentation setup using GitHub Pages.
- Initial implementation of unit tests using `pytest`.

### Features
- Support for default and custom fuel models.
- Functionality for reading and validating fuel model data.
- Utilities for converting units and checking input data quality.
- Calculation of Sobol sensitivity indices for rate of spread models.
- Saving workflow results and data to HDF5 files.
- Plotting of Sobol sensitivity indices for different fuel classes.

### Documentation
- Overview of the FireBench project.
- Tutorials for using default and custom fuel models.
- How-to guides for sensitivity analysis workflows.
- Setup instructions for the development environment.
- Contribution guidelines and code of conduct.
