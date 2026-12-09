import {
  BarChart3,
  Database,
  FileSearch,
  History,
  LayoutDashboard,
  PenSquare,
  type LucideIcon,
  ScanSearch,
  Settings,
  ShieldCheck,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  group: "Post" | "Check" | "Research" | "Account";
}

export const NAV: NavItem[] = [
  { to: "/compose", label: "Create Post", icon: PenSquare, group: "Post" },
  { to: "/", label: "Dashboard", icon: LayoutDashboard, group: "Check" },
  { to: "/analyze", label: "Privacy Analysis", icon: ScanSearch, group: "Check" },
  { to: "/results", label: "Detection Results", icon: FileSearch, group: "Check" },
  { to: "/history", label: "Analysis History", icon: History, group: "Check" },
  { to: "/policy", label: "Policy Rules", icon: ShieldCheck, group: "Research" },
  { to: "/evaluation", label: "Model Evaluation", icon: BarChart3, group: "Research" },
  { to: "/datasets", label: "Dataset Explorer", icon: Database, group: "Research" },
  { to: "/settings", label: "Settings", icon: Settings, group: "Account" },
];
