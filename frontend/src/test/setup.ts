import "@testing-library/jest-dom";

// jsdom does not implement 2D canvas; stub gracefully for AuroraStarsCanvas tests.
if (typeof HTMLCanvasElement !== "undefined") {
  HTMLCanvasElement.prototype.getContext = () => null;
}
