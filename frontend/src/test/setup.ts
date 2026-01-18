import "@testing-library/jest-dom";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Clear all mocks and cleanup after each test
afterEach(() => {
  cleanup();
});
