# Sources for building enrichment

Generated 2026-12-05T17:10:13+00:00. Retrieval date for live layers and the census pull: 2026-12-05.

Every number in `buildings_enrichment.json` comes from a public file or a public endpoint. Simulated Grokathon tables were not used. Coordinates were already on all 141 buildings in `DERIVED_school_buildings.csv` (BuildBPS latitude and longitude). No geocoding was done.

A null field means that source did not return a value. The building's `flags` array says why. Flags are data-quality notes, not findings. Being outside a flood layer is a value (`Outside SFHA` or `0`), not a flag.

## Coverage

| Indicator group | Buildings with a value | Of |
|---|---:|---:|
| FEMA SFHA call | 141 | 141 |
| Climate Ready Boston flood scenarios | 141 | 141 |
| Tract afternoon heat index | 141 | 141 |
| BERDO 2023 emissions intensity | 117 | 141 |
| ACS median household income | 139 | 141 |
| ACS percent of children in poverty | 141 | 141 |
| DESE high-needs share | 111 | 141 |
| Distance to rapid transit | 141 | 141 |
| Distance to a frequent bus stop | 141 | 141 |

## Headline findings

These are screening results for staff, not a determination that a building will flood or that a payment is due.

- 1 building points sit in a FEMA special flood hazard area on Boston Maps' current flood-hazard clip.
- 11 sit in the Climate Ready Boston 9-inch (2030s) 1% annual flood, 24 in the 21-inch (2050s) 1% flood, and 35 in the 36-inch (2070s) 1% flood.
- 0 sit in the 21-inch high-tide layer, which is regular tidal flooding rather than a storm.
- 11 score 3 on the flood ordinal (FEMA SFHA, 2030s 1% flood, or 21-inch high tide). By neighborhood:
- East Boston: 11
- 117 buildings have a 2023 emissions intensity. Median intensity is 4.33 kgCO2e/sf. The 2025 Education standard is 3.9 and the 2030 standard is 2.4. 79 buildings would miss the first standard that applies to their size.
- If each covered property complied on its own, and 2023 emissions did not change, the alternative compliance payments would be about $1,966,814 per year under the 2025 standard (47 properties over 3.9 kg/sf, of 73 properties at or above 35,000 sf) and about $4,872,740 per year under the 2030 standard (99 of 99 covered properties).
- If BPS were allowed to net every covered school property as one portfolio, those same 2023 emissions would imply about $1,547,317 per year at the 2025 standard and about $4,872,740 per year at the 2030 standard. At the 2025 standard the net is lower because some properties are under 3.9 kg/sf. At the 2030 standard every covered property in this file is over 2.4 kg/sf, so there is no surplus to net against and the two figures match. The ordinance allows portfolios only with Review Board approval. Treat the standalone sum as the upper bound.
- Against the 2035 Education standard of 1.8 kg/sf, the standalone figure is about $6,154,836 per year and the netted portfolio figure is about $6,154,836.
- Largest standalone first-period payments in this screen:
- BPS-101, BPS-116 O'Bryant, John D. School of Mathematics & Science (Roxbury): $325,286 per year at the 2025-2029 standard, intensity 5.17 kg/sf (one BERDO property shared by these building ids)
- BPS-081A, BPS-081B Horace Mann School for the Deaf and Hard of Hearing* (Allston): $158,093 per year at the 2025-2029 standard, intensity 7.25 kg/sf (one BERDO property shared by these building ids)
- BPS-079 Blackstone, William Elementary (South End): $155,437 per year at the 2025-2029 standard, intensity 7.32 kg/sf
- BPS-019 English High, The (Jamaica Plain): $124,229 per year at the 2025-2029 standard, intensity 6.25 kg/sf
- BPS-129 Excel High (South Boston): $91,789 per year at the 2025-2029 standard, intensity 6.36 kg/sf
- BPS-121 UP Academy Holland (Dorchester): $86,065 per year at the 2025-2029 standard, intensity 6.55 kg/sf
- BPS-106 Burke, Jeremiah E. High* (Dorchester): $84,590 per year at the 2025-2029 standard, intensity 5.59 kg/sf
- BPS-067 Umana Academy, Mario K-8 (East Boston): $79,986 per year at the 2025-2029 standard, intensity 6.05 kg/sf
- Tract afternoon heat index is populated for 141 buildings and runs only from the mid-90s to about 100°F. 140 are at or above 95°F. The district is hot everywhere on this surface, so the layer is context for a hearing, not a way to rank one school above another. Median tract median household income is $84,417. Median tract child-poverty rate is 10.6%. Several of those rates are 0 or 100 with a large margin of error; buildings where the margin is 20 points or more are flagged `acs_child_poverty_margin_of_error_at_least_20_points`. Median school high-needs share is 88.9%.
- Median straight-line distance to rapid transit is 772 meters. 18 buildings are more than 800 meters, straight-line, from both rapid transit and a frequent bus stop.

