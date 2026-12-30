import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, message: error.message || "Unexpected UI error" };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("OpsNexus UI boundary caught error:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="main-area">
          <div className="card" role="alert">
            <h1 className="page-title">Something went wrong</h1>
            <p className="page-subtitle" style={{ marginTop: "0.5rem" }}>
              {this.state.message}
            </p>
            <button
              className="btn btn-primary"
              type="button"
              style={{ marginTop: "1rem" }}
              onClick={() => this.setState({ hasError: false, message: "" })}
            >
              Try Again
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
