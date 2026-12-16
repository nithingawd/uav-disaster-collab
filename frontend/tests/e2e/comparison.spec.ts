import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test("a saved comparison switches between indexed charts and downloads all metrics", async ({
  page,
}) => {
  const name = '=Coastal, "drill"';
  await page.route("**/workspace/comparisons/test-comparison", (route) =>
    route.fulfill({
      headers: { "access-control-allow-origin": "*" },
      json: {
        id: "test-comparison",
        revision: "test-revision",
        intervention_run: null,
        draft: { name, duration_s: 900, seed: 73, tasks: [] },
        rows: [
          { algorithm: "greedy_nearest", status: "completed", run_id: "run-a" },
          { algorithm: "energy_aware_insertion", status: "completed", run_id: "run-b" },
          { algorithm: "hungarian_rolling", status: "queued", run_id: null },
        ],
      },
    }),
  );
  await page.route("**/runs", (route) =>
    route.fulfill({
      headers: { "access-control-allow-origin": "*" },
      json: [
        {
          id: "run-b",
          algorithm: "energy_aware_insertion",
          kpis: { pwc: 1 },
          counts: { tasks_completed: 17, critical_started: 3, critical_released: 3 },
          timing: {},
        },
        {
          id: "run-a",
          algorithm: "greedy_nearest",
          kpis: { pwc: 0.9, battery_depletion_events: 0, energy_per_task_wh: 15.12345 },
          counts: { tasks_completed: 15, critical_started: 2, critical_released: 3 },
          timing: { wall_s: 0.8 },
        },
      ],
    }),
  );
  await page.goto("/compare/test-comparison");
  const charts = page.getByRole("region", { name: "Metric charts", exact: true });
  const metric = charts.getByRole("combobox", { name: "Chart metric" });
  await expect(metric).toHaveValue("Jobs completed");
  await expect(charts.getByRole("heading", { level: 3 })).toHaveCount(1);
  const jobs = charts.getByRole("region", { name: "Jobs completed", exact: true });
  await expect(jobs.getByRole("listitem", { name: "Planner 1, Greedy Nearest, 15" })).toBeVisible();
  await expect(
    jobs.getByRole("listitem", { name: "Planner 2, Energy-Aware Insertion, 17" }),
  ).toBeVisible();
  await expect(jobs.locator(".comparison-tick").first()).toHaveText("0");
  // A page left open across a stylesheet update can still have the older theme variables.
  await page.locator("html").evaluate((root) => {
    for (const size of ["chart-min", "plot", "axis", "bar"]) {
      root.style.removeProperty(`--z-comparison-${size}`);
    }
  });
  const heights = await jobs
    .locator(".comparison-bar-fill")
    .evaluateAll((bars) => bars.map((bar) => bar.getBoundingClientRect().height));
  expect(heights).toHaveLength(2);
  expect(heights[0]).toBeGreaterThan(80);
  expect(heights[1]).toBeGreaterThan(heights[0]!);
  const ticks = await jobs
    .locator(".comparison-tick")
    .evaluateAll((marks) => marks.map((mark) => mark.getBoundingClientRect().top));
  expect(Math.max(...ticks) - Math.min(...ticks)).toBeGreaterThan(100);
  await metric.selectOption("Total compute time");
  await expect(charts.getByRole("heading", { level: 3 })).toHaveText("Total compute time");
  await metric.selectOption({ label: "All" });
  await expect(charts.getByRole("heading", { level: 3 })).toHaveCount(10);
  const critical = charts.getByRole("region", { name: "Critical started / released", exact: true });
  await expect(critical.getByText("2 / 3", { exact: true })).toBeVisible();
  await expect(critical.getByText("3 / 3", { exact: true })).toBeVisible();
  const battery = charts.getByRole("region", { name: "Battery depletion events", exact: true });
  await expect(
    battery.getByRole("listitem", { name: "Planner 1, Greedy Nearest, 0" }),
  ).toBeVisible();
  await expect(
    battery.getByRole("listitem", { name: "Planner 2, Energy-Aware Insertion, Unavailable" }),
  ).toBeVisible();

  await metric.selectOption("Jobs completed");
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download results (CSV)" }).click();
  const download = await downloaded;
  expect(download.suggestedFilename()).toBe("comparison-test-comparison.csv");
  const csv = await readFile((await download.path())!, "utf8");
  const [header, first, second, pending] = csv.trimEnd().split("\r\n");
  expect(header).toContain('"Critical jobs started","Critical jobs released"');
  expect(first).toContain(`"'${name.replaceAll('"', '""')}"`);
  expect(first).toContain('"greedy_nearest","completed","run-a",15,90,,15.12345,,0');
  expect(second).toContain('"energy_aware_insertion","completed","run-b"');
  expect(pending).toContain('"hungarian_rolling","queued"');
});
