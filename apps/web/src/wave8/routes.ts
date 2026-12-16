// Wave 8 (W32, P32): the app has no router. Any path used to render the app, so a mistyped
// address looked like a working page. Only these paths belong to the app; /status is the public
// status page; everything else is a localised 404.
export type PublicRoute = "app" | "status" | "notfound";

const APP_PATHS = /^\/(index\.html|register|signup)?\/?$/;

export function routeForPath(rawPath: string): PublicRoute {
  const pathname = rawPath || "/";
  if (/^\/status\/?$/.test(pathname)) return "status";
  if (APP_PATHS.test(pathname)) return "app";
  return "notfound";
}
