import { describe, expect, it } from "vitest";
import { applyTheme } from "../../src/design/theme";
import { snapFor } from "../../src/views/tablet";

describe("field tablet", () => {
  it("writes 44 px hit sizes on the tablet and restores the laptop sizes", () => {
    const root = document.createElement("div");
    applyTheme("light", root, "tablet");
    expect(root.dataset.device).toBe("tablet");
    expect(root.style.getPropertyValue("--z-hit")).toBe("44px");
    expect(root.style.getPropertyValue("--z-row")).toBe("44px");
    expect(root.style.getPropertyValue("--z-drawer")).toBe("400px");
    applyTheme("light", root, "laptop");
    expect(root.style.getPropertyValue("--z-hit")).toBe("32px");
    expect(root.style.getPropertyValue("--z-drawer")).toBe("");
  });

  it("snaps a dragged sheet to the nearest point", () => {
    expect(snapFor(0.1)).toBe("peek");
    expect(snapFor(0.4)).toBe("half");
    expect(snapFor(0.8)).toBe("full");
  });
});