## Climate

FEMA. Boston Maps service `CurrentFEMA_Clip`, layer 0, retrieved 2026-12-05.

Spot check against FEMA NFHL layer 28 (national flood hazard polygons), 5 of 5 buildings agreed on whether the point is in an SFHA:
- BPS-078: city clip SFHA=True, national SFHA=True, national zones=['AE']
- BPS-031: city clip SFHA=False, national SFHA=False, national zones=['X']
- BPS-045A: city clip SFHA=False, national SFHA=False, national zones=['X']
- BPS-012: city clip SFHA=False, national SFHA=False, national zones=['X']
- BPS-087: city clip SFHA=False, national SFHA=False, national zones=['X']

Climate Ready Boston. Analyze Boston dataset "Climate Ready Boston Sea Level Rise Inundation", feature service `Climate_Ready_Boston_Sea_Level_Rise_Inundation`. The city describes 9 inches as likely as early as the 2030s, 21 inches in the second half of the century, and 36 inches as the high end toward the end of the century. The service metadata lists a last edit of 2020-07-08. The underlying study is the Climate Ready Boston reanalysis of the MassDOT-FHWA coastal flood model. A point on a roof coordinate can miss a flood polygon that still covers part of a large parcel. This is a point-in-polygon screen, not a site survey.

Heat. Analyze Boston "CT Mean Heat Index" (Boston Maps `Heat_Metrics` layer 1), retrieved 2026-12-05. Fields used: `Mean_p2_T_`, `Mean_p2_HI`, `Mean_ev_HI`. The layer has three periods (morning `Mean_am`, middle `Mean_p2`, evening `Mean_ev`). The middle period is the hottest and is labeled afternoon here. Values are degrees Fahrenheit. The surface is a modeled census-tract mean from the city's canopy and heat work, not a sensor at the school.

## BERDO 2.0

Emissions and floor area: `energy_berdo/PUBLIC_berdo_schools_2023.csv`, which is the city's 2023 BERDO feature service filtered to school property types (organizer download 2026-12-03, item https://www.arcgis.com/home/item.html?id=3e2cf950eadb4811a90e7601a86b67c1). Addresses were normalized and matched to `BERDO_ADDRESS` on the building table. Where the raw row did not match, the pipeline fell back to the GHG, area, and EUI already joined on `DERIVED_school_buildings.csv` and flagged the building.

Unit. The building table names the column `GHG_MTCO2E_2023`. The feature service alias is "Estimated Total GHG Emissions (kgCO2e)". Intensities computed as kilograms per square foot land between about 2.5 and 8.2, which is the same scale as the ordinance standards. Treating the column as metric tons would overstate emissions by 1000. This pipeline uses kilograms.

Standards. City of Boston ordinance, BERDO 2.0, Table 1, Education row (kgCO2e/sf/year): 3.9 (2025-2029), 2.4 (2030-2034), 1.8 (2035-2039), 1.2 (2040-2044), 0.6 (2045-2049), 0 (2050 onward). Source PDF: https://www.boston.gov/sites/default/files/file/2023/12/BERDO%202.0%20Final%20Amended%20Docket%200775_1.pdf

