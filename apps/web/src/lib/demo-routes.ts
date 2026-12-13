/**
 * Routes whose view is still backed by demo fixtures rather than a live API
 * endpoint. A normal workspace session must never see simulated numbers, so
 * the app shell renders an explicit unavailable panel for these routes.
 *
 * Only an explicit demo workspace (a credential with the API's `demo` scope)
 * may render them. When a route gains a live data source, remove it here.
 */
export const DEMO_ONLY_ROUTES: readonly string[] = [
  "/overview/command-center",
  "/overview/network-status",
  "/overview/activity-feed",
  "/investigate/live-investigation",
  "/investigate/threat-intelligence",
  "/investigate/evidence-vault",
  "/network/subnet-explorer",
  "/network/miner-arena",
  "/network/miner-profiles",
  "/network/validator-console",
  "/network/weight-analytics",
  "/network/emissions-rewards",
  "/research/scenario-library",
  "/research/evaluation-history",
  "/research/adversarial-testing",
  "/research/performance-comparisons",
  "/research/signature-demo",
  "/remediation/remediation-plans",
  "/remediation/replay-lab",
  "/remediation/policy-library",
  "/remediation/verification-history",
  "/developers/api-credentials",
  "/developers/api-explorer",
  "/developers/integrations",
  "/developers/sdks",
  "/organization/team",
  "/organization/projects",
  "/organization/environments",
  "/organization/roles-permissions",
  "/organization/audit-center",
  "/settings/security",
  "/settings/data-privacy",
  "/settings/network-configuration",
];

export function isDemoOnlyRoute(pathname: string | null): boolean {
  if (!pathname) return false;
  return DEMO_ONLY_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(route + "/"),
  );
}
