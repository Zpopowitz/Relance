/**
 * Writes web/src/fixtures/bundle so the dashboard matches the shared contract
 * before output/projects.json exists. Run: npm run fixture
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const bundle = path.join(webRoot, "src", "fixtures", "bundle");

const WEIGHTS = {
  building_condition: 0.28,
  building_age: 0.14,
  educational_suitability: 0.18,
  enrollment_pressure: 0.12,
  energy_intensity: 0.12,
  equity_need: 0.16,
};

const FACTOR_META = {
  building_condition: {
    label: "Building condition",
    source_file: "data/schools/SIMULATED_building_systems.csv",
    source_is_simulated: true,
  },
  building_age: {
    label: "Building age",
    source_file: "data/schools/DERIVED_school_buildings.csv",
    source_is_simulated: false,
  },
  educational_suitability: {
    label: "Educational suitability",
    source_file: "data/schools/PUBLIC_schools_buildbps_2015-16.csv",
    source_is_simulated: false,
  },
  enrollment_pressure: {
    label: "Enrollment pressure",
    source_file: "data/schools/SIMULATED_enrollment_projection.csv",
    source_is_simulated: true,
  },
  energy_intensity: {
    label: "Energy intensity",
    source_file: "data/schools/energy_berdo/PUBLIC_berdo_schools_2023.csv",
    source_is_simulated: false,
  },
  equity_need: {
    label: "Equity need",
    source_file: "data/schools/DERIVED_school_buildings.csv",
    source_is_simulated: false,
  },
};

function round1(n) {
  return Math.round(n * 10) / 10;
}

function scoreOf(factors) {
  let sum = 0;
  for (const [key, weight] of Object.entries(WEIGHTS)) sum += weight * factors[key].normalized;
  return round1(sum * 100);
}

function factorsFrom(project) {
  return Object.keys(WEIGHTS).map((key) => {
    const meta = FACTOR_META[key];
    const spec = project.factors[key];
    const weight = WEIGHTS[key];
    const normalized = spec.normalized;
    return {
      key,
      label: meta.label,
      weight,
      raw_value: spec.raw,
      normalized,
      contribution: Math.round(weight * normalized * 1e6) / 1e6,
      source_file: spec.source_file ?? meta.source_file,
      source_is_simulated: spec.source_is_simulated ?? meta.source_is_simulated,
      explanation: spec.explanation,
    };
  });
}

const BUDGET = 605_000_000;

const rawProjects = [
  {
    project_id: "CPS25051",
    project_name: "Madison Park Technical Vocational High School Design",
    school_name: "Madison Park Technical Vocational High School",
    building_id: "BPS-116",
    neighborhood: "Roxbury",
    project_type: "major_renovation",
    needs_building_program: true,
    total_usd: 285_000_000,
    capital_plan_usd: 100_000_000,
    estimate_low_usd: 240_000_000,
    estimate_high_usd: 330_000_000,
    basis:
      "SAMPLE total. FY27–31 capital plan line CPS25051 is $100 million, a design-phase appropriation for Madison Park, not a full construction budget. The $285 million figure is an illustrative replacement-scale total so this fixture can show a cut line inside the $605 million planning budget.",
    data_flags: ["sample_fixture", "total_is_illustrative", "condition_and_enrollment_simulated"],
    factors: {
      building_condition: {
        normalized: 0.95,
        raw: "2.1 / 5 average system rating",
        explanation:
          "Simulated 2026 system ratings, aged from the 2015 BuildBPS scores, put Madison Park among the weakest large buildings in this fixture.",
      },
      building_age: {
        normalized: 0.64,
        raw: "Built 1977",
        explanation: "The Roxbury vocational campus dates to 1977, with a limited 2008 renovation recorded in the building table.",
      },
      educational_suitability: {
        normalized: 0.9,
        raw: "Unsatisfactory educational environment (2015)",
        explanation:
          "The 2015 BuildBPS educational-environment rating is poor for a school that is supposed to deliver modern vocational programs.",
      },
      enrollment_pressure: {
        normalized: 0.82,
        raw: "About 1,350 students against a sample design of 1,200",
        explanation:
          "The simulated ten-year projection keeps the school full, so a smaller building would not relieve the program.",
      },
      energy_intensity: {
        normalized: 0.86,
        raw: "High site EUI in the 2023 BERDO school file",
        explanation: "Published 2023 BERDO energy use for the Malcolm X Boulevard campus is high for a school of this size.",
      },
      equity_need: {
        normalized: 0.93,
        raw: "High share of low-income students, SY2026",
        explanation:
          "The derived building table shows a high SY2026 low-income share, which the sample weights treat as greater need.",
      },
    },
  },
  {
    project_id: "CPS25367",
    project_name: "Brighton High School",
    school_name: "Brighton High School",
    building_id: "BPS-060",
    neighborhood: "Brighton",
    project_type: "major_renovation",
    needs_building_program: true,
    total_usd: 92_000_000,
    capital_plan_usd: 10_000_000,
    estimate_low_usd: 75_000_000,
    estimate_high_usd: 110_000_000,
    basis:
      "SAMPLE total. Capital plan line CPS25367 carries $10 million for Brighton High. The $92 million total is an illustrative major-renovation figure for a 1930 building, not the published appropriation.",
    data_flags: ["sample_fixture", "total_is_illustrative", "condition_and_enrollment_simulated"],
    factors: {
      building_condition: {
        normalized: 0.88,
        raw: "2.4 / 5 average system rating",
        explanation: "Simulated system scores for the Warren Street building are poor, especially envelope and heating.",
      },
      building_age: {
        normalized: 0.92,
        raw: "Built 1930, renovated 1997",
        explanation: "Brighton High opened in 1930. The 1997 renovation is now itself almost thirty years old.",
      },
      educational_suitability: {
        normalized: 0.76,
        raw: "Below-standard educational suitability (2015)",
        explanation: "BuildBPS 2015 rated the educational environment below the standard a comprehensive high school needs.",
      },
      enrollment_pressure: {
        normalized: 0.58,
        raw: "Sample projection near 600 students",
        explanation: "The simulated projection holds enrollment near the sample design of 600, without a sharp decline.",
      },
      energy_intensity: {
        normalized: 0.72,
        raw: "Elevated 2023 site EUI",
        explanation: "BERDO 2023 reports elevated energy use, consistent with an old envelope and steam-era heating.",
      },
      equity_need: {
        normalized: 0.74,
        raw: "Above-district low-income share, SY2026",
        explanation: "The derived SY2026 low-income share is above the district middle, so the equity factor stays elevated.",
      },
    },
  },
  {
    project_id: "CPS24887",
    project_name: "Blackstone School Renovation",
    school_name: "Blackstone Elementary School",
    building_id: "BPS-079",
    neighborhood: "South End",
    project_type: "major_renovation",
    needs_building_program: true,
    total_usd: 64_000_000,
    capital_plan_usd: 500_000,
    estimate_low_usd: 48_000_000,
    estimate_high_usd: 76_000_000,
    basis:
      "SAMPLE total. Capital plan line CPS24887 is a $500,000 study for the Blackstone renovation. The $64 million total is an illustrative full-renovation figure. This fixture intentionally has no architecture package yet.",
    data_flags: [
      "sample_fixture",
      "total_is_illustrative",
      "building_program_not_yet_published",
      "condition_and_enrollment_simulated",
    ],
    factors: {
      building_condition: {
        normalized: 0.8,
        raw: "2.6 / 5 average system rating",
        explanation: "Simulated system ratings for the 1975 Shawmut Avenue building are weak but not the worst in this set.",
      },
      building_age: {
        normalized: 0.58,
        raw: "Built 1975",
        explanation: "Blackstone was built in 1975 and the derived table shows no later MSBA renovation year.",
      },
      educational_suitability: {
        normalized: 0.72,
        raw: "Limited educational suitability (2015)",
        explanation: "The 2015 educational-environment score does not support the elementary program the building holds.",
      },
      enrollment_pressure: {
        normalized: 0.7,
        raw: "Sample projection slightly over a 340-student design",
        explanation: "The simulated projection stays at or above the sample design enrollment, so the school is not emptying out.",
      },
      energy_intensity: {
        normalized: 0.63,
        raw: "Moderate-high 2023 site EUI",
        explanation: "BERDO 2023 energy use is elevated for an elementary school of this floor area.",
      },
      equity_need: {
        normalized: 0.86,
        raw: "High low-income share, SY2026",
        explanation: "A high SY2026 low-income share in the derived building table keeps the equity factor high.",
      },
    },
  },
  {
    project_id: "CPS25369",
    project_name: "South Boston Education Complex Renovation",
    school_name: "South Boston Education Complex",
    building_id: "BPS-129",
    neighborhood: "South Boston",
    project_type: "major_renovation",
    needs_building_program: true,
    total_usd: 78_000_000,
    capital_plan_usd: 15_000_000,
    estimate_low_usd: 62_000_000,
    estimate_high_usd: 95_000_000,
    basis:
      "SAMPLE total. Capital plan line CPS25369 is $15 million for the South Boston Education Complex. The $78 million total is illustrative. The complex hosts more than one school; this row uses Excel High's building id BPS-129 as the join key.",
    data_flags: ["sample_fixture", "total_is_illustrative", "multi_school_complex", "condition_and_enrollment_simulated"],
    factors: {
      building_condition: {
        normalized: 0.72,
        raw: "2.8 / 5 average system rating",
        explanation: "Simulated ratings for the complex are mediocre, with the oldest wing pulling the average down.",
      },
      building_age: {
        normalized: 0.96,
        raw: "Oldest wing built 1901",
        explanation: "The derived building record for Excel High, inside this complex, starts in 1901.",
      },
      educational_suitability: {
        normalized: 0.64,
        raw: "Mixed educational suitability (2015)",
        explanation: "BuildBPS 2015 found the educational layout only partly fit for the schools in the complex.",
      },
      enrollment_pressure: {
        normalized: 0.5,
        raw: "Sample projection flat",
        explanation: "The simulated projection is roughly flat, so enrollment is not the main case for the project.",
      },
      energy_intensity: {
        normalized: 0.78,
        raw: "High 2023 site EUI",
        explanation: "BERDO 2023 shows high energy intensity, which is typical of the uninsulated 1901 wing.",
      },
      equity_need: {
        normalized: 0.6,
        raw: "Near-district low-income share, SY2026",
        explanation: "The equity factor is moderate relative to the other schools in this fixture.",
      },
    },
  },
  {
    project_id: "CPS24970",
    project_name: "Mattahunt School",
    school_name: "Mattahunt Elementary",
    building_id: "BPS-003",
    neighborhood: "Mattapan",
    project_type: "major_renovation",
    needs_building_program: false,
    total_usd: 36_000_000,
    capital_plan_usd: 16_000_000,
    estimate_low_usd: 16_000_000,
    estimate_high_usd: 44_000_000,
    basis:
      "SAMPLE total. Capital plan line CPS24970 is $16 million and is already marked in construction. The $36 million figure widens that line to an illustrative complete-renovation total for the ranking exercise.",
    data_flags: ["sample_fixture", "total_is_illustrative", "condition_and_enrollment_simulated"],
    factors: {
      building_condition: {
        normalized: 0.66,
        raw: "3.0 / 5 average system rating",
        explanation: "Simulated systems are worn but a full replacement is not what this line item is priced as.",
      },
      building_age: {
        normalized: 0.55,
        raw: "Built 1977",
        explanation: "The Hebron Street building opened in 1977 and has no MSBA renovation year in the derived table.",
      },
      educational_suitability: {
        normalized: 0.6,
        raw: "Fair educational suitability (2015)",
        explanation: "The 2015 educational rating is fair, which is why this fixture does not ask for a new building program.",
      },
      enrollment_pressure: {
        normalized: 0.62,
        raw: "Sample projection steady",
        explanation: "The simulated projection does not show a collapse in enrollment that would argue against reinvestment.",
      },
      energy_intensity: {
        normalized: 0.52,
        raw: "Mid-range 2023 site EUI",
        explanation: "BERDO 2023 energy use sits in the middle of this fixture, not at the extreme.",
      },
      equity_need: {
        normalized: 0.82,
        raw: "High low-income share, SY2026",
        explanation: "Mattapan's high SY2026 low-income share is the strongest factor on this row.",
      },
    },
  },
  {
    project_id: "CPS25133",
    project_name: "White Stadium Renovation",
    school_name: "White Stadium",
    building_id: null,
    neighborhood: "Roxbury",
    project_type: "other",
    needs_building_program: false,
    total_usd: 135_000_000,
    capital_plan_usd: 135_000_000,
    estimate_low_usd: 120_000_000,
    estimate_high_usd: 155_000_000,
    basis:
      "SAMPLE range around the published capital-plan amount. Line CPS25133 carries $135 million for the White Stadium renovation. This fixture uses that published amount as the total. It is an athletic facility, not a school building, so it has no building program.",
    data_flags: ["sample_fixture", "not_a_school_building", "no_building_id_on_capital_plan"],
    factors: {
      building_condition: {
        normalized: 0.72,
        raw: "Stadium systems described as failing in the capital plan",
        explanation:
          "There is no simulated school-system row for the stadium. The condition score is a stand-in based on the capital-plan description, and it is marked simulated.",
        source_file: "data/schools/SIMULATED_building_attributes.csv",
        source_is_simulated: true,
      },
      building_age: {
        normalized: 0.55,
        raw: "Historic stadium; no BPS building year",
        explanation:
          "White Stadium is not in the school building table, so age is a coarse stand-in rather than a year-built value from DERIVED_school_buildings.csv.",
        source_file: "data/schools/PUBLIC_capital_plan_fy27.csv",
        source_is_simulated: false,
      },
      educational_suitability: {
        normalized: 0.3,
        raw: "Not a school educational environment",
        explanation:
          "BuildBPS educational ratings do not apply to an athletic stadium, so this factor is intentionally low.",
        source_file: "data/schools/PUBLIC_capital_plan_fy27.csv",
        source_is_simulated: false,
      },
      enrollment_pressure: {
        normalized: 0.12,
        raw: "No enrolled school on this asset",
        explanation: "The stadium has no DESE enrollment. The factor is near zero so it does not pretend to be a capacity project.",
        source_file: "data/schools/SIMULATED_enrollment_projection.csv",
        source_is_simulated: true,
      },
      energy_intensity: {
        normalized: 0.55,
        raw: "No BERDO school match",
        explanation:
          "The 2023 BERDO school extract has no clean match for the stadium, so energy is a simulated stand-in and is badged as such.",
        source_file: "data/schools/SIMULATED_building_attributes.csv",
        source_is_simulated: true,
      },
      equity_need: {
        normalized: 0.4,
        raw: "Citywide athletic asset",
        explanation:
          "The stadium serves the city rather than one school's low-income share, so the equity factor stays modest in this fixture.",
        source_file: "data/schools/PUBLIC_capital_plan_fy27.csv",
        source_is_simulated: false,
      },
    },
  },
  {
    project_id: "CPS25260",
    project_name: "HVAC Repairs at Various Schools",
    school_name: "Various schools",
    building_id: null,
    neighborhood: null,
    project_type: "systems_repair",
    needs_building_program: false,
    total_usd: 48_000_000,
    capital_plan_usd: 10_000_000,
    estimate_low_usd: 10_000_000,
    estimate_high_usd: 48_000_000,
    basis:
      "SAMPLE total. Capital plan line CPS25260 is a $10 million annual HVAC program. The $48 million total illustrates a multi-year bundle of the same work. It is districtwide, so there is no single building id and no building program.",
    data_flags: ["sample_fixture", "total_is_illustrative", "districtwide_project", "condition_and_enrollment_simulated"],
    factors: {
      building_condition: {
        normalized: 0.5,
        raw: "HVAC failures across many buildings",
        explanation:
          "The simulated systems file shows repeated heating and ventilation deficiencies. This row averages them instead of scoring one school.",
      },
      building_age: {
        normalized: 0.36,
        raw: "Many buildings, mixed ages",
        explanation: "A districtwide repair line has no single year built, so age is damped so it cannot dominate the score.",
      },
      educational_suitability: {
        normalized: 0.22,
        raw: "Not a full educational renovation",
        explanation: "HVAC repairs improve classrooms but do not reset educational suitability the way a renovation does.",
      },
      enrollment_pressure: {
        normalized: 0.16,
        raw: "Not an enrollment project",
        explanation: "The simulated projection is not meaningful for a districtwide mechanical program, so the factor stays low.",
      },
      energy_intensity: {
        normalized: 0.7,
        raw: "High heating energy across BERDO schools",
        explanation: "Published BERDO school energy use is the reason a districtwide HVAC line scores as high as it does.",
      },
      equity_need: {
        normalized: 0.48,
        raw: "Spread across neighborhoods",
        explanation: "The work is not aimed at one school's student population, so equity is set near the middle.",
      },
    },
  },
  {
    project_id: "CPS25056",
    project_name: "Kennedy Academy Envelope",
    school_name: "Edward M. Kennedy Academy for Health Careers",
    building_id: "BPS-002",
    neighborhood: "Mission Hill",
    project_type: "systems_repair",
    needs_building_program: false,
    total_usd: 12_500_000,
    capital_plan_usd: 1_892_212,
    estimate_low_usd: 1_892_212,
    estimate_high_usd: 14_000_000,
    basis:
      "SAMPLE total. Capital plan line CPS25056 is $1,892,212 for the Kennedy Academy envelope study. The $12.5 million total is an illustrative construction figure if the study became a project. The building key is BPS-002 (Fenwood Street).",
    data_flags: ["sample_fixture", "total_is_illustrative", "condition_and_enrollment_simulated"],
    factors: {
      building_condition: {
        normalized: 0.4,
        raw: "3.4 / 5 average system rating",
        explanation: "Simulated ratings are better than the renovation candidates. The weak spot is the envelope, not the whole building.",
      },
      building_age: {
        normalized: 0.55,
        raw: "Built 1904",
        explanation: "The Fenwood Street building dates to 1904, which keeps age in the middle of this fixture even though other systems are fair.",
      },
      educational_suitability: {
        normalized: 0.36,
        raw: "Acceptable educational suitability (2015)",
        explanation: "BuildBPS 2015 did not flag this academy as an educational-environment emergency.",
      },
      enrollment_pressure: {
        normalized: 0.24,
        raw: "Sample projection inside capacity",
        explanation: "The simulated projection sits inside a sample capacity, so overcrowding is not the driver.",
      },
      energy_intensity: {
        normalized: 0.4,
        raw: "Moderate 2023 site EUI",
        explanation: "BERDO 2023 energy use is moderate. An envelope project would still cut heat loss in a 1904 shell.",
      },
      equity_need: {
        normalized: 0.42,
        raw: "Mid-range low-income share, SY2026",
        explanation: "The equity factor is present but lower than Madison Park, Blackstone, or the Mattahunt.",
      },
    },
  },
];

const scored = rawProjects.map((project) => ({ project, score: scoreOf(project.factors) }));
scored.sort((a, b) => b.score - a.score || a.project.project_id.localeCompare(b.project.project_id));

const scores = scored.map((s) => s.score);
if (new Set(scores).size !== scores.length) {
  throw new Error(`Fixture scores are not unique: ${scores.join(", ")}`);
}

function tierFor(score) {
  if (score >= 75) return "critical";
  if (score >= 55) return "high";
  if (score >= 35) return "medium";
  return "low";
}

const projects = scored.map(({ project, score }, index) => ({
  project_id: project.project_id,
  project_name: project.project_name,
  school_name: project.school_name,
  building_id: project.building_id,
  neighborhood: project.neighborhood,
  project_type: project.project_type,
  needs_building_program: project.needs_building_program,
  cost: {
    total_usd: project.total_usd,
    capital_plan_usd: project.capital_plan_usd,
    estimate_low_usd: project.estimate_low_usd,
    estimate_high_usd: project.estimate_high_usd,
    basis: project.basis,
    sources: [
      "data/schools/PUBLIC_capital_plan_fy27.csv",
      "data/schools/SIMULATED_cost_options.csv",
      "data/schools/SIMULATED_district_context.json",
    ],
  },
  risk: {
    score,
    rank: index + 1,
    tier: tierFor(score),
    factors: factorsFrom(project),
  },
  data_flags: project.data_flags,
  brief_path: `output/briefs/${project.project_id}.md`,
}));

function allocate(list) {
  let spent = 0;
  const funded = [];
  const deferred = [];
  for (const project of list) {
    const amount = project.cost.total_usd;
    if (spent + amount <= BUDGET) {
      spent += amount;
      funded.push({
        project_id: project.project_id,
        amount_usd: amount,
        cumulative_usd: spent,
        rank: project.risk.rank,
      });
    } else {
      deferred.push({
        project_id: project.project_id,
        amount_usd: amount,
        rank: project.risk.rank,
        reason: `Does not fit in the remaining $${(BUDGET - spent).toLocaleString("en-US")}.`,
      });
    }
  }
  const lastFunded = funded[funded.length - 1];
  return {
    budget_total_usd: BUDGET,
    method:
      "Fund in descending risk rank. Skip a project when its cost is larger than the remaining budget and keep testing the next project. This published file has no reviewer overrides.",
    funded,
    deferred,
    cut_line_rank: lastFunded ? lastFunded.rank : 0,
    unallocated_usd: BUDGET - spent,
  };
}

const allocation = allocate(projects);

const doc = {
  generated_at: "2026-12-05T16:30:00Z",
  budget_total_usd: BUDGET,
  budget_source:
    "Shared hackathon contract: a $605 million BPS capital-planning budget. SIMULATED_district_context.json records the published FY27–31 BPS lines as about $659.9 million across 51 rows (some duplicated). This fixture uses $605 million so staff can practice the cut line.",
  weights: WEIGHTS,
  projects,
};

function write(rel, contents) {
  const file = path.join(bundle, rel);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, contents);
}

function brief(project) {
  const tier = project.risk.tier;
  const dollars = (n) =>
    n.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
  return `# ${project.project_name}

**SAMPLE DATA.** This one-page brief is a fixture for the Relance demo. It is not a Boston Public Schools recommendation and it is not a description of real building conditions.

## Read this aloud

${project.project_name} (${project.project_id}) ranks **${project.risk.rank}** in this sample, with a risk score of **${project.risk.score}** (${tier}). The sample total is **${dollars(project.cost.total_usd)}**. The published FY27–31 capital-plan line is **${dollars(project.cost.capital_plan_usd)}**.

## What the money is

${project.cost.basis}

The sample range runs from ${dollars(project.cost.estimate_low_usd)} to ${dollars(project.cost.estimate_high_usd)}. Treat the range as a conversation bound, not a bid.

## Why the score looks like this

${project.risk.factors
  .map((factor) => {
    const badge = factor.source_is_simulated ? " Simulated data." : "";
    return `- **${factor.label}** (${Math.round(factor.weight * 1000) / 10}%): ${factor.explanation}${badge} Source: \`${factor.source_file}\`.`;
  })
  .join("\n")}

## What families should hear

Scores put the buildings with worse simulated conditions, older fabric, weaker 2015 educational ratings, and higher student need at the top. A high rank is not a vote to close a school, and a low rank is not a clean bill of health. White Stadium and the districtwide HVAC line are in the same list so staff can see a non-school project and a program that has no single building.

## Flags

${project.data_flags.map((flag) => `- ${flag.replaceAll("_", " ")}`).join("\n")}
`;
}

function floorPlanSvg({ sheet, title, school, projectId, level }) {
  const rooms =
    level === 1
      ? [
          [70, 70, 200, 230, "ADMINISTRATION"],
          [270, 70, 160, 230, "HEALTH"],
          [430, 70, 210, 230, "SCIENCE"],
          [640, 70, 230, 230, "SHOP A"],
          [70, 360, 280, 230, "DINING"],
          [350, 360, 170, 230, "KITCHEN"],
          [520, 360, 350, 230, "SHOP B"],
          [890, 70, 250, 520, "GYMNASIUM"],
        ]
      : [
          [70, 70, 180, 230, "CLASSROOM"],
          [250, 70, 180, 230, "CLASSROOM"],
          [430, 70, 180, 230, "CLASSROOM"],
          [610, 70, 180, 230, "SCIENCE"],
          [70, 360, 180, 230, "CLASSROOM"],
          [250, 360, 180, 230, "ART"],
          [430, 360, 180, 230, "MEDIA"],
          [610, 360, 260, 230, "SPECIAL ED."],
          [890, 70, 250, 520, "OPEN TO GYM BELOW"],
        ];
  const corridor = level === 1 ? [70, 300, 800, 60] : [70, 300, 800, 60];
  const roomSvg = rooms
    .map(([x, y, w, h, name]) => {
      const hatch =
        name.startsWith("OPEN")
          ? `<pattern id="hatch" patternUnits="userSpaceOnUse" width="8" height="8"><path d="M0 8 L8 0" stroke="#b9b1a4" stroke-width="1"/></pattern>`
          : "";
      const fill = name.startsWith("OPEN") ? "url(#hatch)" : "#fbfbf8";
      return `${hatch}<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="#1a1814" stroke-width="2.5"/>
        <text x="${x + w / 2}" y="${y + h / 2}" text-anchor="middle" font-family="IBM Plex Mono, ui-monospace, monospace" font-size="13" fill="#1a1814">${name}</text>`;
    })
    .join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1220 820" width="1220" height="820">
  <rect width="1220" height="820" fill="#f7f4ee"/>
  <rect x="36" y="28" width="1148" height="760" fill="#fff" stroke="#1a1814" stroke-width="1.5"/>
  <text x="70" y="58" font-family="Source Sans 3, sans-serif" font-size="14" fill="#8f2d2d" font-weight="700">SAMPLE DATA — NOT FOR CONSTRUCTION</text>
  <text x="70" y="78" font-family="Source Sans 3, sans-serif" font-size="12" fill="#4a453c">${school} · ${projectId}</text>
  ${roomSvg}
  <rect x="${corridor[0]}" y="${corridor[1]}" width="${corridor[2]}" height="${corridor[3]}" fill="#f3efe6" stroke="#1a1814" stroke-width="2.5"/>
  <text x="${corridor[0] + corridor[2] / 2}" y="${corridor[1] + 36}" text-anchor="middle" font-family="IBM Plex Mono, ui-monospace, monospace" font-size="13" fill="#1a1814">CORRIDOR</text>
  <circle cx="1120" cy="120" r="18" fill="none" stroke="#1a1814" stroke-width="1.5"/>
  <path d="M1120 108 L1120 96 L1126 108 Z" fill="#1a1814"/>
  <text x="1120" y="124" text-anchor="middle" font-family="sans-serif" font-size="11">N</text>
  <g font-family="Source Sans 3, sans-serif" fill="#1a1814">
    <rect x="70" y="680" width="1040" height="86" fill="none" stroke="#1a1814" stroke-width="1.5"/>
    <text x="86" y="708" font-size="18" font-family="Source Serif 4, Georgia, serif">${sheet}</text>
    <text x="170" y="708" font-size="16">${title}</text>
    <text x="86" y="732" font-size="13" fill="#4a453c">${school}</text>
    <text x="86" y="752" font-size="12" fill="#8f2d2d">Fixture plan for the Relance demo. Room names are illustrative. Do not issue.</text>
    <text x="860" y="732" font-size="13">Scale: none</text>
    <text x="860" y="752" font-size="13">Sheet ${sheet}</text>
  </g>
</svg>
`;
}

function programFor(projectId) {
  if (projectId === "CPS25051") {
    return {
      project_id: projectId,
      design_enrollment: 1200,
      grades: "9–12",
      standard: "Sample space summary patterned on an MSBA-style program. Not an MSBA submission.",
      spaces: [
        ["Core academic", "General classroom", 18, 850, "Sample count for a 1,200-student vocational high school."],
        ["Science", "Science laboratory", 6, 1200, "Includes prep space in the NSF."],
        ["Vocational", "Career and technical shop", 8, 1800, "Shops are the reason this plan is larger than a comprehensive high school."],
        ["Special education", "Resource and small-group room", 4, 450, ""],
        ["Arts", "Art or music studio", 3, 1100, ""],
        ["Health and PE", "Gymnasium", 1, 12000, "Shown as a double-height space on the sample sheets."],
        ["Health and PE", "Locker rooms", 2, 1200, ""],
        ["Media", "Library and media center", 1, 3500, ""],
        ["Dining", "Cafeteria", 1, 5500, ""],
        ["Dining", "Kitchen and servery", 1, 1800, ""],
        ["Administration", "Main office and guidance", 1, 3200, ""],
        ["Medical", "Nurse suite", 1, 700, ""],
        ["Student support", "Family and community room", 1, 900, ""],
      ],
      grossing_factor: 1.5,
      assumptions: [
        "Design enrollment of 1,200 is a sample, not the official BPS or MSBA enrollment.",
        "Space sizes follow the shape of an MSBA space summary and are not taken from a signed educational program.",
        "Grossing factor 1.50 covers walls, corridors, toilets, and mechanical space.",
      ],
      sources: [
        "data/schools/PUBLIC_capital_plan_fy27.csv",
        "data/schools/DERIVED_school_buildings.csv",
        "data/schools/rules/",
      ],
    };
  }
  return {
    project_id: projectId,
    design_enrollment: 600,
    grades: "9–12",
    standard: "Sample space summary patterned on an MSBA-style program. Not an MSBA submission.",
    spaces: [
      ["Core academic", "General classroom", 16, 850, "Sample count for a 600-student high school."],
      ["Science", "Science laboratory", 4, 1200, ""],
      ["Special education", "Resource room", 3, 450, ""],
      ["Arts", "Art studio", 2, 1000, ""],
      ["Health and PE", "Gymnasium", 1, 9000, ""],
      ["Media", "Library", 1, 2500, ""],
      ["Dining", "Cafeteria and kitchen", 1, 4500, "Combined in this sample."],
      ["Administration", "Main office", 1, 2200, ""],
      ["Medical", "Nurse suite", 1, 600, ""],
    ],
    grossing_factor: 1.45,
    assumptions: [
      "Design enrollment of 600 is a sample for Brighton High in this fixture.",
      "The plan set is one sample sheet, not a permit set.",
    ],
    sources: ["data/schools/PUBLIC_capital_plan_fy27.csv", "data/schools/DERIVED_school_buildings.csv"],
  };
}

function finalizeProgram(draft) {
  const spaces = draft.spaces.map(([category, name, count, nsfEach, notes]) => ({
    category,
    name,
    count,
    nsf_each: nsfEach,
    nsf_total: count * nsfEach,
    notes,
  }));
  const total_nsf = spaces.reduce((sum, space) => sum + space.nsf_total, 0);
  const gross_sf = Math.round(total_nsf * draft.grossing_factor);
  return {
    project_id: draft.project_id,
    design_enrollment: draft.design_enrollment,
    standard: draft.standard,
    spaces,
    total_nsf,
    grossing_factor: draft.grossing_factor,
    gross_sf,
    assumptions: draft.assumptions,
    sources: draft.sources,
    grades: draft.grades,
  };
}

function programMd(program, school) {
  const rows = program.spaces
    .map(
      (space) =>
        `| ${space.category} | ${space.name} | ${space.count} | ${space.nsf_each} | ${space.nsf_total} | ${space.notes || ""} |`,
    )
    .join("\n");
  return `# Building program — ${school}

**SAMPLE DATA.** ${program.standard}

Design enrollment: ${program.design_enrollment}. Grades: ${program.grades}. Total NSF: ${program.total_nsf.toLocaleString("en-US")}. Grossing factor: ${program.grossing_factor}. Gross SF: ${program.gross_sf.toLocaleString("en-US")}.

| Category | Name | Count | NSF each | NSF total | Notes |
| --- | --- | --- | --- | --- | --- |
${rows}

## Assumptions

${program.assumptions.map((item) => `- ${item}`).join("\n")}
`;
}

function simplePdf(lines) {
  const escaped = lines.map((line) =>
    line.replaceAll("\\", "\\\\").replaceAll("(", "\\(").replaceAll(")", "\\)"),
  );
  const commands = ["BT", "/F1 11 Tf", "50 740 Td", "16 TL"];
  escaped.forEach((line, index) => {
    if (index === 0) commands.push(`(${line}) Tj`);
    else commands.push(`(${line}) '`);
  });
  commands.push("ET");
  const stream = commands.join("\n");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let body = "%PDF-1.4\n";
  const offsets = [0];
  objects.forEach((object, index) => {
    offsets.push(body.length);
    body += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xref = body.length;
  let xrefTable = `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i < offsets.length; i += 1) {
    xrefTable += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  }
  body += `${xrefTable}trailer << /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return body;
}

const archProjects = [];
for (const projectId of ["CPS25051", "CPS25367"]) {
  const project = projects.find((item) => item.project_id === projectId);
  const draft = programFor(projectId);
  const program = finalizeProgram(draft);
  const sheets =
    projectId === "CPS25051"
      ? [
          ["A-101", "Level 1 Floor Plan", 1],
          ["A-102", "Level 2 Floor Plan", 2],
        ]
      : [["A-101", "Level 1 Floor Plan", 1]];
  const sheetMeta = sheets.map(([sheetNumber, title]) => ({
    sheet_number: sheetNumber,
    title,
    svg_path: `output/architecture/${projectId}/${sheetNumber}.svg`,
  }));
  for (const [sheetNumber, title, level] of sheets) {
    write(
      `architecture/${projectId}/${sheetNumber}.svg`,
      floorPlanSvg({
        sheet: sheetNumber,
        title,
        school: project.school_name,
        projectId,
        level,
      }),
    );
  }
  write(`architecture/${projectId}/program.json`, `${JSON.stringify(program, null, 2)}\n`);
  write(`architecture/${projectId}/program.md`, programMd(program, project.school_name));
  write(
    `architecture/${projectId}/planset.pdf`,
    simplePdf([
      "RELANCE SAMPLE PLAN SET",
      "SAMPLE DATA - not for construction, bidding, or permitting.",
      "",
      project.school_name,
      project.project_name,
      `Project ${projectId}  Building ${project.building_id}`,
      "",
      `Design enrollment (sample): ${program.design_enrollment}`,
      `Grades: ${program.grades}`,
      `Gross area (sample): ${program.gross_sf} SF`,
      "",
      "Sheets in this fixture:",
      ...sheetMeta.map((sheet) => `  ${sheet.sheet_number}  ${sheet.title}`),
      "",
      "Room names and areas are illustrative.",
      "Simulated building conditions are not real BPS findings.",
    ]),
  );
  archProjects.push({
    project_id: projectId,
    project_name: project.project_name,
    school_name: project.school_name,
    building_id: project.building_id,
    design_enrollment: program.design_enrollment,
    grades: program.grades,
    gross_sf: program.gross_sf,
    program_path: `output/architecture/${projectId}/program.json`,
    program_md_path: `output/architecture/${projectId}/program.md`,
    sheets: sheetMeta,
    planset_pdf_path: `output/architecture/${projectId}/planset.pdf`,
    sources: program.sources,
    assumptions: program.assumptions,
  });
}

const index = {
  generated_at: "2026-12-05T16:30:00Z",
  projects: archProjects,
};

const methodology = `# Methodology

**SAMPLE DATA.** This note describes the fixture loaded when \`output/projects.json\` is not in the repo yet. It is not the analysis pipeline's methodology. When Agent A publishes \`output/methodology.md\`, this page renders that file instead and this sample note disappears.

## What this screen is for

Relance ranks Boston Public Schools capital projects so capital-planning staff can see what the $605 million budget covers, what it does not, and who signed off.

## Score

Each project has factors. Every factor has a normalized value from 0 to 1. Higher means more risk or more need.

\`score = 100 × Σ (weight × normalized)\`

Published weights in this fixture:

| Factor | Weight | Source | Provenance |
| --- | --- | --- | --- |
| Building condition | 28% | \`SIMULATED_building_systems.csv\` | Simulated |
| Building age | 14% | \`DERIVED_school_buildings.csv\` | Derived from public records |
| Educational suitability | 18% | \`PUBLIC_schools_buildbps_2015-16.csv\` | Published (2015) |
| Enrollment pressure | 12% | \`SIMULATED_enrollment_projection.csv\` | Simulated |
| Energy intensity | 12% | \`energy_berdo/PUBLIC_berdo_schools_2023.csv\` | Published |
| Equity need | 16% | \`DERIVED_school_buildings.csv\` (low-income share) | Derived |

Weights sum to 1. The dashboard recomputes scores in the browser when staff move the sliders, using the stored \`normalized\` values. Staff do not need to rerun the pipeline to see a new rank.

Tiers on the published fixture, and the tiers the dashboard uses after a weight change:

- **Critical** — 75 to 100
- **High** — 55 to 74.9
- **Medium** — 35 to 54.9
- **Low** — below 35

Until someone edits weights, the screen keeps the tier stored on each project.

## Allocation

Budget: **$605,000,000**, from the shared contract for this exercise.

The rule is deliberate: walk the list from highest risk score to lowest, fund a project when its full cost still fits, and **skip** a project that does not fit so a smaller one behind it can still be funded. The sample set is built so White Stadium ($135 million) does not fit after the higher-ranked schools, while the smaller HVAC bundle does.

Reviewer overrides happen only in the browser:

- A **score override** replaces the model score before ranking. It requires a name and a written reason.
- **Defer** keeps a project out even when the dollars would fit.
- **Fund** reserves the project first. It still has to fit in the budget. It does not create new money.

Nothing in the override log is uploaded. It stays in this browser until someone exports it.

## Cost

\`capital_plan_usd\` is the FY27–31 published line from \`PUBLIC_capital_plan_fy27.csv\`. \`total_usd\` on most fixture rows is **illustrative**, so the portfolio is large enough to show a cut line. The basis sentence on every project says which number is which. Do not read a sample total as a bid or as the capital-plan appropriation.

## Identity

\`project_id\` is the capital plan's \`project_number\` (for example \`CPS25051\`). \`building_id\` is the BPS building key (\`BPS-116\`) from \`DERIVED_school_buildings.csv\`. Districtwide lines and White Stadium have a null building id because the capital plan does not give them one.

## Architecture fixture

Madison Park (\`CPS25051\`) and Brighton High (\`CPS25367\`) include a sample program, SVG sheets, and a one-page PDF. Blackstone is flagged as needing a program and has **no** architecture entry, so the empty state is visible. Sheets are stamped sample and are not for construction.

## Provenance

- \`PUBLIC_\` files are published data, kept as published.
- \`DERIVED_\` files were built by the dataset organizers from public sources.
- \`SIMULATED_\` files are synthetic stand-ins. The dashboard badges every factor with \`source_is_simulated: true\`. Simulated findings are not real conditions.
`;

write("projects.json", `${JSON.stringify(doc, null, 2)}\n`);
write("allocation.json", `${JSON.stringify(allocation, null, 2)}\n`);
write("methodology.md", methodology);
write(
  "architecture/index.json",
  `${JSON.stringify(index, null, 2)}\n`,
);
for (const project of projects) write(`briefs/${project.project_id}.md`, brief(project));

const fundedSum = allocation.funded.reduce((sum, row) => sum + row.amount_usd, 0);
console.log(
  projects
    .map((project) => `${project.risk.rank}. ${project.risk.score.toFixed(1)} ${project.risk.tier} ${project.project_id} $${project.cost.total_usd}`)
    .join("\n"),
);
console.log("funded", fundedSum, "unallocated", allocation.unallocated_usd, "deferred", allocation.deferred.map((row) => row.project_id).join(", "));