Who is covered. Same ordinance: non-residential buildings at or above 35,000 square feet meet emissions standards starting with 2025. Buildings from 20,000 up to but not including 35,000 square feet are not subject until reporting year 2030 (compliance reported in 2031). Under 20,000 square feet, the emissions standards do not apply. Thresholds use reported BERDO area.

Payment. The ordinance sets the initial alternative compliance payment at $234 per metric ton of CO2e and allows a review every five years. The February 2024 city guide repeats $234: https://www.boston.gov/sites/default/files/file/2024/02/Complying%20with%20BERDO%20Emissions%20Standards.pdf

What the dollar figure is not. It holds 2023 total emissions constant. It does not model a cleaner electric grid, fuel switching, a hardship plan, an individual compliance schedule, or renewable-energy purchases. It does not split a shared campus row across the buildings that point at it. Summing building rows without deduping `berdo_property_key` double-counts those campuses. A district portfolio, if the Review Board approved one, would pay on the net excess only.

K-12 School, vocational school, and preschool rows are scored on the Education standard. Anything else is still scored on Education, because these are school buildings, and flagged.

## Equity

Census. The building coordinate is placed in a Suffolk County census tract from Census TIGERweb (Tracts_Blocks MapServer layer 0). All 235 tract GEOIDs in that layer match ACS 2024 table B19013 for Suffolk County, so the vintage is the one the 2020-2024 estimates use. Income is table B19013 via data.census.gov. Child poverty is subject table S1701 variable S1701_C03_002E, the percent of people under 18 below the poverty level, with the published margin of error. A county-wide S1701 request comes back empty, so each building tract is requested on its own from the same data.census.gov table. The Census API itself now requires a key; data.census.gov served these official tables without one. Tract estimates are neighborhood context, not a description of the students inside the school.

DESE. `PUBLIC_enrollment_history.csv` from the E2C hub dataset t8td-gens, downloaded 2026-12-03: https://educationtocareer.data.mass.gov/d/t8td-gens . School year field `sy=2026`, `hn_pct` and `li_pct`. The economically disadvantaged column `ecd_pct` is empty in that extract, so it is not reported. High needs is the share of students who are low income, English learners, or students with disabilities. Where several buildings share one DESE code, they share one percentage and are flagged.

## Access

MBTA GTFS static feed https://cdn.mbta.com/MBTA_GTFS.zip , feed version `Winter 2027, 2026-12-03T14:41:27+00:00, version D`.

Rapid transit routes in that feed (route_desc = Rapid Transit): B, Blue, C, D, E, Mattapan, Orange, Red.

Frequent bus routes (route_desc = Frequent Bus), which is how the MBTA labels the high-frequency network after the bus network redesign, including the Silver Line: 1, 9, 15, 22, 23, 28, 31, 32, 39, 57, 66, 71, 73, 77, 104, 109, 110, 111, 116, SL1, SL2, SL3, SL4, SL5, SLW.

Distance is a straight line on the WGS84 sphere. It is shorter than a walk. An 800 meter straight line is a reasonable screen for "not a short walk," not a service-planning walk shed.

## Building identity

`building_id` is copied from `DERIVED_school_buildings.csv` with its zero padding (`BPS-031`, not `BPS-31`). Join to projects on that exact string. `school_name` is the BuildBPS name, which will not always match the capital-plan project title.

`BPS-022C` (Snowden at Copley, 140 Clarendon Street) is published with longitude `+71.074564`. Boston is west of the prime meridian, and the other Copley Snowden rows use about `-71.07`. The pipeline flips that one sign, keeps the magnitude, and flags `longitude_sign_corrected_from_71.074564`. The corrected coordinate is what the flood, heat, census, and transit joins use.
