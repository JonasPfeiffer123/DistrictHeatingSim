"""Heat-demand profile generation from building CSV data.

A zero-demand building yields a zero profile.

pyslpheat rejects ``annual_heat_kWh <= 0``; a building with 0.0 Wärmebedarf must still be
carried through with an all-zero profile instead of crashing the whole portfolio.
"""

import os

import numpy as np
import pandas as pd
import pytest

import districtheatingsim
from districtheatingsim.heat_requirement.heat_requirement_calculation_csv import (
    design_load_notes,
    generate_profiles_from_csv,
    resolve_calculation_method,
)

_TRY = os.path.join(
    os.path.dirname(districtheatingsim.__file__),
    "data",
    "TRY",
    "TRY_511676144222",
    "TRY2015_511676144222_Jahr.dat",
)

pytestmark = pytest.mark.skipif(not os.path.exists(_TRY), reason="bundled TRY data not available")


def _buildings(types, subtypes, demands):
    n = len(demands)
    return pd.DataFrame(
        {
            "Wärmebedarf": demands,
            "Gebäudetyp": types,
            "Subtyp": subtypes,
            "WW_Anteil": [0.2] * n,
            "Normaußentemperatur": [-12] * n,
            "VLT_max": [70] * n,
            "RLT_max": [55] * n,
            "Steigung_Heizkurve": [1.5] * n,
        }
    )


@pytest.mark.parametrize(
    ("method", "types", "subtypes"),
    [
        ("BDEW", ["HMF", "HMF"], ["03", "03"]),
        ("VDI4655", ["EFH", "EFH"], ["05", "05"]),
    ],
)
def test_zero_demand_building_yields_zero_profile(method, types, subtypes):
    df = _buildings(types, subtypes, [0.0, 20000.0])
    out = generate_profiles_from_csv(df, _TRY, method, year=2023)
    total_heat_W = out[1]

    assert total_heat_W.shape[0] == 2  # both buildings kept
    assert total_heat_W[0].sum() == 0.0  # zero-demand building → all-zero profile
    assert total_heat_W[1].sum() > 0.0  # normal building → non-zero profile


# --- C42: one method per project, hourly VDI 4655 profiles --------------------------------------


def test_vdi_profiles_are_hourly_and_keep_the_annual_energy():
    # pyslpheat's VDI 4655 profiles are quarter-hourly; they used to be passed on as 35 040
    # "hours" (4x the energy in an hourly model, and only Jan-Mar simulated).
    df = _buildings(["EFH", "MFH"], ["05", "05"], [20000.0, 60000.0])
    time_steps, total_heat_W, heating_W, dhw_W, max_W, supply, _ret, air = generate_profiles_from_csv(
        df, _TRY, "Datensatz", year=2023
    )

    assert len(time_steps) == 8760
    assert (np.diff(time_steps[:3]) == np.timedelta64(1, "h")).all()
    assert total_heat_W.shape == heating_W.shape == dhw_W.shape == supply.shape == (2, 8760)
    assert air.shape == (8760,)
    # 1 h steps: sum of W / 1000 = kWh; VDI 4655 reproduces the annual demand
    np.testing.assert_allclose(total_heat_W.sum(axis=1) / 1000, [20000.0, 60000.0], rtol=1e-3)
    np.testing.assert_allclose(total_heat_W, heating_W + dhw_W)
    np.testing.assert_allclose(max_W, total_heat_W.max(axis=1))


def test_bdew_portfolio_with_residential_types_is_hourly():
    df = _buildings(["HEF", "HMF", "GKO"], ["03", "03", "01"], [20000.0, 60000.0, 40000.0])
    time_steps, total_heat_W, *_ = generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)

    assert len(time_steps) == 8760
    assert total_heat_W.shape == (3, 8760)


def test_heating_curves_stay_at_or_above_room_temperature():
    # C50: the linear heating curve ran far below room temperature in summer (VLT_max 70 °C,
    # slope 1.5, design -12 °C: return down to about -10 °C)
    df = _buildings(["EFH", "MFH"], ["05", "05"], [20000.0, 60000.0])
    *_, supply, return_, air = generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)

    linear = 70.0 - 1.5 * (np.maximum(air, -12.0) + 12.0)
    assert supply.min() == return_.min() == 20.0
    np.testing.assert_allclose(supply, np.broadcast_to(np.maximum(linear, 20.0), supply.shape))
    np.testing.assert_allclose(return_, np.broadcast_to(np.maximum(linear - 15.0, 20.0), return_.shape))


