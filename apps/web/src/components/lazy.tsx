import React from "react";

/**
 * Error boundary for lazily loaded screens. A chunk can fail to load when the
 * user is offline or a new deploy replaced the file an old cached bundle asks
 * for; show a retry instead of a blank app.
 */
export class ChunkBoundary extends React.Component<
  { message: string; retryLabel: string; children: React.ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="card" style={{ display: "flex", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
        <span>{this.props.message}</span>
        <button type="button" className="btn btn-secondary" onClick={() => window.location.reload()}>
          {this.props.retryLabel}
        </button>
      </div>
    );
  }
}
