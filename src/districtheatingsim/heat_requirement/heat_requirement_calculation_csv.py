"""
Heat demand profile generation from CSV building data.

Integrates VDI 4655 and BDEW calculation methods for batch processing
of building portfolios with temperature curves for district heating design.

:author: M.Eng. Jonas Pfeiffer
"""

import logging
import math

import numpy as np
import pandas as pd
from pyslpheat import bdew_calculate, vdi4655_calculate

from districtheatingsim.constants import ROOM_TEMPERATURE_C
from districtheatingsim.utilities.csv_schemas import validate_csv_columns

logger = logging.getLogger(__name__)

# Building type codes per calculation method. BDEW has residential profiles of its own
# (HEF single-family, HMF multi-family), so a project never needs to mix the two methods.
VDI4655_BUILDING_TYPES = frozenset({"EFH", "MFH"})
BDEW_BUILDING_TYPES = frozenset(
    {"HEF", "HMF", "GKO", "GHA", "GMK", "GBD", "GBH", "GWA", "GGA", "GBA", "GGB", "GPD", "GMF", "GHD"}
)

#: Plausible full-load hours of the space heating (heating energy / P_max) [h/a]. Rule of thumb, no
#: standard: the BDEW profiles without P_max have about 2900-3400 h.
HEATING_FULL_LOAD_HOURS_MIN = 1000.0
HEATING_FULL_LOAD_HOURS_MAX = 4000.0


def _building_label(data: pd.DataFrame, position: int) -> str:
    """``'Gebäude 3 (Markt 1)'``: row number as in the building table, address if there is one."""
    address = data["Adresse"].iloc[position] if "Adresse" in data.columns else None
    address = "" if address is None or pd.isna(address) else str(address).strip()
    return f"Gebäude {position + 1} ({address})" if address else f"Gebäude {position + 1}"


def _format_kw(value: float) -> str:
    return f"{value:.1f}".replace(".", ",") + " kW"


def _read_design_load(data: pd.DataFrame, position: int) -> float | None:
    """
    ``P_max`` of a building [kW]: the design heat load (DIN EN 12831), without hot water.

    :return: The value, or ``None`` if the column is missing, the cell is empty or 0
    :raises ValueError: If the value is negative or no number (German message without the building)
    """
    if "P_max" not in data.columns:
        return None
    raw = data["P_max"].iloc[position]
    if raw is None or pd.isna(raw) or str(raw).strip().lower() in ("", "none", "nan"):
        return None
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f"P_max „{raw}“ ist keine Zahl.")
    if value < 0:
        raise ValueError(f"P_max darf nicht negativ sein ({_format_kw(value)}).")
    return value or None


def _explain_design_load_error(
    error: ValueError, design_load_kW: float, annual_heat_kWh: float, dhw_share: float
) -> str | None:
    """German reason why pyslpheat cannot meet ``P_max``, or ``None`` if the error has another cause."""
    text = str(error)
    if "below the minimum" in text:
        mean_kW = annual_heat_kWh * (1 - dhw_share) / 8760 if 0 <= dhw_share <= 1 else annual_heat_kWh / 8760
        return (
            f"P_max = {_format_kw(design_load_kW)} ist zu klein für den Wärmebedarf von {annual_heat_kWh:.0f} kWh/a "
            f"(im Jahresmittel {_format_kw(mean_kW)})."
        )
    if "exceeds the maximum" in text:
        return f"P_max = {_format_kw(design_load_kW)} ist zu groß für den Wärmebedarf von {annual_heat_kWh:.0f} kWh/a."
    if "dhw_share=1" in text:
        return "P_max ist eine Heizlast, bei einem WW_Anteil von 1 gibt es aber keine Raumheizung."
    if "h_T_heating at design_temperature" in text:
        return "Bei der Normaußentemperatur wird nicht geheizt. Heizgrenztemperatur und Normaußentemperatur prüfen."
    return None


