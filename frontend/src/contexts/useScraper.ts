import { useContext } from "react";
import { ScraperContext } from "./ScraperContext";

export function useScraper() {
  const context = useContext(ScraperContext);
  if (!context) {
    throw new Error("useScraper must be used within a ScraperProvider");
  }
  return context;
}
