# Source and produced datasets: notes and limitations

What is worth knowing about the data in the tars.

## How the data are built

- **Surface NMVOC and the speciated VOCs describe the same emissions**: use one or the
  other, never both. In ScenarioMIP the bulk NMVOC equals the sum of the 23 VOCs (checked,
  ratio 1.0000); in historical `d-ec3` the bulk NMVOC is the official CEDS file. VOC10
  and VOC11 do not exist in CMIP7.
- **ScenarioMIP years between the raw years are interpolated.** The IIASA files hold
  2022-2025 and then every fifth year. The years in between are interpolated linearly,
  month by month, as input4MIPs asks; their files carry an `interpolated` attribute.
  They are plausible, not real: no single-year events.
- **Historical biomass-burning CO2 has a peat part.** Besides the total `bbALL`, the CO2
  file holds `bbPEAT`. Use `bbALL` for the total; never add `bbPEAT` to it.
- **Historical `d-ec3` uses the complete CEDS 2025-04-18 data**: official CO2 aviation
  (with a real 2023) and the official bulk surface NMVOC.

## Mass convention of the VOCs: checked against the raw files

The CEDS speciated VOCs and the BB4CMIP7 biomass-burning VOCs are both given as mass of
the compound (`kg m-2 s-1`), not as mass of carbon: CEDS writes `VOC_name` and
`molecular_weight` in each file, BB4CMIP7 writes the `molecular_weight` of the
variable. The bulk CEDS NMVOC has `reporting_unit = "Mass flux of NMVOC (total mass
emitted)"`, and the bulk biomass-burning NMVOCbulk is the sum of the 25 biomass-burning
VOCs (checked, ratio 1.000). So the same compound under two names can be added.

The global totals written in the raw-file attributes (`global_total_emission_1750` in
CEDS, `annual_total_first_year_Tg_yr` in BB4CMIP7) equal the totals of the produced
tars (emissions_stats CSVs), historical 1750, Tg/yr:

| Compound | CEDS anthropogenic | MW (g/mol) | Attribute | Tars | BB4CMIP7 biomass burning | MW (g/mol) | Attribute | Tars |
|----------|--------------------|-----------:|----------:|-----:|--------------------------|-----------:|----------:|-----:|
| ethane   | VOC02              | 30         | 0.56      | 0.56 | C2H6                     | 30.07      | 2.85      | 2.85 |
| propane  | VOC03              | 44         | 0.24      | 0.24 | C3H8                     | 44.1       | 0.54      | 0.54 |
| ethene   | VOC07              | 28         | 0.58      | 0.58 | C2H4                     | 28.05      | 3.57      | 3.58 |
| propene  | VOC08              | 42         | 0.47      | 0.47 | C3H6                     | 42.08      | 2.97      | 2.97 |
| ethyne   | VOC09              | 26         | 0.42      | 0.42 | C2H2                     | 26.04      | 0.95      | 0.95 |
| benzene  | VOC13              | 78         | 0.67      | 0.67 | C6H6                     | 78.11      | 1.14      | 1.14 |
| toluene  | VOC14              | 92         | 0.29      | 0.29 | C7H8                     | 92.14      | 0.56      | 0.56 |
| xylene   | VOC15              | 106        | 0.09      | 0.09 | C8H10                    | 106.17     | 0.18      | 0.18 |
| methanal | VOC21              | 30         | 0.10      | 0.10 | CH2O                     | 30.03      | 3.97      | 3.98 |
| NMVOC    | NMVOC              | -          | 7.25      | 7.25 | NMVOCbulk                | -          | 53.60     | 53.68|

The last digit can differ (rounding, days of each month). ScenarioMIP-m, ethane
(`global_total_emissions_2022` / `_2100`): VOC02 4.63 / 1.61 in the attributes, 4.64 /
1.62 in the tars; NMVOC-C2H6 3.37 / 2.41, and 3.37 / 2.40. C8H10 of biomass burning may
include ethylbenzene besides the xylenes. VOC01, VOC22, VOC23 and VOC24 are groups that
only partly match biomass-burning species: they cannot be paired.

## Limitations

- **CH4 aviation is zero**: the maximum over time, space and levels is exactly 0 in both
  CEDS 2025-04-18 files and in IIASA-IAMC-h-1-1-2 and m-1-1-2 (checked with `cdo`,
  year by year; l and vl not checked, expected the same). The files are processed for
  completeness. Every other aviation species (BC, OC, SO2, NMVOC, CO2, CO, NH3, NOx,
  N2O) is not zero (historical, checked 2000-2023).
- **Historical CH4 and N2O of aviation and of solid biofuel start in 1970** (CEDS);
  earlier tars have no such files, nor the `anthro-surf-ecearth` files of CH4 and N2O
  (derived from the solid biofuel). The other species of aviation and solid biofuel, and
  surface CH4 and N2O, cover 1750-2023.
- **Legacy tars `c` and `c-ec3`: CO2 biomass burning is not the total** (peat only in
  `c`, wrong scaling in `c-ec3`). Use `d-ec3`.
- **ScenarioMIP aviation is read from IIASA 1-1-2, not 1-1-1**: the 1-1-1 aviation has a
  wrong seasonal cycle, corrected in 1-1-2.
- **The IIASA files carry global attributes copied from CEDS** (`time_range`, `history`,
  `global_total_emission_2000`). Trust `start_date`, `end_date` and the time axis.
- **ScenarioMIP biomass burning has no CO2.**

## OpenIFS pre-processor

- **GRIB parameter numbers**: a new tracer needs a number that does not clash with the
  others; see the `paramid` entries of the `.emi` files in `doc/emis_spec/`.
- **Error messages** of `cdo` differ between versions for the same problem; some
  versions reset an unknown paramId to zero.
- **Time interpolation** anchors each month on its 15th day.
- **Fire emissions at the surface**: in OpenIFS, fire emissions are done at the surface,
  as 3D emissions are currently under revision.
