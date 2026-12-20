import React from "react";

export function FallbackPreviewCard({ fallbacks = [] }) {
  return (
    <section className="fallback bento-tile" data-slot="c" data-bento-tile>
      <h2>Ranked backups</h2>
      {!fallbacks.length ? <p>No backup trains in the current P1 snapshot.</p> : fallbacks.slice(0,2).map((item) => (
        <article key={item.train_no}><div><b>{item.train_no}</b><span>{item.train_name}</span></div>
          <dl><div><dt>Departure</dt><dd>{item.dep_time}</dd></div><div><dt>Platform</dt><dd>PF {item.platform}</dd></div>
            <div><dt>Extra wait</dt><dd>{item.extra_wait_min} min</dd></div><div><dt>Catch</dt><dd>{Math.round(item.catch_prob*100)}%</dd></div></dl></article>
      ))}
    </section>
  );
}
