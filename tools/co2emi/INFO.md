<!--
 ! ╭───────────────────────────────────────────────────────────────────────────╮
 ! │ tools/co2emi/INFO.md                                 (updated 2026-12-11) │
 ! │                                                                           │
 ! │ Author:  Ramiro Checa-Garcia (KNMI)                                       │
 ! │ Purpose: Test files for CO2 with aviation as a 2D emission (CO2_GHG):     │
 ! │          what each file is and summary of the emission check              │
 ! ╰───────────────────────────────────────────────────────────────────────────╯
-->

# co2emi: CO2 with aviation as a 2D emission (test files)

Test cases to emit the CMIP7 aviation CO2 (anthro-air, 25 levels) as a 2D field in
OpenIFS, with the GHG tracer `CO2_GHG`. Status of the tests: see `WARNING.md`.


## Files Provided

| File                                        | Content                                                    |
|---------------------------------------------|------------------------------------------------------------|
| `cmip7_m7_simchem_co2ghg-avi_sfc.emi`       | AVI emitted at the surface                                 |
| `cmip7_m7_simchem_co2ghg-avi_8-12km.emi`    | AVI between 8000 and 12000 m (`AltitudeRange`)             |
| `cmip7_m7_simchem_co2ghg-avi_wellmixed.emi` | AVI in the whole column (`LevelRange` 91 -> 1)             |
| `cmip7_m7_simchem_co2ghg-avi_2layers.emi`   | AVI levels 1-15 at 0-9150 m, levels 16-25 at 9150-12200 m  |
| `base_hamm7_simchem_co2_91.nml`             | base namelist with the tracer `CO2_GHG` (`NGHG=1`)         |
| `table_SimChem_CO2_ver19.9.txt`             | tracer table: SimChem (SO2) + `CO2_GHG`                    |
| `check_co2emi.py`                           | checks the emission GRIBs against the NetCDF of the tars   |

## Emission netcdfs involved 

The `.emi` files read all the CO2 emissions of the CMIP7 historical tars
(`CMIP7hist-2025-04-18d-ec3_{year}.tar`) into the tracer `CO2_GHG`:

| File in the tar                                             | Content                          |
|-------------------------------------------------------------|----------------------------------|
| `CMIP7hist-2025-04-18d-ec3_05x05_anthro-surf_CO2_{year}.nc` | anthropogenic surface, 8 sectors |
| `CMIP7hist-2025-04-18d-ec3_05x05_anthro-air_CO2_{year}.nc`  | aviation (AVI), 25 levels        |
| `CMIP7hist-2025-04-18d-ec3_025x025_bburning_CO2_{year}.nc`  | biomass burning                  |

For biomass burning the variable `bbPEAT` (peat fires only) is used, not `bbALL`
(as in `doc/emis_spec/cmip7_m7_simchem_co2-bbPEAT.emi`). The file names use `CO2`
(`_tag=CO2`). 

Note that we are able to differentiate which file use for which species by using:

```
species!=CO2_GHG, sector=biomass_burning: src=...bburning_{xfvar|_tag|species}_{year}.nc, preconvert=cdo_grib1:bbALL, ...
species=CO2_GHG,  sector=biomass_burning: src=...bburning_{xfvar|_tag|species}_{year}.nc, preconvert=cdo_grib1:bbPEAT, ...

species!=CO2_GHG, sector=AVI: vertical_profile_type=3D, src=...anthro-air_..., preconvert=cdo_grib2:..., ...
species=CO2_GHG,  sector=AVI: paramid=212253, _tag=CO2, src=...anthro-air_..., preconvert=cdo_grib1:AVI:-vertsum, ...
```

`species!=CO2_GHG` applies the line to every species except `CO2_GHG`;
`species=CO2_GHG` (or `==`) only to `CO2_GHG`. Without `species!=CO2_GHG` the generic
line would also give `CO2_GHG` a second `src`, and the pre-processing stops with
"multiple values for setting".

The aviation is summed over its 25 levels (`preconvert=cdo_grib1:AVI:-vertsum`) 
and emitted with the vertical profile of each case:

| Case      | AVI paramId     | Vertical profile in the namelist                  |
|-----------|-----------------|---------------------------------------------------|
| surface   | 212253          | Surface (default)                                 |
| 8-12km    | 212253          | `AltitudeRange` 8000-12000 m                      |
| wellmixed | 212253          | `LevelRange` 91 -> 1                              |
| 2layers   | 212253 / 212250 | `AltitudeRange` 0-9150 m / 9150-12200 m           |

> **Level 91 is hardcoded (wellmixed).** `cmip7_m7_simchem_co2ghg-avi_wellmixed.emi`
> has `vertical_base_level=91`, the lowest level of L91; with L137 it must be 137.
> `{levels}` cannot be used there: oifsac calls `parse_emission_spec` with
> `-m levels` (`scripts/core/lib_icmcl_compo.sh`), which leaves `{levels}` unchanged,
> and only `src` and `pre*` options are filled later by `prep_compo_emis`. The
> namelist would keep `{levels}` and the model would fail. Possible solution: add
> `-D levels=$LEVELS` to the `parse_emission_spec` call in `lib_icmcl_compo.sh`
> (tested locally: the namelist then gets 91 or 137). As this depends on how
> `lib_icmcl_compo.sh` is set up in each oifsac, the value 91 is kept for now.

