<!--
 ! ╭───────────────────────────────────────────────────────────────────────────╮
 ! │ tools/co2emi/WARNING.md                              (updated 2026-12-11) │
 ! │                                                                           │
 ! │ Author:  Ramiro Checa-Garcia (KNMI)                                       │
 ! │ Purpose: Status of the tests of tools/co2emi (what was verified,          │
 ! │          what failed)                                                     │
 ! ╰───────────────────────────────────────────────────────────────────────────╯
-->

# WARNING: status of the CO2 aviation (2D) test files

These files are test cases, not a production configuration. This is what has been
verified so far (2026-12-11).

## Tests

OpenIFS 48r1 with HAMM7 + SimChem and one GHG tracer `CO2_GHG`, start 2020-01-01,
20 days in 2 legs of 10 days. Two legs check the emission pre-processing of each leg
and the restart.

| Case      | `.emi`                                      | Aviation (AVI)                            | Result                          |
|-----------|---------------------------------------------|-------------------------------------------|---------------------------------|
| surface   | `cmip7_m7_simchem_co2ghg-avi_sfc.emi`       | surface flux                              | OK                              |
| wellmixed | `cmip7_m7_simchem_co2ghg-avi_wellmixed.emi` | whole column (`LevelRange` 91 -> 1)       | OK                              |
| 2layers   | `cmip7_m7_simchem_co2ghg-avi_2layers.emi`   | `AltitudeRange` 0-9150 m and 9150-12200 m | OK                              |
| height    | `cmip7_m7_simchem_co2ghg-avi_8-12km.emi`    | `AltitudeRange` 8000-12000 m              | model FAILED (under evaluation) |

**height**: the pre-processing worked: its emission files pass the check (see below)
and are identical to those of the other cases; only the vertical profile in the
namelist differs. The model run failed: leg 1 stopped at step 17 (about 8 h of model
time) with a floating-point exception (NaN) in `GPNORM_GFL`. The cause is under
evaluation. Two possibilities:

- the vertical profile: all the aviation mass is put in a few model levels
  (8000-12000 m);
- a human error when launching the experiment (rerun pending).

## Emission files

`check_co2emi.py` compares, per leg and paramId, the emission GRIBs written by the
pre-processing with the NetCDF of the emicmip tars. In all four cases and both legs:
all CO2_GHG fields are 2D (surface), without missing values, and the mass of each
leg agrees with the NetCDF within 0.15 % (ratios 0.9994-1.0015). The namelist of
each case has the intended vertical profile.

## Known limitations

- **Stratospheric aerosol switched off.** `base_hamm7_simchem_co2_91.nml` (the
  namelist used in the tests) has `LCMIP_STRATAER_CMIP7=false` (temporal switch off);
  the base namelist without CO2 has `true`. Set it back to `true` for a realistic run.
- `CO2_GHG` starts at zero (no initial field: `IC=0` in the table, `NREQIN=0` in
  the namelist). The transport and the mass fixer then give negative values next to
  the emission peaks. A realistic run needs an initial field (paramId 210061).
- 2layers uses paramId 212250 for the upper band. In other configurations (TM5,
  CAMS) this paramId belongs to other species.

> **Level 91 is hardcoded (wellmixed).** `cmip7_m7_simchem_co2ghg-avi_wellmixed.emi`
> has `vertical_base_level=91`, the lowest level of L91; with L137 it must be 137.
> `{levels}` cannot be used there: oifsac calls `parse_emission_spec` with
> `-m levels` (`scripts/core/lib_icmcl_compo.sh`), which leaves `{levels}` unchanged,
> and only `src` and `pre*` options are filled later by `prep_compo_emis`. The
> namelist would keep `{levels}` and the model would fail. Possible solution: add
> `-D levels=$LEVELS` to the `parse_emission_spec` call in `lib_icmcl_compo.sh`
> (tested locally: the namelist then gets 91 or 137). As this depends on how
> `lib_icmcl_compo.sh` is set up in each oifsac, the value 91 is kept for now.
