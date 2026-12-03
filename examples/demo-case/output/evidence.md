# Evidence sheet — demo-01

Paper: Rice-straw biochar raises cation exchange capacity while lowering available cadmium in a three-season paddy trial (10.1016/j.geoderma.2021.114982), 2021
Source version: `sha256:800ffe5de9ff58e9`

Each assertion quotes the smallest slice of text that supports it. The locator is
`paragraph §section @absolute-offsets`, so the quote can be re-derived from the
stored text without trusting this file.

## A001 — CEC increased from 11.4 to 16.8 cmol kg-1 at the highest rate in the first season.

- subject / relation / object: `CEC` — `increases` — `16.8 cmol kg-1`
- qualifiers: condition=at the highest rate; timepoint=first season
- evidence: `P004 §S01 @547-685` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> CEC increased from 11.4 to 16.8 cmol kg-1 at the highest rate in the first season, and available Cd fell by 42.6% relative to the control.

## A002 — Available Cd fell by 42.6% relative to the control.

- subject / relation / object: `available Cd` — `decreases` — `42.6%`
- qualifiers: comparator=relative to the control
- evidence: `P004 §S01 @547-685` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> CEC increased from 11.4 to 16.8 cmol kg-1 at the highest rate in the first season, and available Cd fell by 42.6% relative to the control.

## A003 — Grain Cd was 0.09 mg kg-1 at 40 t ha-1 against 0.21 mg kg-1 in the control.

- subject / relation / object: `grain Cd` — `has_value` — `0.09 mg kg-1`
- qualifiers: dose=40 t ha-1; comparator=in the control
- evidence: `P004 §S01 @686-761` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Grain Cd was 0.09 mg kg-1 at 40 t ha-1 against 0.21 mg kg-1 in the control.

## A004 — The CEC gain in the third season was only 2.1 cmol kg-1.

- subject / relation / object: `CEC gain` — `has_value` — `2.1 cmol kg-1`
- qualifiers: timepoint=third season
- evidence: `P004 §S01 @762-886` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> The effect weakened in the third season, where the CEC gain was only 2.1 cmol kg-1 and available Cd reduction fell to 18.3%.

## A005 — Cadmium accumulates in rice grain to concentrations above the 0.2 mg kg-1 food standard.

- subject / relation / object: `cadmium` — `expressed_in` — `grain`
- qualifiers: condition=through irrigation water and phosphate fertiliser
- evidence: `P005 §S02 @1048-1238` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> Cadmium enters paddy soils through irrigation water and phosphate fertiliser, and accumulates in grain to concentrations that exceed the 0.2 mg kg-1 food standard in parts of southern China.

## A006 — The initial pH of the stagnic anthrosol at the site was 5.4.

- subject / relation / object: `initial pH` — `has_value` — `5.4`
- qualifiers: location=Ningxiang, Hunan Province
- evidence: `P006 §S04 @1780-1930` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> The trial was established in Ningxiang, Hunan Province, on a stagnic anthrosol with an initial pH of 5.4 and a total Cd concentration of 0.86 mg kg-1.

## A007 — The biochar BET surface area was 42.6 m2 g-1 after pyrolysis at 500 °C.

- subject / relation / object: `BET surface area` — `has_value` — `42.6 m2 g-1`
- qualifiers: condition=500 °C
- evidence: `P007 §S05 @2086-2245` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Rice straw was pyrolysed at 500 °C for 40 min in a continuous kiln. The biochar had a pH of 9.8, a BET surface area of 42.6 m2 g-1 and an ash content of 31.4%.

## A008 — CEC was measured by ammonium acetate saturation at pH 7.0.

- subject / relation / object: `CEC` — `measured_by` — `ammonium acetate saturation`
- qualifiers: method=ammonium acetate saturation
- evidence: `P008 §S06 @2447-2505` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> CEC was measured by ammonium acetate saturation at pH 7.0.

## A009 — At 40 t ha-1 in season 1, CEC was 16.8 cmol kg-1.

- subject / relation / object: `40` — `has_value` — `16.8`
- qualifiers: dose=40; timepoint=1
- evidence: `P009 §S06 @2743-3008` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> | Season | Rate (t ha-1) | CEC (cmol kg-1) | Available Cd (mg kg-1) | Grain Cd (mg kg-1) | |-|-|-|-|-| | 1 | 0 | 11.4 | 0.047 | 0.21 | | 1 | 20 | 14.9 | 0.033 | 0.14 | | 1 | 40 | 16.8 | 0.027 | 0.09 | | 3 | 0 | 11.6 | 0.049 | 0.22 | | 3 | 40 | 13.7 | 0.040 | 0.16 |

## A010 — CEC rose with application rate in every season.

- subject / relation / object: `CEC` — `increases` — `application rate`
- qualifiers: condition=in every season
- evidence: `P010 §S08 @3058-3170` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> CEC rose with application rate in every season, and the increase was significant at 20 and 40 t ha-1 (p < 0.05).

## A011 — Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season.

- subject / relation / object: `available Cd` — `decreases` — `0.027 mg kg-1`
- qualifiers: dose=40 t ha-1; timepoint=first season
- evidence: `P011 §S09 @3447-3553` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season, a reduction of 42.6%.

