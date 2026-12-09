import {
  BarChart3,
  Cpu,
  Database,
  FileSearch,
  type LucideIcon,
  ScanSearch,
  Settings,
  ShieldCheck,
} from "lucide-react";

/** The user area: a light top bar, three places (D-073). */
export const USER_NAV = [
  { to: "/", label: "Check a post" },
  { to: "/checks", label: "My Checks" },
  { to: "/how", label: "How It Works" },
] as const;

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  group: "Results" | "Tools";
}

/** The research area: technical views for the thesis (D-073). */
export const NAV: NavItem[] = [
  { to: "/research", label: "Models", icon: Cpu, group: "Results" },
  { to: "/research/evaluation", label: "Evaluation", icon: BarChart3, group: "Results" },
  { to: "/research/datasets", label: "Datasets", icon: Database, group: "Results" },
  { to: "/research/policy", label: "Policy rules", icon: ShieldCheck, group: "Results" },
  { to: "/research/check", label: "Research check", icon: ScanSearch, group: "Tools" },
  { to: "/research/results", label: "Check details", icon: FileSearch, group: "Tools" },
  { to: "/research/settings", label: "Settings", icon: Settings, group: "Tools" },
];

export const isActive = (to: string, pathname: string) =>
  to === "/" || to === "/research" ? pathname === to : pathname.startsWith(to);
