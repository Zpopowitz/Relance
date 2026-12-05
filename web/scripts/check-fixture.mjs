import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const bundle = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src/fixtures/bundle");

function round1(value) {
  return Math.round(value * 10) / 10;
}

function fail(message) {
  console.error(message);
  process.exitCode = 1;
}

const projects = JSON.parse(fs.readFileSync(path.join(bundle, "projects.json"), "utf8"));
const allocation = JSON.parse(fs.readFileSync(path.join(bundle, "allocation.json"), "utf8"));
const index = JSON.parse(fs.readFileSync(path.join(bundle, "architecture/index.json"), "utf8"));

const weightSum = Object.values(projects.weights).reduce((sum, value) => sum + value, 0);
if (Math.abs(weightSum - 1) > 0.001) fail(`weights sum to ${weightSum}`);

const scores = [];
for (const project of projects.projects) {
  let sum = 0;
  for (const factor of project.risk.factors) {
    sum += projects.weights[factor.key] * factor.normalized;
    if (factor.source_is_simulated && !/SIMULATED_/i.test(factor.source_file) && factor.key !== "building_condition" && factor.key !== "enrollment_pressure") {
      /* stadium stand-ins may point at simulated files; no extra rule */
    }
  }
  const score = round1(sum * 100);
  scores.push(score);
  if (Math.abs(score - project.risk.score) > 0.05) {
    fail(`${project.project_id} stored score ${project.risk.score} != formula ${score}`);
  }
  const brief = path.join(bundle, "briefs", `${project.project_id}.md`);
  if (!fs.existsSync(brief)) fail(`missing brief ${brief}`);
  if (!fs.readFileSync(brief, "utf8").includes("SAMPLE DATA")) {
    fail(`${project.project_id} brief is not labeled SAMPLE DATA`);
  }
}

if (new Set(scores).size !== scores.length) fail("scores are not unique");
const ranked = [...projects.projects].sort((a, b) => b.risk.score - a.risk.score);
ranked.forEach((project, index) => {
  if (project.risk.rank !== index + 1) fail(`${project.project_id} rank ${project.risk.rank} != ${index + 1}`);
});

const ids = new Set(projects.projects.map((project) => project.project_id));
const seen = new Set();
let spent = 0;
for (const row of allocation.funded) {
  if (!ids.has(row.project_id)) fail(`funded unknown ${row.project_id}`);
  seen.add(row.project_id);
  spent += row.amount_usd;
}
for (const row of allocation.deferred) {
  if (!ids.has(row.project_id)) fail(`deferred unknown ${row.project_id}`);
  if (seen.has(row.project_id)) fail(`both funded and deferred ${row.project_id}`);
  seen.add(row.project_id);
}
if (seen.size !== ids.size) fail("allocation does not cover every project");
if (spent + allocation.unallocated_usd !== projects.budget_total_usd) {
  fail(`funded ${spent} + unallocated ${allocation.unallocated_usd} != budget`);
}
if (!allocation.deferred.some((row) => row.project_id === "CPS25133")) {
  fail("White Stadium should be deferred in the sample so the skip rule is visible");
}
if (!allocation.funded.some((row) => row.project_id === "CPS25260")) {
  fail("HVAC bundle should be funded after White Stadium is skipped");
}

for (const project of index.projects) {
  if (!ids.has(project.project_id)) fail(`architecture project ${project.project_id} is not in the portfolio`);
  for (const relative of [project.program_path, project.program_md_path, project.planset_pdf_path]) {
    const file = path.join(bundle, relative.replace(/^output\//, ""));
    if (!fs.existsSync(file)) fail(`missing ${file}`);
  }
  for (const sheet of project.sheets) {
    const file = path.join(bundle, sheet.svg_path.replace(/^output\//, ""));
    if (!fs.existsSync(file)) fail(`missing ${file}`);
    const svg = fs.readFileSync(file, "utf8");
    if (!svg.includes("SAMPLE DATA")) fail(`${file} is not labeled SAMPLE DATA`);
  }
}

if (!fs.readFileSync(path.join(bundle, "methodology.md"), "utf8").includes("SAMPLE DATA")) {
  fail("methodology is not labeled SAMPLE DATA");
}

if (process.exitCode) {
  console.error("fixture check failed");
} else {
  console.log(`fixture ok: ${projects.projects.length} projects, funded $${spent.toLocaleString("en-US")}, unallocated $${allocation.unallocated_usd.toLocaleString("en-US")}`);
}