## A012 — Available Cd predicted grain Cd with an R2 of 0.87.

- subject / relation / object: `available Cd` — `predicts` — `grain Cd`
- qualifiers: statistic=R2 of 0.87
- evidence: `P011 §S09 @3648-3752` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> Grain Cd tracked available Cd across all treatments, and the relationship was linear with an R2 of 0.87.

## A013 — Cation exchange on the biochar surface is the dominant mechanism lowering available Cd.

- subject / relation / object: `cation exchange on the biochar surface` — `causes` — `available Cd`
- qualifiers: comparator=rather than a pH-driven precipitation
- evidence: `P012 §S10 @4033-4192` (pass, direct support)
- confidence: 0.50 (inference), hedge: may

> Because available Cd tracked CEC rather than pH, the dominant mechanism is likely cation exchange on the biochar surface rather than a pH-driven precipitation.

## A014 — Rice-straw biochar applied once at 40 t ha-1 raised CEC for three seasons.

- subject / relation / object: `rice-straw biochar` — `increases` — `CEC`
- qualifiers: dose=40 t ha-1; timepoint=three seasons
- evidence: `P014 §S12 @4699-4866` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Rice-straw biochar applied once at 40 t ha-1 raised CEC and lowered available and grain Cd for three seasons, but the effect decayed substantially by the third season.

## A015 — Rice-straw biochar applied once at 40 t ha-1 lowered available Cd for three seasons.

- subject / relation / object: `rice-straw biochar` — `decreases` — `available Cd`
- qualifiers: dose=40 t ha-1
- evidence: `P014 §S12 @4699-4866` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Rice-straw biochar applied once at 40 t ha-1 raised CEC and lowered available and grain Cd for three seasons, but the effect decayed substantially by the third season.

## A016 — The soil carried a total Cd concentration of 0.86 mg kg-1 at establishment.

- subject / relation / object: `total Cd concentration` — `has_value` — `0.86 mg kg-1`
- qualifiers: location=Ningxiang, Hunan Province
- evidence: `P006 §S04 @1780-1930` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> The trial was established in Ningxiang, Hunan Province, on a stagnic anthrosol with an initial pH of 5.4 and a total Cd concentration of 0.86 mg kg-1.

## A017 — The biochar produced from rice straw at 500 °C had a pH of 9.8.

- subject / relation / object: `biochar` — `has_value` — `9.8`
- qualifiers: method=500 °C
- evidence: `P007 §S05 @2086-2245` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Rice straw was pyrolysed at 500 °C for 40 min in a continuous kiln. The biochar had a pH of 9.8, a BET surface area of 42.6 m2 g-1 and an ash content of 31.4%.

## A018 — The biochar ash content was 31.4% by mass.

- subject / relation / object: `ash content` — `has_value` — `31.4%`
- qualifiers: method=500 °C
- evidence: `P007 §S05 @2086-2245` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Rice straw was pyrolysed at 500 °C for 40 min in a continuous kiln. The biochar had a pH of 9.8, a BET surface area of 42.6 m2 g-1 and an ash content of 31.4%.

## A019 — Available Cd was extracted with 0.01 M CaCl2 at a soil-to-solution ratio of 1:10.

- subject / relation / object: `available Cd` — `measured_by` — `0.01 M CaCl2`
- qualifiers: method=at a soil-to-solution ratio of 1:10
- evidence: `P008 §S06 @2506-2587` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Available Cd was extracted with 0.01 M CaCl2 at a soil-to-solution ratio of 1:10.

## A020 — Grain Cd was determined by graphite furnace atomic absorption after microwave digestion.

- subject / relation / object: `grain Cd` — `measured_by` — `graphite furnace atomic absorption`
- qualifiers: method=after microwave digestion
- evidence: `P008 §S06 @2588-2676` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Grain Cd was determined by graphite furnace atomic absorption after microwave digestion.

## A021 — The largest CEC gain was 5.4 cmol kg-1 at 40 t ha-1 in the first season.

- subject / relation / object: `gain` — `has_value` — `5.4 cmol kg-1`
- qualifiers: dose=40 t ha-1
- evidence: `P010 §S08 @3171-3250` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> The largest gain, 5.4 cmol kg-1, was recorded at 40 t ha-1 in the first season.

## A022 — Available Cd fell by 29.8% at 20 t ha-1 in the first season.

- subject / relation / object: `available Cd` — `decreases` — `29.8%`
- qualifiers: dose=20 t ha-1
- evidence: `P011 §S09 @3554-3752` (pass, direct support)
- confidence: 0.80 (reported_statistic), hedge: none

> The reduction was smaller at 20 t ha-1 (29.8%) and smaller again in the third season (18.3%). Grain Cd tracked available Cd across all treatments, and the relationship was linear with an R2 of 0.87.

## A023 — Grain Cd in the control was 0.21 mg kg-1.

- subject / relation / object: `grain Cd` — `has_value` — `0.21 mg kg-1`
- qualifiers: comparator=in the control
- evidence: `P004 §S01 @686-761` (pass, direct support)
- confidence: 0.90 (direct_measurement), hedge: none

> Grain Cd was 0.09 mg kg-1 at 40 t ha-1 against 0.21 mg kg-1 in the control.
