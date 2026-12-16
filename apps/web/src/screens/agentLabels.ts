
// Catalog agents only carry an Arabic display name. In English show the agent
// key as a readable title ("data_analyst" -> "Data Analyst") instead of Arabic
// text inside an English interface.
export function agentDisplayName(ag: { agent_key?: unknown; name_ar?: unknown }, lang: string): string {
  const key = String(ag.agent_key ?? "");
  if (lang === "en" && key) {
    return key.split(/[_\-\s]+/).filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");
  }
  return String(ag.name_ar || key);
}

// Eastern Arabic digits and decimal separator for a numeric value in Arabic UI.
export function localizeNumberText(value: unknown, lang: string): string {
  const text = String(value ?? "");
  void lang; // Western digits and decimal point everywhere.
  return text;
}

// Catalog responsibilities come from the backend in Arabic; English UI shows these.
const RESPONSIBILITY_EN: Record<string, string> = {
  research: "Gathers and summarizes sources and cites results back to them.",
  coding: "Designs code and tests and reviews architecture, without running unauthorized system commands.",
  data_analysis: "Analyzes numbers, comparisons and exact calculations.",
  communication: "Drafts messages and notifications, and requires explicit approval before anything is sent outside.",
  knowledge: "Retrieves and organizes memory and indexed documents, respecting permissions.",
  security_audit: "Checks defensive gaps, compliance and policies for authorized assets only.",
  planning_coordination: "Splits complex goals, coordinates hand-offs between agents and prevents loops.",
};

export function agentResponsibility(ag: { agent_key?: unknown; responsibility?: unknown }, lang: string): string {
  const key = String(ag.agent_key ?? "");
  if (lang === "en" && RESPONSIBILITY_EN[key]) return RESPONSIBILITY_EN[key];
  return String(ag.responsibility ?? "");
}
