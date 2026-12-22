# DistrictHeatingSim — Technical Backlog / Known Issues

> Living document. Consolidated from the holistic code review plus findings made
> while integrating the 1D thermal storage model (2026-06). Ordered roughly by
> leverage. Update entries as they land.

## Recently resolved
- **1D thermal storage integration** — replaced `STES` / `StratifiedThermalStorage` /
  `SimpleThermalStorage` with `ThermalStorageAdapter` (network/seasonal) and
  `BufferStorage` (CHP/BiomassBoiler buffer), wrapping the published
  `thermal-energy-storage-1d` package. Merged to `main` 2026-06-09. Storage
  capital + maintenance cost now feeds the system LCOH.
- **`file://` dependency** — `pyproject.toml` now points at the public GitHub URL
  (was a local `file:///…` path that broke installs for everyone but the author).
- **Result-array divergence** (storage / buffer / unmet-demand rows) — the parallel
  result lists in `energy_system.py` are now appended in lockstep; previously they
  diverged and silently misaligned the results table, pie chart, Sankey and CSV
  export. *Structural refactor still open — see C4.*

---

## A. Foundation
### A1. Tests & CI/CD  ← in progress
~35k LOC with effectively no automated tests; `examples/` are the de-facto manual
tests. This is the safety net that makes every refactor below low-risk.
- **Landed 2026-06:** golden-master/regression suite on the GUI-free domain core —
  `tests/test_annuity.py` (VDI 2067 economics incl. the C5 footgun) and
  `tests/test_heat_generators.py` (GasBoiler, PowerToHeat, BiomassBoiler, CHP with
  frozen WGK / Wärmemenge / CO2 / primary-energy metrics). Deterministic fixtures
  in `tests/conftest.py`. GitHub Actions CI added (`.github/workflows/ci.yml`):
  `pytest` on 3.11 + 3.12 (gating) and `ruff` (advisory until the tree is clean).
  pytest/ruff config in `pyproject.toml`; `ruff` scoped to exclude the legacy GUI.
- **Landed 2026-06 (this session):** `tests/test_energy_system.py` — 34 tests:
  - `TestEnergySystemNoStorage` — integration golden-master (CHP + GasBoiler);
    pins `WGK_Gesamt`, per-tech `Wärmemengen`, and uses `_assert_parallel_lists()`
    to guard against C4-style divergence.
  - `TestEnergySystemWithNetworkStorage` — golden-master with a small
    `ThermalStorageAdapter` (100 m³ cylinder, 5 nodes); same structural guard;
    verifies SOC ∈ [0,1] and Q_loss ≥ 0 at system level.
  - `TestThermalStorageAdapter` — unit tests: SOC bounds, Q_loss ≥ 0, charge raises
    SOC / discharge lowers it, `to_dict`/`from_dict` roundtrip, old-config guard.
  - `TestBufferStorage` — unit tests: SOC/Q_loss bounds, history length, sign
    convention, reset.
  - `conftest.py` extended: `matplotlib.use('Agg')`, `time_steps`, `try_data_stub`,
    `cop_data_stub` fixtures. Suite now **68 passed** locally (Py 3.11, Windows).
- **Landed 2026-06 (ruff sweep):** ran ruff over the lint-scoped tree (src minus
  gui, + tests) for the first time — **694 → 48 findings**, all behaviour-preserving
  and test-verified (168 passed after each batch). Applied: PEP 585/604 type hints
  (UP006/UP045/UP007), import sorting (I001), empty f-strings (F541), unused-import
  removal (F401, +explicit `__all__` on `heat_generators/__init__.py`), comparison
  fixes (E711/E712), `zip(strict=False)` (B905). `energy_system.py` hand-cleaned
  (mutable-default args, removed `import *`, closure binding, `raise … from e`) — the
  whole **tested** domain core is now lint-clean.
- **Landed 2026-06 (lint long-tail → gating):** cleared the remaining **48 → 0**
  findings in the untested modules (`net_simulation_pandapipes`, `net_generation`,
  `heat_requirement`, `photovoltaics`, `DistrictHeatingSim.py`, `utilities`), all
  behaviour-preserving + verified (217 passed, import smokes on every touched module):
  B904 (exception chaining), F841 (dead code removed — incl. a wasted 8760-element
  `np.array` build; the `heat_requirement` column reads kept as KeyError validation),
  E741 (Easter `l`→`ll`), E722 (`except Exception`), E402 (moved the runtime pyogrio
  filter below the imports; `# noqa` on the intentional DeprecationWarning-before-imports
  block), B007 (unused loop vars → `_`). **`ruff check .` is now GATING in CI**
  (`continue-on-error` removed, ruff pinned to `0.15.16`); the scoped tree (src minus
  gui, + tests) is clean.
- **Landed 2026-06 (GUI widening, step 1):** assessed + started clearing the GUI.
  **224 findings → 50.** Surfaced **one real bug**: `welcome_screen.py` used
  `sys.frozen`/`sys._MEIPASS`/`sys.executable` with no module-level `import sys`
  (NameError in the frozen-exe path) — fixed (F821). Then a safe-autofix sweep over the
  whole GUI (I001, F401, UP006/045/035, UP015, …) cleared 171 more, all
  behaviour-preserving (verified: 57 GUI modules import offscreen, 217 passed). The
  GUI is **still excluded** from the gating config.
- **Landed 2026-06 (GUI widening, step 2 — DONE):** cleared the remaining 50
  behaviour-neutral findings (B905 `strict=False`, E712, B904 `from e`, B007 `_`,
  E702 semicolons split, F841 — side-effecting calls kept as statements incl. the
  `float()` UTM validation + `addButton`/`plot_surface`, pure reads deleted —, E722,
  UP007). **`gui` dropped from `extend-exclude`**, so `ruff check .` now lints + **gates
  the whole `src` tree incl. the GUI**. Verified: all 57 GUI modules import offscreen,
  217 passed.
- **Landed 2026-06 (simulation golden-master):** `tests/test_simulation_golden_master.py`
  drives the real Görlitz project through the exact GUI calc chain
  (`initialize_geojson` → `time_series_preprocessing` → `thermohydraulic_time_series_net`
  → `calculate_results`) and pins the headline KPIs — geometry/demand tight (rel 1e-4,
  match the GUI), pipeflow-derived looser (1–2 %, cross-platform drift), sizing
  structural (68 ISOPLUS). `slow` + skipif-data-absent; verified deterministic. This is
  the regression net under the whole 0.14 / net-simulation pipeline. *Minor finding:*
  `calculate_results` computes `Jahresgesamtwärmebedarf` from the full-year
  `waerme_ges_kW` while `Jahreswärmeerzeugung` reflects the simulated range — so for a
  **partial** run the loss KPIs are nonsensical (negative). Harmless for the GUI (runs
  the full year); slice the demand to `[start:end]` if partial runs ever matter.
- **Landed 2026-06 (examples smoke net):** `tests/test_examples_smoke.py` runs the
  GUI-free / network-free `examples/` scripts as subprocesses (UTF-8 + Agg + offscreen,
  from the repo root) and asserts they exit cleanly — the examples were the de-facto
  manual tests but nothing guarded them against API drift (they rot silently, cf. the
  0.13→0.14 migration and C13). Does **not** pin values (some use `np.random`); only
  catches crashes/import breakage. Fast set (03/03b/09/10/14/15/17/18_chp/BHKW) runs by
  default; `06`/`07` are `slow` (~15-25 s, numba). `08` excluded (multi-minute full time
  series — covered by `test_simulation_golden_master.py`). Network/Qt/external-path
  examples excluded. Surfaced + fixed C13 (encoding) and stale examples (18_stanet
  hardcoded OneDrive path → committed STANET data; 09 "not up-to-date" note removed).
- **Landed 2026-06 (ruff format adopted):** ran `ruff format` over the whole scoped tree
  (src incl. GUI + tests; examples/docs excluded) — **117 files reformatted**,
  behaviour-preserving (`ruff check` clean, 297 passed unchanged). The CI format step is
  now **gating** (`ruff format --check .`, `continue-on-error` removed) over the whole
  tree, not just `tests`. Formatting is no longer a decision — `ruff format` is canonical.
