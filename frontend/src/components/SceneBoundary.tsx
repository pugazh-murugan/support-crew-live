import { Component, type ReactNode } from "react";

interface State {
  failed: boolean;
}

/** Keeps the app usable (answers, timeline) when WebGL is unavailable or the 3D scene crashes. */
export class SceneBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <div className="scene scene-fallback" role="status">
          <p>
            <strong>3D view unavailable</strong>
          </p>
          <p className="muted">Your browser or device doesn&apos;t support WebGL. Questions and answers still work.</p>
        </div>
      );
    }
    return this.props.children;
  }
}
