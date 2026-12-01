// ENGINEERING PLACEHOLDER (Phase 8A), not a design decision. Replaced by Impeccable in 8B.
// deck.gl positions its canvas absolutely at full size; without a bounded box the map
// covers the page and blocks every operator control. This gives it the smallest box that
// keeps the console usable.
export const MAP_BOX = { position: "relative", height: "60vh" } as const;