def test_mixing_vdi_and_bdew_types_is_rejected():
    df = _buildings(["EFH", "GKO"], ["05", "01"], [20000.0, 40000.0])
    with pytest.raises(ValueError, match="HEF .* HMF"):
        generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)


class TestResolveCalculationMethod:
    def test_follows_the_building_types(self):
        assert resolve_calculation_method(["EFH", "MFH", "EFH"], "Datensatz") == "VDI4655"
        assert resolve_calculation_method(["HEF", "HMF", "GKO"], "Datensatz") == "BDEW"
        assert resolve_calculation_method([" MFH "], "Datensatz") == "VDI4655"  # whitespace from CSVs

    def test_explicit_method_is_kept(self):
        assert resolve_calculation_method(["EFH"], "BDEW") == "BDEW"

    def test_mixed_types_name_both_groups(self):
        with pytest.raises(ValueError, match=r"VDI-4655-Typen \(EFH, MFH\) mit BDEW-Typen \(GHA, HMF\)"):
            resolve_calculation_method(["EFH", "HMF", "MFH", "GHA"], "Datensatz")

    def test_unknown_types_are_rejected(self):
        # They silently fell back to VDI 4655 and failed later inside pyslpheat.
        with pytest.raises(ValueError, match="Unbekannte Gebäudetypen: XYZ, nan"):
            resolve_calculation_method(["HMF", "XYZ", float("nan")], "Datensatz")


# --- C43: leap years (pyslpheat >= 0.4.2 maps the 8 760-h TRY onto 366 days) --------------------


@pytest.mark.parametrize(
    ("types", "subtypes"),
    [(["HEF", "HMF", "GKO"], ["03", "03", "01"]), (["EFH", "MFH"], ["05", "05"])],
    ids=["BDEW", "VDI4655"],
)
def test_leap_year_profiles_cover_366_days(types, subtypes):
    demands = [20000.0, 60000.0, 45000.0][: len(types)]
    df = _buildings(types, subtypes, demands)
    time_steps, total_heat_W, heating_W, dhw_W, _max, supply, _ret, air = generate_profiles_from_csv(
        df, _TRY, "Datensatz", year=2024
    )

    stamps = pd.to_datetime(time_steps)
    assert (
        len(stamps) == 8784
        and stamps[0] == pd.Timestamp("2024-01-01")
        and stamps[-1] == pd.Timestamp("2024-12-31 23:00")
    )
    feb28 = (stamps.month == 2) & (stamps.day == 28)
    feb29 = (stamps.month == 2) & (stamps.day == 29)
    assert feb29.sum() == 24
    np.testing.assert_array_equal(air[feb29], air[feb28])  # 29 Feb repeats the weather of 28 Feb
    assert total_heat_W.shape == supply.shape == (len(types), 8784)
    # Annual energy kept (pyslpheat < 0.4.3 had a few tiny negative BDEW hours, which the app clips:
    # +0.2 kWh for HEF; since 0.4.3 there are none and the clip is only a guard)
    np.testing.assert_allclose(total_heat_W.sum(axis=1) / 1000, demands, rtol=1e-4)
    np.testing.assert_allclose(total_heat_W, heating_W + dhw_W)


# --- P_max: design heat load (space heating, daily mean at Normaußentemperatur) -------------------


def _with_design_load(p_max, demands=(100000.0,), types=None, **columns):
    n = len(demands)
    df = _buildings(types or ["HMF"] * n, ["03"] * n, list(demands))
    df["Normaußentemperatur"] = -15
    df["Adresse"] = [f"Markt {i + 1}" for i in range(n)]
    df["P_max"] = p_max
    for name, values in columns.items():
        df[name] = values
    return df


def _peak_kW(df):
    return generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)[4] / 1000


