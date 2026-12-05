# Building program: Ruth Batson Academy

**Ruth Batson Academy** (CPS25252)

Concept program for Boston Public Schools capital planning. It is not an MSBA-approved space summary and it is not for construction.

## Design enrollment

| | |
| --- | --- |
| Design enrollment | 583 |
| Grades | 7-12 |
| Uses simulated projection | Yes — simulated SY2032 projection |
| Latest actual year in the history file | SY2026 |
| Enrollment that year | 584 |
| Students with disabilities (planning) | 185 (31.8%) |

Grade counts used to size classrooms:

| Grade | Students |
| --- | ---: |
| 7 | 78 |
| 8 | 100 |
| 9 | 113 |
| 10 | 105 |
| 11 | 81 |
| 12 | 102 |

### How the enrollment was chosen

- Latest actual enrollment is SY2026 total 584 (Ruth Batson Academy, DESE 00350558) from PUBLIC_enrollment_history.csv.
- G6_8: SY2026 actual 152 scaled to the simulated SY2032 projection of 178 (Damped linear trend of real SY2019-2026 enrollment). Actual field on that row is 152.
- G9_12: SY2026 actual 428 scaled to the simulated SY2032 projection of 401 (Damped linear trend of real SY2019-2026 enrollment). Actual field on that row is 428.
- 4 students in sp_cnt are not in the simulated grade-band projection (the projection's SY2026 actual matches the graded count). They are added, unscaled, from the real SY2026 file, and they are not given general classrooms.
- Design enrollment is the simulated SY2032 projection, inside the planning horizon named in SIMULATED_district_context.json (FY2028-FY2032). It is not an MSBA-certified enrollment.

## Space program

Standard: Classroom areas are the midpoints of 963 CMR 2.09 Table 4 (pre-K and kindergarten 1,200 nsf inside 1,100–1,300, including toilet; grades 1–6 classrooms 950 nsf inside 900–1,000; middle-school classrooms 900 nsf inside 850–950; high-school classrooms 900 nsf inside 825–950). Grossing factor is 1.50, the maximum 963 CMR 2.09 allows for a new school. The elementary/middle gymnasium is 6,000 nsf, the MSBA participation size. Cafeteria seating is 15 nsf per seat. Other room NSF values are Relance planning allowances for room types named in the MSBA space summary (current types, plus room types the October 21, 2026 MSBA memo recommends adding for Board actions on or after January 1, 2027). The MSBA space-summary spreadsheet itself is not in the data folder. Totals are checked against that memo's current and proposed net-area benchmarks and against the 963 CMR gross-square-feet-per-student tables.

| Category | Space | Count | NSF each | NSF total |
| --- | --- | ---: | ---: | ---: |
| Core Academic | Central Chemical Storage | 1 | 180 | 180 |
| Core Academic | General Classroom | 21 | 900 | 18,900 |
| Core Academic | Science Classroom / Lab | 5 | 1,200 | 6,000 |
| Core Academic | Science Prep Room | 3 | 200 | 600 |
| Core Academic | Small Group Seminar | 2 | 400 | 800 |
| Core Academic | Teacher Planning | 3 | 300 | 900 |
| Special Education | OT/PT Room | 1 | 450 | 450 |
| Special Education | OT/PT Storage | 1 | 80 | 80 |
| Special Education | Resource Room | 5 | 500 | 2,500 |
| Special Education | Self-Contained Special Education Classroom | 5 | 900 | 4,500 |
| Special Education | Self-Contained Special Education Toilet | 5 | 70 | 350 |
| Special Education | Small Group Room | 3 | 280 | 840 |
| Special Education | Special Education Conference Room | 1 | 220 | 220 |
| Special Education | Special Education Office | 1 | 150 | 150 |
| Special Education | Special Education Team Chair Office | 1 | 120 | 120 |
| Special Education | Speech & Language Room | 1 | 250 | 250 |
| Art & Music | Art Classroom | 1 | 1,400 | 1,400 |
| Art & Music | Art Storage | 1 | 200 | 200 |
| Art & Music | Art Workroom with Storage and Kiln | 1 | 400 | 400 |
| Art & Music | Band Room | 1 | 1,800 | 1,800 |
| Art & Music | Chorus Room | 1 | 1,200 | 1,200 |
| Art & Music | Ensemble Room | 1 | 500 | 500 |
| Art & Music | Music Practice Room | 2 | 80 | 160 |
| Art & Music | Music Storage | 1 | 200 | 200 |
| Vocations & Technology | Technology / Engineering Room | 1 | 1,200 | 1,200 |
| Health & Physical Education | Athletic Director Office | 1 | 140 | 140 |
| Health & Physical Education | Gym Storeroom | 1 | 400 | 400 |
| Health & Physical Education | Gymnasium | 1 | 6,000 | 6,000 |
| Health & Physical Education | Health Instructor Office | 1 | 200 | 200 |
| Health & Physical Education | Locker Room | 2 | 500 | 1,000 |
| Health & Physical Education | PE Alternatives | 1 | 3,000 | 3,000 |
| Health & Physical Education | PE Storage | 1 | 250 | 250 |
| Media Center | Media Center / Reading Room | 1 | 3,866 | 3,866 |
| Auditorium & Drama | Auditorium | 1 | 2,800 | 2,800 |
| Auditorium & Drama | Auditorium Storage | 1 | 200 | 200 |
| Auditorium & Drama | Controls / Lighting / Projection | 1 | 120 | 120 |
| Auditorium & Drama | Make-up / Dressing Room | 2 | 150 | 300 |
| Auditorium & Drama | Stage | 1 | 800 | 800 |
| Dining & Food Service | Cafeteria / Dining | 1 | 4,380 | 4,380 |
| Dining & Food Service | Chair and Table Storage | 1 | 180 | 180 |
| Dining & Food Service | Dining and Food Service Office | 1 | 100 | 100 |
| Dining & Food Service | Kitchen | 1 | 1,883 | 1,883 |
| Dining & Food Service | Kitchen Storage | 1 | 200 | 200 |
| Dining & Food Service | Quiet / Small Cafe | 1 | 220 | 220 |
| Dining & Food Service | Servery | 1 | 400 | 400 |
| Dining & Food Service | Staff Lunch Room | 1 | 240 | 240 |
| Medical | Examination / Isolation Room | 1 | 100 | 100 |
| Medical | Examination / Resting Room | 1 | 140 | 140 |
| Medical | Interview Room | 1 | 100 | 100 |
| Medical | Medical Suite Toilet | 1 | 60 | 60 |
| Medical | Nurse Office / Waiting | 1 | 280 | 280 |
| Administration & Guidance | Assistant Principal Office | 2 | 150 | 300 |
| Administration & Guidance | Career Center | 1 | 350 | 350 |
| Administration & Guidance | Conference Room | 1 | 280 | 280 |
| Administration & Guidance | Copy Room | 1 | 80 | 80 |
| Administration & Guidance | General Office / Waiting | 1 | 484 | 484 |
| Administration & Guidance | Guidance Office | 2 | 150 | 300 |
| Administration & Guidance | Guidance Storeroom | 1 | 80 | 80 |
| Administration & Guidance | Guidance Waiting | 1 | 120 | 120 |
| Administration & Guidance | Principal Office | 1 | 220 | 220 |
| Administration & Guidance | Principal Secretary / Waiting | 1 | 140 | 140 |
| Administration & Guidance | Records Room | 1 | 100 | 100 |
| Administration & Guidance | School Safety Office | 1 | 120 | 120 |
| Administration & Guidance | Student Support Office | 1 | 150 | 150 |
| Administration & Guidance | Supervisory / Spare Office | 1 | 120 | 120 |
| Administration & Guidance | Teacher Mail and Time Room | 1 | 100 | 100 |
| Administration & Guidance | Teacher Work Room | 1 | 450 | 450 |
| Administration & Guidance | Wellness Room | 1 | 80 | 80 |
| Custodial & Maintenance | Custodian Office | 1 | 120 | 120 |
| Custodial & Maintenance | Custodian Storage | 1 | 267 | 267 |
| Custodial & Maintenance | Custodian Workshop | 1 | 250 | 250 |
| Custodial & Maintenance | Network / Telecom Room | 1 | 100 | 100 |
| Custodial & Maintenance | Receiving and General Supply | 1 | 300 | 300 |
| Custodial & Maintenance | Recycling and Trash | 1 | 120 | 120 |
| Custodial & Maintenance | Storeroom | 1 | 200 | 200 |

**Total net: 76,090 NSF.** Grossing factor **1.50**. **Gross: 114,135 GSF.**

| Category | Rooms | NSF | Share |
| --- | ---: | ---: | ---: |
| Core Academic | 35 | 27,380 | 36% |
| Special Education | 24 | 9,460 | 12% |
| Art & Music | 9 | 5,860 | 8% |
| Vocations & Technology | 1 | 1,200 | 2% |
| Health & Physical Education | 8 | 10,990 | 14% |
| Media Center | 1 | 3,866 | 5% |
| Auditorium & Drama | 6 | 4,220 | 6% |
| Dining & Food Service | 8 | 7,603 | 10% |
| Medical | 5 | 680 | 1% |
| Administration & Guidance | 19 | 3,474 | 5% |
| Custodial & Maintenance | 7 | 1,357 | 2% |

## Check against the published limits

The October 21, 2026 MSBA memo benchmarks (Grades 9–12 academic high school. Not a Chapter 74 vocational template.) at 583 students, excluding pre-kindergarten:

- Current guideline: 89,566 NSF
- Proposed guideline (recommended for Board actions on or after January 1, 2027): 96,041 NSF
- This program: 76,090 NSF (-13,476 vs current, -19,951 vs proposed)
- 963 CMR gross cap: to be determined in the regulation
- This program at a 1.50 grossing factor: 114,135 GSF

The existing building on file is **115,941 GSF** (built 1967, 2015 condition Good). The drawings are a concept of this program, not a survey of that building.

## Plan set

3 stories, floor to floor 14.5 feet. Rooms are drawn at their program net area (within well under 10 percent; the generator sets width so width times depth equals the NSF).

| Sheet | Title |
| --- | --- |
| G-001 | Cover Sheet |
| A-001 | Site and Massing Diagram |
| A-101 | Level 1 Floor Plan |
| A-102 | Level 2 Floor Plan |
| A-103 | Level 3 Floor Plan |
| A-201 | Building Section |

Title block on every sheet: concept design generated by Relance, for planning only, requires architect review.

## Assumptions

- A Boston Public Schools row in PUBLIC_capital_plan_fy27.csv is included when the project is new construction, a replacement, or a major renovation or redesign of a school. The test is: sub_category is 'MSBA Core' (Core Program means major renovation, addition/renovation, or new construction; MSBA SOGR is the Accelerated Repair Program and is excluded), or the project description states construction of a new school, demolish and rebuild, a major renovation, or a major redesign, or the project renovates a whole school for a new educational use (Brighton High for enrollment growth, the South Boston Education Complex, and the Frederick building for the Winthrop and Clap merger). Excluded on purpose: Accelerated Repair and capital-maintenance projects, districtwide programs, envelope or system upgrades that do not redesign the school (including Mel King, the Mather envelope, and bathroom packages), Mattahunt site and life-safety work, and White Stadium (an athletic grandstand, not a school educational program). project_id is the capital plan project_number so this file joins to the rest of Relance.
- sub_category is MSBA Core (major renovation, addition/renovation, or new construction).
- The capital-plan pin (42.31768, -71.04364) is about 40 meters from BPS-068, the McCormack building at 315 Mt Vernon Street. PUBLIC_schools_directory lists Ruth Batson Academy (DESE 00350558) at that same address.
- DERIVED_school_buildings currently joins the Ruth Batson DESE name to BPS-110A in Hyde Park and leaves BPS-068 on the retired McCormack org (00350179). This program follows the directory address and the capital-plan pin, not that join. MSBA id 202400350179 encodes school 0179, the McCormack code.
- Enrollment and the simulated projection use DESE 00350558, the operating 7-12 school.
- Capital-plan coordinate (42.31768, -71.04364) is 41 m from BPS-068 (315 Mt Vernon St Dorchester, MA 02125).
- Published site acreage 6.48 is identical on BPS-068 and BPS-069 Dever, Paul A. Elementary. The site diagram uses one rectangle for that published area.
- Gross area equals total net area times 1.50. That is the maximum grossing factor 963 CMR 2.09 allows for a new school. It is meant to cover corridors, stairs, elevators, toilets that are not listed as rooms, shafts, partitions, and exterior walls.
- PUBLIC_enrollment_history.csv swd_pct for DESE 00350558 in SY2026 The program plans spaces for about 185 students with disabilities.
- Where the program net area is above the Oct 2026 memo benchmark, the difference is the planning allowances and any pre-K or Chapter 74 area the benchmark does not include. It is a variance for MSBA review, not a claim that the area is reimbursable.
- 963 CMR marks gross square feet per student as 'To Be Determined' for this enrollment bracket.
- A 7-12 school is checked against the academic high-school benchmark and the high-school gross-area table, because it is one building with one gym and one kitchen. Grade 7-8 rooms use the same 900 nsf classroom, which is inside both the middle and high-school ranges.

## Sources

- data/schools/PUBLIC_capital_plan_fy27.csv
- data/schools/rules/DERIVED_msba_process_notes.md
- data/schools/rules/PUBLIC_963_cmr_2_msba_regulations.pdf
- data/schools/DERIVED_school_buildings.csv
- data/schools/DERIVED_msba_project_list.csv
- data/schools/PUBLIC_enrollment_history.csv
- data/schools/PUBLIC_schools_directory.csv
- data/schools/SIMULATED_enrollment_projection.csv
- data/schools/SIMULATED_building_attributes.csv
- data/schools/SIMULATED_district_context.json
- https://www.law.cornell.edu/regulations/massachusetts/963-CMR-2-09
- https://www.massschoolbuildings.org/sites/default/files/edit-contentfiles/About_Us/Board_Meetings/2026_Board/10.28.2026/FY27_MSBA_Space_Summary_Guidelines_Adjustments_Memo_October_2026.pdf
- https://www.massschoolbuildings.org/sites/default/files/edit-contentfiles/About_Us/Board_Meetings/2016_Board/11_9_16/Space_Summary_Guidelines_for_Auditoriums_and_Gymnasiums.pdf
