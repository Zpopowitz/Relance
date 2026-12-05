# Building program: Brighton High School

**Brighton High School** (CPS25367)

Concept program for Boston Public Schools capital planning. It is not an MSBA-approved space summary and it is not for construction.

## Design enrollment

| | |
| --- | --- |
| Design enrollment | 630 |
| Grades | 7-12 |
| Uses simulated projection | Yes — simulated SY2032 projection |
| Latest actual year in the history file | SY2026 |
| Enrollment that year | 609 |
| Students with disabilities (planning) | 188 (29.9%) |

Grade counts used to size classrooms:

| Grade | Students |
| --- | ---: |
| 7 | 86 |
| 8 | 71 |
| 9 | 104 |
| 10 | 118 |
| 11 | 111 |
| 12 | 139 |

### How the enrollment was chosen

- Latest actual enrollment is SY2026 total 609 (Brighton High School, DESE 00350505) from PUBLIC_enrollment_history.csv.
- G6_8: SY2026 actual 133 scaled to the simulated SY2032 projection of 157 (Damped linear trend of real SY2019-2026 enrollment). Actual field on that row is 133.
- G9_12: SY2026 actual 475 scaled to the simulated SY2032 projection of 472 (Damped linear trend of real SY2019-2026 enrollment). Actual field on that row is 475.
- 1 students in sp_cnt are not in the simulated grade-band projection (the projection's SY2026 actual matches the graded count). They are added, unscaled, from the real SY2026 file, and they are not given general classrooms.
- Design enrollment is the simulated SY2032 projection, inside the planning horizon named in SIMULATED_district_context.json (FY2028-FY2032). It is not an MSBA-certified enrollment.

## Space program

Standard: Classroom areas are the midpoints of 963 CMR 2.09 Table 4 (pre-K and kindergarten 1,200 nsf inside 1,100–1,300, including toilet; grades 1–6 classrooms 950 nsf inside 900–1,000; middle-school classrooms 900 nsf inside 850–950; high-school classrooms 900 nsf inside 825–950). Grossing factor is 1.50, the maximum 963 CMR 2.09 allows for a new school. The elementary/middle gymnasium is 6,000 nsf, the MSBA participation size. Cafeteria seating is 15 nsf per seat. Other room NSF values are Relance planning allowances for room types named in the MSBA space summary (current types, plus room types the October 21, 2026 MSBA memo recommends adding for Board actions on or after January 1, 2027). The MSBA space-summary spreadsheet itself is not in the data folder. Totals are checked against that memo's current and proposed net-area benchmarks and against the 963 CMR gross-square-feet-per-student tables.

| Category | Space | Count | NSF each | NSF total |
| --- | --- | ---: | ---: | ---: |
| Core Academic | Central Chemical Storage | 1 | 180 | 180 |
| Core Academic | General Classroom | 23 | 900 | 20,700 |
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
| Media Center | Media Center / Reading Room | 1 | 4,016 | 4,016 |
| Auditorium & Drama | Auditorium | 1 | 3,024 | 3,024 |
| Auditorium & Drama | Auditorium Storage | 1 | 200 | 200 |
| Auditorium & Drama | Controls / Lighting / Projection | 1 | 120 | 120 |
| Auditorium & Drama | Make-up / Dressing Room | 2 | 150 | 300 |
| Auditorium & Drama | Stage | 1 | 800 | 800 |
| Dining & Food Service | Cafeteria / Dining | 1 | 4,725 | 4,725 |
| Dining & Food Service | Chair and Table Storage | 1 | 180 | 180 |
| Dining & Food Service | Dining and Food Service Office | 1 | 100 | 100 |
| Dining & Food Service | Kitchen | 1 | 1,930 | 1,930 |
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
| Administration & Guidance | General Office / Waiting | 1 | 500 | 500 |
| Administration & Guidance | Guidance Office | 3 | 150 | 450 |
| Administration & Guidance | Guidance Storeroom | 1 | 80 | 80 |
| Administration & Guidance | Guidance Waiting | 1 | 120 | 120 |
| Administration & Guidance | Principal Office | 1 | 220 | 220 |
| Administration & Guidance | Principal Secretary / Waiting | 1 | 140 | 140 |
| Administration & Guidance | Records Room | 1 | 100 | 100 |
| Administration & Guidance | School Safety Office | 1 | 120 | 120 |
| Administration & Guidance | Student Support Office | 1 | 150 | 150 |
| Administration & Guidance | Supervisory / Spare Office | 1 | 120 | 120 |
| Administration & Guidance | Teacher Mail and Time Room | 1 | 100 | 100 |
| Administration & Guidance | Teacher Work Room | 1 | 700 | 700 |
| Administration & Guidance | Wellness Room | 1 | 80 | 80 |
| Custodial & Maintenance | Custodian Office | 1 | 120 | 120 |
| Custodial & Maintenance | Custodian Storage | 1 | 274 | 274 |
| Custodial & Maintenance | Custodian Workshop | 1 | 250 | 250 |
| Custodial & Maintenance | Network / Telecom Room | 1 | 100 | 100 |
| Custodial & Maintenance | Receiving and General Supply | 1 | 300 | 300 |
| Custodial & Maintenance | Recycling and Trash | 1 | 120 | 120 |
| Custodial & Maintenance | Storeroom | 1 | 200 | 200 |

**Total net: 79,079 NSF.** Grossing factor **1.50**. **Gross: 118,618 GSF.**

| Category | Rooms | NSF | Share |
| --- | ---: | ---: | ---: |
| Core Academic | 37 | 29,180 | 37% |
| Special Education | 24 | 9,460 | 12% |
| Art & Music | 9 | 5,860 | 7% |
| Vocations & Technology | 1 | 1,200 | 2% |
| Health & Physical Education | 8 | 10,990 | 14% |
| Media Center | 1 | 4,016 | 5% |
| Auditorium & Drama | 6 | 4,444 | 6% |
| Dining & Food Service | 8 | 7,995 | 10% |
| Medical | 5 | 680 | 1% |
| Administration & Guidance | 20 | 3,890 | 5% |
| Custodial & Maintenance | 7 | 1,364 | 2% |

## Check against the published limits

The October 21, 2026 MSBA memo benchmarks (Grades 9–12 academic high school. Not a Chapter 74 vocational template.) at 630 students, excluding pre-kindergarten:

- Current guideline: 94,197 NSF
- Proposed guideline (recommended for Board actions on or after January 1, 2027): 100,768 NSF
- This program: 79,079 NSF (-15,118 vs current, -21,689 vs proposed)
- 963 CMR gross cap: 143,010 GSF at 227 gross square feet per student (published value, bracket 620-639)
- This program at a 1.50 grossing factor: 118,618 GSF

The existing building on file is **216,213 GSF** (built 1930, 2015 condition Fair). The drawings are a concept of this program, not a survey of that building.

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
- renovation to house higher enrollment at Brighton High.
- Brighton High (DESE 00350505) is BPS-060. The capital-plan pin matches that building.
- The FY27 line is $10 million for auditorium, bathroom, HVAC, and roof work tied to enrollment from other school closings. That budget will not build this program. The program is the educational target if the work becomes a whole-school renovation.
- Capital-plan coordinate (42.34964, -71.14602) is 83 m from BPS-060 (25 Warren St Brighton, MA 02135).
- Gross area equals total net area times 1.50. That is the maximum grossing factor 963 CMR 2.09 allows for a new school. It is meant to cover corridors, stairs, elevators, toilets that are not listed as rooms, shafts, partitions, and exterior walls.
- PUBLIC_enrollment_history.csv swd_pct for DESE 00350505 in SY2026 The program plans spaces for about 188 students with disabilities.
- Where the program net area is above the Oct 2026 memo benchmark, the difference is the planning allowances and any pre-K or Chapter 74 area the benchmark does not include. It is a variance for MSBA review, not a claim that the area is reimbursable.
- Program gross area is within the 963 CMR cap of 143,010 sf (227 gsf per student, published).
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
