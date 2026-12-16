import React from "react";
import App from "../App";
import { AppErrorBoundary, NotFoundScreen } from "./ErrorScreens";
import { StatusPage } from "./StatusPage";
import { routeForPath } from "./routes";

/** Entry wrapper (W32, P32): path routing for the status page and 404, plus the top-level error boundary. */
export function Wave8Root() {
  const route = routeForPath(window.location.pathname);
  if (route === "status") return <AppErrorBoundary><StatusPage /></AppErrorBoundary>;
  if (route === "notfound") return <NotFoundScreen />;
  return (
    <AppErrorBoundary>
      <App />
    </AppErrorBoundary>
  );
}