How is the emission relocated is described just in the emission specification files
but additional information is needed:

### Tables

To be read CO2 we need it described as one species in the table file, as the
configuration M7+SimChem was the one evaluated in testing we have created:

`table_SimChem_CO2_ver19.9.txt`

for other like M7+TM5 we can proceed in a similar way but we need to be careful
about GRIBNUMERS to avoid any conflict with other TM5 species.

### Nameslist 

The namelist also need to be updated, in the testing with M7+SimChem, it is 
added CO2 in the list of species YGHG, therefore a new block with this information
was added in file:

`table_SimChem_CO2_ver19.9.txt`

## Other aviation species

Only `CO2_GHG` has aviation as a 2D emission. In these `.emi` files no other species
has an aviation (`sector=AVI`) paramId, so only CO2 is emitted from aviation.

The files keep the generic 3D aviation line for all other species:

```
species!=CO2_GHG, sector=AVI: vertical_profile_type=3D, src=...anthro-air_..., preconvert=cdo_grib2:..., ...
```

If aviation is added for another species that species is emitted in 3D through 
this line, not as 2D. The same holds for a file of another chemistry scheme 
(e.g. TM5, with more aviation species) made from these: only `CO2_GHG` is 
pre-processed as 2D.


## Check of the emission files

```bash
python3 check_co2emi.py -e EXPID -p EXPS_PATH [-t TARDIR]
```

Example: experiment `co2e`, experiments under `<exps-path>` (so `<exps-path>/co2e/runs/`
and `<exps-path>/co2e/chem_ic/` exist). From an empty work directory:

```bash
python3 check_co2emi.py -e co2e -p <exps-path>
```

| Directory                   | Read by the script | Files                                                                                       |
|-----------------------------|--------------------|---------------------------------------------------------------------------------------------|
| `<exps-path>/co2e/chem_ic/` | yes                | `compo_sfc-<start>_em` (2D emission GRIBs, one per leg)                                     |
|                             |                    | `compo_emis.namelist-<start>-<end>` (emission namelist, one per leg: AVI paramIds, profile) |
|                             |                    | `compo_3D-<start>_em` (3D emission GRIBs, if any: AVI paramIds must not be there)           |
| `<exps-path>/co2e/runs/`    | no                 | model run and logs (e.g. `log/001/NODE.001_01`), not used by the script                     |

`<start>` and `<end>` are the dates of the leg as YYYYMMDDHH (e.g.
`compo_sfc-2020010100_em`, `compo_emis.namelist-2020010100-2020011100`).


### Warning!!

The NetCDF are extracted from `CMIP7hist-2025-04-18d-ec3_<year>.tar` (`<year>` from the
dates of the GRIB). The tar name and the ECFS directory are hardcoded in the script
(`TAR_PREFIX` and `ECFS_DIR`), set to the `src` of these `.emi` files; the script does not read the
`.emi`. If the source in the `.emi` changes, the script must be changed too. The tar is taken,
in this order, from the directory given with `-t`, from the work directory, or copied
with `ecp` from `ec:/nldac/emissions/cmip7hist/` into the work directory. A NetCDF
already extracted in the work directory (previous run) is reused.

`chem_ic/` holds the emission GRIBs (`compo_sfc-*_em`) and namelists
(`compo_emis.namelist-*`) written by the pre-processing; other names with `-g`, `-n`,
`-m` (see the header of the script). cdo and ecCodes are checked at start. Per file and paramId it gives the number of
messages, level type, dates, missing values, min/max, and the mass (Tg) of the GRIB
against the mass expected from the NetCDF (monthly means interpolated in time as the
pre-processing does).

Result for the four test experiments (2020-01-01 to 2020-01-21, legs of 10 days).
All paramIds: 11 messages per leg, level type `sfc`, no missing values. The emission
files of the four cases are identical except for AVI in 2layers.

| paramId | Sector             | Leg 1 (Tg) | Ratio  | Leg 2 (Tg) | Ratio  |
|---------|--------------------|-----------:|-------:|-----------:|-------:|
| 216101  | AGR                | 0          | -      | 0          | -      |
| 216102  | ENE                | 534.88     | 1.0000 | 513.98     | 1.0001 |
| 216103  | IND                | 257.09     | 0.9995 | 245.33     | 0.9996 |
| 216104  | RCO                | 189.24     | 1.0014 | 187.15     | 1.0015 |
| 216105  | SHP                | 22.67      | 1.0005 | 21.98      | 1.0005 |
| 216106  | WST                | 1.55       | 0.9994 | 1.56       | 0.9994 |
| 216107  | TRA                | 194.52     | 1.0004 | 195.64     | 1.0004 |
| 216108  | SLV                | 1.71       | 1.0008 | 1.72       | 1.0008 |
| 210080  | bbPEAT             | 0.135      | 0.9998 | 0.185      | 1.0000 |
| 212253  | AVI (25 levels)    | 31.34      | 1.0003 | 35.46      | 1.0003 |
| 212253  | AVI_low (2layers)  | 12.58      | 1.0007 | 14.24      | 1.0007 |
| 212250  | AVI_high (2layers) | 18.76      | 1.0000 | 21.22      | 1.0000 |

AGR is zero in the source data. In 2layers the two bands add up to the AVI of the
other cases (40 % / 60 %).
