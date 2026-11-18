import { createRoot } from "react-dom/client";
import "@knowlens/ui/styles.css";
import { KnowLensIntlProvider } from "@knowlens/ui";
import { ExperienceCenterPage } from "@/knowlens/ExperienceCenterPage.js";
import { KnowledgeBasePage } from "@/knowlens/KnowledgeBasePage.js";
import { SkillsPage } from "@/knowlens/SkillsPage.js";

type Theme = "light" | "dark" | "zai-light" | "zai-dark" | "system";

function resolveTheme(theme: Theme): "light" | "dark" {
  if (theme === "system") {
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  return theme === "dark" || theme === "zai-dark" ? "dark" : "light";
}

function applyTheme(): void {
  const saved = (localStorage.getItem("knowlens-theme") as Theme | null) ?? "zai-light";
  const resolved = resolveTheme(saved);
  const applied =
    saved === "system" ? (resolved === "dark" ? "zai-dark" : "zai-light") : saved;
  document.documentElement.classList.toggle("dark", resolved === "dark");
  document.documentElement.classList.toggle("theme-zai-light", applied === "zai-light");
  document.documentElement.classList.toggle("theme-zai-dark", applied === "zai-dark");
}

applyTheme();

const view = new URLSearchParams(window.location.search).get("view") || "experience";
const page =
  view === "knowledge" ? (
    <KnowledgeBasePage />
  ) : view === "skills" ? (
    <SkillsPage />
  ) : (
    <ExperienceCenterPage />
  );

const container = document.getElementById("root");
if (container) {
  createRoot(container).render(<KnowLensIntlProvider>{page}</KnowLensIntlProvider>);
}