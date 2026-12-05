import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { allocateBudget } from "../src/lib/allocation";
import { normalizeProjectsFile } from "../src/lib/normalize";
import { effectiveWeights, modelScore, rankProjects } from "../src/lib/scoring";

const root = process.env.RELANCE_ROOT
  ? path.resolve(process.env.RELANCE_ROOT)
  : path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

describe("default dashboard view", () => {
  const projectsFile = JSON.parse(readFileSync(path.join(root, "output/projects.json"), "utf8"));
  const allocationFile = JSON.parse(readFileSync(path.join(root, "output/allocation.json"), "utf8"));
  const catalog = normalizeProjectsFile(projectsFile);
  const ranked = rankProjects(catalog.projects, catalog.weights, {}, catalog.weights);
  const allocation = allocateBudget(ranked, catalog.budget_total_usd);

  it("matches allocation.json at the published weights", () => {
    assert.equal(ranked[0]?.project.project_id, "CPS25369");
    assert.equal(ranked[0]?.adoptedScore, 64.4);
    assert.equal(ranked[1]?.project.project_id, "CPS25133");
    assert.equal(ranked[1]?.adoptedScore, 62.4);
    assert.equal(allocation.funded.length, 22);
    assert.equal(allocation.fundedUsd, 578_681_096);
    assert.equal(allocation.deferred.length, 17);
    assert.equal(allocation.unallocatedUsd, allocationFile.unallocated_usd);
    assert.deepEqual(
      allocation.funded.map((row) => row.project.project.project_id),
      allocationFile.funded.map((row: { project_id: string }) => row.project_id),
    );
    assert.deepEqual(
      allocation.deferred.map((row) => row.project.project.project_id),
      allocationFile.deferred.map((row: { project_id: string }) => row.project_id),
    );
  });

  it("renormalizes the way the pipeline does", () => {
    const white = catalog.projects.find((project) => project.project_id === "CPS25133");
    const ruth = catalog.projects.find((project) => project.project_id === "CPS25252");
    assert.ok(white && ruth);
    const whiteWeights = effectiveWeights(white, catalog.weights);
    assert.ok(Math.abs((whiteWeights.building_condition ?? 0) - 0.18) < 1e-9);
    assert.equal(whiteWeights.berdo_emissions_gap, undefined);
    const ruthWeights = effectiveWeights(ruth, catalog.weights);
    assert.ok(Math.abs((ruthWeights.building_condition ?? 0) - 0.1224) < 1e-9);
    assert.ok(Math.abs((ruthWeights.flood_exposure ?? 0) - 0.16) < 1e-9);
    assert.equal(ruthWeights.berdo_emissions_gap, undefined);
    for (const project of catalog.projects) {
      assert.equal(modelScore(project, catalog.weights), project.risk.score, project.project_id);
    }
  });
});