def design_load_notes(data: pd.DataFrame, heating_heat_W: np.ndarray, calc_method: str = "Datensatz") -> list[str]:
    """
    German notes on ``P_max`` values that have no effect or do not fit the annual heat demand.

    :param data: Building data the profiles were calculated from
    :type data: pd.DataFrame
    :param heating_heat_W: Hourly space heating of every building [W] (from :func:`generate_profiles_from_csv`)
    :type heating_heat_W: np.ndarray
    :param calc_method: Calculation method of the profiles
    :type calc_method: str
    :return: One note for a VDI 4655 portfolio with ``P_max``; for BDEW one per building whose full-load
             hours of the space heating are outside ``HEATING_FULL_LOAD_HOURS_MIN`` … ``_MAX``
    :rtype: list[str]
    """
    if "P_max" not in data.columns:
        return []

    if resolve_calculation_method(data["Gebäudetyp"].values, calc_method) == "VDI4655":
        given = []
        for position in range(len(data)):
            try:
                is_given = _read_design_load(data, position) is not None
            except ValueError:  # invalid, but not used either
                is_given = True
            if is_given:
                given.append(_building_label(data, position))
        if not given:
            return []
        listed = ", ".join(given[:5]) + (f" und {len(given) - 5} weitere" if len(given) > 5 else "")
        return [f"P_max wirkt nur bei BDEW-Profilen und wurde bei VDI 4655 nicht berücksichtigt: {listed}."]

    notes = []
    for position in range(len(data)):
        design_load_kW = _read_design_load(data, position)
        heating_kWh = float(np.sum(heating_heat_W[position])) / 1000
        if design_load_kW is None or heating_kWh <= 0:
            continue
        hours = heating_kWh / design_load_kW
        if hours < HEATING_FULL_LOAD_HOURS_MIN:
            reason = "sehr groß"
        elif hours > HEATING_FULL_LOAD_HOURS_MAX:
            reason = "sehr klein"
        else:
            continue
        notes.append(
            f"{_building_label(data, position)}: P_max = {_format_kw(design_load_kW)} ist {reason} für den "
            f"Wärmebedarf ({hours:.0f} Vollbenutzungsstunden der Heizung, üblich sind etwa "
            f"{HEATING_FULL_LOAD_HOURS_MIN:.0f} bis {HEATING_FULL_LOAD_HOURS_MAX:.0f})."
        )
    return notes


def resolve_calculation_method(building_types, calc_method: str) -> str:
    """
    Return the one calculation method used for all buildings of a portfolio.

    In ``'Datensatz'`` mode the method follows from the building types: VDI 4655 if all
    buildings are EFH/MFH, BDEW if all are BDEW types. The two methods are never mixed —
    their profiles differ in resolution and methodology (BACKLOG C42); residential buildings
    in a BDEW project use HEF/HMF.

    :param building_types: ``Gebäudetyp`` of every building
    :type building_types: Iterable[str]
    :param calc_method: ``'Datensatz'``, ``'VDI4655'`` or ``'BDEW'``
    :type calc_method: str
    :return: ``'VDI4655'`` or ``'BDEW'`` (an explicit method is returned unchanged)
    :rtype: str
    :raises ValueError: If ``'Datensatz'`` finds unknown types or both VDI 4655 and BDEW types
    """
    if calc_method != "Datensatz":
        return calc_method

    types = {str(t).strip() for t in building_types}
    unknown = sorted(types - VDI4655_BUILDING_TYPES - BDEW_BUILDING_TYPES)
    if unknown:
        # German: the message reaches the user (UT-M1); an empty cell reads as "nan"
        raise ValueError(
            f"Unbekannte Gebäudetypen: {', '.join(unknown)}"
            + (" („nan“ = Gebäudetyp nicht ausgefüllt)" if "nan" in unknown else "")
            + f". Erlaubt sind VDI-4655-Typen ({', '.join(sorted(VDI4655_BUILDING_TYPES))}) oder BDEW-Typen "
            f"({', '.join(sorted(BDEW_BUILDING_TYPES))}); die Gebäudeliste bearbeiten Sie im Tab „Projektdefinition“."
        )
    vdi = sorted(types & VDI4655_BUILDING_TYPES)
    bdew = sorted(types & BDEW_BUILDING_TYPES)
    if vdi and bdew:
        raise ValueError(
            f"Die Gebäudeliste mischt VDI-4655-Typen ({', '.join(vdi)}) mit BDEW-Typen ({', '.join(bdew)}). "
            "Ein Projekt rechnet nur mit einem Verfahren: für Wohngebäude in einem BDEW-Projekt HEF "
            "(Einfamilienhaus) oder HMF (Mehrfamilienhaus) statt EFH/MFH verwenden."
        )
    return "VDI4655" if vdi else "BDEW"


