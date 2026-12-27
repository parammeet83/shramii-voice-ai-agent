import {
  Activity,
  CalendarDays,
  Hourglass,
  LayoutDashboard,
  LifeBuoy,
  MessagesSquare,
  PhoneCall,
  Settings,
  Users,
  Workflow,
  type LucideIcon,
} from "lucide-react"

export type NavItem = { title: string; href: string; icon: LucideIcon }

export const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "Operations",
    items: [
      { title: "Overview", href: "/", icon: LayoutDashboard },
      { title: "Customers", href: "/customers", icon: Users },
      { title: "AI Calling", href: "/calls", icon: PhoneCall },
      { title: "Conversations", href: "/conversations", icon: MessagesSquare },
    ],
  },
  {
    label: "Scheduling",
    items: [
      { title: "Technician Schedule", href: "/schedule", icon: CalendarDays },
      { title: "Waiting List", href: "/waiting-list", icon: Hourglass },
      { title: "Human Escalations", href: "/escalations", icon: LifeBuoy },
    ],
  },
  {
    label: "System",
    items: [
      { title: "Agent Activity", href: "/activity", icon: Activity },
      { title: "Integration Design", href: "/integration", icon: Workflow },
      { title: "Settings", href: "/settings", icon: Settings },
    ],
  },
]
