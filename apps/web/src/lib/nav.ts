import type { Role } from "./api";

/**
 * Information architecture. The sidebar renders exactly this tree; every
 * leaf has an `href` that resolves to a real route (see app/(workspace)).
 */
export interface NavItem {
  title: string;
  href: string;
  /** Roles allowed to see the item. Omitted = everyone. */
  roles?: Role[];
  badge?: string;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

const PRIVILEGED: Role[] = ["owner", "admin"];
const OPERATORS: Role[] = ["owner", "admin", "analyst"];
const BUILDERS: Role[] = ["owner", "admin", "developer"];

export const NAV: NavSection[] = [
  {
    title: "Overview",
    items: [
      { title: "Command Center", href: "/overview/command-center" },
      { title: "Network Status", href: "/overview/network-status" },
      { title: "Activity Feed", href: "/overview/activity-feed" },
    ],
  },
  {
    title: "Investigate",
    items: [
      { title: "Trace Explorer", href: "/investigate/trace-explorer" },
      { title: "Live Investigation", href: "/investigate/live-investigation" },
      { title: "Threat Intelligence", href: "/investigate/threat-intelligence" },
      { title: "Incidents", href: "/investigate/incidents" },
      { title: "Evidence Vault", href: "/investigate/evidence-vault", roles: OPERATORS },
      { title: "Warden Assistant", href: "/investigate/assistant", roles: OPERATORS },
      { title: "Intelligence Graph", href: "/investigate/intelligence-graph", roles: OPERATORS },
    ],
  },
  {
    title: "Network",
    items: [
      { title: "Subnet Explorer", href: "/network/subnet-explorer" },
      { title: "Miner Arena", href: "/network/miner-arena" },
      { title: "Miner Profiles", href: "/network/miner-profiles" },
      { title: "Validator Console", href: "/network/validator-console" },
      { title: "Weight Analytics", href: "/network/weight-analytics" },
      { title: "Emissions & Rewards", href: "/network/emissions-rewards" },
      { title: "TAO Contracts", href: "/network/tao-contracts" },
    ],
  },
  {
    title: "Research",
    items: [
      { title: "Benchmark Foundry", href: "/research/benchmark-foundry" },
      { title: "Scenario Library", href: "/research/scenario-library" },
      { title: "Evaluation History", href: "/research/evaluation-history" },
      { title: "Adversarial Testing", href: "/research/adversarial-testing" },
      { title: "Performance Comparisons", href: "/research/performance-comparisons" },
      { title: "Signature Demo", href: "/research/signature-demo" },
    ],
  },
  {
    title: "Remediation",
    items: [
      { title: "Remediation Plans", href: "/remediation/remediation-plans" },
      { title: "Replay Lab", href: "/remediation/replay-lab" },
      { title: "Policy Library", href: "/remediation/policy-library" },
      { title: "Verification History", href: "/remediation/verification-history" },
      { title: "Policy Lab", href: "/remediation/policy-lab" },
    ],
  },
  {
    title: "Developers",
    items: [
      { title: "API Explorer", href: "/developers/api-explorer" },
      { title: "SDKs", href: "/developers/sdks" },
      { title: "Integrations", href: "/developers/integrations", roles: BUILDERS },
      { title: "Webhooks", href: "/developers/webhooks", roles: BUILDERS },
      { title: "Documentation", href: "/developers/documentation" },
      { title: "API Credentials", href: "/developers/api-credentials", roles: BUILDERS },
    ],
  },
  {
    title: "Organization",
    items: [
      { title: "Team", href: "/organization/team", roles: PRIVILEGED },
      { title: "Agent Registry", href: "/organization/agents" },
      { title: "Projects", href: "/organization/projects" },
      { title: "Environments", href: "/organization/environments" },
      { title: "Roles & Permissions", href: "/organization/roles-permissions", roles: PRIVILEGED },
      { title: "Audit Center", href: "/organization/audit-center", roles: PRIVILEGED },
      { title: "Usage & Billing", href: "/organization/usage-billing", roles: PRIVILEGED },
    ],
  },
  {
    title: "Settings",
    items: [
      { title: "Profile", href: "/settings/profile" },
      { title: "Security", href: "/settings/security" },
      { title: "Notifications", href: "/settings/notifications" },
      { title: "Data Privacy", href: "/settings/data-privacy", roles: PRIVILEGED },
      { title: "Appearance", href: "/settings/appearance" },
      { title: "Network Configuration", href: "/settings/network-configuration", roles: PRIVILEGED },
    ],
  },
];

export function canAccess(role: Role, item: NavItem): boolean {
  return !item.roles || item.roles.includes(role);
}

export function visibleNav(role: Role): NavSection[] {
  return NAV.map((section) => ({ ...section, items: section.items.filter((item) => canAccess(role, item)) })).filter(
    (section) => section.items.length > 0,
  );
}

export function allNavItems(): NavItem[] {
  return NAV.flatMap((section) => section.items);
}

/** Longest matching nav item for a pathname, for breadcrumbs/active state. */
export function matchNavItem(rawPath: string): { section: NavSection; item: NavItem } | null {
  const pathname = rawPath.split(/[?#]/)[0] ?? rawPath;
  let best: { section: NavSection; item: NavItem } | null = null;
  for (const section of NAV) {
    for (const item of section.items) {
      if (pathname === item.href || pathname.startsWith(`${item.href}/`)) {
        if (!best || item.href.length > best.item.href.length) best = { section, item };
      }
    }
  }
  return best;
}

/**
 * Whether `role` may open the page at `pathname` at all. A path that matches
 * no nav leaf (e.g. a marketing page) is open; a deeper segment under a
 * restricted item inherits that item's restriction.
 */
export function canAccessPath(role: Role, pathname: string): boolean {
  const match = matchNavItem(pathname);
  return match === null || canAccess(role, match.item);
}

/** Every nav href the given role may not open. */
export function restrictedPaths(role: Role): string[] {
  return allNavItems()
    .filter((item) => !canAccess(role, item))
    .map((item) => item.href);
}