def _quarter_hours_to_hourly(values_kWh: np.ndarray) -> np.ndarray:
    """
    Sum quarter-hourly energies [kWh per 15 min] to hourly energies [kWh per h = mean kW].

    :param values_kWh: Quarter-hourly values; the length must be a multiple of 4
    :type values_kWh: np.ndarray
    :return: Hourly values, a quarter of the length; the total energy is preserved
    :rtype: np.ndarray
    """
    return np.asarray(values_kWh, dtype=float).reshape(-1, 4).sum(axis=1)


def _easter_sunday(year: int) -> pd.Timestamp:
    """
    Compute Easter Sunday for a given year using the Anonymous Gregorian algorithm.

    :param year: Four-digit year
    :type year: int
    :return: Easter Sunday date
    :rtype: pd.Timestamp
    """
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    month = (h + ll - 7 * m + 114) // 31
    day = ((h + ll - 7 * m + 114) % 31) + 1
    return pd.Timestamp(year=year, month=month, day=day)


def _german_national_holidays(year: int) -> np.ndarray:
    """
    Return German national public holidays for *year* as a ``datetime64[D]`` array.

    Includes only holidays that apply across all Bundesländer.

    :param year: Four-digit year
    :type year: int
    :return: Array of holiday dates
    :rtype: numpy.ndarray
    """
    easter = _easter_sunday(year)
    dates = [
        pd.Timestamp(year, 1, 1),  # Neujahr
        easter - pd.Timedelta(days=2),  # Karfreitag
        easter + pd.Timedelta(days=1),  # Ostermontag
        pd.Timestamp(year, 5, 1),  # Tag der Arbeit
        easter + pd.Timedelta(days=39),  # Christi Himmelfahrt
        easter + pd.Timedelta(days=50),  # Pfingstmontag
        pd.Timestamp(year, 10, 3),  # Tag der Deutschen Einheit
        pd.Timestamp(year, 12, 25),  # 1. Weihnachtstag
        pd.Timestamp(year, 12, 26),  # 2. Weihnachtstag
    ]
    return np.array([d.date() for d in dates], dtype="datetime64[D]")