class TestDesignLoad:
    def test_changes_the_peak_and_keeps_the_annual_energy(self):
        df = _with_design_load([None, 40.0, 60.0], demands=[100000.0] * 3)
        _, total, heating, _, peak, *_ = generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)
        assert total.sum(axis=1) / 1000 == pytest.approx([100000.0] * 3, rel=1e-6)
        assert heating.sum(axis=1) / 1000 == pytest.approx([80000.0] * 3, rel=1e-6)
        assert peak / 1000 == pytest.approx([32.21, 48.89, 67.37], abs=0.01)

    def test_is_the_daily_mean_heating_at_the_design_temperature(self):
        # The coldest allocation temperature of the TRY as design temperature: that day's mean is P_max
        # (weekday factor of HMF is 1)
        from pyslpheat.bdew import calculate_allocation_temperature, calculate_daily_averages, import_TRY

        daily = np.round(calculate_daily_averages(import_TRY(_TRY)[0]), 1)
        coldest = float(calculate_allocation_temperature(daily).min())
        df = _with_design_load([40.0], Normaußentemperatur=[coldest])
        heating = generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)[2][0]
        assert heating.reshape(-1, 24).mean(axis=1).max() / 1000 == pytest.approx(40.0, rel=1e-3)

    @pytest.mark.parametrize("not_given", [None, float("nan"), "", " ", "None", "nan", 0, "0"])
    def test_empty_or_zero_means_not_given(self, not_given):
        without = _with_design_load([None]).drop(columns="P_max")
        expected = generate_profiles_from_csv(without, _TRY, "Datensatz", year=2023)
        actual = generate_profiles_from_csv(_with_design_load([not_given]), _TRY, "Datensatz", year=2023)
        for a, b in zip(actual, expected, strict=True):
            np.testing.assert_array_equal(a, b)

    def test_profile_without_p_max_is_frozen(self):
        assert _peak_kW(_with_design_load([None]))[0] == pytest.approx(32.21, abs=0.005)

    def test_text_from_the_building_table(self):
        assert _peak_kW(_with_design_load(["40"]))[0] == pytest.approx(48.89, abs=0.01)

    @pytest.mark.parametrize("no_demand", [0.0, float("nan")])
    def test_building_without_demand_stays_zero(self, no_demand):
        df = _with_design_load([60.0, 40.0], demands=[no_demand, 100000.0])
        peak = _peak_kW(df)
        assert peak[0] == 0.0
        assert peak[1] == pytest.approx(48.89, abs=0.01)

    def test_impossible_values_name_every_building(self):
        df = _with_design_load(
            [5.0, 40.0, 100000.0, -1.0, "viel", 30.0, 30.0],
            demands=[100000.0] * 7,
            WW_Anteil=[0.2, 0.2, 0.2, 0.2, 0.2, 1.0, 0.2],
            Normaußentemperatur=[-15.0] * 6 + [float("nan")],
        )
        with pytest.raises(ValueError) as error:
            generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)
        message = str(error.value)
        assert "Gebäude 1 (Markt 1): P_max = 5,0 kW ist zu klein" in message
        assert "Gebäude 2" not in message
        assert "Gebäude 3 (Markt 3): P_max = 100000,0 kW ist zu groß" in message
        assert "Gebäude 4 (Markt 4): P_max darf nicht negativ sein" in message
        assert "Gebäude 5 (Markt 5): P_max „viel“ ist keine Zahl" in message
        assert "Gebäude 6 (Markt 6): P_max ist eine Heizlast" in message
        assert "Gebäude 7 (Markt 7): P_max braucht eine Normaußentemperatur" in message

    def test_design_temperature_above_the_heating_limit(self):
        df = _with_design_load([40.0], Heizgrenztemperatur=[-20.0])
        with pytest.raises(ValueError, match=r"Gebäude 1 \(Markt 1\): .*wird nicht geheizt"):
            generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)

    def test_other_errors_are_not_blamed_on_p_max(self):
        df = _with_design_load([40.0])
        df["Subtyp"] = "99"
        with pytest.raises(ValueError, match="HMF99"):
            generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)


class TestDesignLoadNotes:
    def test_implausible_full_load_hours(self):
        df = _with_design_load([15.0, 40.0, 100.0, None, 60.0], demands=[100000.0] * 4 + [0.0])
        heating = generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)[2]
        low, high = design_load_notes(df, heating)
        assert low.startswith("Gebäude 1 (Markt 1): P_max = 15,0 kW ist sehr klein") and "5333" in low
        assert high.startswith("Gebäude 3 (Markt 3): P_max = 100,0 kW ist sehr groß") and "800 Voll" in high

    def test_vdi_4655_has_no_p_max(self):
        df = _with_design_load([15.0, None, -1.0], demands=[20000.0] * 3, types=["EFH"] * 3)
        heating = generate_profiles_from_csv(df, _TRY, "Datensatz", year=2023)[2]
        (note,) = design_load_notes(df, heating)
        assert "VDI 4655 nicht berücksichtigt: Gebäude 1 (Markt 1), Gebäude 3 (Markt 3)." in note
        df["P_max"] = None
        assert design_load_notes(df, heating) == []

    def test_no_column_no_notes(self):
        assert design_load_notes(_buildings(["HMF"], ["03"], [1000.0]), np.zeros((1, 8760))) == []
