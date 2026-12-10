import { describe, expect, test } from "bun:test";
import { nameFromEmail } from "@/lib/session";
import { utcStamp } from "@/lib/utils";

describe("display helpers tolerate missing values", () => {
  test("utcStamp formats real timestamps and never throws on empty ones", () => {
    expect(utcStamp("2026-12-07T22:09:20.000Z")).toBe("2026-12-07 22:09:20Z");
    // A webhook that never delivered has last_delivery_at = null → "".
    expect(() => utcStamp("")).not.toThrow();
    expect(utcStamp("")).toBe("—");
    expect(utcStamp("not-a-date")).toBe("—");
  });

  test("nameFromEmail falls back to Analyst for a missing email", () => {
    expect(nameFromEmail(undefined)).toBe("Analyst");
    expect(nameFromEmail(null)).toBe("Analyst");
    expect(nameFromEmail("ada.okonkwo@example.com")).toBe("Ada Okonkwo");
  });
});