- **Landed 2026-06-28 (first GUI behaviour-test seam — `pytest-qt`):** added `pytest-qt`
  to the `dev` extra; `tests/conftest.py` pins `PYTEST_QT_API=pyqt6` (this machine has
  PyQt5/PyQt6/PySide6 all installed → pytest-qt would otherwise auto-pick the wrong
  binding and corrupt the in-process PyQt6 import). First widget-level behaviour tests,
  pinning the **C29 project-change reset** contract (the GUI resets previously had "no
  test seam"):
  - `tests/test_netsim_widgets.py` (5) — `PipeConfigTable.clear` (populate→clear empties
    + hides + is re-populatable) and `TimeSeriesWidget.clear` (dropdown teardown), driven
    through the public interface with lightweight pandas/`plot_data` fakes (no pandapipes
    solve). **NetworkPlotWidget is intentionally excluded** — it embeds a `QWebEngineView`
    which *crashes the process* under offscreen/headless Qt (construction already segfaults,
    exit 127); documented in the test module header.
  - `tests/test_tab_reset_views.py` (5) — `BuildingTabView.clear_display` (table + building
    combobox emptied, re-populatable) and `ComparisonDashboard.update_dashboard([])` →
    `clear_dashboard` (all KPI tiles back to "--"). Both views are WebEngine-free → stable
    headless. **342 passed** locally (Py 3.11, Windows), ruff + format clean.
  - **Pattern for the B1 GUI refactors:** construct the widget with the `qtbot` fixture,
    drive its public populate/clear/update methods with minimal fakes, assert observable
    state. Avoid widgets that embed `QWebEngineView` (NetworkPlotWidget, LeafletTab map) —
    no headless seam there; extract their GUI-free logic and test *that* instead.
- **Still open:**
  - The CI `lint`/`test` jobs are gating but still **unverified on GitHub** (heavy deps +
    2 git deps; first gating run happens on the next push — expect to tweak the install
    step). Can't be verified locally.

## B. Architecture & maintainability
### B1. God-objects in the GUI  ← in progress
- **`_04_technology_dialogs.py` (1582 → 28-line façade): DONE 2026-06.** Extracted
  into a `technology_dialogs/` package: declarative `Field`/`CheckField` schema +
  `SchemaDialog` base (`_base.py`), per-tech schemas (`_schemas.py`), schema-driven
  `_simple.py` (Gas/PowerToHeat/WasteHeatPump) and `_combustion.py`
  (Biomass/CHP/HolzgasCHP, shared 9-field storage block via `storage_fields()`).
  The 6 migrated dialogs shrank from ~668 lines of copy-paste to ~125 lines of
  dialog-specific code + 117 lines reusable infra. `_04` is now a re-export façade
  so the import path (`from ..._04_technology_dialogs import TechInputDialog`,
  used in `_03_technology_tab.py:25`) is unchanged. Behaviour pinned by
  `tests/test_technology_dialogs.py` (44 tests, green before *and* after).
  - **Follow-up DONE 2026-06:** `_base.py` gained `ComboField` + `Section` (group
    boxes) + a viz-friendly `_build_fields()`; `_solar.py` (212→86), `_geothermal.py`
    (128→63) and `_heat_pump.py` (River+Aqva, 155→70) are now schema-driven (3D-viz /
    CSV kept via `_build()`/`getInputs()` overrides; viz reads `self._widgets`).
    Viz wiring covered by `TestVisualizationSmoke`. **48 dialog tests green.**
  - **Deliberately left hand-written:** `_storage.py` (ThermalStorage1D). It is
    *unique* (no duplication to remove) and has dynamic loss-model/fluid sections +
    conditional output (`U_top`/`T_ambient` resolved from the active section, three
    widgets for one value). Forcing it through the schema would grow `_base.py` more
    than it shrinks the dialog — net negative. Leave as-is.
- **`osm_dialogs.py` (1248 → 939): DONE 2026-06.** Two near-identical download
  dialogs (`DownloadOSMDataDialog`, `OSMBuildingQueryDialog`) shared method-level
  duplication. Extracted in two steps:
  - `osm/area_selection.py` (GUI-free, **13 tests**): `build_highway_filter`,
    `polygon_from_csv`/`_from_geojson`, `resolve_area_polygon`. Both worker methods
    (`downloadWithOSMnx`/`downloadBuildings`) now call it; ~95 lines of duplicated
    geo logic removed and the C9 thread bug fixed.
  - `osm_dialogs_base.py::OSMDownloadDialogBase`: shared map-polygon capture
    (`getCapturedPolygonFromMap`, `clearCapturedPolygon`, `_begin_polygon_capture`),
    thread-lifecycle (`_onDownloadCanceled`/`_onDownloadError`) and construction,
    parametrised via `self._download_button` / `_temp_polygon_filename`. Both
    dialogs inherit it; import path (`from ...osm_dialogs import …`, used in
    `leaflet_tab.py:28`) unchanged. Smoke-tested by `tests/test_osm_dialogs.py`
    (14 tests). The two distinct `initUI`/`startQuery`/`_onDownloadComplete` stay
    per-dialog (genuinely different — streets have highway filters + 4 area types).
- `interactive_network_plot.py` **done (B1/B3, 2026-06)**: 1179 → 755 LOC, now a
  Plotly-only renderer; all net queries moved to the new `plot_data.py` (548 LOC,
  Plotly-/GUI-free, unit-tested). See B3.
- `main_view.py` (~~1244~~ **1183 LOC; B1 complete 2026-06-28 — rest is irreducible Qt glue**):
  - **Slice 1 (done):** extracted the project/variant filesystem logic into the new
    GUI-free `gui/MainTab/project_structure.py` (`VARIANT_PREFIX`,
    `DEFAULT_VARIANT_NAME`, `discover_variants`). This removed a *triplicated* and
    subtly divergent variant scan — `main_view.get_available_variants` (no sort),
    `main_presenter` (no `isdir` check, arbitrary `variants[0]`), `comparison_tab`
    (sorted) — all three now call `discover_variants`, which is `isdir`-checked and
    **sorted** (so "activate the first variant" is deterministic — a minor, beneficial
    behaviour change for the presenter copy path). The constants moved out of
    `main_data_manager` into the PyQt-free module (re-imported there). First real test
    seam for `main_view`-adjacent logic: `tests/test_project_structure.py` (7 tests).
    All 6 GUI modules import offscreen; 239 passed.
  - **Slice 2 (done):** extracted the project-folder *creation* into
    `project_structure.py` (`PROJECT_INPUT_FOLDERS`, `VARIANT_SUBDIRS`,
    `create_variant_structure`, `create_project_structure`). The variant sub-folder
    list (`Ergebnisse`/`Gebäudedaten`/`Lastgang`/`Wärmenetz`) was **duplicated** across
    `main_presenter.create_new_project` and `create_project_variant`; both now call the
    shared, GUI-free, tmp_path-testable helpers (`create_project_structure` keeps the
    "fail on existing project" behaviour via `os.makedirs` without `exist_ok`). Pinned by
    `tests/test_project_structure.py` (+4 → 11); 280 passed.
  - **Slice 3 (done 2026-06-28):** extracted the new-project picker's start-directory
    resolution into `project_structure.resolve_new_project_start_dir(recent_projects)`
    (parent of most-recent project → `~/Documents` → home). It was inline branching logic
    in `on_create_new_project` (untestable behind a `QFileDialog`); the view now retrieves
    `recent_projects` and calls the helper. Pinned by `tests/test_project_structure.py`
    (+4 → 15). `main_view.py` 1193 → 1183 LOC. **This is the last GUI-free island in
    `main_view.py`** — the audit (2026-06-28) confirmed the rest is irreducible Qt glue.
  - **Conclusion (2026-06-28): `main_view.py` is done as far as B1 goes.** The bulk is
    genuine Qt glue (menus/tabs/theme/dialogs, project/variant/save orchestration — each
    method is `dialog → presenter/tab call → message`). Extracting any of it only *moves*
    LOC and risks breaking signal/stylesheet wiring; the testable GUI-free logic has been
    fully harvested (slices 1–3). A qtbot harness now exists (see A1) but the remaining
    methods are orchestration over real tabs/presenters, not unit-testable widget behaviour.
  - **Newly-surfaced god-objects (2026-06-15 audit, OPEN):** three large GUI files are *not*
    in the original B1 list but hold extractable logic — `gui/ProjectTab/project_tab.py`
    (~~1278~~ **1040 LOC, progress logic extracted 2026-06-28**; geocoding/CSV logic
    duplicated with its worker — see B2),
    `gui/EnergySystemTab/_11_generator_schematic.py` (~~1264~~ **1231 LOC, geometry extracted
    2026-06-28** — its `delete_selected`
    ~~tears down + rebuilds the whole scene, losing manually-dragged layout~~ **fixed 2026-06-17
    (pulled into v2.0.0)**: now removes only the selected component + its linked partner + their
    pipes/label, leaving every other item's position untouched; the full-rebuild path is gone), and
    `gui/ComparisonTab/comparison_tab.py` (~~1126~~ **1001 LOC, data layer extracted 2026-06-28**).
    Same caveat as `main_view`: extract the GUI-free islands, leave the Qt glue. *The full
    god-object decompositions stay post-release.*
    - **`comparison_tab.py` GUI-free data layer extracted (DONE 2026-06-28):** moved the
      discovery / loading / transform logic out of the three Qt classes into
      `gui/ComparisonTab/comparison_data.py` (168 LOC, GUI-free) — `discover_variant_configs`,
      `variant_has_results` (was `ProjectExplorer.validate_variant`), `clean_variant_name` (was
      `ComparisonDashboard.get_clean_variant_name`), `load_network_kpis` (was
      `ComparisonTab.load_network_data`), `process_variant_results` (the float/list
      `primärenergiefaktor` reconciliation + rounding), plus the already-extracted
      `format_kpi_range` (re-exported from `comparison_tab` for back-compat). The widgets are
      now thin callers. Unit-tested by `tests/test_comparison_data.py` (17 tests) +
      `tests/test_comparison_kpis.py`; the `clear_dashboard` reset by `tests/test_tab_reset_views.py`.
      The chart-drawing / tree-building / Qt-signal glue stays in `comparison_tab.py`.
    - **`project_tab.py` progress-tracker logic extracted (DONE 2026-06-28):** moved the
      filesystem/CSV step-completion logic out of `ProjectPresenter` into
      `gui/ProjectTab/project_progress.py` (157 LOC, GUI-free) — `check_csv_status`,
      `check_network_dimensioned` and `evaluate_process_steps` (the per-step
      completed/missing-files + overall-progress computation, incl. the dimensioned-network
      special case). `update_progress_tracker` is now a 4-line caller that pushes the result
      into the view. `project_tab.py` 1162 → 1040 LOC. Unit-tested by
      `tests/test_project_progress.py` (17 tests) — the first tests for this module.
      *Minor hardening:* `evaluate_process_steps` guards the empty-step-list case
      (`base_path and process_steps`) where the old inline code would `IndexError`; harmless
      for the real path (always 6 steps). The CSV-table / tree / dialog / Qt-signal glue stays.
    - **`_11_generator_schematic.py` geometry extracted (DONE 2026-06-28):** pulled the two pure
      coordinate computations out of the QGraphicsScene into
      `gui/EnergySystemTab/schematic_geometry.py` (83 LOC, GUI-free) — `snap_to_grid` and
      `optimal_label_position` (the collision-avoiding label placement: centred-x, below/above
      side preference per item type, offset stepping, fallback). The scene methods are thin
      adapters that convert `QPointF`/`QRectF` and pass a `collides` predicate. Unit-tested by
      `tests/test_schematic_geometry.py` (12 tests; the placement logic was previously untestable
      because it queried scene items). This file is **mostly genuine Qt scene glue** (item
      creation, connection points, pipe routing, paint) — only the pure math was extractable;
      the rest stays.
    - **Move-crash (found + fixed 2026-06-17, pulled into v2.0.0):** dragging a component **froze
      the app and crashed with no error** — `ComponentItem.itemChange` called `self.setPos(value)`
      *inside* the `ItemPositionChange` handler, which re-entered `itemChange` recursively (infinite
      recursion). Fixed by splitting it: `ItemPositionChange` now only snaps to grid (returns the
      value, never calls `setPos`); the pipe/label/connection-point updates moved to
      `ItemPositionHasChanged` (fires after the move, so no recursion). GUI-only, no test seam —
      verified manually in the running app.
### B2. MVP violations
The main frame is clean, but the MVP pattern is applied inconsistently and domain
logic leaks into the views. Concrete findings (2026-06 survey):

1. **Two architectures side by side.** `BuildingTab` and `LeafletTab` have a real
   Model/View/Presenter triad; `NetSimulationTab`, the `EnergySystemTab` sub-tabs,
   `ComparisonTab` and `ProjectTab` skip the presenter and hold `folder_manager` +
   `data_manager` directly, coordinating themselves.
2. **Domain/business logic executed inside views:**
   - ~~`net_simulation_tab.recalculateNetwork` runs `pp.pipeflow` + `run_control`
     directly in a view method.~~ **First slice done (2026-06):** the solver step is
     now `utilities.recalculate_net(net)` (pipeflow + controllers, wraps solver
     failures in a clear `RuntimeError`), called from a `NetRecalculationThread`
     worker (no more UI-thread freeze), with `_on_recalculation_done/_error` handlers
     mirroring the init/timeseries flows. Unit-tested via the net seam
     (`test_net_simulation.py` — reconverge + error wrapping). **Done.**
   - ~~`_05_cost_tab.py:422` calls `annuity(...)` in the view.~~ **Done (2026-06):**
     the economic mapping is now `annuity.infrastructure_annuity(…, economic_parameters)`
     (maps the GUI dict to `annuity()`, guards a zero lifespan); the tab's
     `calc_annuität` is a thin pass-through. Tested in
     `test_annuity.py::TestInfrastructureAnnuity`.
   - ~~`network_info_panel.py:105` calls `network_data.calculate_results()` in a panel.~~
     **Done (2026-06):** the worker threads (init/timeseries/recalc) now compute
     `calculate_results()` off the UI thread when they produce the net; the panel just
     renders `network_data.kpi_results` (falling back to compute only for an older
     loaded project whose JSON predates `kpi_results`). KPI computation pinned by
     `test_net_simulation.py::TestNetworkInitialization::test_calculate_results_topology_kpis`.
   - ~~`comparison_tab.update_kpis` inlined the KPI aggregation (filter missing/zero →
     single value / `min`-`max` range / "unavailable") six times next to Qt label-setting.~~
     **Done (2026-06):** extracted the GUI-free `format_kpi_range(variant_data, key, fmt,
     empty=…)`; the view is now a data-driven loop over a `(widget, key, fmt, empty)` spec
     (~70 lines → ~16). Pinned by `tests/test_comparison_kpis.py` (7).
   - ~~`ProjectModel.calculate_centroid` recursed through `self` for a pure geometry
     average.~~ **Done (2026-06):** extracted the GUI-free `centroid_of(coordinates)`
     (point / LineString / Polygon / MultiPolygon); the model method is a thin wrapper.
     Pinned by `tests/test_project_centroid.py` (4).
   - Worker threads (`_06_calculate_energy_system_thread`, `net_calculation_threads`)
     call domain code — more acceptable (off-UI-thread) but still GUI-package
     orchestration. (`run_energy_system_calculation` is now the GUI-free seam — see C1.)
   - *Remaining smaller candidates:* `building_tab.combine_data_with_results` (thin, but
     has an in-place `reset_index` side effect to untangle first) and the
     `KostenBerechnungDialog` cost math (`Σ quantity·spec_cost`, tightly coupled to Qt
     input parsing).
   - ~~*(2026-06-15 audit)* `ProjectModel.create_csv_from_geojson` … duplicated … in
     `GeoJSONToCSVThread.run`~~ **done 2026-06-17 (pulled into v2.0.0)**: extracted the GUI-free
     `geocoding/building_csv.py::geojson_to_building_csv(...)` (reverse-geocoding + CRS transform +
     GeoJSON parsing + CSV write, with optional `progress`/`should_stop` hooks and an injectable
     `geocoder`/`transformer` for testing). `centroid_of` moved there too (re-exported from
     `project_tab` for compat). Both the model method and the worker `run()` are now thin callers;
     pinned by `tests/test_building_csv.py` (5).
   - ~~*(2026-06-15 audit)* config-name↔filename convention duplicated across tabs~~ **done
     2026-06-17**: extracted `gui/EnergySystemTab/config_naming.py`
     (`config_name_to_filename` / `filename_to_config_name`); both tabs import it, so the byte-
     identical `_filename_to_config_name` duplication is gone and both now sanitise identically
     ("A/B" → "A-B" everywhere, not just on save — the comparison tab previously lacked the
     sanitiser). The slash→dash transform is inherently lossy (can't round-trip a `/` in a
     filename), now documented + pinned by `tests/test_config_naming.py` (3). (Pulled into v2.0.0.)
     (The `geojson_to_building_csv` extraction above is also done — same B2 batch.)
3. **Cross-component reach-through.** `main_view` drives other tabs by calling their
   presenters directly (`buildingTab.presenter.load_csv(...)`,
   `projectTab.presenter.save_csv(...)`).

Full normalisation (presenters everywhere) is a large, untestable GUI refactor; the
tractable wins are pulling domain logic out of the views into testable domain
functions (leveraging the net-simulation test seam).
### B3. Plotly tightly coupled to pandapipes (done 2026-06)
`interactive_network_plot.py` (was ~1179 LOC, one class, 60 `self.net` reads) mixed
pandapipes queries with Plotly trace building in each `_add_<component>` method → hard
to test. **Decoupled** into `net_simulation_pandapipes/plot_data.py`, a Plotly-free /
GUI-free, unit-tested data layer (548 LOC); `interactive_network_plot.py` is now a
755-LOC Plotly-only renderer. Slice-by-slice (one commit each): parameters
(`available_plot_parameters` + `parameter_label`/`parameter_value`), junctions
(`junction_plot_data` + `junction_geodata_wgs84`), pipes (`pipe_plot_data`), heat
consumers (`heat_consumer_plot_data`), pumps (`pump_plot_data`, both pump tables +
the supply/return hover swap), flow controls (`flow_control_plot_data`). Each `_add_*`
is now a thin renderer over a `*_plot_data(net, junctions_wgs84, parameter)` call.
Tested in `tests/test_net_simulation.py` (TestAvailablePlotParameters, TestJunctionPlotData,
TestParameterHelpers, TestPipePlotData, TestHeatConsumerPlotData, TestPumpPlotData,
TestFlowControlPlotData) + a slow render smoke (`test_interactive_plot_renders`, builds
a real figure from the net seam).
### B4. DE/EN naming mix
`Wärmeleistung_kW` next to `HeatPump`, German UI strings + English docstrings;
inconsistent method names (`calculate_heat_generation_cost()` vs `…costs()`).
### B5. Domain core imports the GUI (fixed 2026-06)
`heat_generators/energy_system.py` imported `CustomJSONEncoder` from
`gui/EnergySystemTab/_10_utilities.py`, which imports PyQt6 — so the GUI-free domain
core (and every test that touches it) transitively required PyQt6, and the Linux CI
failed to even import it (`libEGL.so.1`). **Fixed**: moved the encoder (a pure
`json.JSONEncoder`, no GUI dependency) to `heat_generators/json_encoder.py`;
`energy_system` imports it from there, `_10_utilities` re-exports it for the GUI. The
domain core is now PyQt6-free, pinned by `tests/test_serialization.py` (subprocess:
importing `energy_system` must not load `PyQt6`). *Note:* the CI apt step for Qt libs
is still required for the actual GUI tests.

## C. Correctness & robustness
### C1. Threading not thread-safe (partially fixed 2026-06)
Worker threads mutate shared state without locking; error signatures were inconsistent;
thread lifecycle is partly unguarded. **Fixed:**
- **Error signals unified** — all 10 GUI worker threads now use `pyqtSignal(str)`
  carrying the formatted message (was a mix of `str` / `Exception`, plus
  `NetGenerationThread` emitting `Exception(...)` on a `str` signal — a type mismatch).
- **Concurrent-calc race** — `CalculateEnergySystemThread` (which mutates the shared
  `energy_system` via `calculate_mix`) gained a `stop()`, and `start_calculation` now
  refuses to launch a second run while one is in flight (previously it orphaned the
  first thread and let two mutate the same object at once).
- **Threads stopped on close** — each thread-owning tab (`NetSimulationTab`,
  `EnergySystemTab`, `VisualizationTabLeaflet`→its presenter) now has a `stop_threads()`
  method (built on `gui/utilities.stop_qthreads`, which `stop()`s each running thread),
  and `main_view.closeEvent` calls it on every tab before `event.accept()` — no more
  QThread destroyed while still running on app exit.

- **Worker isolation — energy system (done 2026-06).** `CalculateEnergySystemThread`
  mutated the shared `energy_system` in place via `calculate_mix`, so the UI could read
  it mid-run. The compute now runs on a **deep copy** and the main thread swaps the
  result in via `calculation_done` — the producer→swap pattern. Extracted the GUI-free
  `run_energy_system_calculation(energy_system, optimize, weights)` (deep-copies,
  computes, returns the copy) so it is unit-testable without a QThread; the thread is a
  thin wrapper. Pinned by `tests/test_energy_system_thread.py` (input left unmutated).
- **Worker double-start guard — net threads (done 2026-06).** The three
  `NetSimulationTab` workers (init / time-series / recalc) all mutate the shared
  `NetworkGenerationData` (+ its pandapipes net) in place but had **no** double-start
  guard (unlike the energy-system one), so two could run on the same object at once.
  Added `_net_thread_running()` (over the GUI-free `gui/utilities.any_thread_running`,
  duck-typed + unit-tested) and a guard on all three start methods that refuses + warns
  while a run is in flight. Pinned by `tests/test_gui_thread_guard.py`.

*Still open (deliberately deferred):* deep-copying the **pandapipes net** per net run
(full producer→swap isolation for the net side too) — expensive (large nets) and
pandapipes-deepcopy is fiddly, while the race is now bounded by the double-start guard +
the user-initiated, progress-bar-modal nature of the run. Revisit only if a concurrent
read of the net during a recalc is actually observed.
### C2. Solver path lacks error handling (partially fixed 2026-06)
`run_timeseries()` ran without try/except and no NaN/inf checks, so a non-converged
or infeasible run either crashed opaquely or let NaN propagate into the heat/
temperature post-processing. **Fixed for the thermohydraulic path:**
`net_simulation_pandapipes/result_validation.py::validate_simulation_results`
(GUI-free, numpy-only — unit-tested in `tests/test_net_simulation.py`) raises a clear
`RuntimeError` on an empty result set or NaN/inf in any result array;
`thermohydraulic_time_series_net` now wraps `run_timeseries` in try/except (adds run
context) and validates `np_results` before post-processing. The **simplified** path is
also guarded: `validate_design_state` rejects a NaN/inf design state (failed init
pipeflow) before it is scaled across every time step. Both validators are unit-tested
in `tests/test_net_simulation.py`. **Build-time guard added:** `create_network` now
calls `validate_net_results(net)` after the design pipeflow + diameter sizing — an
empty or NaN/inf `res_junction` raises a clear `RuntimeError` (disconnected/infeasible
network) instead of letting NaN reach the time series. Unit-tested
(`TestValidateNetResults`) + verified it passes on the real Görlitz net.
*Update (C11):* a live end-to-end network seam now **exists** —
`test_net_simulation.py::TestNetworkInitialization` (marked `slow`) builds + solves a
tiny net on pandapipes 0.14 and `recalculate_net` is tested through it. The earlier
blocker (the repo's `examples/06_*` not converging) was resolved by the 0.14 migration;
the seam is the leverage for the remaining C1/C3 + the `net_simulation_pandapipes` ruff
long-tail.
### C3. Naive return-network offset (fixed 2026-06)
The return network was generated by translating **every vertex by one fixed vector**
(`offset_lines_by_angle`), so segments running parallel to that direction ended up
collinear with — lying on top of — the supply line (worst at tight crossings).
**Fixed:** each vertex is now offset **perpendicular to its local direction** (the
segment perpendicular, flipped to the `angle_degrees` preferred side), so segments of
every orientation are separated. Connectivity is preserved exactly — the offset is
computed once per vertex coordinate, so a shared vertex maps to a single return
coordinate (the junction model keys on exact coordinate tuples); at a multi-orientation
junction the return naturally converges but never overlaps. Z/elevation carried over.
Pinned by `tests/test_net_generation.py::TestReturnNetworkOffset` (perpendicular offset,
shared-junction connectivity, no supply/return overlap for any orientation, Z
preserved). Independent of the golden-master (which loads pre-generated geometry).
### C4. Fragile result aggregation (structurally fixed 2026-06)
`energy_system.py` kept ~8 parallel lists (`techs`, `Wärmemengen`, `Anteile`,
`WGK`, `specific_emissions_L`, `primärenergie_L`, `colors`, `Wärmeleistung_L`)
appended in lockstep across four code sites — the source of two (fixed) divergence
bugs. **Structural fix landed:** each row is now a `TechnologyResult` record
(`heat_generators/results.py`, English fields) appended via the single
`EnergySystem._add_tech_result(...)`; the German lists are a pure projection built
once by `_project_results()`. One append → all lists stay in lockstep, so divergence
is now impossible. Records are the source of truth (`es.tech_results`), not
serialized; the German `results` keys are kept for GUI + serialization compat
(Option A). Pinned by `tests/test_energy_system.py::TestTechnologyResultRecords`.
The broad DE/EN rename of the `results` *dict keys* (+ GUI + saved-project
migration) remains separate — see B4.
### C5. Economic-model footgun (fixed 2026-06)
`annuity()` expects interest/inflation as *factors* (`1.05`), not *rates* (`0.05`);
a rate silently yielded ~0 cost. **Fixed**: `annuity()` now raises a clear
`ValueError` when `interest_rate_factor <= 1` or `inflation_rate_factor < 1` (also
rejects `q == 1`, which makes the annuity factor 0/0). `r == 1` (0 % inflation)
stays valid. Pinned by `tests/test_annuity.py::TestAnnuityRateFactorGuard` (the old
characterization test was flipped). The GUI always passed factors, so production was
never affected — the guard just makes the misuse loud.
### C6. CHP cost calc brittle to instance name (fixed 2026-06)
`chp.calculate_heat_generation_costs()` (and `__init__`/`get_display_text`) branched
on `self.name.startswith("BHKW")` / `"Holzgas-BHKW"`; a `CHP` named anything else
left `spez_Investitionskosten_BHKW` unbound → `UnboundLocalError` (and `__init__`
never set the CO₂/primary-energy factors). **Fixed**: `CHP` now keys economics off
an explicit `self.fuel_type` (`"gas"` / `"wood_gas"`), a new constructor param
inferred from the name once (default `"gas"`); call sites use `_resolve_fuel_type()`
(falls back to name inference for pre-C6 saves, since `from_dict` bypasses
`__init__`). Standard `BHKW`/`Holzgas-BHKW` behaviour is unchanged (golden master
green); arbitrary names now default to gas instead of crashing. Pinned by
`tests/test_heat_generators.py::TestCHP` (`test_arbitrary_name_defaults_to_gas`,
`test_explicit_fuel_type_overrides_name`).
### C7. Dialog capacity read/write key asymmetry (fixed 2026-06)
`GasBoilerDialog` / `PowerToHeatDialog` / `BiomassBoilerDialog` read the capacity
field's initial value from `th_Leistung_kW` / `P_BMK` but emitted it under
`thermal_capacity_kW` (the generators' actual attribute), so editing an existing
tech reset the displayed capacity to the field default. **Fixed**: the schema
fields now read and write `thermal_capacity_kW` (dropped the `in_key` overrides in
`_schemas.py`); the add flow is unaffected (new techs open with an empty dict).
Round-trip now pinned by `tests/test_technology_dialogs.py::TestCapacityRoundTrip`.
(`Field.in_key` remains available as a general capability but is now unused.)
### C8. CHP/HolzgasCHP storage-cost default typo (fixed 2026-06)
The "spez. Investitionskosten Speicher" field defaulted to `"0.8"` in the CHP and
Holzgas-CHP dialogs but `"750"` in Biomass — a typo (€/m³). **Fixed**:
`_schemas.CHP_STORAGE` now defaults to `"750"`; `TestStorageToggle` updated.
### C9. GUI access inside OSM download threads (fixed 2026-06)
The OSM worker methods (`downloadWithOSMnx`/`downloadBuildings`) run inside
`OSMStreetDownloadThread`/`OSMBuildingDownloadThread` but called
`QMessageBox.warning(self, …)` + `return` when a CSV lacked `UTM_X`/`UTM_Y` — GUI
access off the main thread, and the `return None` then crashed on `polygon.bounds`.
**Fixed** by extracting the logic to `osm/area_selection.py`, which `raise`s
`ValueError`; the thread catches it and emits `download_error` → a proper error box
on the main thread. Pinned by `tests/test_area_selection.py`. (Audit the other
threads in `net_generation_threads.py` for the same anti-pattern.)
### C10. Overpass HTTP 406 on building download (fixed 2026-06)
`OSMBuildingQueryDialog` building downloads failed with
`OverpassUnknownHTTPStatusCode: 406`. Root cause: overpy 0.7 issues its request via
`urllib` **without a User-Agent**, and overpass-api.de rejects the default
`Python-urllib/x.y` UA with HTTP 406. **Fixed** in
`osm/import_osm_data_geojson.py`: a module-level global urllib opener now sends a
descriptive User-Agent, and `download_data` targets the HTTPS endpoint
(`OVERPASS_ENDPOINT`). Verified live (canonical endpoint returns features again);
config pinned by `tests/test_osm_import.py`. Only raw-urllib (overpy) traffic is
affected by the global opener — geopy/osmnx use their own HTTP stacks.
### C11. pandapipes 0.13 → 0.14 migration (in progress 2026-06)
The repo's pipe types (`KMR 100/250-2v`, `material="KMR"`) only exist on pandapipes
**0.14**, where they are anchored as ISOPLUS bonded-steel pipes (`ISOPLUS_DRE…`); on
0.13 those std-types are absent (the code was already broken for them). **Done:**
pin bumped to `0.14.0`; `KMR 100/250-2v` → `ISOPLUS_DRE100_2x` and `material="KMR"` →
`"P235GH/PUR/PEHD"` across `dialog_config.json`, the diameter helpers and the examples.
0.14 stores the ISOPLUS heat loss as `u_w_per_mk` [W/m·K] (per length) and leaves the
legacy `u_w_per_m2k` empty, so `net_simulation_pandapipes/pipe_std_types.py::resolve_pipe_u_w_per_m2k`
returns the per-area value when present else converts via the outer surface
(`u/(π·d_outer)`, matching pandapipes); applied at all 6 read sites; unit-tested in
`tests/test_net_simulation.py`. **Diameter columns migrated:** 0.14 removed the pipe
`diameter_m` column (std-type pipes carry `inner_diameter_mm` [mm]); all 12 sites in
`utilities.py` (`init_diameter_types`, `optimize_diameter_types`,
`optimize_diameter_parameters`, the GeoJSON export) now use `inner_diameter_mm` with
explicit unit handling. **`examples/06` runs end-to-end on 0.14** (all three net
builders converge; pipes get ISOPLUS std-types, finite u-values). Added an end-to-end
**network test seam**: `tests/test_net_simulation.py::TestNetworkInitialization`
(marked `slow`, ~30 s numba cold-start) builds a tiny net + runs the production
diameter-init path, asserting convergence / finiteness / ISOPLUS selection — the first
real test of the simulation code, and the seam for C1/C3. **Old-project load
migration:** a net pickled on 0.13 (KMR std-types, `diameter_m`, no
`inner_diameter_mm`) crashed `pipeflow` on load and showed obsolete KMR names.
`net_migration.migrate_loaded_net` (called in `net_simulation_tab.loadNet`) re-anchors
KMR pipes to their ISOPLUS successors (`kmr_to_isoplus_std_type`, taking diameter +
u from the catalog) and adds `inner_diameter_mm` from the legacy `diameter_m`; unit-
tested in `tests/test_net_simulation.py`. **Embedded-catalog gotcha:** a pickled net
ships its own `net.std_types["pipe"]` library — an old one holds only KMR types, so the
remap must look up (and replace the net's library from) a *fresh* net's catalog, else
the GUI combo keeps offering KMR. `pipe_config_table.py` also read/wrote the obsolete
`diameter_m` column at 5 sites → moved to `inner_diameter_mm`. **Nearest-size snap:**
some legacy names have a blank outer diameter (`KMR 175/-2v`) and a nominal width with
no ISOPLUS size (DN175); `nearest_isoplus_for_kmr` parses these and snaps to the same
insulation grade at the nearest available width (DN175 → DRE200, rounding up on a tie),
so every pipe maps to a valid type instead of silently defaulting to `80_GGG` (and
crashing the u lookup). Verified on the real Görlitz net (68 pipes → all ISOPLUS,
pipeflow converges). `apply_changes_to_net` also guards the u lookup. **197 passed.**
**Full production path verified on 0.14:** ran the GUI's net-generation +
time-series chain on the real Görlitz data — `initialize_geojson` / `create_network`
→ `time_series_preprocessing` → `thermohydraulic_time_series_net` →
`calculate_results` produces the headline metrics (Jahreswärmebedarf, Trassenlänge,
Verteilverluste …); example 07's time-series path also runs. Last `material_filter="KMR"`
references in `examples/06b/08` migrated to `"P235GH/PUR/PEHD"`.
**pandas chained-assignment fixed:** the time-series controllers + diameter helpers
wrote through chained indexing (`net.heat_consumer["treturn_k"].at[i] = …`,
`net.pipe.std_type.at[i] = …`) → silently a no-op under pandas 3.0 Copy-on-Write. All
9 write sites in `controllers.py` / `utilities.py` moved to single-step `.at[i, col]`
/ `.loc[:, col]`; verified the full time-series runs clean under
`-W error::FutureWarning`.
**`examples/08` modernised:** dropped the obsolete split-to-temp-files dance + the
multi-path `NetworkGenerationData` API (`flow_line_path` …) for the current
`network_geojson_path`; points at `examples/data/osmnx_steiner_output/Wärmenetz.geojson`
with `secondary_producers=[]` (that data set has one producer). Runs end-to-end on 0.14
(net generation → time series → `calculate_results` → plots).
No `diameter_m` reads remain in `src` except the intentional one in `net_migration`
(old → new column). C11 is complete. (The 0.14 circ-pump outlet-temperature change was
considered for a 0.13 cross-check but dropped — not worth installing a second
pandapipes version; pandapipes states it does not change the outcome in most cases.)
### C12. NetworkGenerationData arrays round-trip as strings (fixed 2026-06)
`net_simulation_tab.saveNet` writes the network-init JSON with
`json.dump(meta, …, default=str)`, so the numpy-array fields
(`return_temperature_heat_consumer`, `min_supply_temperature_heat_consumer`, …) are
saved as their `str(array)` repr instead of a list — and `NetworkGenerationData.from_dict`
loaded them back as **`str`**. `thermohydraulic_time_series_net` gates its controller
updates on `isinstance(…, np.ndarray)`, so the (string) return-temperature controllers
were silently skipped → their 1-row design `DFData` survived → the time series died at
step 1 with `KeyError: 1` (surfaced via the C2 wrapper as "Thermohydraulic time-series
simulation failed"). This blocked **every** loaded project's time-series run, not just
old ones. **Fixed (load side):** `from_dict` now coerces every `np.ndarray`-typed field
back to an array (`NetworkGenerationData._coerce_array`: list / 1-D `str(array)` repr →
array; truncated/2-D/garbage → `None`, since those are recomputed or reloaded from the
CSV). The per-consumer fields are small and parse cleanly; verified end-to-end on the
Görlitz project (load → preprocess → thermohydraulic → `calculate_results`). Tested by
`tests/test_net_simulation.py::TestNetworkDataArrayCoercion`. **Save side fixed too:**
`saveNet` now dumps with `NetworkDataClass.json_default` (numpy arrays → lists, scalars
→ native, `str` fallback) instead of `default=str`, so arrays are written losslessly
(no more numpy `…` abbreviation); the big time-series arrays are still popped + stored
in the CSV. Lossless save+load round-trip pinned by
`TestNetworkDataArrayCoercion::test_json_default_round_trip_is_lossless`.
**`secondary_producers` round-trip fixed:** `json_default` now serialises any dataclass
via `asdict` (so each `SecondaryProducer` is saved as a dict, not `str(obj)`), and
`from_dict` rebuilds them with `_coerce_secondary_producers` (dict → object; legacy
`str` reprs dropped). Previously a non-empty list saved as `str(obj)` and loaded as
strings, breaking the time-series code's `producer.index` access. Pinned by
`tests/test_net_simulation.py::TestSecondaryProducerRoundTrip` + verified through
`from_dict` on the real Görlitz config. C12 is complete.
### C13. Non-ASCII prints crash under the Windows cp1252 console (fixed 2026-06)
~37 diagnostic `print` statements across 9 domain/simulation modules emit non-ASCII
characters (`→`, `≤`, German umlauts). On Windows the default console codepage is
cp1252, where `→`/`≤` are unencodable, so `print()` raises `UnicodeEncodeError`. The
worst was `net_simulation_pandapipes/utilities.py::optimize_diameter_types` (printed
`{current_type} → {new_type}`): this is **production code the GUI runs**, so the
diameter optimization crashed mid-run whenever stdout was cp1252 (terminal launch,
frozen exe, or any redirected stdout). Reproduced via `examples/08` (failed inside
`utilities.py:559`, not the example). **Fixed in two layers:** (1) the GUI entry point
`DistrictHeatingSim.main()` now calls `_configure_stdio_encoding()`, reconfiguring
stdout/stderr to UTF-8 with `errors="backslashreplace"` (guarded for the frozen
no-console case) — robust for *all* current/future prints in the running app; (2) the
4 `→`/`≤` decorations in `optimize_diameter_types` are now ASCII (`->`/`<=`) so the
simulation library is safe even when imported outside the app. Verified: `examples/08`
runs end-to-end under `PYTHONIOENCODING=cp1252`. Guarded by `tests/test_examples_smoke.py`
(runs the examples with UTF-8) — the GUI entry-point reconfigure itself is not unit-tested
(it mutates process-global streams). *Note:* the remaining umlaut prints in
`heat_generators/*` are cp1252-safe (umlauts exist in cp1252) and covered by layer (1).
### C14. Result validation accepts physically-impossible negative pressures (fixed 2026-06)
`result_validation.py` checked only for **NaN/inf**, not physical plausibility, so a
pipeflow that "converges" to a *negative absolute pressure* (vacuum/cavitation) passed
every validator silently. **Fixed:** added a *soft* `validate_pressure_plausibility(net)`
(warns via `logging`, returns the offending junction indices, never raises — an
under-pressurized result is a legitimate intermediate planning state the user fixes by
raising the pump pressure / enabling diameter optimization). Wired into `create_network`
after `validate_net_results`. Pinned by `tests/test_net_simulation.py::TestValidatePressurePlausibility`
(7 tests); 246 passed + the slow build test green on the real net.

**Investigation of *why* the warning appeared (dp too high):** the pandapipes
"pressure is negative at nodes […]" warnings on the Görlitz net are **transient**, not
the final state. Mechanism, found by probing the net:
- `init_diameter_types` (called by `create_network`) sizes pipes in a **single pass**
  from one initial pipeflow (`required_d = d·√(v/v_max)`) and picks the **closest**
  std-type via `min(abs(d − required))` — which can **round *down***, leaving pipes
  above `v_max`. On Görlitz that left velocities up to **2.68 m/s** (limit 2.0) on
  DRE20/DRE25 pipes → total `dp` ≈ **23.8 bar** → `run_control` auto-scaled the pump to
  **15.65 bar**; the negative pressures appear in the intermediate solves *before* the
  pump scales. The **final** `res_junction` is already positive (min **2.5 bar**).
- The iterative `optimize_diameter_types` (which actually enforces `v_max`) is **not**
  run by `create_network` / `initialize_geojson` — it's a separate GUI step in
  `net_calculation_threads.py` (gated on `diameter_optimization_pipe_checked`). With it,
  velocities drop to ≤ **1.99 m/s**, `dp` to **12.3 bar**, pump to **9.98 bar**. So the
  golden-master / `initialize_geojson`-only paths see the un-optimized (worse) net.
- **Follow-up (done 2026-06):** `init_diameter_types` now **rounds up** (smallest
  std-type with `inner_diameter_mm ≥ required`) instead of picking the merely closest
  type. On Görlitz this drops max velocity 2.68 → 2.02 m/s, total `dp` 23.8 → 13.4 bar,
  pump head 15.65 → 10.71 bar, and the transient "pressure is negative" warnings go to
  **zero** — the single-pass init state now already satisfies `v ≤ v_max` without relying
  on the GUI-only `optimize_diameter_types`. Golden master regenerated in the same commit
  (`test_simulation_golden_master.py::test_solver_kpis`: Pumpenstrom 0.0054716 → 0.0037649,
  Jahreswärmeerzeugung 6.2590 → 6.2508). `TestNetworkInitialization` pins only invariants,
  unaffected. 246 passed + slow build/golden-master green.
- **Insulation-grade stepping (fixed 2026-06):** `optimize_diameter_types` stepped
  position±1 over the *flat* catalog (`_STD`→`_1x`→`_2x`→next bore), so an UPSIZE could
  change insulation without changing the bore (wasted iterations; arbitrary final
  insulation grade). Now it steps within a **per-grade diameter ladder**
  (`build_diameter_ladders` / `neighbor_std_type`, both unit-tested), so sizing changes
  the bore and keeps the insulation grade constant. On Görlitz the GUI optimize path now
  yields a uniform `_STD` grade (was a mix of `_STD`/`_2x`) at the same hydraulics
  (max v 1.99 m/s, pump 9.98 bar). GUI-only path (not in the golden master); pinned by
  `tests/test_net_simulation.py::TestDiameterLadders` (6 tests). C14 fully closed.

### C15. Pump-pressure / elevation / pipe-cost modelling notes (observations, 2026-06)
Investigating "why does the Görlitz net need ~10 bar pump pressure" surfaced three
modelling facts (no code bugs — design choices / data / missing model):
1. **`v_max` is the dominant driver of pump pressure.** The net is small (9 buildings,
   2.14 MW, ~1171 m trasse) and **flat** (see 2), so the pump head is *pure friction*.
   Sweep (init+optimize, same net):

   | v_max [m/s] | pump p_flow | plift | Σ\|dp\| | max v | pipe material [m·mm] |
   |---|---|---|---|---|---|
   | 1.0 | 4.34 bar | 1.84 | 3.51 | 0.95 | 122 535 |
   | 1.5 | 6.54 bar | 4.04 | 7.32 | 1.49 | 101 366 |
   | 2.0 | 9.98 bar | 7.48 | 12.27 | 1.99 |  92 223 |

   Dropping the **default `v_max=2.0`** to a more typical DH 1.0 m/s cuts the pump
   differential ~75 % (7.48 → 1.84 bar) for ~33 % more pipe material — the classic
   pump-energy vs pipe-capex trade-off. **Update 2026-06-17 (checked for v2.0.0):** this note
   was *stale* — the production defaults are **already 1.0** (`init_diameter_types`
   `v_max_pipe=1.0`, `optimize_diameter_types` `v_max=1.0`, the GUI `dialog_config.json`
   `v_max_pipe=1.0`), lowered during the C14 work; the golden master already reflects 1.0, so no
   regeneration was needed. The only remaining `2.0` was the **unused** `optimize_diameter_parameters`
   (no callers in src/examples/tests) → set to 1.0 for consistency. Going *below* 1.0 would be a
   further modelling decision, not done. (Dead `optimize_diameter_parameters` is a removal candidate.)
2. **Elevation is implemented but the Görlitz example carries none.** The DEM pipeline
   (`net_generation/elevation_utils.py`: GeoTIFF or OpenTopoData API → Z-coords →
   `height_m` → geodetic head in pandapipes) is fully wired via the `dem_path` arg of
   `generate_and_export_layers`. But `…/Görlitz/Variante 1/Wärmenetz/Wärmenetz.geojson`
   is **2-D** (all `height_m = 0`), so terrain is ignored in its hydraulics. Real nets
   with relief must be (re)generated with a DEM or internet (API fallback) — otherwise
   the geodetic pressure component is silently absent. Data gotcha, not a bug.
3. **No per-diameter pipe/trasse cost model.** Diameter optimization is purely
   *velocity*-driven; there is no €/m-by-diameter cost anywhere in `net_*`, so the tool
   cannot cost the v_max trade-off above (trasse cost is a lump infrastructure input in
   `_05_cost_tab`). A diameter→€/m table would let the optimizer (and the user) trade
   pump energy against pipe capex properly. Possible future feature.

### C16. Energy-system optimizer has no demand-coverage constraint (verified + fixed 2026-06-16)
**Was a pre-release blocker.** `EnergySystemOptimizer.optimize` called
`scipy_minimize(objective_function, …, method="SLSQP", bounds=bounds, …)` with **only
`bounds` — no `constraints` and no unmet-demand penalty**. The objective was the pure weighted
sum `WGK_Gesamt + specific_emissions_Gesamt + primärenergiefaktor_Gesamt`, all three minimized
by *shrinking* generator capacities: less generation → the uncovered load lands in the
cost-free "Ungedeckter Bedarf" row → every term (divided by the full `Jahreswärmebedarf`) falls
toward 0. Structurally biased toward undersized/empty systems.
- **Verified (2026-06-16) before changing the model.** Direct objective probe of a CHP-only
  system across capacities: WGK/emissions/PEF all fall monotonically as the CHP shrinks (CHP=10 kW
  → WGK 5.3, only 4.4 % of demand covered), and reach **0** at a capacity so large the CHP never
  runs (min_Teillast). A seeded real SLSQP run (start 300 kW, bounds 0–1000) optimized to **0.00 kW
  / 0 % coverage / objective 0** — the optimizer literally optimized the system out of existence.
- **Fixed (penalty approach, Jonas's call).** Added `unmet_demand_penalty` (constructor +
  `optimize_mix` param, default **1e6**); the objective now adds
  `unmet_demand_penalty · max(Restwärmebedarf, 0)/Jahreswärmebedarf`. Proportional to the uncovered
  *fraction*, so it stays well-defined when full coverage is physically impossible (minimises the
  gap, then cost). Re-verified seeded: CHP-only → **296.8 kW / 67.4 %** (max achievable with one
  CHP); CHP+GasBoiler → CHP **128.7 kW / 100 %** covered. Pinned by
  `tests/test_energy_system.py::TestOptimizerCoverage` (seeded; asserts capacity > 50 kW and
  coverage > 50 %, ranges not exact values — SLSQP/platform drift). 71 domain-core tests green.
- ~~*POST-RELEASE follow-up:* the SLSQP random restarts draw from the global unseeded `np.random`~~
  **done 2026-06-17**: `EnergySystemOptimizer`/`optimize_mix` take an optional `seed` and the restarts
  now draw from a local `np.random.default_rng(seed)` (no global side effect; `seed=None` stays
  non-deterministic). `optimize_mix` is now reproducible — pinned by
  `TestOptimizerCoverage::test_seed_makes_optimization_reproducible` (and the coverage test uses
  `seed=42` instead of seeding the global RNG). (Pulled into v2.0.0.)

### C17. Heat-pump electricity overstated at part load → wrong emissions/WGK (fixed 2026-06-16)
Two HP techs did not rescale electricity to the capped heat output (both were untested):
- **`RiverHeatPump.calculate_operation` (fixed).** It capped
  `Wärmeleistung_kW = min(Last_L, Wärmeleistung_FW_WP)` but took
  `el_Leistung_kW`/`Kühlleistung_kW` from `calculate_heat_pump` at the **full nominal**
  capacity and never rescaled, so at load < nominal `Strommenge_MWh`, CO₂, primary energy
  and WGK were overstated. Now, on the operating mask,
  `el_Leistung_kW = Wärmeleistung_kW / COP` and the river extraction follows the energy
  balance `Kühlleistung_kW = Wärmeleistung_kW − el_Leistung_kW`. (The per-timestep
  `generate()` path delivers full nominal heat, so it was already consistent — no change.)
- **`Geothermal.generate` (fixed).** It wrote the **extraction** power into the electricity
  array: `el_Leistung_kW[t] = Wärmeleistung_kW[t] − (Wärmeleistung_kW[t]/Wärmeleistung)·el_Leistung`
  reduced (since `Wärmeleistung_kW[t] == Wärmeleistung` here) to `Wärmeleistung − el_Leistung
  = Entzugsleistung`, not the electrical power. Now `el_Leistung_kW[t] = Wärmeleistung_kW[t]
  / COP[t]` (the dead `el_Leistung` local was removed). The bulk `calculate_operation` path
  was already correct.
- **Tests:** `tests/test_heat_generators.py::TestRiverHeatPumpPartLoad` (el scales to the
  capped output; energy balance Q = extraction + el) and `::TestGeothermalElectricity`
  (generate reports electrical, not extraction, power), both built on a small deterministic
  COP grid (`_COP_GRID`, interpolates to COP 4.0). 13 heat-generator tests green; ruff clean.
- *POST-RELEASE:* `calculate_COP` silently clamps the required flow temperature to
  source+75 K (`base_heat_pumps.py:118`) and zeros the COP out of table bounds (`:140-148`,
  `print` not `logging`) — warn/flag instead of silently clamping.
- ~~*POST-RELEASE (found 2026-06-16):* `Geothermal.generate`/`RiverHeatPump.generate` pass
  **scalar** `VLT` into the array-shaped `calculate_COP` → NumPy `DeprecationWarning`~~ **fixed
  2026-06-17**: both `generate()` paths now pass the scalar as `np.atleast_1d(VLT)` and take `[0]`,
  so the "ndim > 0 to scalar" deprecation is gone (it would have become an error on a future
  NumPy). Pinned by running `TestGeothermalElectricity`/`TestRiverHeatPumpPartLoad` with the
  deprecation promoted to an error. (Pulled into v2.0.0.) *(The 75 K clamp warning above stays
  post-release.)*

### C18. `QClipboard()` instantiated directly → copy/paste buttons dead (fixed 2026-06-16)
`layer_generation_dialog.py:594` and `:607` did `clipboard = QClipboard()`; `QClipboard`
has no public constructor in PyQt6 (`TypeError: … cannot be instantiated`), so the
"Koordinaten kopieren/einfügen" buttons raised on click — the feature was dead.
**Fixed:** both sites now use `QApplication.clipboard()` (the canonical singleton accessor);
the unused `from PyQt6.QtGui import QClipboard` import was dropped and `QApplication` added
to the QtWidgets import. Verified: module imports offscreen, ruff check + format clean.
(Qt-glue with no behaviour-test seam — smoke-import + lint, as for the other GUI fixes.)

### C19. ProjectTab geocoding handler/signal mismatch → no auto-reload (fixed 2026-06-16)
`GeocodingThread.calculation_done` is `pyqtSignal(object)` and emits the tuple
`(self.inputfilename, result_dict)` (`gui/LeafletTab/net_generation_threads.py:247,276`;
`process_data` returns a dict, `geocoding/geocoding.py:55`), and the LeafletTab handler
unpacks it. But ProjectTab's `on_geocode_done(self, fname)`
(`gui/ProjectTab/project_tab.py:730`) treated the whole tuple as a path →
`os.path.exists(tuple)` raised `TypeError` (swallowed by Qt). After "Geokoordinaten
berechnen" the table was never reloaded and no success message showed (the CSV *was*
written). **Fixed:** `on_geocode_done(self, result)` now unpacks `fname, _summary = result`
(mirroring `leaflet_tab.on_geocode_done`) before the reload. Verified: module imports
offscreen, ruff check + format clean. (Same Qt-glue caveat as C18.)

### C20. `preprocessData` UnboundLocalError if the main feed pump isn't named exactly (fixed 2026-06-16)
Same class as fixed C6. In `_01_energy_system_main_tab.py:506-508`,
`flow_temp_circ_pump`/`return_temp_circ_pump` were assigned only inside
`if pump_type == "Heizentrale Haupteinspeisung"`, then used unconditionally to build
`EnergySystem`. A results CSV without that exact key (renamed feed, multi-producer net) →
`UnboundLocalError`. **Fixed:** both are initialised to `None` before the loop; if no main
feed is found, `preprocessData` raises a clear `ValueError` naming the CSV. The call site in
`start_calculation` now wraps `preprocessData()` in `try/except (ValueError, KeyError)` and
surfaces the message via `QMessageBox.warning` + `return` (no crash, no orphaned thread).
Verified: module imports offscreen, ruff check + format clean. (GUI orchestration with no
behaviour-test seam.)

### C21. Domain robustness edges in EnergySystem (fixed 2026-06-16)
GUI-free domain-core edge cases that used to fail silently or opaquely. All three fixed +
unit-tested:
- **Single-timestep duration (fixed).** `EnergySystem.duration = (np.diff(time_steps[:2]) /
  np.timedelta64(1,"h"))[0]` raised `IndexError` for a single-timestep profile (empty
  `np.diff`). Now guarded by `len(self.time_steps) >= 2`, falling back to `1.0` h (hourly
  resolution) instead of crashing in `__init__`.
- **Zero-demand guard (fixed).** `aggregate_results` divides every share/WGK/emissions term
  by `results["Jahreswärmebedarf"]`, which is 0 for an all-zero/empty load profile → the whole
  result set went NaN/inf silently. `calculate_mix` now raises a clear `ValueError` right after
  `initialize_results()` when `Jahreswärmebedarf <= 0`.
- **Cost sentinels unified + CHP `None` fall-through (fixed).** The zero-Wärmemenge sentinel
  is now `inf` in `chp.py`/`biomass_boiler.py`/`solar_thermal.py` (was `0`), matching
  GasBoiler/PowerToHeat/storage so an idle generator never shows a misleading `0` WGK. (Safe:
  the `WGK_Gesamt` aggregation in `aggregate_results:231` is gated on `Wärmemenge > 1e-6`, so
  the sentinel only affects the per-tech display record, not the system total — golden masters
  unchanged.) CHP's `calculate_heat_generation_costs` used to fall off the end returning `None`
  when `self.BEW` was neither `"Ja"` nor `"Nein"` (`chp.py:361-364`) → `None` flowed into WGK;
  now an `else: raise ValueError`.
- **Tests:** `tests/test_energy_system.py::TestEnergySystemRobustness` (single-step duration,
  zero-demand raise) + `tests/test_heat_generators.py::TestCHP` (`test_invalid_bew_raises`,
  `test_zero_heat_amount_cost_is_inf`). 68 domain-core tests green.

### C22. `QThread.terminate()` can corrupt the in-flight geocoding CSV (restart sites fixed 2026-06-16; OSM-cancel left)
**Severity: pre-release — C1 leftover.** Restarting geocoding/generation called `terminate()`
+ `wait()`. `QThread.terminate()` kills the thread at an arbitrary point — it can abort
mid-write of the geocoded CSV / generated output, leaving a truncated file. C1 moved other
threads to cooperative `stop()`/`isInterruptionRequested()`; these sites still hard-terminated.
**Fixed (the three restart sites):** `gui/ProjectTab/project_tab.py:722` and
`gui/LeafletTab/leaflet_tab.py:388,623` now call the cooperative `stop()` the threads already
define (`GeocodingThread.stop`, `NetGenerationThread.stop` — `requestInterruption()` + `wait()`).
The blocking `run()` doesn't poll `isInterruptionRequested()`, so `stop()` simply *waits* for the
current run to finish writing cleanly before the new one starts — the right "restart" semantics
and no mid-write kill. Verified: both modules import offscreen, ruff clean.
**Left (deliberately): `osm_dialogs_base.py:155` (`_onDownloadCanceled`).** This is a genuinely
different case: (1) it is a user *cancel*, not a restart, so a cooperative `stop()` that *waits*
would freeze the UI for the whole in-flight osmnx/Overpass download; (2) the OSM download threads
(`OSMStreetDownloadThread`/`OSMBuildingDownloadThread`) have **no** interruption seam — `run()` is
a single blocking `download_func(...)` call that can't poll for cancellation; (3) the corruption-
safe "detach + let it finish in the background" pattern risks a *"QThread destroyed while running"*
crash if the dialog's thread ref is reassigned. Every option (terminate=corrupt, wait=freeze,
detach=GC-crash) has a real downside and there is no GUI behaviour-test seam to verify the fix.
Correct fix needs a small refactor (write the download to a temp path + atomic rename on success,
so a killed/abandoned download never leaves a consumable partial file) — post-release, with the
other `net_generation_threads.py` thread-audit work (C9 follow-up).

### C23. Pipe-type UI: KMR residue, non-ISOPLUS clutter, wheel-scroll, no change cue (fixed 2026-06-18)
Four issues around the pipe-type selectors, all user-reported and fixed for v2.0.0:
- **KMR material filter (C11 residue).** `dialog_config.json` still had
  `diameter_optimization.material_filter = ["KMR", "FL", "HK"]`, so "Wärmenetz generieren" defaulted
  to `material_filter="KMR"` → `init_diameter_types` filtered the std-types to the (now non-existent)
  KMR material → `ValueError: No standard pipe types found for material filter: KMR`. Set to
  `["P235GH/PUR/PEHD"]` (the ISOPLUS material).
- **Only ISOPLUS pipes selectable.** The initial-pipe combo (`network_config_tab.py`) and the pipe
  table (`pipe_config_table.py`) listed *all* pandapipes std-types (gas/water utility pipes too).
  New `pipe_std_types.isoplus_std_type_names(df)` (filters by the `material` column, falls back to the
  `ISOPLUS` name prefix; unit-tested) now feeds both selectors.
- **Wheel-scroll changed the selection.** Scrolling while hovering a combo cycled its value. New
  `gui/utilities.NoScrollComboBox` ignores wheel events (the table/page scrolls instead; value still
  changes via click); used for the table + initial-pipe combos.
- **No change cue.** Pipe rows whose std-type/DN/k were edited since the last calculation are now
  tinted (`_capture_baseline` at each `_fill_table`; `_update_row_highlight` on edit; cleared on the
  next calculation). GUI-only — verified by the helper test + manual GUI run.

### C24. OSM highway filter missed `unclassified` / `track` streets (fixed 2026-06-18)
The street-download UI only offered 6 highway types (`primary|secondary|tertiary|residential|
living_street|service`), so streets tagged `unclassified` (a normal minor public road, very common
in villages) or `track` were silently dropped. Verified live against **Ödernitz** (Niesky): the
Helmut-Just-Straße and Brunnenstraße have `unclassified` segments, and Apfelallee/Wilhelminenthal
are fully `unclassified` — all were missing; Ullersdorfer Straße is a `track`. **Fixed:** added
`unclassified` and `track` to the offered highway types in both dialogs (`osm_dialogs.py`,
`layer_generation_dialog.py`) and to the default filter strings, in **both** download paths — the
OSMnx custom-filter and the direct Overpass tag query (`examples/02`). `unclassified` is checked by
default; `track` is offered but **off** by default (most tracks are field/forest paths without
buildings). Pinned by `tests/test_osm_dialogs.py::TestHighwayFilter` (offered + default state).

### C25. Polygon street query dropped boundary-crossing streets (fixed 2026-06-18)
The OSMnx polygon street download (`osm_dialogs.py::downloadWithOSMnx`,
`net_generation/osmnx_steiner_network.py::generate_street_graph`) called
`ox.graph_from_polygon(...)` with the default `truncate_by_edge=False`, which removes any edge with
a node outside the polygon — so streets that only *cross* the polygon boundary were silently dropped,
not just clipped. **Fixed:** pass `truncate_by_edge=True` at both call sites (keeps an outside node
when one of its neighbours is inside, so boundary-crossing streets are retained). Verified live on an
Ödernitz polygon: edges 20 → 38, named streets 4 → 8 — four boundary streets (Am Sandberg, Am Wald,
An der Bahn, Fichtenweg) that were dropped before are now included. No unit-test seam (live osmnx/
Overpass call); verified manually.

### C26. Zero-demand building crashed profile generation (fixed 2026-06-18)
A building CSV with a `Wärmebedarf` of `0.0` made `generate_profiles_from_csv` crash: pyslpheat's
`bdew.py` (and VDI) raise `ValueError("Provide annual_heat_kWh > 0 …")`. **Fixed:** a building with
no/invalid/NaN annual demand now contributes an **all-zero profile** — pyslpheat is still called with
a 1 kWh placeholder (to get the building-independent time steps + temperatures), then the demand
arrays are zeroed. Covers BDEW and VDI. Pinned by `tests/test_heat_requirement_csv.py` (skipif TRY
absent). *Downstream:* a 0-demand building becomes a `qext=0` heat consumer — expected to be fine in
pandapipes (no flow), but worth confirming on the real net run.
- **Pre-existing, separate (OPEN — won't-happen-in-practice per Jonas, 2026-06-18):** mixing VDI
  types (EFH/MFH → 15-min, 35040 steps) and BDEW types (commercial → hourly, 8760 steps) in one CSV
  under `calc_method="Datensatz"` makes `np.array(total_heat_W)` raise *"inhomogeneous shape"* (ragged
  rows). Jonas confirmed VDI and BDEW are never mixed in one project (two different systems), so this
  is only a latent edge case. *Note:* even a pure-VDI run yields a 35040-long demand profile but an
  8760-long temperature array — a resolution mismatch worth tidying if VDI is exercised further.

### C27. Normal network crashed on a missing COP file (fixed 2026-06-18)
`time_series_preprocessing` unconditionally ran `np.genfromtxt(NetworkGenerationData.COP_filename)`
at the top, but the COP characteristic field is only used in the `netconfiguration == "kaltes Netz"`
branches (heat-pump house stations). A normal (Niedertemperatur) network has no heat pumps, so its
`COP_filename` is `None` (`ProjectFolderManager.cop_filename` defaults to None and is only set from
`project_settings.json` or an explicit GUI selection) → `genfromtxt(None)` raised
`TypeError: 'NoneType' object is not iterable`. **Fixed:** load the COP field only for a cold network
(and raise a clear German error if a cold network has no COP file set, instead of the opaque numpy
error); a normal network leaves `COP_file_values = None` and never touches it. Pinned by
`tests/test_simulation_golden_master.py::test_normal_network_runs_without_cop_file` (COP_filename=None,
slow).
- **Follow-up (2026-06-18):** a fresh project now **seeds the bundled standard TRY *and* COP files**
  (previously neither was auto-set — both `try/cop_filename` defaulted to None until the user confirmed
  the dialog). `ProjectFolderManager.apply_default_data_files()` copies the standard
  `data/TRY/…` and `data/COP/Kennlinien WP.csv` into the project (`Klimadaten/` / `Wärmepumpendaten/`)
  and persists them; `create_new_project` calls it. The two default resource paths are centralized as
  `utilities.utilities.DEFAULT_TRY_RESOURCE` / `DEFAULT_COP_RESOURCE` (used by both the seeding and the
  `TemperatureDataDialog`/`HeatPumpDataDialog` defaults). Pinned by
  `tests/test_project_settings.py::test_apply_default_data_files_seeds_try_and_cop`.

### C28. MST net generation crashed on 3-D building points + 2-D streets (fixed 2026-06-18)
"MST"/"Advanced MST" net generation crashed with `ValueError: setting an array element with a sequence
… inhomogeneous shape after 1 dimensions … (2,) + inhomogeneous part` in
`create_perpendicular_line` → `LineString([point, nearest_point_on_line])`. Root cause: the elevation
step in `load_layers` enriches the **point** layers (heat consumers/generators) with a Z-coordinate
(3-D) but the **OSM street** layer stays 2-D; projecting a 3-D building point onto a 2-D street yields
a 2-D point, and combining a 3-D and a 2-D coordinate in one LineString is the inhomogeneous-shape
error. (The golden master never caught it — it loads a pre-generated network, never runs
`generate_network`.) **Fixed:** (1) `create_perpendicular_line` builds the connection in 2-D
(`[(point.x, point.y), (npl.x, npl.y)]`), keeping the whole MST/Advanced-MST/offset path 2-D and
consistent — Z is assigned uniformly to every line vertex afterwards by `assign_elevation` (so a 3-D
approach would instead have moved the crash into the Advanced-MST road-snapping); (2) the **point**
elevation enrichment is now guarded by `any(z != 0.0)`, matching the line enrichment — points stay 2-D
when there is no real terrain, so no 3-D-z=0 / 2-D mix. Pinned by
`tests/test_net_generation.py::TestCreatePerpendicularLine`.

### C29. UI tabs not reset on project change — stale state from the previous project (LeafletTab fixed 2026-06-18)
Tabs connect `project_folder_changed` but most only update their **base path**, not their **content**,
so switching projects leaves the previous project's data on screen.
- **LeafletTab (Kartenansicht Netzgenerierung) — fixed.** `on_project_folder_changed` only set the
  base path + CRS; the previous project's overlay layers stayed on the Leaflet map. Now it reloads the
  empty `map.html` (drops every overlay layer; CRS re-injected on `loadFinished`) and clears
  `model.layers` / `current_unified_network`. Guarded against the initial setup call. GUI-only (no test
  seam — verified manually).
- **NetSimulationTab — fixed 2026-06-18.** `_update_base_path` only set `base_path`, keeping
  `NetworkGenerationData`, the pipe table, the network plot and time-series widget. Added `clear()` to
  `PipeConfigTable` / `NetworkPlotWidget` / `TimeSeriesWidget` and a `_reset_network_view()` that nulls
  `NetworkGenerationData` and clears all three; `_update_base_path` calls it on a project change
  (guarded against the initial `__init__` call before the widgets exist). 72 net-simulation tests green.
- **BuildingTab / EnergySystemTab / ComparisonTab — fixed 2026-06-18.**
  - *BuildingTab:* `standard_path` now nulls `model.data`/`model.results` and calls a new
    `view.clear_display()` (blanks the building table, the building combobox and the profile plot).
  - *EnergySystemTab:* `updateDefaultPath` now clears `results`/`energy_system` + the tech scene
    (`tech_objects.clear()` / `rebuildScene()` / `updateTechList()`), then **loads the new project's
    active config** (`load_results_JSON`) if it has saved results — so the tab shows the new project's
    data instead of the old one's.
  - *ComparisonTab:* connects `project_folder_changed` to a `_reset_on_project_change` that clears the
    dashboard (`update_dashboard([])` → variants/KPIs/charts blanked); the explorer tree already reset
    via its own `set_base_path`.
  All GUI-only — verified by import smoke + ruff; manual UI confirmation pending.
  **C29 complete** (LeafletTab + NetSimulationTab + Building + EnergySystem + Comparison).
  - *Test seam added 2026-06-28:* the widget-level `clear()`/`clear_display()`/`clear_dashboard`
    reset contracts are now pinned by `tests/test_netsim_widgets.py` + `tests/test_tab_reset_views.py`
    (`pytest-qt`, see A1). NetworkPlotWidget + the LeafletTab map stay untested (QWebEngineView
    crashes headless); the tab-level signal wiring (`project_folder_changed` → reset) is not yet
    covered — only the widget reset methods are.
  - *Follow-up fix 2026-06-18:* the EnergySystem reset above called `_active_json_path()` on every
    project load, which had a side effect — `os.makedirs(ergebnisse_dir, exist_ok=True)`. On a
    cloud-synced (OneDrive) `Ergebnisse/` folder that raised `FileExistsError [WinError 183]` even with
    `exist_ok=True` (the reparse-point folder isn't seen as a dir), crashing project load. Fixed: made
    `_active_json_path()` a pure path-getter (no side effects), moved the directory creation into the
    save path (`save_results_JSON`), and wrapped it in `try: os.makedirs(...) except FileExistsError:
    pass` to tolerate the cloud-folder quirk.

### C30. Diameter init dropped the user's insulation grade (fixed 2026-06-29)
**Symptom (user-reported):** generating a pandapipes net with diameter optimization and a
start type like `ISOPLUS_DRE100_2x` (double insulation) yielded *uninsulated* `_STD` pipes —
the optimization "removed" the insulation. **Root cause:** `init_diameter_types`
(`net_simulation_pandapipes/utilities.py`, runs *before* the already-grade-safe
`optimize_diameter_types`) selected each pipe's std-type by inner diameter across the **whole**
catalog. The ISOPLUS grades STD/1x/2x share **identical inner diameters** per DN, so the
`idxmin()` tie-break always returned the first catalog entry (`_STD`), silently resetting every
pipe's grade. **Fix:** extracted `select_std_type_within_grade(filtered_by_material, grade,
required_mm)` (round-up sizing **within one grade**, full-catalog fallback for an unknown grade);
`init_diameter_types` now reads the pipe's current grade and stays in it. Pinned by
`tests/test_net_simulation.py::TestSelectStdTypeWithinGrade` (4) + a golden-master regression
(`test_network_structure` asserts all 68 pipes keep `_2x`). The golden-master solver KPIs were
**re-pinned** in the same commit (keeping 2x lowers heat loss → `Jahreswärmeerzeugung` 6.2508→6.1981,
`Pumpenstrom` 0.0037649→0.0036684).
- **UI follow-up (same commit):** the start-type selector was one flat dropdown of all 66 ISOPLUS
  types. Replaced with a **cascading** grade → nominal-width pair (`network_config_tab.py`):
  pick the Dämmstärke (Standard/1-fach/2-fach), then the DN within it; default stays
  `ISOPLUS_DRE100_2x`. GUI-free grouping `group_isoplus_by_grade` / `parse_isoplus_std_type` +
  `ISOPLUS_GRADE_LABELS` in `pipe_std_types.py`, tested by
  `tests/test_net_simulation.py::TestIsoplusGrouping` (5). The dialog reads the full name via
  `NetworkConfigTab.selected_pipe_type()`. *Possible follow-up:* the per-pipe `PipeConfigTable`
  std-type combo is still a flat ISOPLUS list (post-generation edit) — could get the same cascade.
  Also widened that table's Std-Typ column (Stretch) + shrank Name so long ISOPLUS names show fully.

### C31. Edited Leaflet network silently disconnects pandapipes generation (fixed 2026-06-29)
**Symptom (user-reported):** after editing a generated network in the Leaflet tab, pandapipes
generation failed with an opaque connectivity error. **Root cause:** generation
(`pp_net_initialisation_geojson`) merges line endpoints into junctions by **exact** `(x, y)`
coordinate match (`get_line_coords_and_lengths` keeps raw floats; junction dicts keyed by the
tuple). So a vertex the editor nudged even a fraction off its neighbour becomes a *separate*
junction → the Vor-/Rücklauf graph splits → the solver fails far from the cause, with no hint.
**Fix — GUI-free checker + gate + UI:**
- `net_generation/network_connectivity.py` (GUI-/geopandas-free) reproduces that exact-match
  topology and reports: flow/return connected-component counts (healthy = 1 each), HAST/producer
  connections that don't bridge a flow node to a return node ("floating"), missing producer, and
  **near-miss endpoint clusters** (within a tolerance, default 0.5 m, but not exactly equal — the
  usual root cause). `snap_*` collapses each near-miss cluster onto its representative coordinate
  (outliers move onto the existing junction; intermediate vertices + z preserved). GeoJSON adapters
  (`feature_groups_from_geojson` / `check_geojson_connectivity` / `snap_geojson_endpoints`) work on
  the unified-schema dict (stored in EPSG:25833 → metre tolerance applies directly). Tested by
  `tests/test_network_connectivity.py` (14, incl. a real-Görlitz `ok` check).
- **Gate:** `initialize_geojson` now runs the check first and raises a clear, actionable
  `ValueError` (listing what's split / floating) instead of letting the solver fail — surfaced via
  the existing `NetInitializationThread` error signal.
- **Leaflet UI:** new "Konnektivität prüfen" menu action checks the saved network, lists issues,
  and offers **Auto-Snap** for near-miss groups (writes the corrected file + reloads the map).
  *Caveat:* the button checks the **saved** file (the JS map's unsaved edits aren't read back), so
  the dialog reminds the user to save first; the gate is the backstop for the generation path. The
  map reload after snap is a one-shot reload (untested — WebEngine/JS, no headless seam).

### C32. Saved/edited network lost `feature_type` → reload crashed (fixed 2026-06-29)
**Symptom (user-reported, pre-existing):** after saving a project/network and reopening, opening the
pandapipes net-generation dialog crashed with `Fehler beim öffnen des Dialogs aufgetreten: 'feature_type'`
(a `KeyError`), and the saved `Wärmenetz.geojson` could no longer be imported on the map (nothing
appeared). **Root cause:** the Leaflet save (`geojsonHandler.js::getAllLayersAsGeoJSON`) wrote each
feature's `layer_name` (Vorlauf/Rücklauf/HAST/Erzeugeranlagen) but **not** `feature_type`. Every
network reader filters with `gdf[gdf["feature_type"] == …]`, so a file without that property/column
raised `KeyError: 'feature_type'` (or, on the map's `.get()` path, classified nothing → empty import).
**Fix — write it + repair old files:**
- *Writer (root cause):* `getAllLayersAsGeoJSON` now also sets `feature_type` from the layer name
  (`LAYER_NAME_TO_FEATURE_TYPE`), so every future save carries it.
- *Reader repair (for files already saved broken):* `NetworkGeoJSONSchema.ensure_feature_types(dict)`
  and `read_network_gdf(path)` derive a missing `feature_type` from `layer_name`. Applied at every
  network read: `pp_net_initialisation_geojson` (gate + generation), `network_data_tab` (the crashing
  dialog), `producer_order_tab`, `_02_energy_system_dialogs`, and the Leaflet map import. `Vorlauf →
  network_line_flow`, `Rücklauf → return`, `HAST → building_connection`, `Erzeugeranlagen → generator`.
- Pinned by `tests/test_network_geojson_schema.py` (6). The JS/map round-trip itself has no headless
  test seam — only the Python repair is covered. **415→421 non-slow passed.**

### C33. Flow-centric network editing (AP1 — in progress, 2026-06-29)
Manual four-layer editing in Leaflet is unintuitive and the source of the C31/C32 disconnect class:
the Rücklauf and the HAST/Erzeuger VL↔RL bridges are pure geometric *derivations* of the Vorlauf
(return = perpendicular offset; each bridge = a flow vertex offset by the **same** per-vertex vector).
Plan: make only the Vorlauf editable; show HAST/Erzeuger as non-editable circles; regenerate the rest
on save. Decided model **A** (flow layer = backbone + stubs; consumer/producer points fixed).
- **Core landed (GUI-free, tested):** `net_generation/net_generation.py::build_offset_map` extracted
  from `offset_lines_by_angle` (behaviour-preserving; `TestReturnNetworkOffset` still green), and
  `net_generation/flow_network_rebuild.py::rebuild_network_from_flow(geojson)` — keeps the flow as-is,
  regenerates return features as its offset, and recomputes each building/generator bridge as
  `[vl, vl + offset_map[vl]]` with `vl` snapped to the nearest flow vertex (so a moved flow reattaches
  and the bridge lands on a return junction). Protected building/generator *data* preserved; only
  geometry recomputed. Pinned by `tests/test_flow_network_rebuild.py` (6, incl. a real-Görlitz
  roundtrip that stays connected via the C31 checker).
- **Leaflet integration landed:** the map now plots **only the editable Vorlauf** plus HAST/Erzeuger
  as **non-editable circle points** at their VL endpoint (`_load_unified_network_geojson` drops the
  Rücklauf and converts the bridges to points; `geojsonHandler.js` renders points via
  `pointToLayer → circleMarker`). On "Netzwerk speichern", `saveEditedNetwork` runs
  `rebuild_network_from_flow` before writing, so the Rücklauf + bridges are regenerated from the
  edited flow (and `rebuild_network_from_flow` accepts Point HAST/generator geometry, always emitting
  the canonical VL→RL bridge LineString). Verified end-to-end on Görlitz (34 flow + 9 HAST + 1 gen
  points → rebuilt to 34+34+9+1, connected). *No headless seam for the JS render/geoman editing.*
- **AP2 landed (node/split, GUI-free, tested):** `flow_network_rebuild.node_flow_lines` explodes the
  flow into 2-point segments and splits each at any *other* segment's endpoint lying on its interior
  (within 0.5 m). This fixes two things pandapipes could not handle: a multi-vertex "kink" line (it
  wired only `coords[0]→coords[1]`, dropping the rest) and a line whose endpoint lands **mid-way**
  along another (no junction there → open). `rebuild_network_from_flow` now nodes the flow first, then
  derives return + bridges + regenerates the flow features from the noded segments. Pinned by
  `tests/test_flow_network_rebuild.py::TestNodeFlowLines` (3) + `TestMidpointConnection` (a stub on a
  line's interior is 2 components pre-rebuild, connected after). Works in 2-D (the editor is 2-D).
- **Still to do:** **AP3** (move-node-with-lines vs. split UX — pure geoman/JS, hardest, no headless
  seam); model B (projection snap for connections) becomes clean now that AP2 nodes touch points.

### C34. Network-info KPIs with/without house connections + plot scroll (2026-06-29)
- **Trassenlänge with/without HAST (user-reported):** `Trassenlänge Wärmenetz [m]` summed *all*
  supply pipes, including the house-connection stubs, which inflates the density KPIs.
  `NetworkGenerationData.calculate_results` now also reports `Trassenlänge ohne Hausanschlüsse [m]`
  and the matching `Wärmebedarfsdichte`/`Anschlussdichte ohne Hausanschlüsse` — house-connection
  pipes are those incident to a heat-consumer (HAST) junction (one supply + one return stub per
  building). Existing keys unchanged (back-compat with `comparison_tab` + the golden master); the
  panel shows the new keys next to their counterparts (`network_info_panel._PRIORITY_KEYS`). Pinned
  in `test_simulation_golden_master.py` (Görlitz: 1171.1 m with → 966.5 m without) +
  `test_net_simulation.py::TestHouseConnectionRouteLengths` (the extracted
  `house_connection_route_lengths(net)` static helper). *Load fix:* a **loaded** project shows the
  saved (older) `kpi_results` verbatim, so the panel augments them with the new keys from the net +
  persisted demand when they are missing (`network_info_panel._with_house_connection_kpis`) — a full
  recompute is avoided because a loaded project does not restore the demand time series.
- **Plotly plot vertical scroll (user-reported):** the embedded network plot used a fixed 600 px
  figure height that overflowed into a vertical scroll region, and the wheel scrolled the panel
  instead of zooming. `network_plot_widget` now sets the figure `autosize`/`height=None`, writes the
  HTML with `scrollZoom`+`responsive` and `default_height="100%"`, and injects CSS
  (`html,body{overflow:hidden;height:100%}` + `.plotly-graph-div{height:100vh}`) so the map fills the
  view and the wheel only zooms (consumed → the surrounding scroll area stays put). No headless seam
  (QWebEngineView) — ruff-checked only.

### C35. Secondary producers: time-series controllers all target pump 0 → crash with ≥2 (fixed 2026-09-29)
**Severity: correctness — any network with two or more secondary producers.** Found in the
2026-09-29 performance audit, **reproduced** on a tiny net with two mass-flow producers: the
thermohydraulic time series aborts in the first step with `KeyError: 'mdot_flow_kg_per_s_1'`.
- `utilities.create_controllers` creates the per-producer `ConstControl`s for `circ_pump_mass`
  (`mdot_flow_kg_per_s`, `t_flow_k`) and `flow_control` (`controlled_mdot_kg_per_s`) with a
  hard-coded `element_index=0`, although `create_network` creates one `circ_pump_mass` + one
  `flow_control` **per producer** (in list order). With ≥2 producers every controller drives
  pump/flow-control 0; the others keep their init mass flow.
- `update_secondary_producer_controller` assigns each producer's `DFData` to **all**
  `circ_pump_mass`/`flow_control` controllers (no index check), so the last producer wins — and its
  column `mdot_flow_kg_per_s_{last}` does not match the other controllers' `profile_name` → the
  `KeyError` above. It also `print`s the whole mass-flow array per producer.
- With exactly one secondary producer everything happens to line up (index 0), which is why this
  went unnoticed. No test covered >1 secondary producer in the time series.
- **Fixed:** new `utilities.secondary_producer_element_indices(net, k)` (the k-th producer owns the
  k-th `circ_pump_mass` / `flow_control` row — `create_network` creates them in list order);
  `create_controllers` uses it instead of the hard-coded 0. `update_secondary_producer_controller`
  now matches each controller by its `profile_name` and re-points `element_index` at the k-th row,
  and `update_heat_generator_supply_temperature_controller` does the same for the per-producer
  `t_flow_k` controllers — so **nets saved before the fix** (all at index 0) run correctly too. The
  whole-array `print` is gone. Pinned by `tests/test_net_simulation.py::TestSecondaryProducerControllers`
  (fast, drives `ConstControl.time_step` on the pre-fix controller layout) and
  `TestSecondaryProducerTimeSeries` (slow, real time series on a tiny net with two producers; each
  pump follows its own profile). All three fail on the old code.

### C36. Static supply temperature + start time step > 0 crashed the time series (fixed 2026-09-29)
Found while fixing C35. With `supply_temperature_control == "Statisch"` the supply temperature is a
scalar; `update_heat_generator_supply_temperature_controller` expanded it to `len(time_steps)` values
and then **still sliced** `[start:end]` — for any start > 0 (settable in the time-series dialog) the
slice is empty or short → `ValueError: Length of values (0) does not match length of index`.
**Fixed:** the scalar is expanded, not sliced (profiles are still sliced). Pinned by
`tests/test_net_simulation.py::TestStaticSupplyTemperatureController` (fails on the old code).

### C37. Solar thermal lost ~half its yield after a JSON save/load (fixed 2026-09-29)
Found during G3. `SolarThermal.to_dict()` serialises the IAM tables (`IAM_W`/`IAM_N`,
`{0: 1, 10: 1, 20: 0.99, …}`); JSON turns the angle keys into strings (`"10"`), and
`from_dict` kept them because the dict is non-empty. `calculate_solar_radiation` looks angles up
by value, so string keys never match → the beam IAM became 0 for every hour. **Verified:**
Vakuumröhrenkollektor 200 m², Görlitz TRY — 93.4 MWh fresh vs **46.0 MWh** after a JSON round
trip. Affects every energy system with solar thermal that was saved and reloaded (the in-memory
`__deepcopy__` path does not go through JSON and was fine).
**Fixed:** `SolarThermal.from_dict` converts numeric-string IAM keys back to floats
(`_numeric_keys`). Pinned by `tests/test_solar_thermal.py::TestJsonRoundTrip` (fails on the old code).

### C38. Solar thermal standalone model: storage content goes negative (fixed 2026-10-01, variant B)
Observation from the G3 characterization tests, not investigated further. In
`calculate_solar_thermal_with_storage` the storage balance subtracts losses and output without a
lower bound, so `Speicherinhalt` goes negative (e.g. min −59 kWh with a 2 m³ storage; the summed
series is negative for the default 20 m³ case). Physically the content should be clamped at 0 and
the output limited accordingly. Needs a modelling decision (it changes WGK/Wärmemenge) → pin the
new values deliberately in `tests/test_solar_thermal.py` when fixing.
**Analysis 2026-10-01 — the "should be clamped" above was too quick.** Scope: the standalone path
(`SolarThermal.calculate`), i.e. every energy system with solar thermal and *without* a network
storage (with one, `generate()` uses the external storage). `Speicherinhalt` is the usable energy
above the lower storage level (`QSmax = 1.16·vs·(Tsmax − Tm_rl)`); an empty storage keeps losing
heat, so the content goes below zero = the storage cools below the usable level and the collector
must reheat it before it delivers again (−254 kWh for 20 m³ ≈ 11 K, −594 kWh for 100 m³ ≈ 5 K —
physically plausible). Two real inconsistencies: heat is delivered from the content *before* the
previous step's losses are taken (`min(K + S[i−1], Last)`), and the loss temperature of a cooled
storage barely follows the deficit. Compared on four cases (200 m² VRK 20 m³ golden master, 200 m²
20 m³ and 1000 m² 100 m³ with a seasonal 1/3 GWh load, 2 m³ stagnation case):
| variant | Wärmemenge | WGK |
|---|---|---|
| today | — | — |
| **B** keep the deficit, deliver only after losses, loss temperature follows the deficit | −0.1…+0.1 % | −0.1…+0.1 % |
| **A** clamp at 0 (an empty storage never cools below the usable level; its losses are not charged to the solar plant) | +2.3…+5.8 % | −2.2…−5.5 % |
The storage is "below empty" 3 900–8 760 h a year today. The series are not shown in the GUI
(only in the results dict: `Speicherladung_L`, `Speicherfüllstand_L`).
**Decision needed:** may an empty solar storage cool below its usable level (B — conservative,
results unchanged, makes today's behaviour consistent), or is it kept at least at that level, e.g.
by the network return (A — optimistic, +2–6 % solar heat)? Recommendation: B. Either way, re-pin the
golden masters in `tests/test_solar_thermal.py` deliberately.
**Decision 2026-10-01: B — implemented** in `_solar_storage_steps` (shared by the Python and numba
paths): heat is delivered only from `Kollektorfeldertrag + Speicherinhalt[i−1] − Verlust[i−1]`, and
while the content is below zero the loss temperature is `max(air, TS_unten + deficit / (1.16·vs))`.
A negative `Speicherinhalt` now means one thing only: the storage has cooled below its usable level
by that much. Golden masters re-pinned deliberately (identical on both paths): VRK 93.406 → 93.466
MWh (+0.06 %), WGK 141.62 → 141.53; FK 68.049 → 68.122 MWh (+0.11 %); 2 m³ stagnation case 25.251
→ 25.233 MWh, 710 → 712 stagnation hours. New `test_storage_energy_balance` (fails on the old
kernel): no delivery beyond what is left after the losses, every step closes the balance (capped
at QSmax), a cooled storage never gains heat from the air.
**Follow-up 2026-10-01 — overflow was platform-dependent (made the merged `main` CI red):** on
overflow the code subtracted the excess and re-added the balance, which lands at QSmax ± 1 ulp; the
stagnation check (`content >= QSmax`) then depended on the rounding of each overflowing hour —
Linux CI counted 710 stagnation hours in the 2 m³ case, Windows 712, and many overflowing hours
were not detected at all. The content is now computed once and set to exactly QSmax on overflow:
every overflowing hour counts as full (2 m³ case 712 → 736 h, Wärmemenge +0.04 %; 1000 m² / 20 m³
seasonal 453 → 493 h, −0.04 %; cases without overflow bit-identical). Pinned: no content within
1e-12 below QSmax (fails on the old kernel).

### C39. Network generation crashed whenever elevation data was available (fixed 2026-09-29)
Found while verifying G5 on `examples/data`. `generate_and_export_layers` (the GUI's net generation
path via `net_generation_threads`) elevates the building points in `load_layers`, so the
connection lines built from them are already 3-D; later, when the elevation lookup (DEM or the
OpenTopoData API) returns any non-zero height, `assign_elevation_to_geodataframe` unpacked every
vertex as `(x, y)` → `ValueError: too many values to unpack`. **Any** network generation with
elevation data crashed (MST, Advanced MST — offline, the lookup is all zeros and the step is
skipped, which hid it). **Fixed:** vertices are read as `c[0], c[1]` and an existing Z is kept when
the lookup has no value for that vertex (also for 3-D points). Pinned by
`tests/test_elevation_integration.py::TestAssignElevationToGeoDataFrame` (+2, fail on the old code);
the real generation runs through again.

### C40. AqvaHeat heat pump cannot be calculated (hidden from the GUI 2026-09-30; model open)
Found while moving its CoolProp import (G8). `AqvaHeat.__init__` does not call `super().__init__()`,
so `calculate` fails at the end with `AttributeError: 'AqvaHeat' object has no attribute
'primärenergiefaktor'` — before and after G8 (the CoolProp part runs fine). The technology is
selectable in the GUI dialogs; it also reports placeholder values (`WGK = -1`, `spec_co2_total = -1`)
and has no optimization parameters, i.e. it looks unfinished. Decide: finish it (factors, costs,
tests) or hide it from the GUI.
**Decision 2026-09-30: hide it for now.** Correction: it was never in the "Wärmeerzeuger
hinzufügen" menu — only half-wired (dialog dispatch, schematic mapping, name counter), reachable
through a saved configuration. Those remnants are removed; `TechnologyTab.createTechnology` now
accepts only the technologies the GUI offers (the `global_counters` keys), so a configuration
with AqvaHeat is refused with a clear message instead of failing mid-calculation. The model
(`heat_generators/aqvaheat_heat_pump.py`, `TECH_CLASS_REGISTRY`) and the empty `AqvaHeatDialog`
stay for when it is finished (then: dispatch branch, counter, schematic mapping, menu entry).
Tests: `tests/test_technology_tab_counters.py`, `tests/test_technology_dialogs.py`.

### C41. Energy-system optimizer returned systems that cover no demand (fixed 2026-09-30)
Found while hardening the optimizer (G4). Where no generator runs — e.g. a CHP capacity whose
minimum part load exceeds the whole load — the objective is flat (only the unmet-demand penalty).
SLSQP stops there after **one** iteration and reports `success`. The good runs on the non-smooth
dispatch objective typically end at the **iteration limit** (`success=False`, status 9) and were
**discarded** by `if result.success and …`. Result: the "best" solution was the flat one.
Reproduced with CHP bounds 0–5000 kW on a 50–400 kW load: with the GUI's 5 restarts **8 of 12
seeds returned a CHP covering 0 % of the demand** (its size = the random start); with 1 restart 11
of 12. **Fixed** in `EnergySystemOptimizer.optimize`: a restart whose result covers no demand is
retried once from the configured values (clipped to the bounds; the random draws of the other
restarts are unchanged); results stopped by the line search or the iteration limit (status 8/9)
compete with their actual objective value; if no candidate covers any demand the optimizer raises
a clear `RuntimeError`. Now every seed lands at ~300 kW / 67 % coverage. Pinned by
`tests/test_energy_system.py::TestOptimizerPlateau` (4, all fail on the old code).

### C42. Mixing residential (VDI 4655) and commercial (BDEW) buildings crashes the heat demand (fixed 2026-09-30)
Found while verifying pyslpheat 0.4.1 (independent of that version). `generate_profiles_from_csv`
maps EFH/MFH to VDI 4655, which pyslpheat returns **quarter-hourly** (35 040 values; the code even
converts kWh/15 min → kW), and all other types to BDEW (hourly, 8 760). One project with both →
`np.array` over the per-building lists fails ("inhomogeneous shape"). A residential-only project
"works" but produces 35 040-step profiles while the rest of the app is hourly (time-series dialog
max 8760, energy system) — it most likely simulates only the first quarter of the year. **Proposed
fix:** aggregate the VDI profiles to hourly means inside `generate_profiles_from_csv` (energy
preserving; the air temperature is already taken hourly) — changes results of residential
projects → decision pending.
**Fixed 2026-09-30 (decision: never mix the two methods — BDEW has residential profiles, HEF/HMF).**
Verified first: a VDI-only portfolio returned 35 040 quarter-hour values while temperatures had
8 760 — read as hours that is 4× the annual energy (20 MWh → 80 MWh) and only Jan–Mar simulated.
- `resolve_calculation_method` picks **one** method per portfolio in `Datensatz` mode (the GUI's
  mode): VDI 4655 if all buildings are EFH/MFH, BDEW if all are BDEW types. Mixing raises a
  `ValueError` that points to HEF/HMF; unknown types (they silently fell back to VDI 4655 and
  failed inside pyslpheat) raise one naming them.
- VDI 4655 profiles are summed to hourly values (kWh per hour = mean kW) — energy preserving,
  8 760 steps like BDEW; the hourly peak is lower than the old quarter-hour peak.
- Existing residential projects must recalculate the heat demand (their stored profiles have
  35 040 rows). Projects are BDEW by default (`HMF`), the golden masters are unaffected.
Tests: `tests/test_heat_requirement_csv.py` (hourly VDI incl. annual energy, BDEW portfolio with
HEF/HMF, mixing rejected, method resolution).

### C43. Leap-year calculation year crashes the heat demand (fixed 2026-10-01 via pyslpheat 0.4.2)
The project tab lets the user pick the calculation year; for a leap year (2024, 2028, …) with the
standard 8 760-h TRY both BDEW and VDI 4655 fail in pyslpheat (`shapes (365,) (366,)`), also in
0.4.1. Fix either in pyslpheat (map the 8 760-h weather year onto 366 days, e.g. repeat 28 Feb) or
restrict the year in the app → decision pending.
**Decision 2026-09-30: fix in pyslpheat** (prompt for the pyslpheat agent written); then verify
here with a leap-year test in `tests/test_heat_requirement_csv.py` (8 784 hourly steps, annual
energy kept, VDI via the new hourly aggregation).
**Verified 2026-10-01 with pyslpheat 0.4.2:** 2023 profiles bit-identical to 0.4.1; 2024/2028 give
8 784 hourly steps for BDEW and VDI (29 Feb repeats the weather of 28 Feb, annual energy kept) —
pinned by `test_leap_year_profiles_cover_366_days`. The Görlitz project with year 2024 runs
heat demand → net initialisation (8 784 steps) → time series at 1 Jan, across 29 Feb and up to
step 8 760 → results. **Remaining limitations (small, not crashes):** the time-series dialog caps
at step 8 760, so 31 Dec of a leap year is not simulated; the energy system indexes the 8 760-h TRY
directly, so from 29 Feb on its weather (solar, air-source COP) is one day behind the load. Fix
when needed: apply the same 29-Feb mapping to the TRY in the energy system and lift the cap to the
profile length.

### C44. Failed net generation is reported as success (fixed 2026-09-30)
`generate_and_export_layers` (`net_generation/import_and_create_layers.py`) catches every error
while loading the layers (missing file, missing CSV column, …) and while exporting the network
GeoJSON, logs it and *returns* — the `NetGenerationThread` then emits `calculation_done`, so the
GUI reports success although no network was written (and an older `Wärmenetz.geojson` stays in
place). Found while moving its prints to logging (G10); the errors are at least in the log file
now. Fix: raise instead of returning, so the thread's existing `calculation_error` path shows it.
**Fixed 2026-09-30:** `load_layers` and the export no longer catch errors (the docstring already
promised `:raises`); the GUI now shows the real cause (missing file, missing `UTM_X`/`UTM_Y`, …)
and nothing is written. The OSMnx variant already re-raised. Tests:
`tests/test_import_and_create_layers.py` (fail before any elevation lookup — no network access).

### C45. Duplicate technology names after reloading/reordering (fixed 2026-09-30)
Found while hiding AqvaHeat (C40). `TechnologyTab.rebuildScene` (after loading a configuration
and after reordering) reset *all* name counters inside its loop, so only the last technology type
kept its count: with `Gaskessel_1, BHKW_1, BHKW_2` loaded, the next added gas boiler was named
`Gaskessel_1` again (verified). The reset now runs once before the loop.
Test: `tests/test_technology_tab_counters.py`.

### C46. A generator without heat crashed the cost table (fixed 2026-10-16)
Found in the Zittau GUI run of the `feat/methodik` changes: a solar thermal plant behind a CHP that
covered the load delivered nothing, `calculate_heat_generation_costs` returned before the
investment costs, and `CostTab.updateTechDataTable` → `extract_tech_data` failed with
`AttributeError: 'SolarThermal' object has no attribute 'Investitionskosten_Speicher'` — the result
view stayed empty. Same pattern in the CHP and the biomass boiler; gas boiler and power-to-heat set
their investment to 0 when idle and did not crash. **Fixed:** CHP, biomass boiler and solar thermal
compute their investment before the no-heat return (an installed plant costs its investment,
operated or not). Tests: `TestIdleGeneratorCosts`, `test_cost_data_without_heat` (fail on the old code).

### C47. Time series crashes with time-dependent building temperatures (fixed 2026-11-16)
Found while verifying pandapipes 0.17 (independent of the version, same on 0.14). With
"Gebäudeheizungstemperaturen im zeitlichen Verlauf berücksichtigen" (`building_temperature_checked`)
`time_series_preprocessing` read `supply_temperature_buildings_curve` /
`return_temperature_buildings_curve`, but `initialize_geojson` sets `supply_temperature_building_curve`
/ `return_temperature_building_curve` (`NetworkDataClass.py:173-174`) → `AttributeError` for normal
and cold networks. The names had drifted apart in the `NetworkGenerationData` refactor (May 2025);
no test covered the option (the Parquet test in `test_simulation_golden_master.py` checked the
misspelt name behind a `hasattr` guard, i.e. nothing). **Fixed:** the curves are read under their
real names (clear `ValueError` if a saved net lacks them). Normal network: HAST return = building
return curve + dT_RL; a set minimum supply temperature is raised to building supply curve + dT_RL
where that is higher (tooltip: "Ist eine Mindestvorlauftemperatur vorgegeben wird diese
berücksichtigt"; without one the net has no controllers for it, so none is added). Secondary
producers' mass flows use each hour's mean return temperature. Two more bugs surfaced once it ran
(Görlitz, minimum supply 60 °C):
- `MinimumSupplyTemperatureController.time_step` restored the *first* step's return temperature in
  every step. Its ConstControl for `treturn_k` writes first (same level/order; pandapower sorts with
  a non-stable `argsort`, so that order is not guaranteed either), so every hour ran with the first
  hour's return temperature. It now skips the restore when a return-temperature ConstControl drives
  the consumer (that one resets the step's setpoint anyway); static returns: same results.
- pandapower's control loop stops at `max_iter=30` and raises `ControllerNotConverged`, before the
  controller's own `max_iterations=100`. The controller raises the return temperature by 1 K per
  iteration; with summer return temperatures of 15–20 °C, weak stations need up to 55 iterations
  (Görlitz, July; hours 5007–5009: 36–53) → the whole time series aborted. `thermohydraulic_time_series_net` now
  passes `max_iter=CONTROL_MAX_ITER` (120). Runs that converged before are unchanged. Such hours are
  slow, see G11.
Tests: `TestBuildingTemperaturePreprocessing`, `TestMinimumSupplyTemperatureControllerWithReturnProfile`
(`test_net_simulation.py`), `test_time_series_with_building_temperatures_and_minimum_supply_temperature`
(slow, Görlitz: January returns follow the curves, a July hour with 53 control iterations runs and
holds 65 °C). All fail on the old code.

### C48. Cold network time series crashes without building temperatures (fixed 2026-11-16)
Found together with C47 (same on pandapipes 0.14). For `netconfiguration == "kaltes Netz"` without
time-dependent building temperatures, `time_series_preprocessing` divided `waerme_hast_ges_W`
(buildings × hours) by the per-building `cop` (buildings,) →
`ValueError: operands could not be broadcast together with shapes (9,8760) (9,)`. Together with C47
the cold-network time series failed in both modes. Behind the crash: the COP was applied twice
(`initialize_geojson` had already taken the heat pump electricity off `waerme_hast_ges_W`), and
every re-run of a saved net would have applied it once more. With building temperatures the branch
also overwrote the HAST return temperature with the building return curve + dT_RL (a hot-network
copy; ~35 °C return in a 10 °C network) and used that as the heat pump source temperature. The
original (pre-refactor) code kept the network temperatures. **Fixed:** new
`utilities.heat_pump_split` splits the *buildings'* demand (`waerme_gebaeude_ges_W`) into network
heat and heat pump electricity, so the heat pumps are applied once and a re-run gives the same
values. Sink = building supply temperature (VLT_max, or its curve with the option, COP per hour),
source = HAST return temperature. The network temperatures stay as initialised in both modes.
Görlitz (10/5 °C, 24 h January): COP 2.5 static, 3.8–4.1 with the heating curve; network heat + electricity = building
demand to 10⁻¹¹ W. Tests: `TestColdNetworkPreprocessing`, `TestHeatPumpSplit`,
`test_cold_network_time_series[static|building_curves]` (slow, Görlitz). All fail on the old code.

### C49. Net generation dialog: temperatures reset, cold-network defaults infeasible (fixed 2026-11-16)
Found with C48. `NetworkConfigTab.updateInputFieldsVisibility` runs on every checkbox toggle and
on every switch of the supply temperature control, and each time it set the maximum/minimum
supply temperature and the HAST return temperature back to the defaults of the network type, so
values typed in before ticking e.g. "Rücklauftemperatur für alle HA-Stationen festlegen" were
lost without notice. A switch of the network type, on the other hand, kept the building minimum
supply temperature and dT_RL of the previous type. The cold-network defaults
(`dialog_config.json`) could not be initialised: return 20 °C in a 10 °C network, building
minimum 30 + 5 °C, and without a fixed return the building returns (+ dT_RL) are far above the
network temperature anyway (English message without a hint). **Fixed:** the defaults are applied
only when the network type changes, then for all its fields (`apply_netconfiguration_defaults`);
cold-network defaults 10/8 °C supply, 5 °C return, building minimum 2 °C (HAST 7 °C); the
initialisation messages are German, name the values, and for a cold network without a fixed return
point to the option. Tests: `tests/test_network_config_tab.py` (2 of 3 fail on the old code),
`test_dialog_defaults_pass_the_initialisation_checks`, `test_cold_network_with_the_dialog_defaults`
(slow, Görlitz with the cold defaults), `test_infeasible_temperatures_are_rejected_at_initialisation`.

### C50. Building heating curves far below room temperature in summer (fixed 2026-11-16)
Found while profiling G11. `calculate_temperature_curves` (`heat_requirement_calculation_csv.py`)
extends the heating curve `VLT_max − slope · (T_out − T_design)` linearly without a lower bound and
sets the return a constant `VLT_max − RLT_max` below it. Görlitz (VLT_max 70 °C, RLT_max 55 °C,
slope 1.5, design −15 °C): supply down to 1.9 °C, return down to −13.1 °C, return below 20 °C in
4570 of 8760 hours. Only the time-dependent building temperatures (C47) use the curves in a
calculation: summer HAST returns of −8 °C to 15 °C gave large spreads and small mass flows, so the
minimum supply temperature needed large return raises (a large part of G11). Cold networks were not
affected (`COP_WP` raises the sink to 35 °C), the building tab plots the curves. **Fixed:** both
curves are not below `constants.ROOM_TEMPERATURE_C` (20 °C), at the source and, for heat demands
calculated before, when the time series reads them (`_building_temperature_curves`). Tests:
`test_heating_curves_stay_at_or_above_room_temperature` (`test_heat_requirement_csv.py`),
`test_building_curves_below_room_temperature_are_raised_to_it`. The model keeps the constant spread
(at part load a radiator's spread shrinks); 20 °C is only the physical floor.

## D. State & data
### D1. Double state source (fixed 2026-06)
`try_filename`/`cop_filename` lived in both `DataManager` and `ProjectFolderManager`,
mirrored by hand in `main_view` (and slightly buggy: raw vs project-copied path).
**Fixed**: `ProjectFolderManager` is now the single owner (it persists them in
`project_settings.json`); `DataManager` holds only `map_data`; the three consumer
tabs read `folder_manager.try_filename/.cop_filename` (they already held the ref).
Pinned indirectly by `tests/test_project_settings.py`. *Variant-name leftover fixed
2026-06:* the variant folder name was hardcoded as the literal `"Variante 1"` / the
prefix `"Variante"` across 6 GUI files (creation, default, detection, sequential
naming) — drift between the default name and the `startswith("Variante")` detection
was a latent bug. Centralized into `main_data_manager.DEFAULT_VARIANT_NAME` /
`VARIANT_PREFIX` (the `ProjectFolderManager` module, a leaf so no import cycle);
`main_presenter`, `main_view`, `comparison_tab`, `project_tab`, `welcome_screen` now
import them. Behaviour-identical (all 6 modules import offscreen; 232 passed). UI
strings like "Variantenvergleich" and the `__main__` demo path in `building_tab` are
left as-is.
### D2. No schema versioning / migration (fixed 2026-06)
Neither `project_settings.json` nor the EnergySystem project JSON had a version
field. **Fixed**: both carry a `version` (`PROJECT_SETTINGS_VERSION`,
`ENERGY_SYSTEM_SCHEMA_VERSION`) and route loads through a migration hook
(`_migrate_project_settings`; `from_dict` reads + warns on newer-than-app files).
Old files (no `version` = v0) still load with defaults. Pinned by
`tests/test_project_settings.py` + `tests/test_energy_system.py::TestSerializationVersion`.
(The storage `from_dict` → `None` + warning remains its own one-off path.)
### D3. Scattered physical constants / magic numbers (largely fixed 2026-06)
`cp` was both 4.18 and 4.2 kJ/kgK; `273.15` was hard-coded ~20×; CO₂/primary-energy/
BEW factors were duplicated across generators. **Fixed**: central
`districtheatingsim/constants.py` (`KELVIN_OFFSET`, `CP_WATER_KJ_KGK`, `CO2_FACTOR_*`,
`PRIMARY_ENERGY_FACTOR_*`, `BEW_SUBSIDY_SHARE`). All generators + the
`net_simulation_pandapipes` Kelvin/cp sites now import from it. The factor + Kelvin
centralization is value-identical (golden masters unchanged); **cp was unified to
4.18** — this *changed* the former `4.2` sites in the (untested) pandapipes layer by
~0.5 % toward correctness. Pinned by `tests/test_constants.py`.
- **Won't do (deliberate, 2026-06):** the remaining temperature limits (e.g. the 75 K
  Hub) and `cp=4187 J/kgK` in `thermal_storage.py` (different unit system) stay as-is.
  Jonas's call — not worth the churn/risk for no behavioural gain. D3 is considered
  closed.
### D4. Project-wide serialization/versioning strategy (done 2026-06)
D2 versioned only two artifacts (`project_settings.json`, EnergySystem JSON). The app
reads/writes **many** serialized files of different kinds, and most are unversioned.
A blanket "add a version field everywhere" is wrong — the strategy must be
differentiated by artifact kind.

**Step 1 landed (2026-06):** `utilities/schema.py` (GUI-free, stdlib-only — safe for the
domain core, B5) holds the shared bookkeeping: a `SCHEMA_VERSIONS` registry (single
source of truth, replaced the scattered `*_VERSION` constants), `add_meta(data, kind)`
(writes a `_meta` block with `schema_version` + diagnostic `app_version`),
`schema_version_of` (tolerant read: `_meta` → legacy top-level `version` → 0) and
`check_version` (warns if newer than the app). `project_settings.json` and the
EnergySystem JSON now route save/load through it; old files (legacy top-level `version`
*and* pre-versioning) still load — pinned by `tests/test_schema.py` (8) plus
backward-compat cases in `test_project_settings.py` / `test_energy_system.py`. 262 passed.

**Step 2 landed (2026-06):** routed the building combined-data JSON
(`BuildingTab/building_tab.py::BuildingModel.save_json`/`load_json`) and
`dialog_config.json` (`NetSimulationTab/net_generation_dialog.py`) through the same
helper (registry kinds `building_data`, `dialog_config`). The `_meta` block is skipped
by the building loader's existing `'wärme'` filter and ignored by the dialog tabs (which
read config by key); legacy/pre-versioning files of both kinds still load. Pinned by
`tests/test_artifact_versioning.py` (4). 266 passed.

**Step 3 landed (2026-06):** the network GeoJSON already embedded its version as
`metadata.version` (a semver *string*, e.g. `"2.0"` — its own convention, kept distinct
from the int `_meta` registry since a FeatureCollection carries metadata inline). Added
the missing **load validation**: `NetworkGeoJSONSchema.validate_version` warns (soft) on
a missing or newer-major version and is called from `import_from_file` (the GUI load
path — `project_tab`, `_02_energy_system_dialogs`). *Note:* the simulation path
(`initialize_geojson`) reads geometry via `gpd.read_file`, which drops the top-level
`metadata` member, so it never sees the version — out of scope here. Pinned by
`tests/test_net_generation.py::TestNetworkGeoJSONVersion` (4). 270 passed.

**Step 4 landed (2026-06):** CSV column-contracts. New `utilities/csv_schemas.py`
(GUI-/pandas-free at import) centralizes the required columns per CSV kind
(`building` — the 8 demand/profile columns; `coordinates` — `UTM_X`/`UTM_Y`) with
`validate_csv_columns(df, kind)` raising a `KeyError` that names *every* missing column
up front. Wired into `import_and_create_layers` (generalized the ad-hoc UTM check,
preserving the `KeyError` the caller already catches) and
`heat_requirement_calculation_csv.generate_profiles_from_csv` (turns the opaque
mid-calculation `KeyError` into a clear up-front one). No version field — the header
*is* the contract (a version row would break pandas/Excel interop), as planned. Pinned
by `tests/test_csv_schemas.py` (6); example 03 still runs on the real CSV. 276 passed.
**D4 complete.**

**Inventory (the persistence footprint):**
- **Project-state JSON (app-owned, format evolves → version):** `project_settings.json`
  ✅(D2), EnergySystem results JSON ✅(D2), building combined-data JSON
  (`BuildingTab/building_tab.py::save_json`), `dialog_config.json`
  (`NetSimulationTab/net_generation_dialog.py`).
- **App-config JSON (app-owned, lower priority, regenerable):** `recent_projects.json`,
  `file_paths.json` (`MainTab/main_data_manager.py::ProjectConfigManager`).
- **Network GeoJSON (app-owned):** `net_generation/network_geojson_schema.py` — version
  belongs *inside* the GeoJSON (top-level/`properties` key), not a sidecar.
- **Domain CSV (app + user-editable):** building/Lastgang CSVs (`UTM_X`/`UTM_Y` …),
  geocoding CSV (`GeoJSONToCSVThread` fieldnames), results CSV
  (`energy_system.save_to_csv`, `pp_net_time_series_simulation.save_results_csv`). The
  **column header is the contract** — a version row would break pandas/Excel interop.
- **Interchange / ephemeral (do NOT version):** OSM GeoJSON layers (external standard),
  Leaflet HTML, plot outputs (regenerated on demand).

**Strategy:**
1. **One shared helper + registry.** D2 already duplicated the version+migrate logic
   twice (the C4 anti-pattern again). Add `utilities/schema.py` with
   `write_versioned(data, kind, version)` / `read_versioned(raw, kind, current, migrate)`
   writing a `"_meta"` block, plus a single registry listing every versioned artifact +
   its current version + migration steps. Migrate `project_settings`/`EnergySystem` onto
   it (removes the scattered `*_VERSION` constants).
2. **Separate `schema_version` from `app_version`.** Schema version drives migration;
   `app_version` (`districtheatingsim` from `pyproject`, e.g. 1.0.3) is diagnostics only.
   Both live in `"_meta"`.
3. **CSV = column-contract validation, not a version field.** Centralize required
   columns (`csv_schemas.py`: required columns per file kind + `validate(df, schema)`),
   point loaders at it, raise a clear error on missing/renamed columns (extends the
   `UTM_X/UTM_Y` checks already present).
4. **A version field is worthless without (a) a migration path and (b) a golden-file
   regression test** per artifact: a fixture of an *old* version that must still load.
   That discipline — not the field — is the real protection.

**Rollout (leverage → effort):** ~~(1) `utilities/schema.py` + registry, migrate the two
D2 artifacts onto it~~ **done**; ~~(2) building JSON + `dialog_config.json`~~ **done**;
~~(3) NetworkGeoJSON schema version + load validation~~ **done**;
~~(4) CSV column-contracts~~ **done 2026-06**. Explicitly out of scope:
ephemeral/interchange artifacts. **All four steps landed — D4 complete.**

## E. Hygiene
### E1. `.gitignore` casing (resolved 2026-06)
The build-logs ignore entry is now lowercase `build_logs/` (`.gitignore:162`), which
matches on case-sensitive Linux/CI — the earlier capital-L concern no longer applies.
(No code path actually creates a build-logs dir, so the entry is vestigial but
harmless.) The earlier `error_log.txt` flag was a non-issue — it was never tracked,
only ignored. The 52 MB Görlitz example project is large but acceptable. Nothing to do.
### E2. Naming/method-name inconsistencies
Same root cause as B4.
### E3. Cross-platform & defensive-coding hygiene (partially fixed 2026-06-17)
**Severity: post-release (Windows-first app; bites Linux/CI dev).**
- ~~Hardcoded backslashes in `gui/ProjectTab/project_tab.py` (`required_files` +
  `os.path.join(base_path, "Wärmenetz\\Wärmenetz.geojson")`)~~ — **fixed 2026-06-17**: all the
  `required_files` literals and the two `Wärmenetz\\Wärmenetz.geojson` sites now use forward
  slashes (portable on both Windows and POSIX), so the progress tracker / dimensioned-network
  check work on Linux/CI. (Pulled into v2.0.0.)
- ~~Broad `except Exception: pass` swallowers~~ **fixed 2026-06-17 (pulled into v2.0.0)**: the
  silent swallowers in `project_tab.py` (CSV-status → masked a corrupt/locked CSV as "ist
  vorhanden"; network-dimensioned read; CRS auto-suggest; CSV fast-path probe; sample-coord
  extraction) and `comparison_tab.py` (`update_kpis`, `update_charts`, variant network-KPI read)
  now `logging.warning`/`logging.debug` the exception (file/parse ones narrowed to
  `OSError`/`csv.Error`/`json.JSONDecodeError`/`ValueError`/`KeyError`; best-effort ones kept broad
  but logged at debug). `import logging` added to both files.
- **Hardcoded backslashes in `examples/` paths (CI-relevant subset fixed 2026-06-16).** A
  literal `"examples\\data\\TRY\\…"` in `examples/14_example_photovoltaics.py` failed the gating
  `test_examples_smoke.py` on Linux CI (`FileNotFoundError` — `\` is not a separator on POSIX).
  Fixed to forward slashes (the convention in 08/09/10/18_stanet). **Still backslashed (not in the
  smoke set, so not CI-gated — fix when touched):** `20_leaflet_test.py:53` (Qt, excluded),
  `benchmark_synthetic_net_generation.py:16-18,74` and `generate_synthetic_gis_data.py:95,98-100`
  (dev/benchmark scripts). Forward slashes work on Windows too — no `os.path.join` churn needed.

## F. Release readiness & distribution (2026-06-15 audit)
The mechanics of actually shipping a clean release. None of these are A–E code debt; they
gate the release itself.
### F1. Two git dependencies block PyPI distribution (decided 2026-06-16)
`pyproject.toml:27-28` pulls `pyslpheat` and `thermal-energy-storage-1d` via `@ git+https://…`.
PyPI rejects any distribution whose metadata carries a direct (`git+`) URL, so
`pip install districtheatingsim` from PyPI is impossible as-is; only the source/git-URL install
works (and silently requires `git`). **Decision (Jonas, 2026-06-16): GitHub-source /
PyInstaller-exe only — no PyPI for now** (the two deps stay unpublished). The `git+` deps stay
as-is (fine for `pip install git+…` / `pip install .` / editable). **Pinned to release tags
2026-10-01:** `pyslpheat@v0.4.2` (leap years, C43) and `thermal-energy-storage-1d@v1.1.0` (faster
storage step) — both tags point at the commits verified here (bit-identical results, G3/C43).
**2026-11-12: `thermal-energy-storage-1d@v2.1.0`** (MIT license since 2.1.0); verified against
1.1.0: temperatures, losses and energy mix bit-identical, SOC up to +1 percentage point (fix in
`get_soc()` with `WaterProperties`), `examples/18` buffer heat amounts −0.14 %.
**2026-11-16: `pyslpheat@v0.6.0`** (BDEW hourly factor fixes from 0.4.3/0.4.4: every BDEW profile
changes hour by hour, annual energy unchanged, peaks −30 … +14 % by profile type; VDI 4655
bit-identical; Görlitz recalculated: peak 1933 → 1463 kW, 23 of 68 pipes one size smaller) and
**`pandapipes==0.17.0`** (was 0.14.0; results within solver tolerance, see CHANGELOG; time series
~40 % slower, see G2). TES stays at v2.1.0 (no newer tag).
**2026-12-22: `pandapipes==0.19.0`** (was 0.17.0; Görlitz, 3 configurations: KPIs and pump results
identical, run time unchanged) and **`pyslpheat@v0.7.0`** (BDEW holidays, `GKO` Sundays, `GBA`/`GGA`
weekday factors; peaks `GBA` −14.6 %, `GGA` −10.5 %, other types ±0.4 %; HEF/HMF/VDI 4655
identical). Consequences: keep the install
docs on the GitHub/git-URL path and drop any bare `pip install districtheatingsim` PyPI hint
(F5: `index.rst:91`). Revisit only if PyPI distribution is wanted later (then publish both deps).
### F2. No console/GUI entry point (fixed 2026-06-16)
There was no `[project.scripts]`/`[project.gui-scripts]` in `pyproject.toml`; after `pip install`
there was no `districtheatingsim` command (only `python -m districtheatingsim`). The README told
users to run the in-tree `DistrictHeatingSim.py`, which doesn't exist for a pip install.
**Fixed:** added `[project.gui-scripts]` `districtheatingsim = "districtheatingsim.DistrictHeatingSim:main"`
and updated the two README run instructions to the `districtheatingsim` command (`python -m
districtheatingsim` as the equivalent). Verified: `pip install -e .` registers the
`districtheatingsim` executable (`shutil.which` resolves it); the entry-point target imports +
is callable; pyproject parses. (`gui-scripts` rather than `scripts` so the Windows launcher opens
no console window.)
### F3. Empty CHANGELOG + version bump (done 2026-06-16)
`CHANGELOG.md` `[Unreleased]` was empty despite 114 commits since `v1.0.3`. **Done:** wrote the
full release section from the git log + the "landed" notes (Added/Changed/Fixed/Refactored/
Testing), with the pandapipes 0.13→0.14 migration flagged **BREAKING**. **Bumped 1.0.3 → 2.0.0**
(major, Jonas's call — the pandapipes break + forced old-project migration) at all four sites
(`pyproject.toml`, `__init__.py`, `docs/source/conf.py` release+version, and the stale **1.0.0**
badge in `docs/source/index.rst`); the CHANGELOG header is now `[2.0.0] - 2026-06-16` with a fresh
empty `[Unreleased]`. Verified: all four sites read 2.0.0 and `districtheatingsim.__version__`
imports as `2.0.0`. (The bare `pip install districtheatingsim` in `index.rst:91` is left to F5.)
### F4. CI now gating but the run status is unconfirmed
**Severity: pre-release.** `HEAD == origin/main == b5079e7` — everything is pushed, so the
gating `ci.yml` (pytest 3.11/3.12 + `ruff check` + `ruff format --check`) triggered on the
last push. The earlier CLAUDE.md/BACKLOG note "main is ahead of origin / CI never run" is
**stale** and should be corrected. The risky step is `pip install -e .[dev]` (2 git clones +
heavy scientific stack on Ubuntu). Check the GitHub Actions result for `b5079e7`; if red, fix
before tagging. (`rasterio`/elevation extra is *not* a CI failure point — imported lazily,
not at test-collection time.)
### F5. Docs sweep (done 2026-06-16)
Prose docs (`thermal_storage.rst`, README) were already current (no KMR/STES residue — verified
by a stale-term sweep). The rot was in the **hand-maintained autodoc stubs**, which missed every
module added during the refactors. **Done** — added the missing `automodule` blocks (rather than a
blanket `sphinx-apidoc -f`, which would clobber the curated prose pages): `heat_generators.{results,
json_encoder}`, `constants` (→ `districtheatingsim.rst`), `net_simulation_pandapipes.{net_migration,
pipe_std_types,plot_data,result_validation}`, `utilities.{csv_schemas,schema}`, `osm.area_selection`,
`net_generation.elevation_utils`, and the whole `technology_dialogs/` package (`_base`/`_schemas`/
`_dispatcher`/`_simple`/`_combustion`/`_solar`/`_geothermal`/`_heat_pump`/`_storage`) alongside the
`_04_technology_dialogs` façade in the EnergySystemTab stub. Also fixed the **1.0.0 → 2.0.0** badge
(F3) and the install/run instructions in `index.rst` (bare `pip install districtheatingsim` → the
git URL; in-tree `DistrictHeatingSim.py` → the `districtheatingsim` entry point). **Verified:**
`sphinx -b html` builds (exit 0); all 12 new modules render into the HTML; the remaining build
warnings are **pre-existing** docstring-formatting issues (math notation / indentation in
`osmnx_steiner_network`, `controllers`, `thermal_storage`, the `*_error` pyqtSignal docstrings) —
*not* introduced here, logged below as a post-release cleanup.
- *POST-RELEASE:* clean the pre-existing autodoc docstring warnings (reST `|x|` substitutions read
  as undefined in `osmnx_steiner_network.create_steiner_tree` / `controllers.*.is_converged`,
  "Inline emphasis" in the `calculation_error`/`download_error` signal docstrings, "Unexpected
  indentation" in `thermal_storage.current_storage_temperatures`).
### F6. PyInstaller build + specs reviewed and reorganised (build run still pending — 2026-06-16)
**Severity: pre-release (the chosen distribution channel — see F1).** With PyPI off the table the
**PyInstaller exe is the primary user-facing artifact**, but the six build files had not been
revisited since the 2026-06 refactors. Reviewed all six; **fixed the real bugs and deduplicated**:
- **🔴 pyslpheat data was missing from the build (real bug, fixed).** `pyslpheat` ships `data/`
  (BDEW/VDI profile CSVs, TRY files) + `images/` that PyInstaller's import-following does **not**
  collect — the frozen exe's heat-demand calc would have failed at runtime. The specs now call
  `collect_data_files('pyslpheat')` + `collect_data_files('thermal_energy_storage_model')` (the
  real import name of `thermal-energy-storage-1d`). Verified: `get_datas()` pulls **30** pyslpheat
  entries incl. `bdew/hourly_coefficients.csv`, the VDI 4655 load profiles and TRY `.dat` files.
- **🔴 cp1252 console crash (C13 class, fixed).** `build.py`/`build_debug.py` printed `✓✗⚠ℹ→` →
  `UnicodeEncodeError` on a fresh Windows console. Now `build_common.configure_utf8_stdout()` +
  ASCII markers (`[OK]`/`[WARN]`/`[FAIL]`/`[INFO]`).
- **🔴 wrong exe path** in `build_debug.py` (`dist/DistrictHeatingSim.exe` → `dist/DistrictHeatingSim/…`).
- **🟠 deduplicated.** The two specs were ~95% identical and `build.py`/`build_debug.py` duplicated
  the cleanup/move helpers verbatim. New **`spec_common.py`** (shared `datas`/`hiddenimports`/excludes,
  the data collection, OS-agnostic entry path) imported by both specs; new **`build_common.py`**
  (UTF-8 setup, `run_pyinstaller`, cleanup, `move_user_data_outside`, `post_build`) used by both thin
  scripts.
- **🟠 dead code removed.** The `datas_inside/outside_internal` split in both specs partitioned
  `a.datas` then concatenated it straight back — a no-op (the real "move outside" is the post-build
  step). Replaced with `COLLECT(exe, a.binaries, a.datas, …)`. Also dropped the vestigial
  `numpy_financial` hiddenimport (its only consumers, `renovation_analysis`/`SanierungsanalysefuerGUI`,
  no longer exist) and the leftover verbose `('v',…)` EXE option from the **release** spec.
- **🟡 guide rewritten.** `PYINSTALLER_BUILD_GUIDE_EN.md` was stale (referenced a non-existent
  `requirements.txt`, "188 MB" Görlitz (actually ~55 MB), two conflicting PyInstaller-version footers,
  and a `run_debug.bat` that didn't match the actual file — the real one *runs* the built exe, it is
  not a build launcher). Rewritten to the reorganised layout.
All new/changed Python modules import clean + ruff check/format clean.

**Build run done (2026-06-17) — three runtime crashes found + fixed:**
- **numpy 2.x not fully bundled.** The frozen exe crashed at startup with
  `ModuleNotFoundError: No module named 'numpy._core._exceptions'` — PyInstaller 6.5.0 (released
  before numpy 2.0) ships a stale numpy hook that misses the `numpy._core` submodules of numpy 2.3.5.
  Fixed: `HIDDENIMPORTS += collect_submodules("numpy")` in `spec_common.py`. (A newer PyInstaller +
  pyinstaller-hooks-contrib would also fix it.)
- **thermal-energy-storage-1d editable install not bundled.** Next crash:
  `ImportError: cannot import name 'ConstantAmbientLoss' from 'thermal_energy_storage_model'
  (unknown location)`. The dep is installed **editable** (PEP 660, at `C:\Users\username\thermal-energy-
  storage-1d`); PyInstaller can't resolve its custom import finder, so it bundled only `py.typed`.
  `collect_submodules` returned the names but PyInstaller still couldn't find the source. Fixed by
  copying the whole package dir in as **data** (`get_datas()` → `(_tes_dir, "thermal_energy_storage_model")`),
  so its modules are importable from `_internal`. (pyslpheat is a normal site-packages install and was
  bundled fine — modules + its data via `collect_data_files`.)
- **UPX disabled.** Set `upx=False` in both specs — UPX wasn't installed (harmless "UPX is not
  available" log line) and UPX-packed exes frequently trip Windows Defender/AV false positives, so off
  is the right default for a distributed exe.
After these, the debug exe **starts and runs** (reaches the Qt event loop, no import errors). Verified
in the real build: `_internal/pyslpheat/data/bdew/*.csv` + VDI profiles bundled, all new domain modules
present, `_internal/thermal_energy_storage_model/{__init__,losses,…}.py` present.
**STILL PENDING — the manual GUI functional test** (Windows-only, Jonas): launch, create/load a project,
run a net + an energy-system calc end-to-end. *Note:* the debug build's verbose-import EXE option
(`('v',…)`) makes a headless/piped launch crawl — irrelevant to the no-console release build.
Backslash entry path is now OS-agnostic (`os.path.join`), though the build remains Windows-only.

### F7. Read the Docs build broken — config referenced removed requirements files (fixed 2026-06-22)
**Severity: pre-release (the public docs site `districtheatingsim.readthedocs.io` had not built in a
while).** RTD failed at `pip install … -r requirements.txt` (exit 1): the `pyproject.toml` migration
(`a67a066`) deleted both `requirements.txt` and `documentation_requirements.txt`, but `.readthedocs.yaml`
still pointed at them. **Fixed:** `.readthedocs.yaml` now installs the package with its `[docs]` extra
straight from `pyproject.toml` (`method: pip` / `path: .` / `extra_requirements: [docs]`) — single
source of truth, no standalone requirements files.
- **Full runtime install is deliberate, not mocking.** autodoc imports the real modules, and the
  codebase uses PEP 604 unions in runtime-evaluated annotations (e.g.
  `base_heat_generator.get_plot_data -> dict[str, list | np.ndarray]`, `utilities.py:140`,
  `LineString | None`). A docs-only + `autodoc_mock_imports` build was prototyped and **rejected**: it
  crashed the import of ~40 modules (the whole `heat_generators` domain core cascades off
  `base_heat_generator.py:163`) because `list | <Mock>` raises `TypeError` at function-definition time.
  Salvaging it would need `from __future__ import annotations` across the domain core, which
  `NetworkDataClass` blocks (it reads `cls.__annotations__` at runtime, lines 453/472/476).
- **Verified** in a clean venv with the full runtime: `sphinx -b html` → exit 0, **0 autodoc import
  failures**, all modules render. Residual warnings are the **pre-existing** cosmetic docstring/reST
  nits already logged under F5 POST-RELEASE, plus the deprecated `display_version` sphinx_rtd_theme
  option in `conf.py` (one line, harmless).

## G. Performance & frontend (2026-09-29 audit)
Measured on the Görlitz project (9 buildings, 68 pipes) and the test fixtures, Py 3.12 / Windows,
no numba, **without a profiler** (the first audit pass timed under `cProfile`, which inflated the
Python-heavy paths ~3× — the numbers below are the re-measured wall-clock times; profiler runs
were only used to locate hotspots). "Extrapolated" marks projections. Items are tagged
**quick win** (small, local, high effect), **medium** or **large**.

### G1. Net time series: pump controller gain + solver damping (quick win, done 2026-09-29)
The thermohydraulic time series cost **275 ms per time step** on Görlitz → a full year
extrapolates to **~40 min**. Almost all of it is pandapipes itself; our controllers are cheap.
Two parameters multiplied the number/cost of pipeflows:
- `BadPointPressureLiftController` was a P-controller with `proportional_gain=0.2`: the bad-point
  Δp follows the pump lift ~1:1, so the error shrank by only ~20 % per control iteration, and every
  iteration is a full pipeflow → **3.9 pipeflows per step**. Gain 0.6 → 1.9 per step (gain 1.0 was
  tried too but lands the Δp at the edge of the 0.2 bar tolerance band).
- `run_timeseries(..., alpha=0.5)` halved every Newton step → ~60 linear solves per pipeflow.

| Görlitz, 48 steps | ms / step | pipeflows / step | full year (extrapolated) |
|---|---|---|---|
| before (gain 0.2, alpha 0.5) | 275 | 3.92 | ~40 min |
| after (gain 0.6, alpha 1.0 + damped retry) | **74** | 1.92 | **~11 min** |

Heat generation identical (35.3388 MWh), Pumpenstrom −0.14 % (0.021649 → 0.021619 MWh), pipe
sizing unchanged (same 68 ISOPLUS types). **Done:**
- `controllers.DEFAULT_PUMP_CONTROLLER_GAIN = 0.6` is the controller default (rationale in the
  class docstring). `net_migration.migrate_loaded_net` raises pickled controllers still on the
  legacy 0.2 (`LEGACY_PUMP_CONTROLLER_GAIN`) to the new default, so **loaded projects** get the
  speed-up too; any other gain is left alone.
- `pp_net_time_series_simulation.pipeflow_with_damping_fallback` is passed to `run_timeseries` as
  its `run` function: undamped (`alpha=1`) first, damped (`alpha=0.5`) retry only on
  `PipeflowNotConverged` — per pipeflow, so a single hard time step does not slow the whole run.
- Pinned by `tests/test_net_simulation.py::TestPipeflowDampingFallback` (3: undamped only / damped
  retry / raises when both diverge) and `TestMigrateLoadedNet` (+2: legacy gain raised, custom
  gain kept). Golden master unchanged (`test_simulation_golden_master.py` green without re-pinning).

### G2. Net time series: numba + parallel chunks (done 2026-09-30, both opt-in)
- ~~numba is not installed / not declared~~ **Declared 2026-09-30 as optional extra `fast`**
  (`pip install -e .[fast]`; installed in the dev venv). pandapipes picks it up automatically.
  Measured on Görlitz (after G1): 70 → 62 ms/step (~11 %), but the first pipeflow pays **~5 s JIT
  compilation** — worth it for full-year runs (~70 s saved), not for short ones; larger nets gain
  more. **Side effect:** pandapower imports numba at import time when it is installed
  (`pandapower.auxiliary`), so with the extra the warm startup import grows by ~0.2 s (2.2 → ~2.6 s);
  without it nothing changes. **PyInstaller:** numba is bundled only if present in the build env —
  untested in the frozen app so far (kernel falls back to Python if caching/compiling fails there).
- **Done 2026-09-30 — parallel blocks (decided: opt-in, default sequential):**
  `thermohydraulic_time_series_net(nd, workers=N)` splits the range into ≥ 1-week blocks
  (`split_time_range`, `PARALLEL_MIN_BLOCK_STEPS = 168`), simulates them in `spawn` worker processes
  (fork with running Qt threads is unsafe; BLAS limited to one thread in the children to avoid
  oversubscription), merges the logged results in time order, recomputes the pump results and keeps
  the net of the last block (like a sequential run). GUI: "Parallele Prozesse" in the time-series
  dialog (1 = off, disabled for the simplified calculation); `multiprocessing.freeze_support()` in
  the entry point for the frozen exe. **Accuracy (Görlitz):** heat generation, all temperatures and
  mass flows identical to the sequential run; only the pump pressures differ in the first hours
  after each block start (the bad-point controller restarts from the initial lift instead of the
  previous hour's): 2 weeks / 2 workers → 24 h affected, ≤ 7 %; 8 weeks / 4 workers → 88 h, ≤ 10 %;
  Pumpenstrom +0.05 %. **Speed:** each worker needs a few seconds to start (imports; numba JIT if
  installed), so it pays off from a few weeks on: 2 weeks / 2 workers 22.2 → 19.9 s; 8 weeks /
  4 workers 94–149 s → 50–59 s (≈ 1.6–2.6×; timings on the dev laptop vary strongly). Pinned by
  `tests/test_net_simulation.py::TestSplitTimeRange` + `TestParallelTimeSeries` (slow, real worker
  processes, heat results equal to sequential). Runs in the
  frozen release exe (checked 2026-12-22).
- **pandapipes 0.17 (2026-11-16): time series ~40 % slower.** Görlitz, 168 h, numba on:
  17 → 24 s. Same 243 pipeflow calls and 4020 linear solves as 0.14, so the extra time is
  per-iteration overhead of the restructured solver (`pf/system_index.py` `_check_conflict` /
  `add` / `assemble` ≈ 5 s, 2.3× more fluid-property interpolations). Upstream; worth reporting to
  pandapipes if full-year runs become a bottleneck.

### G3. Solar thermal dominates the energy-system optimizer (done 2026-09-29/30; storage step via TES 1.1.0 2026-10-01)
`examples/10` (optimizer, ~160 `calculate_mix` calls) ran **28.2 s** standalone (57 s in the smoke
test, which runs it as a subprocess next to the other examples); **26.8 s** of it were
`SolarThermal.calculate_solar_thermal_with_storage` (173 ms per call).
- **Done:** day-of-year was a Python list comprehension over `datetime.fromtimestamp` → one numpy
  expression; the IAM lookup used `np.vectorize(dict.get)` → `solar_radiation._iam_lookup`
  (`searchsorted`, same exact-key semantics, always float — `np.vectorize` took the dtype from the
  first element, so a leading integer IAM value would have truncated the array).
  `calculate_solar_radiation`: **31.8 → 2.8 ms**. Caching it (the original plan) is no longer worth
  it: ~0.6 s over all optimizer calls.
- **Done:** the hourly loop formatted two time stamps with `np.datetime_as_string` every hour for
  the stagnation same-day check → `solar_thermal._same_day_as_previous` precomputes it once
  (`calculate`); `generate` compares `datetime64[D]` scalars.
- **Effect:** `calculate()` **158 → 85 ms**, per-step `generate` year 159 → 95 ms (short, repeatable
  measurements). Inside examples/10 the per-call time is **not** a reliable yardstick on this
  machine: repeated runs of the *same* code gave 100–180 ms per solar call, with the state-free
  radiation step varying in the same ratio (3.2–5.6 ms) — sustained ~30 s full load throttles the
  clock. (The example also optimizes without a seed, so its call count varies.) Results bit-identical: new `tests/test_solar_thermal.py` (the first tests for the
  solar model — radiation, `calculate` for both collector types, a stagnation scenario, `generate`)
  was captured on the old code and passes on old and new.
- **Done 2026-09-30 — loop on plain floats:** the hourly loop read/wrote ~40 numpy array elements
  per step (each read creates a numpy scalar). It now runs on local Python lists/floats with the
  expressions unchanged and writes the 18 result arrays back once — **~2× faster, bit-identical**
  (all 18 arrays compared with `np.array_equal` against the old code in 5 scenarios: both collector
  types, stagnation, varying VLT + integer RLT + start content, partial year; `** 2` stays `** 2`
  because numpy and Python both evaluate it via `pow`, while `x*x` would differ in the last bit).
  examples/10 now ~13.5 s, of which the solar loop is still ~90 %.
- **Done 2026-09-30 — optional numba kernel (decided: optional extra, not a hard dependency):** the
  loop body is now the module-level `_solar_storage_steps`, one source for both paths: plain Python
  on lists (default; **bit-identical** to the pre-G3 loop) or, if numba is installed, the same
  function `njit`-compiled on float arrays. numba is imported lazily on first use (not at startup),
  compiled with `cache=True` (falls back to no cache if the location is not writable, and to the
  Python path for the session if compilation fails); `DISTRICTHEATINGSIM_DISABLE_NUMBA=1` forces
  Python. numba does not bounds-check, so sequences shorter than the step count take the Python
  path (which raises `IndexError` as before). Result difference of the numba build: **one ulp in
  single steps** (LLVM evaluates `x ** 2` as `x * x`) — Wärmemenge and stagnation hours identical in
  all 5 comparison scenarios. Speed: steady **47 → 4.8 ms per call** (incl. ~3 ms radiation; 158 ms
  before G3), first call per process +0.3 s (loading the compiled kernel). **examples/10: 14.5 →
  2.0 s** (`calculate_mix` 79 → 8 ms). Declared as extra `fast` in `pyproject.toml`. Pinned by
  `tests/test_solar_thermal.py` (golden masters parametrised over both paths via the `kernel_path`
  fixture; kernel selection, env switch, short-input safety).
- **Not here:** the per-hour buffer loops in `chp.py` / `biomass_boiler.py` and the network storage
  spend ~70 % in `ThermalStorage1D.step` of the external `thermal-energy-storage-1d` package — like
  pyslpheat (G6), that optimisation belongs in that repo. **Done there 2026-10-01
  (`thermal-energy-storage-1d` 1.1.0), verified here:** 38 of 38 result arrays bit-identical to
  1.0.0 (storage temperatures, losses, SoC, net flow, heat amounts, WGK; 5/20/50 nodes, cylinder +
  truncated cone, constant + ground loss); a yearly `calculate_mix` with storage 2.1 → 0.6 s
  (5 nodes), 3.2 → 1.4 s (20), 5.0 → 1.8 s (50).

### G4. Energy system with network storage + optimizer (overhead: measured, not worth it; storage step 2–3× faster since TES 1.1.0)
- `calculate_mix` without storage: **2 ms** (vectorised). With the 1D `ThermalStorageAdapter`:
  **0.92 s** (8760 Python steps in `thermal-energy-storage-1d`, ~¼ of it adapter overhead; 2.3–3.4×
  faster with `thermal-energy-storage-1d` 1.1.0, bit-identical — see G3). The
  optimizer called `calculate_mix` 156× in a 1-variable test → extrapolated **~2.4 min** with storage,
  growing with every optimization variable (finite differences) and restart.
- Every objective evaluation deep-copies the whole system (`EnergySystemOptimizer.optimize` →
  `self.energy_system_copy.copy()`) and `calculate_mix` ends with `getInitialPlotData()` — neither is
  needed inside the optimizer loop. **Measured 2026-09-30 (examples/10, 167 evaluations): `copy`
  2.0 ms/call = 0.35 s total, `getInitialPlotData` 0.2 ms/call = 0.03 s — ~1 % of the 31 s run;
  `calculate_mix` itself is the other 99 %.** Not worth changing; the levers are the per-hour loops
  (G3 large) and the optimizer method below.
- ~~SLSQP stalled on a plateau and was still counted as `success`~~ **hardened 2026-09-30 (C41):**
  flat "covers nothing" results are retried from the configured values, iteration-limited runs
  compete. Decided to keep SLSQP (no method switch) — a derivative-free/global method remains an
  option; restarts are embarrassingly parallel.

### G5. Net generation: O(n²) MST + full street scans (done 2026-09-29/30)
- **Done:** `generate_mst` built the complete graph with nested `iterrows` + a shapely distance per
  pair into networkx (`minimal_spanning_tree.py`) → `scipy.spatial.distance.pdist` +
  `scipy.sparse.csgraph.minimum_spanning_tree`: **300 points 3.9 s → 16 ms, 1000 points ~45 s
  (extrapolated) → 154 ms**. It is also called again inside `adjust_segments_to_roads`. scipy reads
  (near-)zero distances as "no edge", so coincident points are merged first and re-attached with
  zero-length edges (exactly what the complete-graph MST did). Where several trees have exactly
  the same length the pick is unspecified — it already was: the input comes from a `set` of
  points whose order changes per process. Pinned by `tests/test_net_generation.py::TestGenerateMst`
  (same edge set as the networkx reference on 60 random points, coincident points, Z kept, <2
  points). Real generation (`examples/data`, MST + Advanced MST) produces identical networks
  (1071.708 m / 18 lines and 1095.517 m / 29 lines) before and after.
- **Done 2026-09-30:** `adjust_segments_to_roads` computed the distance to *every* street per
  segment per iteration (`street_layer.distance(pt).idxmin()`, twice per adjusted segment, up to 50
  iterations), and `find_nearest_line` (building → street connections) looped over every street in
  Python. Both now use `net_generation/nearest.py::nearest_position` — the layer's cached spatial
  index (`sindex.nearest(..., return_all=True)`, lowest position on ties = the old first-wins rule).
  Görlitz streets (1277) + random buildings: **500 buildings 5.5 s → 0.38 s** (connections 2.81 →
  0.03 s, road alignment 2.70 → 0.35 s; 150: 2.6 → 0.24 s), results identical (same line count +
  total length at 50/150/500; `examples/data` MST/Advanced MST unchanged). Pinned by
  `tests/test_net_generation.py::TestNearestPosition` (matches a full scan on 100 random queries,
  tie → first, empty layer). The remaining cost is `simplify_network`'s O(P²) point merge (0.19 s at
  500 buildings) — not worth touching yet.

### G6. Heat demand: slow profile generation, runs on the UI thread (done 2026-09-30)
- ~**24 ms per building** (180 buildings = 4.3 s; extrapolated ~12 s for 500). Cause is in
  `pyslpheat` (own package, **separate repo**): the TRY file and coefficient tables are re-read per
  building (360× `read_csv` for 180 buildings; ~40 % of the profile), and `get_weekday_factor`
  iterates rows with `.iloc` (~35 %). **Done in pyslpheat 0.4.1** (commit 8dcfb51, separate agent;
  installed here 2026-09-30): profiles **bit-identical** to the previous version (2751480) for 45 BDEW
  + 45 VDI 4655 buildings in 2023 and 2025; **BDEW 25.7 → 2.7 ms, VDI 4655 101.4 → 4.3 ms per
  building**. `pyproject.toml` still points at the unpinned git URL (installs take the latest commit).
- **Done:** `BuildingPresenter.calculate_heat_demand` ran the profiles, the formatting and the (large)
  JSON write synchronously on the UI thread → the window froze. New
  `gui/BuildingTab/heat_demand_thread.py`: `compute_and_save_heat_demand` (profiles → formatted
  results → combined data → JSON, no widget access; a failed write keeps the results and reports
  `save_error`, as before) + `HeatDemandThread`. The presenter starts the worker, disables the menu
  entry while it runs ("Gebäudelastgänge werden berechnet …"), refuses a second start, applies the
  results on the UI thread — and **discards** them if the project changed meanwhile (they were
  already written to the old project's folder). `BuildingTab.stop_threads` joins it on close.
  `combine_data_with_results` no longer resets the caller's index in place (the B2 side effect).
  `BuildingModel.calculate_heat_demand` / `save_json` keep their API and delegate. Pinned by
  `tests/test_heat_demand_thread.py` (7: job + JSON + untouched input, failed write, thread
  done/error signals, presenter applies results, project change discards them, double start refused).

### G7. Data storage: JSON bloat + pickled net (done 2026-09-30)
- `Gebäude Lastgang.json` was **15.8 MB for 9 buildings** (written with `indent=4`; `zeitschritte` and
  `außentemperatur` repeated per building); extrapolated ~900 MB at 500 buildings. **Done
  2026-09-30:** new generic format `utilities/array_store.py` — every long, type-homogeneous list /
  1-D numpy array becomes a (zstd-compressed) Parquet row, identical arrays are stored once, the
  rest stays as a small JSON skeleton in the Parquet metadata. `load` returns **exactly** what
  `json.load` returned (element types int/float/bool/str, NaN/inf, key conversion; objects go
  through the JSON encoder's `default` like `json.dump(cls=…)`) — verified on the real Görlitz files
  (identical) and by `tests/test_array_store.py` (22 cases compared via `json.dumps`). Görlitz:
  Lastgang **15.8 → 1.88 MB** (load 107 → 44 ms), Ergebnisse 20.8 → 1.80 MB, Ergebnisse_Gaskessel
  4.9 → 0.36 MB. The building profiles file is now `Lastgang/Gebäude Lastgang.parquet`
  (`heat_requirement/building_profiles_io.py`): written by the heat demand worker and "speichern"
  (a chosen `.json` still writes JSON), read by the building tab, the network initialisation, the
  network dialog and the auto-load — format detected from the content; the default path takes the
  newer of Parquet / legacy JSON; loading a legacy JSON makes later saves go to the `.parquet` next to
  it; the progress tracker accepts either. The committed Görlitz sample stays JSON (exercises the
  legacy path; golden master unchanged). Pinned by `tests/test_building_profiles_io.py` (Görlitz
  round trip identical + < 20 % size, JSON export, content detection, newer-file rule),
  `tests/test_heat_demand_thread.py` (worker writes Parquet; legacy JSON load → Parquet target) and
  `test_simulation_golden_master.py::test_net_initialisation_reads_parquet_profiles_identically`
  (slow).
- **Done 2026-09-30 — energy-system results:** `Ergebnisse.parquet` / `Ergebnisse_<name>.parquet`
  (`EnergySystem.save_to_file` / `load_from_file`, format detected from the content; `save_to_json` /
  `load_from_json` unchanged for scripts). The naming *and* the discovery now live only in
  `gui/EnergySystemTab/config_naming.py` (`discover_configs`, `config_file`, `config_files`) —
  previously the EnergySystem tab and the comparison tab each scanned for `*.json` themselves. Both
  formats are recognised; a config present in both is listed once with the newer file; deleting a
  config removes both files (a leftover JSON would bring it back). The comparison tab and the
  progress tracker read either format. Görlitz `Ergebnisse.json` 20.8 MB → 1.8 MB, identical
  `to_dict()` after JSON → Parquet → load. Pinned by `tests/test_config_naming.py` (naming both
  ways, other files ignored, newer-file rule, delete-both) and
  `tests/test_energy_system.py::TestEnergySystemFileFormat` + `test_goerlitz_results_survive_json_to_parquet`.
  *No GUI test constructs the EnergySystem main tab* — its config combo / new / save-as / delete
  flow is covered only through the `config_naming` functions → check by hand once in the app.
- ~~The pandapipes net is persisted with `pp.to_pickle`~~ **Done 2026-09-30:** saved as pandapipes
  JSON (`Wärmenetz/Ergebnisse Netzinitialisierung.json`, new `file_paths.json` key `pp_net_file_path`)
  via `net_simulation_pandapipes/net_io.py`; `load_net` still reads the legacy `.p` of older projects
  and, if both exist, takes the **newer** file (an older app version may re-save the pickle).
  Verified on Görlitz: all 29 controllers incl. the project's own classes round-trip, the file is
  225 kB instead of 508 kB, and a 12-step time series on the reloaded net matches the pickle run to
  rounding noise (≤ 3e-13 K, ≤ 5e-15 bar — pandas' JSON writer keeps ~15 significant digits; pipe
  lengths differ ≤ 5e-16 km, geodata coordinate tuples come back as lists, values identical).
  pandapower's JSON reader still imports the modules/classes named in the file (no `__init__`,
  no pickle-style arbitrary code) — much less exposed than unpickling, not a sandbox. The progress
  tracker accepts either file (`required_files` entries may now be lists of alternatives).
  Pinned by `tests/test_net_simulation.py::TestNetIo` (newer file wins both ways, legacy-only,
  missing) + `TestNetJsonRoundTrip` (slow: controllers survive, reloaded net re-solves identically)
  and `tests/test_project_progress.py::TestAlternativeRequiredFiles`.

### G8. Startup: eager imports + eager tabs (done 2026-09-30)
- Importing `main_view` took **4.5 s warm / 15 s on the first run** (re-measured 3.97 s warm before
  the fix): all tabs are imported eagerly and with them CoolProp 0.85 s (only for the Aqvaheat heat
  pump), osmnx 0.66 s (+ scikit-learn, rasterio), pandapipes/pandapower ~0.8 s.
- **Done:** CoolProp is imported inside `AqvaHeat.calculate` (the only user); the osmnx re-exports
  of `net_generation/__init__.py` resolve lazily via PEP 562 `__getattr__` (importing *any*
  `net_generation` submodule — e.g. the GeoJSON schema — ran that `__init__`); `NetGenerationThread`
  imports `osmnx_steiner_network` only in its OSMnx branch. **Warm import 3.97 → ~2.2 s.** Pinned
  by `tests/test_startup_imports.py` (subprocess: `main_view` must not load CoolProp/osmnx — fails
  on the old code; the lazy re-export still resolves).
- **Not done — seaborn:** it looked avoidable (the comparison tab only calls
  `sns.set_style("whitegrid")`), but **pandapower imports seaborn itself**
  (`pandapower.create` → `plotting` → `get_colors`), so it stays on the path as long as pandapower
  does. The comparison-tab change was reverted.
- **Done 2026-09-30 — lazy main interface:** `initUI` builds only the welcome screen; the main
  interface (menu, six tabs incl. two `QWebEngineView`s, logo) is built — and the tab modules are
  imported (inside `initTabs`) — by `show_main_interface` on first use (`_ensure_main_interface`,
  wait cursor, theme toggle + folder label synced). It is still built completely *before* a project
  is opened, so the tabs see the same folder-change sequence as before; `closeEvent` copes with
  tabs that were never built. QtWebEngineWidgets is now imported explicitly in the entry point
  before the `QApplication` (Qt requires that; the tab imports used to do it implicitly). The COP
  dialog (built at startup because its file path is needed) creates its matplotlib Kennfeld canvas
  on first show instead of at construction (758 → 2 ms). **Startup to the welcome screen 3.7 s →
  0.5 s** with none of pandapipes/pandapower/geopandas/matplotlib/pyarrow/scipy loaded; the first
  switch to the main interface then takes ~2.7 s once (imports + tabs). Pinned by
  `tests/test_startup_imports.py::test_welcome_screen_builds_no_tabs_and_loads_no_heavy_packages`
  (subprocess: welcome window built headless, no tabs, no heavy packages, closes cleanly — the
  first test that constructs the main window at all). *Possible follow-up:* pre-import the heavy
  packages in a background thread while the welcome screen is shown, to hide most of the 2.7 s.

### G9. Leaflet map: unused/unpinned CDN libraries (done 2026-09-29/30)
- **Done:** three.js r170 was loaded on every map start but used nowhere (no `THREE` reference in
  the JS or in any Python-injected script) → removed from `map.html`.
- **Done:** Leaflet-Geoman was loaded from `@latest` (CSS + JS) with no SRI hash → pinned to
  **2.20.2** (what `@latest` resolved to on 2026-09-29, so behaviour is unchanged; peer dep
  Leaflet ^1.2.0) with `sha384` SRI + `crossorigin` (unpkg sends `Access-Control-Allow-Origin: *`,
  needed because the page is loaded via `file://`). **Verified** by rendering `map.html` headless in
  Edge: the map container and all Geoman toolbar buttons are in the DOM (the script passed the SRI
  check and `main.js` ran `map.pm.addControls`). No automated seam (QWebEngineView) — re-check by
  hand in the app when bumping the version (compute the new hashes from the pinned URLs).
- **Done 2026-09-30 — vendored:** all libraries came from CDNs → **no map at all without internet**
  (verified: offline the page failed with `L is not defined`, no editor). Leaflet 1.9.4, proj4js
  2.12.1 and Leaflet-Geoman 2.20.2 now live in `leaflet/vendor/` (byte-identical to the CDN files —
  same SRI hashes — plus their licenses; sources/update steps in `leaflet/vendor/README.md`); the
  PyInstaller specs and `package-data` already ship the whole `leaflet/` folder. Dropped two unused
  includes: **proj4leaflet** (no `L.Proj` anywhere) and **Leaflet.draw** (only a `typeof`-guarded
  fallback in `main.js` for when Geoman is missing — now dead code, left in place). **Verified**
  headless in Edge: online the rendered map DOM equals the CDN version (only difference: Leaflet's
  internal stamp counter in the base-layer radio names) with all Geoman tools; **offline** the whole
  map UI + editor loads (only the base-map tiles are missing). Only remaining console error in both:
  `qt is not defined` (expected outside QtWebEngine).

### G10. Hygiene (done 2026-09-30)
- ~~221 `print` calls vs 49 `logging` calls in `src`; lost in the no-console exe, some in hot paths
  (whole arrays per producer in the time-series setup).~~ **Done 2026-09-30:** every module logs
  through `logging.getLogger(__name__)`; the two import-time `logging.basicConfig` calls in library
  modules (`energy_system.py`, `net_simulation_pandapipes/utilities.py`) and all root-logger calls
  are gone. `utilities/logging_setup.configure_logging()` is called once by the entry point:
  package loggers at INFO (`DISTRICTHEATINGSIM_LOG_LEVEL` overrides), root at WARNING (third-party
  warnings only), Python warnings captured, console (when there is one) + rotating file
  `%LOCALAPPDATA%\DistrictHeatingSim\logs\districtheatingsim.log` (2 MB × 4,
  `DISTRICTHEATINGSIM_LOG_DIR` overrides; console only if the folder is not writable). Per-step /
  per-pipe / per-building chatter and whole arrays went to DEBUG (arrays summarised as maxima),
  progress summaries to INFO, data problems to WARNING, swallowed exceptions to ERROR with
  traceback. The global exception handler and startup failures now log with traceback, so
  crashes of the no-console exe leave a trace. The controllers' `debug=True` flag logs at INFO.
  Pinned by `tests/test_logging_setup.py` incl. an AST guard: no `print`, `logging.basicConfig`
  or root-logger call in the package (the entry point's console prompts excepted). Worker
  processes of the parallel time series (G2) do not configure logging (their warnings go to
  stderr via Python's last-resort handler). Also fixed an invalid `\*` escape in an
  `advanced_plots.py` docstring (SyntaxWarning on Python 3.12). Found on the way: C44.
- ~~`MinimumSupplyTemperatureController`s are created even when the minimum supply temperature is
  disabled~~ **Correction 2026-09-30:** not in the app — the GUI passes `None` when the option is
  off, and then no controllers are created. The 5 °C controllers only appeared in the audit's
  benchmark (the golden-master setup passes `0.0` + ΔT). With the option *on*, each controller's
  `all(net.heat_consumer["qext_w"] == 0)` is O(N) per call: measured 15 → 9 ms per control
  iteration at 500 buildings with a vectorised check — negligible next to a pipeflow. Left as is.
- ~~The network plot polls for clicks every 200 ms via `runJavaScript` (`network_plot_widget.py`)~~
  **Done 2026-09-30:** the page's `plotly_click` handler calls `pipeBridge.pipeClicked(index)` over
  a `QWebChannel` (`PipeClickBridge` → `pipe_selected`); the timer (5 renderer round trips per
  second for as long as the widget existed, also with the tab hidden) is gone. `qwebchannel.js`
  (the Leaflet map's copy) is inlined into the plot HTML like plotly.js; the page patch touches
  only the first `</head>` and the last `</body>`. Side fix: clicking the same pipe again selects
  it again (the poller swallowed repeats of the last pipe). Verified end-to-end on the real
  Windows platform with the Görlitz net (clicks incl. a repeat, and after an in-place
  `Plotly.react` recolour, arrive in Python); headless tests (`tests/test_network_plot_click.py`)
  pin the page patch and the bridge — the web view itself still has no headless seam.
- ~~`GeoDataFrame.unary_union` is deprecated~~ **done 2026-09-30:** `osm/area_selection.py` uses
  `union_all()` (`tests/test_area_selection.py` passes with `-W error::DeprecationWarning`).

### G11. Minimum supply temperature: slow, and aborts when the minimum cannot be met (fixed 2026-11-16)
Found with C47. `MinimumSupplyTemperatureController` raised a station's return temperature by
`temperature_adjustment_step` = 1 K per control iteration, each one a full bidirectional pipeflow.
Where the supply at the station rises by only ~0.15 K per K of return raise (sliding supply 70 °C,
station minimum 65 °C), weak stations needed up to 55 iterations per hour; pandapower stops the
control loop at 30 (C47 raised that to 120). And `is_converged` returned `False` as long as the
minimum was not met, before its own `max_iterations` check: a minimum that cannot be met drove the
return up to the supply temperature until the pipeflow diverged. That is the "pipeflow error" of
sliding supply + station minimum 65 + 5 °C + fixed return 45 °C (Görlitz hours 2900–2972, pandapipes
0.14 and 0.17): the supply slides down to 70 °C, the stations demanded 70 °C, returns reached
69–70 °C, pump lift 9.3 bar, divergence. **Fixed:**
- Step: first the supply deficit, then a secant step (deficit / supply rise per K of the previous
  raise of this hour, clamped to 0.05–0.9), at least 1 K. Deficits up to 1 K keep the old 1 K steps.
- The return stays `min_temperature_spread` = 3 K below the station's supply
  (`DEFAULT_MIN_TEMPERATURE_SPREAD`); with a known response the controller aims at the return where
  the rising supply and that limit meet (that aim can land up to ~1 K closer). At the limit, or after
  `max_iterations`, the hour counts as not met and the controller converges. The 1 K controller met
  minima with spreads down to 0.3 K (a station working like a bypass, huge mass flows); the pipeflow
  diverged below ~1 K. Görlitz, sliding, minimum 60 °C, 72 July hours, minimum missed: 5 K → 28 h
  by ≤ 1.4 K, 2 K → none, 3 K (chosen) → 12 h by ≤ 0.5 K.
- `thermohydraulic_time_series_net` logs a warning with the hours, stations and largest deficit
  where the minimum was missed (`unmet_minimum_supply_temperature`), once for the whole run (the
  parallel workers now call `_sequential_thermohydraulic_time_series`).
- `initialize_geojson` checks return and minimum supply temperature of the stations against the
  *lowest* generator supply (sliding: its minimum, was: always the maximum), with German messages
  that name the values. The configuration above is rejected there now.
- `pipeflow_with_damping_fallback`: the undamped attempt gets `UNDAMPED_MAX_ITER` = 40 Newton
  iterations (converging ones need ≤ 25 on Görlitz; after large return raises most undamped attempts
  failed only after all 100, the damped retry then needed ≤ 28). If the damped retry fails too, the
  undamped one gets the full 100 as before.

Görlitz, minimum supply 60 °C (+ 5 K), 72 h (old = commit `ac248e1`; its runs partly shared the
machine with a second run, so its times are rough):

| Scenario | old | new | results new vs old |
|---|---|---|---|
| static 85 °C, static return, January / July | 3.3 / 20.8 s | 4.0 / 16.7 s | identical |
| sliding, static return, July | 2351 s | 28 s | missed in 12 h by ≤ 0.5 K; generation −0.006 %, pump energy −0.07 %, ≤ 0.9 K |
| sliding, static return, transition (h 2900) | 9.5 s | 8.4 s | identical within 0.02 K |
| building temperatures, static, July | 601 s | 42 s | differ by C50 (returns ≥ 25 °C) |
| building temperatures, sliding, July | 2130 s | 50 s | C50; minimum missed in 25 h by ≤ 1.6 K |
| sliding, station minimum 70 °C = generator minimum | aborts after 6 s | rejected at initialisation | |
| sliding, station minimum 69 °C, transition / July | 234 / 491 s, met with spreads down to 0.3 K | 47 / 74 s | missed in 51 / 60 h by ≤ 3.6 K; pump energy −63 / −72 %, generation −0.13 / −0.21 % |

Control iterations per July hour (building temperatures, static): ≤ 11 instead of ≤ 55. Tests:
`TestMinimumSupplyTemperatureControllerSteps` (single station: a 14 K deficit in ≤ 15 iterations,
the 1 K controller exceeded 30 already in the initial `run_control`; small deficits unchanged;
unreachable minima accepted at 3 K and reported), `TestUnmetMinimumSupplyTemperature`,
`TestPipeflowDampingFallback` (5), `test_infeasible_temperatures_are_rejected_at_initialisation`.

### G12. Golden master ran with a 0 °C house-station return; minimum load checked against pandapipes 0.18 (fixed 2026-11-17)
Found while checking whether pandapipes 0.18 (#867, "fix when flow is close to zero") makes the 2 %
minimum load per house station (`MIN_LOAD_SHARE`, UT-K8) unnecessary. It does not.
- 0.18 only changes the hydraulic Jacobian: a branch at standstill (|Re| ≤ 1e-8) gets the laminar
  slope (Hagen-Poiseuille) instead of none, which left parallel stagnant pipes singular; the friction
  derivative is now taken with respect to Re. The residuals are unchanged. Görlitz (a tree, no
  meshes): 0.17 and 0.18 agree to 4e-16 bar with the same pipeflow calls and Newton iterations, also
  in the runs that abort; the golden-master and net-simulation tests pass under 0.18.
- The minimum load is still needed. Görlitz, summer hours 2700–6300 in six 600-h blocks, 0.18:

  | Configuration | 2 % minimum load | 0 % |
  |---|---|---|
  | return RLT_max + dT_RL (as in the GUI) | 6/6 run | 3/6 abort |
  | building temperatures, station minimum 60 °C | 6/6 run | 2/6 abort |

  Every abort is an hour in which one station has a tiny non-zero load (58–242 W): the damped and
  the undamped pipeflow both fail after 100 iterations. Exactly 0 W is fine, pandapipes sets a
  `qext_w`/`treturn_k` heat consumer with `qext_w` = 0 (or return ≥ supply) to zero mass flow. The
  ill-conditioned case is mdot = qext / (cp · (T_supply − T_return)) at a tiny load, in the thermal
  heat-consumer model that #867 does not touch. Cost of the 2 %: +0.05 % annual demand (Görlitz),
  +0.1–0.6 % generation per summer block. Smaller shares were not tested with the GUI return.
- The golden-master helper `_make_nd` passed `fixed_return_temperature_heat_consumer=0.0` and
  `min_supply_temperature_building=0.0` (flags unchecked); the dialog passes `None` for an unchecked
  option, and `initialize_geojson` only tests `is None`. So the golden master ran with a fixed 0 °C
  return (ΔT 85 K instead of 25 K, under a third of the mass flow) and a 5 °C minimum supply
  (0 + dT_RL) with a controller per station (29 controllers instead of 20). A station's supply never
  falls to a 0 °C return, so the low-load case above was not covered: there, 0 % minimum load ran
  through all six blocks. **Fixed:** the helper passes `None` and derives the `*_checked` flags from
  the values. Re-pinned: design mass flow 6.0 → 20.5 kg/s, larger pipes (up to DN125, still 68
  ISOPLUS `_2x`), generation 5.9204 → 6.0436 MWh (+2.1 %), pumpstrom 0.0023542 → 0.0075248 MWh
  (×3.2); topology and demand KPIs unchanged. The test with building temperatures and a minimum
  supply (`test_time_series_with_building_temperatures_and_minimum_supply_temperature`) now
  initialises with the building returns as well and passes unchanged.

---

## H. User test 2026-10-08 (`ANWENDERTEST_2026-10-08.md`)
First-time-user run of the real GUI (headless, scripted) with four projects: Görlitz example,
Zittau (address CSV), Ostritz (OSM buildings), Freiburg (Excel export, UTM 32). Full findings
(German) with code locations in `ANWENDERTEST_2026-10-08.md`; the scenario scripts that
reproduce them are in `tests/e2e/` (`CHECK <id>` / `WORKAROUND <id>` markers in `events.log`).
IDs below are the report's IDs with a `UT-` prefix.

**Stage 1 – correctness (done 2026-10-09, branch `fix/anwendertest-stufe1`):**
- UT-K1 — pipe heat losses 2–4× too high: the diameter sizing never updates `outer_diameter_mm`.
  **Fixed 2026-10-08:** `pipe_std_types.apply_pipe_std_type` takes over every type-dependent column
  (std_type, inner/outer diameter, u, k) and is used by `init_diameter_types`,
  `optimize_diameter_types` and the GUI pipe table; `migrate_loaded_net` resets stale outer
  diameters of saved nets (`sync_outer_diameters_with_std_types`). Zittau design state: pipe losses
  126.2 → 52.7 kW, 0 of 146 pipes stale; Görlitz golden master re-pinned (generation −2.0 %,
  pump power −4.7 %). Tests: `TestApplyPipeStdType`, `TestMigrateLoadedNet`,
  `TestNetworkInitialization::test_*_lose_the_catalogue_heat`.
- UT-K7 — *found while fixing UT-K1:* the simplified time series took the peak of the summed load
  profile as the design consumer load, but the design pipeflow is solved with every building at its
  own peak; the non-simultaneity was booked as a permanent network loss (Zittau 148 kW instead of
  ~50 kW). **Fixed 2026-10-08:** `design_consumer_load_kW` reads the solved consumer load of the net.
  Zittau yearly losses 49.3 % → 39.4 % (UT-K1) → 18.1 % (UT-K7). Tests: `TestSimplifiedTimeSeries`.
  (Side note: pandapipes' own `res_circ_pump_*.qext_w` uses cp(T)·T with absolute temperatures and
  is 3–5 % too high at 40–85 °C; the app computes m·cp·ΔT itself, so it is not affected.)
- UT-K8 — *found while checking UT-K7:* the minimum load (2 %) used the peak of the *largest* house
  station as reference for every station, in both `initialize_geojson` and
  `time_series_preprocessing` (copy-pasted); the electricity minimum compared the already clamped
  heat and never applied. Zittau: a single-family house +49 %, the quarter +4 %; Görlitz +7 %.
  **Fixed 2026-10-08:** one `utilities.apply_minimum_load` (2 % of each station's own peak, mask from
  the unclamped heat) used by both. Golden master re-pinned (demand 4443.6 → 4155.1 MWh/a) and a new
  invariant pins the network demand to the building profiles (±0.1 %). Projects keep their stored
  (inflated) station profiles until the net is initialised again. Tests: `TestMinimumLoad`,
  `test_network_demand_matches_the_building_profiles`.
- UT-K2 — CRS outside UTM 33: default 25833 without a hint, CRS change does not reproject,
  producer geocoding and OSMnx export ignore the project CRS.
  **Fixed 2026-10-09:** `ProjectPresenter.change_project_crs` asks and converts the building CSV
  (`crs_utils.reproject_building_csv`, other columns kept as text) for the combo, "Vorschlagen" and
  after geocoding; geocoded coordinates outside the CRS's area of use (pyproj, ±1°) trigger the
  suggestion (`outside_crs_area`, `suggest_crs_for_coordinates`). Producer geocoding uses the project
  CRS; the OSMnx export is labelled with it (`export_unified_network`, and it now raises instead of
  swallowing export errors, cf. C44). The project tab now also reports addresses that were not found
  (`format_geocoding_summary`, shared with the map tab; part of UT-H6). Verified with the Freiburg
  scenario: producer (412551 / 5314169), OSMnx network at 7.82° E. Tests: `tests/test_crs_handling.py`.
  Open: streets/network files of a project keep their CRS on a switch (the dialog says so).
- UT-K3 — "CSV importieren" fast path does not copy into the project; geocoding then writes into
  the user's source file. **Fixed 2026-10-09:** both import paths write the project's
  `Quartier IST.csv` (`;`, UTF-8 BOM, values as text) via `_store_imported_buildings`, asking before
  existing buildings are replaced; choosing the project file itself just loads it. The building CSV
  path is normalised (no more `…\Variante 1\..\…` in messages). Tests: `tests/test_project_tab_import.py`.
- UT-K4 — saving while a net thread runs stores an intermediate net that never converges again.
  **Fixed 2026-10-09:** every calculating tab has `is_busy()`; `save_all_project_results` (also behind
  "Speichern und schließen" and project/variant switches) lists the running calculations and saves
  nothing; `saveNet`, the GeoJSON export and the energy-system save refuse on their own too. Verified in
  `scenario_robustness.py save_while_calculating`. Tests: `tests/test_save_while_busy.py`. (Closing with
  "Ohne Speichern" during a run still waits for the worker — UT-H1.)
- UT-K6 — recent-projects file in the package folder; read-only install → projects open silently
  not at all; example project opened (and overwritten) in the package folder. **Fixed 2026-10-09:**
  the list lives in `path_utils.user_settings_dir()` (`%APPDATA%/DistrictHeatingSim`,
  `$DHS_SETTINGS_DIR` for tests; a list in the package folder is taken over once); reading/writing it
  can no longer fail an open; the welcome screen reports open/create errors instead of `except: pass`;
  the bundled example opens as `~/Documents/DistrictHeatingSim/Görlitz (Beispiel)`
  (`project_structure.working_copy_of_example`). Verified in `scenario_p0_example.py
  open_bundled_example` and `scenario_robustness.py read_only_recent_list`. Tests:
  `tests/test_user_settings.py`.
- UT-H2 — default basemap CARTO returns "API KEY REQUIRED" tiles. **Fixed 2026-10-09:** basemaps
  OpenStreetMap (default), OpenStreetMap Deutschland (FOSSGIS) and OpenTopoMap, all without a key;
  after repeated tile errors the map switches to the next one; the web view identifies the app in its
  User-Agent (OSM tile usage policy). Plotly's `carto-positron` (vector tiles) still works and stays.
- UT-H7 — project-tab CSV round trip prepends a BOM per save. **Fixed 2026-10-09:** `ProjectModel.load_csv`
  and `geocoding.process_data` read with `utf-8-sig` and strip accumulated BOMs from the first header.
  Tests: `TestBomRoundTrip`.
- UT-M3 — map: network layers loaded once per folder-change signal (3×), `fitBounds` ends on the
  single producer point. **Fixed 2026-10-09:** `_reload_map_then` keeps one pending callback and runs it
  on the first successful load (aborted loads keep it pending); imports fit the map to all layers
  (`fitMapToAllLayers`, maxZoom 18); the per-feature console log on import is gone. Görlitz example:
  9 → 3 layer entries, the whole network in view. Tests: `tests/test_map_reload.py`. (Old layers on
  re-generation: still open, cf. report M3.)

**Stage 2 – the most frequent breaks on first contact (branch `fix/anwendertest-stufe2`):**
- UT-H8 — a double click on any non-variant folder in the project tree made it the project folder
  (TRY/COP reset, CRS default, sub-folder in "Zuletzt geöffnet"); a variant switched without asking
  to save and without loading its results. **Fixed 2026-10-09:** only another variant folder of the
  open project reacts; the tree emits `ProjectTabView.variantRequested` and the main window switches
  through the same path as "Variante öffnen" (`_confirm_leaving_variant`, then results). Other folders
  just expand. Verified in `scenario_robustness.py tree_double_click`. Tests: `tests/test_project_tree.py`.
- UT-H5 — real tables: an Excel export (Windows-1252) broke the import with a UnicodeDecodeError;
  decimal commas passed the import and broke the heat demand; street + house number could not be
  combined; "Nutzung"/"Anteil WW" were not recognised; empty cells became the text "nan"; the WW
  share had no default. **Fixed 2026-10-09:** `csv_import_dialog.read_source_table` (UTF-8, else
  cp1252; empty cells stay empty) feeds both import paths; `prepare_buildings` turns decimal commas
  (and German thousands dots in kWh/kW) into dot decimals; `validate_buildings` lists what the heat
  demand would reject (line + field: missing/non-numeric numbers, WW share outside 0–1, unknown or
  mixed building types) and the user decides before anything is saved. The mapping dialog has a
  "+ Spalte" column (house number appended to the street automatically), more aliases, WW default
  0.2, and short source names ("Typ") no longer match by substring. Verified with the Freiburg Excel
  export in `scenario_p3_freiburg.py import_excel geocode_default_crs` (12/12 geocoded with house
  numbers, heat demand computed). Tests: `tests/test_csv_import_dialog.py`, `TestImportExcelTables`.
- UT-H3 — Overpass/Nominatim without an error strategy: one Overpass endpoint, no retry, raw
  tracebacks; geopy's `RateLimiter` swallowed Nominatim failures, so a blocked or unreachable
  Nominatim looked like "address not found". **Fixed 2026-10-09:** `utilities/web_services.py` —
  `call_with_retries` asks every server per round (`OVERPASS_SERVERS`: overpass-api.de, then the
  public instance overpass.private.coffee) and pauses 15 s / 45 s between three rounds;
  `is_transient` separates busy/unreachable servers from bad queries and empty areas; a final
  failure is a `ServiceUnavailableError` with a German message, shown without traceback by the
  download, net-generation and geocoding threads and the producer geocoding. Used by the building
  download (overpy), the street download and the OSMnx net generation (`osmnx_with_retries`, which
  points OSMnx at the next server per attempt). Nominatim: `swallow_exceptions=False`; geocoding stops
  with the message and leaves the CSV unchanged. Verified with `scenario_robustness.py
  osm_server_down` (unreachable server simulated) and against the real servers on 2026-10-09, when
  overpass-api.de answered 504 "Server load too high" to every query and private.coffee 500: three
  rounds, then the message after ~90 s. Tests: `tests/test_web_services.py`.
  Open: a local response cache for the building query (OSMnx caches already).
- UT-H1 — the detailed time series was the default (1.5–3 h for a year, 15 buildings), showed an
  endless busy bar, could not be cancelled, and closing the app during a run froze it (`stop()`
  requested an interruption `run()` never checked). **Fixed 2026-10-09:** the dialog defaults to the
  simplified run (worker count stays 1 for the detailed one, G2 keeps parallel opt-in);
  `thermohydraulic_time_series_net(progress=…)` reports every step through pandapower's
  `progress_function` hook and stops between two steps on `TimeSeriesCancelled` — in parallel runs
  through a manager queue, cancelling terminates the pool (`multiprocessing.Pool` instead of
  `ProcessPoolExecutor`). `NetCalculationThread` runs on a deep copy (a cancelled or failed run leaves
  the tab's net untouched), emits `progress`/`calculation_cancelled`, and `stop()` cancels. The tab
  shows "Zeitschritt n von N – noch ca. X min" and an "Abbrechen" button. Verified with
  `scenario_robustness.py cancel_time_series` (Zittau: cancel in 1.5 s, 32 controllers before and
  after). Tests: `tests/test_time_series_progress.py`.
  Open from the report: calibrating the simplified method against the detailed one (summer losses).
- UT-K5 — OSM → building CSV: unthrottled reverse geocoding (Nominatim 429), every failure fell back
  to the dialog's address of the first building (212 of 239 at "Spanntigstraße 5"), OSM `addr:*`
  ignored, every building 30 MWh/a and HMF (church and garages too), result outside the project,
  GeoJSON read without encoding. **Fixed 2026-10-09:** `geocoding/building_csv.py` skips outbuildings
  (`OUTBUILDING_TAGS`: garage, shed, roof, …) and small buildings without address
  (`min_footprint_m2`, dialog default 30 m²); takes the address from `addr:street`/`addr:housenumber`
  and reverse-geocodes only the rest through geopy's `RateLimiter` (1 request/s, errors not swallowed;
  a failed lookup stays empty and is listed by CSV line; after three consecutive Nominatim service
  failures it stops asking and reports it); estimates the demand as footprint × storeys
  (`building:levels`, else a default) × a specific value (dialog default 100 kWh/(m²·a), area via
  `make_valid` — relations with their inner ring first had a negative area); suggests HEF/HMF (EFH/MFH
  for a VDI default) for houses and apartment blocks. The dialog drops the shared "Adresse" field;
  the conversion returns a summary (`format_building_csv_summary`), and the buildings go into the
  project's `Quartier IST.csv` like an import (asking before replacing buildings). Verified with
  `scenario_p2_ostritz.py convert_example_subset` (139 OSM buildings around the Zittau market from
  `examples/data`, as Overpass answered 504 that day): 125 taken, 3 outbuildings and 11 huts skipped,
  82 addresses from OSM and 43 from Nominatim in 42 s (the report's run: ~20 min), no empty address,
  demand 5.8–349 MWh/a. 70 buildings share an address — mostly rear buildings that Nominatim gives
  the nearest (front) address; the report says so. Tests: `tests/test_building_csv.py`.
- UT-H4 — connectivity: MST/Advanced MST left every house connection and the producer unconnected
  (Freiburg: 12 of 12; after auto-snap 1), the message named no building, a connected OSMnx net was
  reported with "74 fast-zusammenfallende Endpunkt-Gruppen – wahrscheinliche Ursache der Trennung",
  and "Advanced MST" without a street file failed with a traceback. **Fixed 2026-10-09:** root cause
  of the floating connections: `generate_connection_lines` shifted the connection end by a fixed
  vector (`offset_angle`, east) while the return lines are offset perpendicular to each supply line
  (`build_offset_map`, whose docstring already promised the shared vector) — it now takes the same
  `offset_map`, so every connection ends on its return junction. The near-miss note only appears when
  the net is actually split; unconnected connections are named by address (`connection_label`) and
  marked on the map as layer "Nicht angebundene Hausanschlüsse"; the generation dialog names missing
  inputs (`missing_generation_inputs`: street file for MST modes, building file, producer) instead of
  starting. Verified with `scenario_p3_freiburg.py networks mst_hydraulics`: MST, Advanced MST and
  OSMnx "vollständig verbunden" without auto-snap; the MST net initialises in pandapipes (12
  consumers, 479.5 kW). Tests: `test_every_house_connection_ends_on_a_return_junction`,
  `TestUserTestH4`, `TestGenerationInputs`, `test_unconnected_buildings_are_marked_on_the_map`.
- UT-H6 — geocoding quality not reported: the project tab dropped the summary (fixed with UT-K2),
  and nobody said when Nominatim fell back to the street (an unknown house number) or the town, or
  when several buildings got the same point; an empty address was sent as ", Stadt, …" and came back
  as the town centre; the map tab geocoded into EPSG:25833 whatever the project CRS. **Fixed
  2026-10-12:** `geocoding.locate_address` returns the match precision from Nominatim's `place_rank`
  (`match_precision`: ≥ 28 house, 26–27 street, below town; `get_coordinates` wraps it);
  `process_data` lists `not_found`, `street_only`, `town_only` and `same_point` groups with the table
  row number, skips rows without address and keeps blank lines. `format_geocoding_summary` names them
  all (capped at 15 per finding); the project tab colours the rows with the note as tooltip
  (`geocoding_row_notes`), the map tab passes the project CRS and adds a layer "Geocoding prüfen"; the
  producer geocoding warns when only the street/town was found. Verified with `scenario_p3_freiburg.py
  geocode_quality corrected_data` against Nominatim: streets without number → 12 street-only, 4×
  Vaubanallee on one point; with numbers still 2 street-only (Walter-Gropius-Straße 13,
  Kurt-Tucholsky-Straße 9), which used to count as found. Tests: `tests/test_geocoding_quality.py`.

**Stage 3 – guided project start (branch `fix/anwendertest-stufe3`):**
- UT-H9 — every project got the bundled TRY (Oberlausitz, 51.17° N / 14.42° E) and VDI 4655 climate
  zone 9 / 2 persons per household without a hint; the solar thermal dialog was pre-filled with
  Görlitz in mixed signs (−14.42 / +15, UT-M4: the hourly profile one hour early); the map always
  opened over Görlitz. **Fixed 2026-10-12:** `utilities/project_location.py` (TRY location from the
  file name or the EPSG:3034 header, distance, the 15 DWD TRY regions as `CLIMATE_ZONES`);
  `ProjectFolderManager` stores `location`, `climate_zone`, `persons_per_household`
  (`project_settings.json`, defaults = the former fixed values) and finds the project location
  (stored, else the mean of the geocoded buildings); the heat demand passes zone and persons to
  pyslpheat and asks once per project and TRY when the TRY lies more than 50 km away (DWD link);
  the TRY dialog ("Datenbasis → Klimadaten (TRY) festlegen") shows the distance; the project tab
  has climate zone and persons next to the year; a new solar collector takes the project location
  (west-positive, MEZ −15) and the dialog default meridian is −15; the map opens at the project.
  UT-M4 partly: the producer coordinate (Görlitz with one digit too many), the Bad Muskau address
  and the street dialog's "Zittau" are gone (placeholders; the street dialog takes the project's
  place). Tests: `tests/test_project_location.py`.

- Assistant "Neues Projekt" (report section 6, stage 2) — creating a project asked for a parent
  folder and a name only; location, CRS, climate data and the building source had to be found in
  four places, an existing name ended in "[WinError 183]" (UT-M17) and two success messages
  appeared (UT-N). **Done 2026-10-12:** `gui/MainTab/new_project_wizard.py` — page 1 name + folder
  (`project_name_problem`: empty, forbidden characters, existing folder; "Weiter" stays disabled),
  page 2 place search (`geocoding.find_place` on a worker thread) → CRS suggestion, bundled-TRY
  check with DWD link and own TRY file, climate zone, persons per household; page 3 buildings from
  a table import, OpenStreetMap or by hand. `HeatSystemPresenter.create_new_project(…, choice)`
  stores the answers, refuses an existing folder itself and creates the building CSV without a
  second message; the main window shows one summary (`new_project_summary`) and continues with
  the import, the map (OSM guide) or the empty table. Verified with `scenario_p3_freiburg.py
  assistant` against Nominatim (Freiburg → EPSG:25832, TRY 590 km "passt nicht", zone 12 in the
  project tab) and `import_excel geocode_default_crs` through the assistant. Tests:
  `tests/test_new_project_wizard.py`. Open from the report's page 3: producer location by map click
  in the assistant, OSMnx as the default network mode.

- UT-H10 — results went stale without notice: a variant copy took over every generator result, and
  after the buildings, the load profiles or the network changed the comparison still showed the old
  numbers. File times cannot tell: every project save rewrites the building CSV, the net files and
  the generator results. **Fixed 2026-10-12:** `utilities/calculation_state.py` — each step records
  a stamp when it *computes* in `<variant>/Berechnungsstand.json` (id + inputs): the load profiles
  the fingerprint of the heat-demand columns (`building_data_fingerprint`; addresses/coordinates and
  number formats do not count) and the climate settings, the net initialisation the profiles' id,
  the time series the net's id and its file, each generator config the time series' id (only if it
  read that file). `outdated_results` follows the chain; projects without stamps report nothing.
  `project_progress.variant_outdated` adds the network check (one house connection per geocoded
  building); the progress tracker shows "⚠ Veraltet: …" (outdated steps do not count) with the
  reasons in the details, the comparison marks configs "(veraltet)" with the reason as tooltip.
  Verified with `scenario_p1_zittau.py … outdated`: nothing after calculating and after "Projekt
  speichern"; a changed building → steps 2, 4, 5 and all four configs; recomputed profiles → 4, 5.
  Tests: `tests/test_calculation_state.py`. Open: a re-generated network or pipe edits after the
  initialisation are not detected (the dimensioned export rewrites the network file).
- UT-M14 — progress tracker: the street download was a required step although OSMnx loads the
  streets itself, "Schritt 3" came twice, the texts named old tabs, the generator step only counted
  after a CSV export (M9). **Fixed 2026-10-12:** `project_progress.default_process_steps` (five steps
  with the app's tab names; streets mentioned for MST only; any saved generator config counts); the
  details dialog no longer divides by zero for a step without required files.
- UT-M13 — two building editors with different templates (project tab 13 columns, heat demand tab 18
  with an "MFH" example); found while testing H10: "Projekt speichern" wrote the heat demand tab's
  older table over the project tab's edits (a changed demand 462000 was back to 420000). **Fixed
  2026-10-12:** the heat demand tab shows the project's building list read-only (no template, no
  save; "Gebäudeliste neu laden"), reloads it when the file changed (`refresh_buildings`, on project
  change and when the tab is opened) and is no longer saved by the project save; the project tab
  saves its edited table when the user leaves it (`save_if_modified`); "CSV erstellen" uses the
  import's `TARGET_COLUMNS` (incl. the optional BDEW columns). Verified: the changed building
  survives a project save. Tests: `TestOneBuildingEditor`.

- Welcome screen at 125–150 % display scaling (reported 2026-10-12, an old problem): a maximised
  window has only ~650–800 logical pixels of height there, the screen needed ~920 (scroll list
  minimum 400 px, a six-line intro, a row for the theme switcher, 40 px margins) and Qt squeezed the
  sections below their minimum size — buttons cut off inside their frames, overlapping link buttons;
  fine at 100 %. **Fixed 2026-10-12:** the page sits in a scroll area, the layout fits at 125 % on
  1080p without scrolling (smaller margins, list minimum 180 px, intro two to three lines, theme
  switcher in the title row), project cards size to their content and shorten the path in the
  middle (`ElidedLabel`, full path as tooltip); the footer labels no longer show as bands. Tests:
  `tests/test_welcome_screen.py` (no squeezed widget at 100/125/150 %).

**Stage 4 – finishing (branch `fix/anwendertest-feinschliff`):**
- UT-M5 — cancelling "Projekt öffnen" still asked to save and then said "Projektpfad '' nicht
  gefunden"; the project was opened before the variant was chosen, a cancelled choice left it half
  open (and `set_project_folder` kept the previous project's variant until the caller switched).
  **Fixed 2026-10-12:** a cancelled dialog returns at once; a folder without variants is refused as
  "kein DistrictHeatingSim-Projekt"; the variant is chosen before the save question and the open.
- UT-M6 — every close/switch asked to save (default "Speichern"), the save asked again ("Daten werden
  überschrieben … keine Versionierung") and rewrote everything; re-exporting an unchanged net
  overwrote a network generated on the map since. **Fixed 2026-10-12:** the tabs track what is unsaved
  (project table, net computed/changed, generator results); the question appears only then and
  names it; the save writes only those parts; "Datei → Projekt speichern" (Ctrl+S).
- UT-M17 (rest) — switching to a variant asked which generator config to load whenever none was
  stored (every new variant copy). **Fixed 2026-10-12:** no question; the stored config, else the most
  recently saved one; a variant copy takes over the source's active config.
- UT-H10 (open item) — pipe edits after the initialisation ("Neu berechnen") now give the net a new
  stamp, so a time series computed before shows as outdated.
  Tests: `tests/test_main_window_flows.py`; robustness scenario `cancel_open close_with_save`.
- UT-M1 — raw, often English tracebacks ("Unknown building types: nan", "unsupported operand …
  'NoneType'", "No optimization parameters available", "could not convert string to float").
  **Fixed 2026-10-12:** `utilities/error_messages.py` — `report_error` logs the traceback and returns
  "<Schritt> ist fehlgeschlagen" with cause and hint (missing/locked file, non-converged hydraulics →
  connectivity check, missing value, …) and the log file (`logging_setup.current_log_file`); used by
  the heat demand, net (init/recalc/time series) and generator threads; the domain messages for
  building types and the optimisation are German; the scale factor is checked with a German message.
- UT-M8 — the time series could be started after a failed initialisation; a missing load profile
  in the generator tab ended in an unhandled FileNotFoundError. **Fixed 2026-10-12:** the net tab
  starts a time series only with an initialised or loaded net; the generator tab says which load
  profile is missing and where it comes from, other preparation errors go through `report_error`.
- UT-M9 — "Ergebnisse als CSV exportieren…" opened no dialog and always wrote
  `calculated_heat_generation.csv`. **Fixed 2026-10-12:** save dialog, default name with the config
  (`calculated_heat_generation_<Konfiguration>.csv`). Tests: `tests/test_error_messages.py`.
- UT-M7 — variant comparison: KPIs "--" until "Projekte aktualisieren" (the reset slot ran after the
  explorer's reload on a project change and cleared the dashboard again); the energy-mix pies
  collapsed next to a legend per pie; Power-to-Heat had the gas boiler's colour (AqvaHeat the river
  heat pump's). **Fixed 2026-10-12:** reset connected first; the comparison reloads when its tab is
  opened; one legend below all pies, shares written in them; `comparison_data.TECH_COLORS` /
  `technology_color` (one colour per type, also for results saved before); PtH and AqvaHeat got
  their own colours.
- UT-M10 — year chart: y axis from the smallest value (a 150 kW CHP running all year was almost
  invisible); the variable list showed internal keys ("BHKW_1_betrieb_mask"). **Fixed 2026-10-12:**
  y axis from 0 (or the storage charging below), up to the stacked maximum; boolean masks are no
  plot variables; readable names (`EnergySystem.plot_labels`, "BHKW 1: elektrische Leistung (kW)")
  in the list and the legend; "Second y-Axis" → "Zweite y-Achse für Linien" (part of M2).
- UT-M16 — sensitivity: the default gas range 30–60 €/MWh (electricity 60–120) did not contain the
  base price 70 (150); the legend covered the 3D surfaces. **Fixed 2026-10-12:** ranges 60–140 % of
  the base prices of the economic parameters (`price_range`, kept when the user edited them for the
  same prices), the base price in the label; one legend below the plot. UT-N: tab name
  "Sensivitätsuntersuchung" → "Sensitivitätsuntersuchung". Tests: `tests/test_result_charts.py`.
- UT-M12 — the pump lift given as 1.5 bar silently became 3.3 bar; v_max = 1 m/s also for the DN20
  house connections. **Found while fixing (2026-10-12):** the bad-point controller kept the worst
  point it found when it was created; `run_control` after the diameter sizing therefore regulated a
  station that was no longer the worst — in Zittau station 11 ended at **−1.09 bar** (supply 3.56 <
  return 4.65 bar, its control valve "pumping" 0.29 kg/s against the return), the shown 3.2 bar
  lift was not enough. **Fixed 2026-10-12:** `BadPointPressureLiftController.is_converged` takes the
  worst point from the current results on every iteration; Zittau now needs 5.44 bar for 1.14 bar at
  station 11 (Görlitz golden master unchanged). After the initialisation a message says the pump
  lift (vs. the given value), why the bad-point control changed it, the differential pressure at the
  worst station and the highest velocity with the sizing limit (`utilities.initialisation_summary`);
  the v_max field has its unit and says it applies to all pipes. Tests:
  `tests/test_initialisation_summary.py`.
  **Decided 2026-10-16 – pressure loss criterion next to v_max (branch `feat/methodik`):** sizing by
  velocity alone left small pipes at up to 687 Pa/m in Zittau (DN 20 at ~1 m/s). `init_diameter_types`
  and `optimize_diameter_types` now take the smallest type of the grade that meets both limits
  (`within_sizing_limits`; `specific_pressure_loss_pa_per_m` = friction only, without the geodetic
  part). Default `constants.MAX_PRESSURE_LOSS_PA_PER_M = 300` (dialog field "Maximaler Druckverlust
  durch Reibung in Pa/m", empty = velocity only; nets saved before get the default). Comparison
  (v_max 1 m/s, init + optimisation; pump lift / pipe material m·mm / design heat loss):
  | limit | Zittau | Görlitz |
  |---|---|---|
  | none | 5.40 bar / 285 460 / 52.7 kW | 2.32 bar / 221 421 / 25.6 kW |
  | 300 Pa/m | 3.24 bar / +3.4 % / +2.8 % | 2.19 bar / +0.5 % / +0.7 % |
  | 200 Pa/m | 3.20 bar / +8.0 % / +4.6 % | 2.02 bar / +0.6 % / +0.9 % |
  | 150 Pa/m | 2.89 bar / +11.5 % / +6.1 % | 2.12 bar / +0.6 % / +0.9 % |
  | 100 Pa/m | 2.23 bar / +19.1 % / +9.5 % | 1.66 bar / +3.2 % / +3.6 % |
  300 takes most of the lift for little extra heat loss (which lasts all year); 100 Pa/m is the
  long-standing conservative practice for service pipes (Energiforsk 2021:813). **Gotcha found on
  the way:** pandapipes reports `res_pipe.dp_friction_loss_bar` as the *mean over the internal
  sections*; the nets use 5 sections, so the pipe loss is 5× that value (a first comparison read
  1/5 of the real losses and wrongly concluded the limit changes nothing). Golden master re-pinned
  (it sizes with v_max 2 m/s: lift 2.22 → 1.39 bar, pumpstrom −29.6 %). Tests:
  `TestSpecificPressureLoss`, `test_optimisation_keeps_the_pressure_loss_limit`,
  `test_pressure_loss_and_its_limit_are_named`.
- UT-M2 — missing units and English leftovers. **Fixed 2026-10-12:** Qt's German translation is
  installed at start (`gui/qt_translation.py`: "OK/Abbrechen/Ja/Nein", file dialogs, file tree
  "Name/Größe/Typ/Änderungsdatum"; the e2e harness does the same); the thermal storage dialog is
  German (labels and choices; the model keys stay the item data); units in the network
  configuration (°C, bar, K; the pump pressure marked "Startwert") and the generator dialogs (kW,
  €/kW, m³, °C, K, shares 0–1 — only where the code documents the unit); network plot legend and
  parameter list German; new nets name their pipes "Vorlauf/Rücklauf/Hausanschluss n", the pipe
  table shows older English names in German (`pipe_display_name`); map help text German.
  Still English: the type column of the file tree ("File Folder") comes from Windows itself.
  **To check in the next exe build:** that PyInstaller bundles `qtbase_de.qm` (otherwise the log says
  "Deutsche Qt-Übersetzung nicht gefunden" and the buttons stay English).
- UT-N — **fixed 2026-10-12:** "Erzeugerstandort 162" → numbered 1, 2, … as on the map; the
  one-option combo "Importtyp" is hidden; the network preview labels UTM metres as "Rechtswert/
  Hochwert in m"; the 85/70 °C preset is "Warmes Netz" instead of "Niedertemperaturnetz" (only "kaltes
  Netz" is ever compared; saved nets keep working); the project tree's name column takes the free
  width; the progress percentage is in the label, not on the blue bar; README no longer promises a
  PDF report (the `gui_framework.rst` reference was already fixed). Tests: `tests/test_german_texts.py`.
- UT-M3 (rest) — old layers stayed on a re-generation (every generation added another "Vorlauf/
  HAST/Erzeugeranlagen"), and an empty "Neuer Layer (0)" sat in the list from the start.
  **Fixed 2026-10-12:** `importGeoJSON` replaces layers of the same name (`removeLayersByName`; also
  the building points and the "Geocoding prüfen"/"Nicht angebundene Hausanschlüsse" markers); the
  drawing layer is created on first use as "Gezeichnete Objekte" (`ensureDrawingLayer`) instead of
  an empty default layer, and drawing without an active layer no longer ends in an alert. Verified in
  the map: generating the Zittau network twice gives one set of layers; drawing without an active
  layer creates the drawing layer once.
- UT-M11 — infrastructure costs were flat placeholders (network 2 Mio. €, planning 0.5 Mio. €) in
  every generator calculation unless "Kosten aus geoJSON berechnen" was clicked; "T_N, F_inst,
  F_w_insp" were not explained. **Fixed 2026-10-12:** `gui/EnergySystemTab/infrastructure_costs.py`
  estimates the network (flow route × 1000 €/m incl. civil works) and, once the network is
  calculated, the house stations (Σ max. heat demand × 250 €/kW); `CostTab.prefill_from_network`
  replaces only values that still equal the placeholder (on a variant change and before every
  generator calculation), a note below the table names the estimates and the remaining flat values,
  the column headers explain T_N/F_inst/F_w_insp/Bedienaufwand (VDI 2067). Verified in the Zittau
  cost tab (3,074 m route → 3.07 Mio. €). Tests: `tests/test_infrastructure_costs.py`.

- UT-M15 — plausibility of the generator results. **Done 2026-10-12:** the weighting dialog explains
  the objective. **Analysed, needs decisions (no code changed):**
  1. *PEF rises with a CHP while CO₂ falls:* `CHP.calculate_environmental_impact` credits the
     generated electricity for CO₂ (`co2_savings = Strommenge × co2_factor_electricity`) but not for
     primary energy (`primärenergie = Brennstoffbedarf × primärenergiefaktor`). Consistent would be a
     credit in both (Stromgutschrift, e.g. AGFW FW 309-1 / GEG with a displacement factor) or in
     neither; which method and factor is a decision.
     **Decided + done 2026-10-16 (`feat/methodik`): credit in both, on the basis the CO₂ credit
     already uses** — `primärenergie = Brennstoff × fP − Strom × PRIMARY_ENERGY_FACTOR_ELECTRICITY_CREDIT`
     (1.8 = GEG grid electricity, the PE counterpart of `CO2_FACTOR_ELECTRICITY` 0.4; may go negative,
     like CO₂; CHPs saved before take the constant). Test CHP: 1572.1 → 723.2 MWh. **Still open:** the
     normative credit method (AGFW FW 309-1, GEG Anlage 4 Nr. 11) uses the displacement mix for both
     — fP 2.8 and 860 g CO₂/kWh — and floors the overall factor at 0; a reported switch of the GEG to
     the Carnot method (from 2027) is not verified. Switching means changing both constants and adding
     the floor.
  2. *Optimizer weights are unscaled:* the objective is `w·WGK + w·CO₂ + w·PEF` with WGK ≈ 100 €/MWh,
     CO₂ ≈ 0.2 t/MWh, PEF ≈ 1 — equal weights optimise practically the costs only (now explained in
     the dialog). Normalising (e.g. by the start values) would change every optimisation.
     **Decided + done 2026-10-16 (`feat/methodik`):** each indicator is divided by its value for the
     configured system (`energy_system.objective_scales`; magnitudes, floors 10 €/MWh / 0.02 t/MWh /
     0.1 against near-zero references, typical magnitudes if the configured system cannot be
     evaluated or covers nothing). The sum is expressed in €/MWh of the configured system, so the
     solver tolerance and the unmet-demand penalty keep their calibration and the default weights
     (costs only) give exactly the old objective. Dialog text updated. Tests: `TestObjectiveScales`.
  3. *773 m² collector with 16 m³ storage:* ~21 l/m², far below the usual 50–100 l/m² for daily
     storage; a plausibility check (storage per m² collector, full-load hours, loss share, heat
     density — report stage 4 "Plausibilitätsampel") or tighter optimisation bounds.
     **Done 2026-10-16 (`feat/methodik`), both:** (a) the optimizer keeps at least
     `constants.SOLAR_STORAGE_MIN_L_PER_M2 = 50` l/m² (`SolarThermal.optimization_constraints`, an
     SLSQP inequality; left out when the bounds cannot meet it; `BaseHeatGenerator` returns none).
     Reproduced first: bounds only → 134 m² / 1 m³ = 7 l/m² (volume at its lower bound), with the
     constraint 137 m² / 6.8 m³ = 50 l/m² for +0.18 €/MWh. (b) Traffic light
     `utilities/plausibility.py` — network: loss share (QM Holzheizwerke ≤ 10 % green, ≤ 20 % yellow;
     only for a full-year series), heat density (≥ 1.8 MWh/(m·a) QM Holzheizwerke green, ≥ 0.5 former
     KfW funding yellow), max. friction pressure loss vs. the sizing limit; generators: storage per m²
     collector (≥ 50 green, ≥ 25 yellow), full-load hours (heat / highest hourly output) as information
     only — no reliable threshold found. Shown as cards in the network info panel and as section
     "Plausibilität" in the generator results tab (hint with threshold and source as tooltip). Tests:
     `tests/test_plausibility.py`, `TestStorageConstraint`.
  4. *Storage costs:* the thermal network storage defaults to 50 €/m³ (a large pit storage value) at
     1000 m³, the generator buffer storages to 750 €/m³ — size-dependent defaults would fit both.
     **Done 2026-10-16 (`feat/methodik`):** `thermal_storage.typical_storage_cost_eur_per_m3`,
     c(V) = 750 €/m³ · (V / 20 m³)^−0.37 — through the buffer/solar default (750 at 20 m³), tank
     storages (store4grid: ~150–100 €/m³ at 1,500–2,500 m³) and Danish pits (Dronninglund 60,000 m³
     38 €/m³, Vojens 210,000 m³ 24 €/m³). A new network storage starts at the curve value (1000 m³:
     176 €/m³; `ThermalStorageAdapter(spez_Investitionskosten=None)`), the dialog shows the value for
     the entered volume; saved storages keep theirs. Tests: `tests/test_storage_costs.py`.
     **Still open:** the cost stays linear in the volume once set, so the optimizer does not see the
     economy of scale of a larger solar storage (its `kosten_speicher_spez` is fixed per m³).

**Later stages (see the report, section 6):** ~~stage 4 plausibility indicators~~ (done, UT-M15);
stage 5 e2e as `pytest -m e2e` with mocked services; ~~user handbook~~ (done, below).

**Documentation for 2.0.0 (2026-10-17, branch `feature/dokumentation`):** German user guide
`docs/source/benutzerhandbuch.rst` ("Mein erstes Quartier", Zittau, 22 screenshots) and
`docs/source/berechnungsmethodik.rst` (methods, defaults, thresholds with sources); README features
and usage rewritten (AqvaHeat is no feature, both demand methods, generator optimisation, exe build
guide; `sphinx-apidoc -f` no longer recommended — it would overwrite the curated pages); 23 modules
added to the API pages. The screenshots come from `tests/e2e/docs_screenshots.py` — run it again
before a release. **Gotchas of the screenshot run:** the native platform with the GPU is needed
(offscreen renders no WebEngine content, and the network plot's base map needs WebGL), and the
scale must be set with `QT_SCALE_FACTOR` = 96 / display DPI — `QT_ENABLE_HIGHDPI_SCALING=0` keeps
the fonts at the display DPI and cuts labels off. **Seen in the screenshots, not fixed:** the toggle
"Erweiterte OSMnx-Einstellungen" in the network generation dialog is nearly invisible (light text on
a light background); the plant schematic draws "Speicher 1" over the "Vorlauf" label.

## I. Planned (2026-12-22)
### I1. PyQt6 → PySide6 (steps 1–4 done 2026-12-22; prerequisite for a license other than the GPL)
PyQt6 and PyQt6-WebEngine are the only GPL runtime dependencies; PySide6 is available under the LGPL-3.0.
The app uses QtCore, QtGui, QtWidgets, QtWebChannel, QtWebEngineCore and QtWebEngineWidgets, none of
which is GPL-only.

**Trial (throw-away copy, PySide6 6.12.1, PyQt6 blocked):** after a text replacement
(`PyQt6` → `PySide6`, `pyqtSignal`/`pyqtSlot` → `Signal`/`Slot`) plus one moved import, all tests pass.
The real `map.html` loads, and the web channel works from JavaScript to Python (`float`, `str` with
umlauts, no argument).

**Differences found:**
- `QFileSystemModel` is in `QtWidgets`, not `QtGui` (`project_tab.py`, `test_german_texts.py`).
- `Signal(dict)` converts its argument: the receiver gets a copy, and a dict with non-string keys
  arrives **empty**, with only a message on stderr. Three signals are declared that way
  (`accepted_inputs`, `polygon_drawn`, `layers_imported`) → `Signal(object)`, like `Signal(list)` in
  `comparison_tab.py`.
- `runJavaScript` callbacks: strings and numbers arrive, `null` and objects arrive as `''`. The app's
  only callback (`osm_dialogs_base.getCapturedPolygonFromMap`) returns a JSON string and treats `''`
  as "no polygon". The e2e harness (`map_layer_names`) returns an array → use `JSON.stringify`.

- Instance attributes hide overridable Qt methods: `ComponentItem.shape = "rect"` in the generator
  schematic broke `QGraphicsItem.shape()` (`TypeError` as soon as a pipe was placed next to a second
  component). Found by the e2e scenarios, not by the tests; renamed to `shape_type`, new
  `tests/test_schematic_scene.py`. All Qt subclasses in `src` were scanned: no other case (`layout`,
  `parent` and `path` are not virtual).
- `disconnect()` of a signal that is not connected warns instead of raising `TypeError` → the two
  "disconnect first" blocks (`main_view.py`, `osm_dialogs_base.py`) now connect only once.

**Checked on PySide6 after step 3 (Windows):** full tests with PyQt6 blocked; e2e scenarios P0, P1 (load
profiles, hydraulics, energy, outdated) and robustness (all but `osm_server_down`) without an unhandled
exception, on a copy of the Zittau project.

**Steps** (branch `refactor/pyside6`, one commit each):
1. **Done.** While still on PyQt6: the three dict signals and the list signal to `Signal(object)`; harness results
   as JSON; remove the dead `VisualizationTabView.update_map_view` (left over from folium).
2. **Done (after step 3).** A test that loads the real map page and calls the web channel
   (`tests/test_map_web_channel.py`). Not possible with PyQt6: the web view crashed under offscreen Qt.
3. **Done.** Switch: imports and signal names in `src` (49 files) and `tests` (20), the moved import,
   `pyproject.toml` (`PySide6` instead of the two PyQt6 packages), `PYTEST_QT_API` in `conftest.py`,
   the CI comments, README.
4. **Done.** PyInstaller: only the 19 Qt libraries the app needs are bundled (`QT_LIBRARIES` in
   `spec_common.py`), so no GPL-only module; build guide updated. Two bugs of the exe found and fixed:
   missing compiled modules of pyogrio/rasterio (GeoJSON unreadable), and no stdout/stderr without a
   console (every detailed time series failed). Checked inside the release exe, started without a
   console: all bundled app modules import, sequential and parallel time series, e2e P0 and P1
   (load profiles, hydraulics, energy, outdated).
5. Acceptance: full tests on Windows and Linux CI, e2e scenarios, and by hand in the exe: map
   (draw, edit, save, pick coordinates), pipe click in the network plot, cancelling running
   calculations, closing the app, German dialogs, dark theme.
6. License change as a separate commit and release: `LICENSE`, `pyproject.toml` (license, classifier),
   README, `docs/`, license texts of Qt/PySide6 in the exe. Released versions stay under the GPL.

License: MIT (Jonas, 2026-12-22). `leaflet/qwebchannel.js` (Qt, LGPL-3.0 option) stays a separate file
under its own license; name it in the third-party notices. Four old example scripts still import PyQt5
(`16`, `19`, `20`, `spidernet_diagramm_qpainter.py`): port or remove them before the license change.

### I2. Offline geocoding with the German address data set (idea, optional)
[heatbrAIn/deutsche-adressen](https://github.com/heatbrAIn/deutsche-adressen): 22.7 million address
points for all of Germany (basemap.de), CC BY 4.0, one GeoParquet file (383 MB). A local copy in the
repository root is ignored by git (`/adresskoordinaten_*`).
- Reading one municipality takes 0.04 s by `gmdschl` and about 1 s by name (`gmd`); measured for Zittau
  (6 723 addresses) and Görlitz (10 119). `pyarrow` is already a dependency.
- Use it when the file is present, Nominatim otherwise and for addresses without a match: forward
  (`geocoding.py`) and reverse (nearest address point in `building_csv.py`, which now is throttled to
  one request per second).
- To solve: spelling (`Str.`/`Straße`, `4a` = `hnr` + `adz`), `ort` versus `gmd`, the same street in
  several districts (no postal code in the data → report as ambiguous, do not guess), a configurable
  file path, attribution in the app and README.

---

## Suggested order
**Done 2026-06:** A1 (test suite + CI + full ruff sweep incl. GUI, gating), B1
(`_04_technology_dialogs`, `osm_dialogs`, `interactive_network_plot`/B3), B5, C2
(solver error handling + the `net_simulation_pandapipes` test seam,
`TestNetworkInitialization`), C3–C13, D1, D2, D3. The domain core + the simulation
pipeline are now well-tested and lint-clean; the easy low-risk wins are harvested.

**The 2026-06 cluster (C14, threading isolation, quick wins, D4) is cleared.** A ground-up
re-audit on **2026-06-15** found the remaining work splits cleanly into *before* the planned
clean release and *after* (Weiterentwicklung). Most A–E debt is closed; what's left is
concentrated in newly-found correctness bugs in the un-refactored modules (C16–C22) and the
release mechanics themselves (section F). See the **Release plan** below.

**2026-09-29 performance/frontend audit (section G + C35) — agreed order:**
1. ~~C35 (secondary-producer crash) + regression test with two producers.~~ **Done 2026-09-29**
   (+ C36, found on the way).
2. Quick wins: ~~G1 (pump gain + damping with fallback)~~ **done 2026-09-29**, ~~G3 quick wins (vectorised
   day-of-year + IAM lookup, precomputed day index)~~ **done 2026-09-29** (+ C37), ~~G5 MST via scipy~~ **done 2026-09-29** (+ C39), ~~G9 (drop three.js, pin
   Geoman)~~ **done 2026-09-29**.
3. Medium: ~~G6 heat demand worker thread~~ **done 2026-09-30** (+ `pyslpheat` 0.4.1 caching, verified), ~~G8 lazy imports + lazy main interface~~ **done 2026-09-30**, ~~G9
   vendoring~~ **done 2026-09-30**, ~~G5 spatial index~~ **done 2026-09-30**, ~~G4 optimizer overhead~~ measured
   2026-09-30: ~1 % of an optimization run — not worth changing.
4. Large (2026-09-30, decisions: numba optional, parallel opt-in, pickle + Parquet, optimizer
   hardened not replaced): ~~numba for the solar loop (G3)~~ **done**, ~~parallel yearly net
   simulation (G2)~~ **done**, ~~Parquet instead of JSON + JSON instead of pickle (G7)~~ **done**,
   ~~optimizer (G4)~~ **hardened, C41 fixed**, ~~G10 hygiene (logging, click events)~~ **done**.
   ~~`thermal-energy-storage-1d` step loop (G3/G4, other repo)~~ **1.1.0 integrated + verified
   2026-10-01**; ~~C42~~, ~~C44~~, ~~C45~~ fixed and C40 hidden (2026-09-30); ~~C43~~ **fixed via
   pyslpheat 0.4.2 (2026-10-01)**, ~~C38~~ **fixed (variant B, 2026-10-01)**. The 2026-09-29
   audit list is done; left: tag pyslpheat 0.4.2 / thermal-energy-storage-1d 1.1.0 and pin them,
   the small leap-year limitations under C43.

## Release plan (2026-06-15 audit)

### Before the new release
**Correctness bugs (all verified at file:line on 2026-06-15):**
1. ~~**C18 / C19** — quick wins: `QClipboard()` dead buttons; ProjectTab geocode handler
   mismatch (no auto-reload).~~ **Done 2026-06-16.**
2. ~~**C20 / C21 / C22** — `preprocessData` UnboundLocalError (C6 class); EnergySystem
   robustness edges (1-step duration, zero-demand NaN, cost sentinels/None);
   `QThread.terminate()` CSV corruption.~~ **Done 2026-06-16** (C22: the 3 restart sites;
   the OSM-download *cancel* in `osm_dialogs_base` is carved out to post-release — see C22).
3. ~~**C17** — river/geothermal HP electricity overstated at part load (untested → fix + test).~~
   **Done 2026-06-16.**
4. ~~**C16** — optimizer has no coverage constraint. Highest value, but **verify against a
   real run first** before touching the model.~~ **Verified + fixed 2026-06-16** (unmet-demand
   penalty, default 1e6; the collapse was confirmed against a real seeded run first).

**Release mechanics (section F):**
5. ~~**F1** — decide the distribution model (2 git deps block PyPI).~~ **Decided 2026-06-16:
   GitHub-source / PyInstaller-exe only — no PyPI for now** (git deps stay; keep install docs on
   the git-URL path).
6. ~~**F2** — add the `[project.gui-scripts]` entry point.~~ **Done 2026-06-16** (+ README run
   instructions; `pip install -e .` registers the `districtheatingsim` command).
7. ~~**F3** — write the CHANGELOG `[Unreleased]` section + bump the version (4 sites incl. the
   stale 1.0.0 docs badge).~~ **Done 2026-06-16** (bumped 1.0.3 → **2.0.0**, major).
8. **F4** — check the GitHub Actions status for the latest push (CI is now gating). *Currently
   green per Jonas; re-confirm after pushing the C16–C22 / F2–F3 commits.*
9. ~~**F5** — docs sweep (regenerate autodoc stubs; fix the badge + the bad `pip install` in
   `index.rst`).~~ **Done 2026-06-16** (12 missing autodoc modules added; install/run docs fixed;
   `sphinx -b html` builds clean of new errors).
10. **F6** — PyInstaller build + specs reviewed/reorganised + bugs fixed (2026-06-16) **and the build
    run + fixed (2026-06-17)**: numpy 2.x `collect_submodules`, thermal-energy-storage-1d editable
    dir-copy, `upx=False`. The debug exe now starts/runs with no import errors. *Remaining: the manual
    GUI functional test (load project + run net/energy-system), Windows-only, Jonas.*

**Pulled forward into v2.0.0 (2026-06-17):** E3 `project_tab` backslash paths + except-swallowers,
B2 `config_naming` + `geojson_to_building_csv` extractions, C16 optimizer `seed`, C17 `generate()`
scalar→`calculate_COP` deprecation, the schematic `delete_selected` rebuild, and the `v_max` default
consistency (C15.1 — already 1.0 in production).

### After the new release (Weiterentwicklung)
- **Architecture:** B1 remaining god-object *decompositions* (`project_tab`, `_11_generator_schematic`,
  `comparison_tab`, `main_view` — extract the GUI-free islands, leave the Qt glue);
  B4/E2 DE/EN naming sweep.
- **Modelling / features:** diameter→€/m cost model (C15.3); going *below* `v_max=1.0` if wanted
  (C15.1); WP 75 K clamp warning (C17 note); remove the dead `optimize_diameter_parameters`.

## Pre-release (do last, only once the above are settled)
- **Update the docs — now scoped as F5.** Sweep `docs/` (Sphinx/readthedocs) + the README
  for everything the refactors changed (constants, `TechnologyResult`, the pandapipes 0.14 /
  ISOPLUS pipe model, the thermal-storage adapter, the new test/CI workflow); regenerate the
  autodoc stubs (they miss every new module — see F5). Only worth doing once the API churn
  from the C16–C22 fixes has stopped — otherwise it rots again immediately.
- **Clean release + history reset.** Long-term plan (Jonas): once the optimizations are
  in, cut a clean release and collapse the long history (squash to a baseline commit or
  start a fresh orphan branch / fresh repo state). Do the docs update *before* this so
  the released baseline ships accurate docs.
