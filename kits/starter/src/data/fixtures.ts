// Sample data for the starter prototype. Prototypes never call real APIs.

export type Status = "active" | "draft" | "paused" | "failed";

export type Item = {
  id: string;
  name: string;
  owner: string;
  status: Status;
  updatedAt: string;
  description: string;
  metric: number;
};

export const product = { name: "Workspace" };

export const items: Item[] = [
  { id: "1", name: "Renewal reminders", owner: "Priya Shah", status: "active", updatedAt: "2026-10-12", description: "Calls customers a week before their plan renews.", metric: 82 },
  { id: "2", name: "Payment follow-up", owner: "Arjun Mehta", status: "paused", updatedAt: "2026-10-10", description: "Follows up on overdue invoices by phone and email.", metric: 47 },
  { id: "3", name: "Onboarding survey", owner: "Neha Rao", status: "draft", updatedAt: "2026-10-08", description: "", metric: 12 },
  { id: "4", name: "Lead qualification", owner: "Rahul Iyer", status: "failed", updatedAt: "2026-10-05", description: "Scores new leads before they reach sales.", metric: 30 },
  { id: "5", name: "Feedback calls", owner: "Kavya Nair", status: "active", updatedAt: "2026-10-01", description: "Asks recent customers how the first month went.", metric: 91 },
];

export const stats = [
  { label: "Active", value: items.filter((item) => item.status === "active").length },
  { label: "Needs attention", value: items.filter((item) => item.status === "failed" || item.status === "paused").length },
  { label: "Total", value: items.length },
];
