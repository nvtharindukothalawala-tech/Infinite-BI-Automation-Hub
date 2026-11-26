import {
  LayoutDashboard,
  UploadCloud,
  ChartNoAxesCombined,
  ChartColumn,
  Layers,
  FileSpreadsheet,
  MessageSquare,
  Workflow,
  Activity,
} from "lucide-react";

export const navigation = [
  {
    title: "Overview",
    href: "/",
    icon: LayoutDashboard,
  },
  {
    title: "Data Import Center",
    href: "/imports",
    icon: UploadCloud,
  },
  {
    title: "Revenue Analytics",
    href: "/revenue",
    icon: ChartNoAxesCombined,
  },
  {
    title: "Brand Performance",
    href: "/brands",
    icon: ChartColumn,
  },
  {
    title: "Business Groups",
    href: "/groups",
    icon: Layers,
  },
  {
    title: "Report Center",
    href: "/reports",
    icon: FileSpreadsheet,
  },
  {
    title: "Delivery Center",
    href: "/deliveries",
    icon: MessageSquare,
  },
  {
    title: "Batch Management",
    href: "/batches",
    icon: Workflow,
  },
  {
    title: "System Monitoring",
    href: "/system",
    icon: Activity,
  },
];
