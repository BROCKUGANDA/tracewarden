import { describe, expect, test } from "bun:test";
import {
  THREAT_CATEGORIES,
  THREAT_CATEGORY_IDS,
  getThreatCategory,
  isThreatCategory,
  mergeTaxonomy,
} from "../src/index.js";

describe("security taxonomy", () => {
  test("ids are unique and match their keys", () => {
    const ids = Object.entries(THREAT_CATEGORIES).map(([k, v]) => {
      expect(v.id).toBe(k);
      return v.id;
    });
    expect(new Set(ids).size).toBe(ids.length);
  });

  test("related ids all resolve to real categories", () => {
    for (const c of Object.values(THREAT_CATEGORIES)) {
      for (const r of c.related) expect(isThreatCategory(r)).toBe(true);
    }
  });

  test("unknown categories return undefined", () => {
    expect(getThreatCategory("nope")).toBeUndefined();
    expect(isThreatCategory("nope")).toBe(false);
  });

  test("custom categories extend but cannot shadow built-ins", () => {
    const merged = mergeTaxonomy([
      { id: "org_custom", label: "Custom", description: "", defaultSeverity: "low", related: [] },
      { id: "prompt_injection", label: "Hijack", description: "", defaultSeverity: "low", related: [] },
    ]);
    expect(merged.get("org_custom")?.label).toBe("Custom");
    expect(merged.get("prompt_injection")?.label).toBe(THREAT_CATEGORIES.prompt_injection.label);
    expect(merged.size).toBe(THREAT_CATEGORY_IDS.length + 1);
  });
});
