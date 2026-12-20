import React from "react";

export function FallbackPreviewCard({ fallbacks = [] }) {
  return (
    <section className="fallback bento-tile" data-slot="c" data-bento-tile>
      <div className="replay-box-intro"><h2>Backup trains</h2><p>Other trains ranked by how practical they may be if this connection is missed.</p></div>
      {!fallbacks.length ? <p>No backup trains in the current P1 snapshot.</p> : fallbacks.slice(0,2).map((item) => (
        <article key={item.train_no}><div><b>{item.train_no}</b><span>{item.train_name}</span></div>
          <p className="fallback-reason">{item.reason||item.route_summary||'A possible alternative based on the current replay.'}</p>
          <dl><div><dt>Departure</dt><dd>{item.dep_time}</dd></div><div><dt>Platform</dt><dd>PF {item.platform}</dd></div>
            <div><dt>Extra wait</dt><dd>{item.extra_wait_min} min</dd></div><div><dt>Chance of catching it</dt><dd>{item.catch_prob!=null?`${Math.round(item.catch_prob*100)}%`:'Unknown'}</dd></div></dl>
          <small className="fallback-note">{item.is_step_free?'Step-free transfer available':'Transfer may include stairs'} · {item.transfer_ease_score!=null?`Ease score ${Math.round(item.transfer_ease_score*100)}%`:'Ease estimate unavailable'}</small>
        </article>
      ))}
    </section>
  );
}