def generate_profiles_from_csv(
    data: pd.DataFrame,
    TRY: str,
    calc_method: str,
    year: int = 2023,
    climate_zone: str = "9",
    number_people_household: int = 2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Generate heat demand profiles from CSV building data.

    :param data: Building data with required columns (Wärmebedarf, Gebäudetyp, Subtyp,
                 WW_Anteil, Normaußentemperatur, VLT_max, RLT_max, Steigung_Heizkurve)
                 and optional BDEW columns (Heizgrenztemperatur, Heizexponent, P_max).
    :type data: pd.DataFrame
    :param TRY: Path to Test Reference Year weather data file
    :type TRY: str
    :param calc_method: Calculation method ('Datensatz', 'VDI4655', or 'BDEW')
    :type calc_method: str
    :param year: Year for profile calculation (affects weekday/holiday pattern and TRY mapping),
                 defaults to 2023
    :type year: int
    :param climate_zone: VDI 4655 climate zone ("1" … "15", the DWD TRY regions), defaults to "9"
    :type climate_zone: str
    :param number_people_household: VDI 4655 persons per household, defaults to 2
    :type number_people_household: int
    :return: Tuple of (time_steps, total_heat_W, heating_heat_W, warmwater_heat_W, max_heat_W,
             supply_temp, return_temp, air_temp)
    :rtype: Tuple[np.ndarray, ...]
    :raises KeyError: If required CSV columns are missing
    :raises ValueError: If data types are invalid, or ``P_max`` cannot be met with the annual heat
        demand (one German message naming all buildings concerned)
    :raises FileNotFoundError: If TRY file not found

    .. note::
        'Datensatz' mode selects one method for all buildings from their types (see
        :func:`resolve_calculation_method`): VDI 4655 if all are EFH/MFH, BDEW otherwise;
        mixing both raises ``ValueError``. VDI 4655 profiles (quarter-hourly in pyslpheat) are
        summed to hourly values like BDEW, so every profile has one value per hour.
        Optional BDEW columns (Heizgrenztemperatur, Heizexponent, P_max) are read
        per building if present; missing values fall back to pyslpheat defaults.

        ``P_max`` is the design heat load [kW] (DIN EN 12831): space heating without hot water, as
        daily mean at ``Normaußentemperatur``. The annual demand is kept, the hourly peak is usually
        higher than ``P_max``. Empty or 0 means not given; it is ignored for buildings without demand
        and by VDI 4655 (see :func:`design_load_notes`).
    """
    # Fail up front with one clear message naming every missing required column,
    # instead of an opaque KeyError deep in the calculation (BACKLOG D4 step 4).
    validate_csv_columns(data, "building")

    holidays = _german_national_holidays(year)

    # Project settings since UT-H9; both were fixed to zone 9 and 2 persons for every project
    climate_zone = str(climate_zone)
    # Extract and validate CSV data
    try:
        YEU_total_heat_kWh = data["Wärmebedarf"].values.astype(float)
        data["Gebäudetyp"].values.astype(str)
        data["Subtyp"].values.astype(str)
        data["WW_Anteil"].values.astype(float)
        data["Normaußentemperatur"].values.astype(float)
    except KeyError as e:
        raise KeyError(f"Missing column in CSV: {e}. Please check CSV file completeness.") from e
    except ValueError as e:
        raise ValueError(f"Invalid data types in CSV: {e}. Please ensure data is correctly formatted.") from e

    # Initialize result containers
    total_heat_W = []
    heating_heat_W = []
    warmwater_heat_W = []
    max_heat_requirement_W = []
    yearly_time_steps = None
    design_load_problems = []

    # One method for the whole portfolio — VDI 4655 and BDEW are never mixed (BACKLOG C42)
    current_calc_method = resolve_calculation_method(data["Gebäudetyp"].values, calc_method)

    # Process each building in the dataset
    for idx, YEU in enumerate(YEU_total_heat_kWh):
        current_building_type = str(data.at[idx, "Gebäudetyp"]).strip()
        current_subtype = str(data.at[idx, "Subtyp"])
        current_ww_demand = float(data.at[idx, "WW_Anteil"])

        # A building with no (or invalid/NaN) annual demand contributes an all-zero profile.
        # pyslpheat rejects annual_heat_kWh <= 0, so we still call it with a 1 kWh placeholder to
        # obtain the correctly-shaped time steps + temperatures, then zero the demand arrays below.
        zero_demand = not (float(YEU) > 0)

        # Execute appropriate calculation method
        if current_calc_method == "VDI4655":
            # Split total demand into heating and hot water components.
            if zero_demand:
                heating, hot_water = 1.0, 1.0  # placeholder shape; zeroed after the call
            else:
                heating = YEU * (1 - current_ww_demand)
                hot_water = YEU * current_ww_demand

            # Calculate VDI 4655 profiles via pyslpheat
            df_vdi = vdi4655_calculate(
                annual_heating_kWh=heating,
                annual_dhw_kWh=hot_water,
                annual_electricity_kWh=1,  # placeholder; electricity not used downstream
                building_type=current_building_type,
                number_people_household=number_people_household,
                year=year,
                climate_zone=climate_zone,
                TRY=TRY,
                holidays=holidays,
            )
            # pyslpheat's VDI 4655 profiles are quarter-hourly; the rest of the app is hourly.
            # Sum each hour's four quarter-hours: kWh per hour = mean kW (energy preserving).
            # They used to be passed on as 35 040 "hours" (4× the energy, only Jan–Mar simulated).
            yearly_time_steps = df_vdi.index.values[::4]
            hourly_heat_demand_total_kW = _quarter_hours_to_hourly(df_vdi["Q_total_kWh"].values)
            hourly_heat_demand_heating_kW = _quarter_hours_to_hourly(df_vdi["Q_heat_kWh"].values)
            hourly_heat_demand_warmwater_kW = _quarter_hours_to_hourly(df_vdi["Q_dhw_kWh"].values)
            # temperature is hourly in TRY; VDI DataFrame repeats each value 4 times
            hourly_air_temperatures = df_vdi["temperature_C"].values[::4]

        elif current_calc_method == "BDEW":
            # Read optional per-building BDEW parameters (None → pyslpheat uses its defaults)
            heating_limit_temp = (
                float(data.at[idx, "Heizgrenztemperatur"])
                if "Heizgrenztemperatur" in data.columns and pd.notna(data.at[idx, "Heizgrenztemperatur"])
                else None
            )
            heating_exponent = (
                float(data.at[idx, "Heizexponent"])
                if "Heizexponent" in data.columns and pd.notna(data.at[idx, "Heizexponent"])
                else 1.0
            )
            # Design heat load; not for a zero-demand building: no profile with 1 kWh/a can meet it
            design_load_kW = None
            design_temperature = None
            if not zero_demand:
                try:
                    design_load_kW = _read_design_load(data, idx)
                except ValueError as e:
                    design_load_problems.append(f"{_building_label(data, idx)}: {e}")
                    continue
            if design_load_kW is not None:
                design_temperature = float(data.at[idx, "Normaußentemperatur"])
                if not math.isfinite(design_temperature):
                    design_load_problems.append(
                        f"{_building_label(data, idx)}: P_max braucht eine Normaußentemperatur."
                    )
                    continue

            # Calculate BDEW profiles via pyslpheat (1 kWh placeholder for a zero-demand building).
            try:
                df_bdew = bdew_calculate(
                    annual_heat_kWh=(1.0 if zero_demand else YEU),
                    profile_type=current_building_type,
                    subtype=current_subtype,
                    TRY_file_path=TRY,
                    year=year,
                    dhw_share=current_ww_demand,
                    heating_limit_temp=heating_limit_temp,
                    heating_exponent=heating_exponent,
                    peak_design_kW=design_load_kW,
                    design_temperature=design_temperature,
                )
            except ValueError as e:
                reason = (
                    _explain_design_load_error(e, design_load_kW, YEU, current_ww_demand)
                    if design_load_kW is not None
                    else None
                )
                if reason is None:
                    raise
                # Go on, so that one message names every building concerned
                design_load_problems.append(f"{_building_label(data, idx)}: {reason}")
                continue
            yearly_time_steps = df_bdew.index.values
            hourly_heat_demand_total_kW = df_bdew["Q_total_kWh"].values
            hourly_heat_demand_heating_kW = df_bdew["Q_heat_kWh"].values
            hourly_heat_demand_warmwater_kW = df_bdew["Q_dhw_kWh"].values
            hourly_air_temperatures = df_bdew["temperature_C"].values

        # A zero-demand building keeps the time steps + temperatures but an all-zero profile.
        if zero_demand:
            hourly_heat_demand_total_kW = np.zeros_like(hourly_heat_demand_total_kW)
            hourly_heat_demand_heating_kW = np.zeros_like(hourly_heat_demand_heating_kW)
            hourly_heat_demand_warmwater_kW = np.zeros_like(hourly_heat_demand_warmwater_kW)

        # Ensure non-negative demand values (clip physical impossible negative values)
        hourly_heat_demand_total_kW = np.clip(hourly_heat_demand_total_kW, 0, None)
        hourly_heat_demand_heating_kW = np.clip(hourly_heat_demand_heating_kW, 0, None)
        hourly_heat_demand_warmwater_kW = np.clip(hourly_heat_demand_warmwater_kW, 0, None)

        # Convert to Watts and store results
        total_heat_W.append(hourly_heat_demand_total_kW * 1000)
        heating_heat_W.append(hourly_heat_demand_heating_kW * 1000)
        warmwater_heat_W.append(hourly_heat_demand_warmwater_kW * 1000)
        max_heat_requirement_W.append(np.max(hourly_heat_demand_total_kW * 1000))

    if design_load_problems:
        listed = design_load_problems[:15]
        if len(design_load_problems) > len(listed):
            listed.append(f"… und {len(design_load_problems) - len(listed)} weitere.")
        raise ValueError(
            "P_max (Heizlast ohne Warmwasser bei Normaußentemperatur) passt nicht zu den Gebäudedaten:\n\n"
            + "\n".join(listed)
            + "\n\nWerte in der Gebäudetabelle korrigieren oder P_max leer lassen."
        )

    # Convert lists to numpy arrays for efficient processing
    total_heat_W = np.array(total_heat_W)
    heating_heat_W = np.array(heating_heat_W)
    warmwater_heat_W = np.array(warmwater_heat_W)
    max_heat_requirement_W = np.array(max_heat_requirement_W)

    # Calculate supply and return temperature curves
    supply_temperature_curve, return_temperature_curve = calculate_temperature_curves(data, hourly_air_temperatures)

    return (
        yearly_time_steps,
        total_heat_W,
        heating_heat_W,
        warmwater_heat_W,
        max_heat_requirement_W,
        supply_temperature_curve,
        return_temperature_curve,
        hourly_air_temperatures,
    )


def calculate_temperature_curves(
    data: pd.DataFrame, hourly_air_temperatures: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """
    Calculate supply and return temperature curves for district heating systems.

    :param data: Building data (VLT_max, RLT_max, Steigung_Heizkurve, Normaußentemperatur)
    :type data: pd.DataFrame
    :param hourly_air_temperatures: Hourly outdoor temperature [°C]
    :type hourly_air_temperatures: np.ndarray
    :return: Tuple of (supply_temperature_curve, return_temperature_curve)
    :rtype: Tuple[np.ndarray, np.ndarray]

    .. note::
        Weather-compensated curves: T_supply = T_max + slope × (T_outdoor - T_design), return =
        supply - (VLT_max - RLT_max); both not below ``ROOM_TEMPERATURE_C``.
    """
    # Extract heating system parameters from building data
    supply_temperature_buildings = data["VLT_max"].values.astype(float)
    return_temperature_buildings = data["RLT_max"].values.astype(float)
    slope = -data["Steigung_Heizkurve"].values.astype(float)  # Negative for decreasing curve
    min_air_temperatures = data["Normaußentemperatur"].values.astype(float)

    # Initialize temperature curve containers
    supply_temperature_curve = []
    return_temperature_curve = []

    # Calculate system temperature difference (constant for each building)
    dT = np.expand_dims(supply_temperature_buildings - return_temperature_buildings, axis=1)

    # Generate supply temperature curves for each building
    for st, s, min_air_temperature in zip(supply_temperature_buildings, slope, min_air_temperatures, strict=False):
        # Apply heating curve equation
        st_curve = np.where(
            hourly_air_temperatures <= min_air_temperature,
            st,  # Maximum temperature at/below design conditions
            st + (s * (hourly_air_temperatures - min_air_temperature)),  # Modulated temperature above design
        )
        supply_temperature_curve.append(st_curve)

    # Convert to numpy arrays for efficient operations
    supply_temperature_curve = np.array(supply_temperature_curve)

    # Calculate return temperature curves (constant spread from supply)
    return_temperature_curve = supply_temperature_curve - dT

    # Not below room temperature: the linear curve ran far below it in summer (VLT_max 70 °C,
    # slope 1.5, design -15 °C: supply 2.5 °C and return -12.5 °C at 30 °C outside)
    return (
        np.maximum(supply_temperature_curve, ROOM_TEMPERATURE_C),
        np.maximum(return_temperature_curve, ROOM_TEMPERATURE_C),
    )
