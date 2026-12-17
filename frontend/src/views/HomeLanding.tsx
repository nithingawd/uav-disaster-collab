import type { ReactNode } from "react";
import "../design/home.css";
import { SilkBackdrop } from "./SilkBackdrop";

export function HomeLanding({ homeHref, children }: { homeHref: string; children: ReactNode }) {
  return (
    <div className="home-landing">
      <header className="home-header">
        <a className="home-wordmark" href={homeHref} aria-label="Home" aria-current="page">
          UAV Ops
        </a>
        <nav aria-label="Workspace">{children}</nav>
      </header>
      <section className="home-hero" aria-labelledby="home-title">
        <div className="home-intro">
          <h1 id="home-title">
            UAV Ops Console
            <br />
            for disaster response
          </h1>
          <p>Plan missions, track the fleet and compare simulation results.</p>
          <a className="btn home-action" href="/builder">
            Open Scenario Builder
          </a>
        </div>
        <SilkBackdrop />
      </section>
    </div>
  );
}
