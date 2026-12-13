/**
 * Routes whose view is still backed by demo fixtures rather than a live API
 * endpoint. A normal workspace session must never see simulated numbers, so
 * the app shell renders an explicit unavailable panel for these routes.
 *
 * Only an explicit demo workspace (a credential with the API's `demo` scope)
 * may render them. When a route gains a live data source, remove it here.
 *
 * Empty: every workspace route is now backed by the API or by real reference
 * content. Add a route here if it ever renders demo fixtures again.
 */
export const DEMO_ONLY_ROUTES: readonly string[] = [];

export function isDemoOnlyRoute(pathname: string | null): boolean {
  if (!pathname) return false;
  return DEMO_ONLY_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(route + "/"),
  );
}
