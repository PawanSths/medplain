import { Component, type ReactNode } from "react";

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="mx-auto max-w-xl px-5 py-16">
        <h1>This page could not be shown</h1>
        <p className="my-4">Your saved reports are not affected.</p>
        <a href="/">Go back to the home page</a>
      </main>
    );
  }
}
