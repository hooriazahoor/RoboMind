import { useState } from "react";
import type { ProofNode, TickRecord } from "../api";
import { ACTION_COLOR } from "../api";

export function ActionBadge({ action, small }: { action: string; small?: boolean }) {
  return (
    <span className={`badge${small ? " small" : ""}`} style={{ background: ACTION_COLOR[action] ?? "#555" }}>
      {action.toUpperCase()}
    </span>
  );
}

export function DecisionPanel({ rec }: { rec: TickRecord }) {
  const d = rec.decision;
  const ex = rec.explanation;
  return (
    <section className="panel decision" aria-live="polite">
      <header className="decision-head">
        <div>
          <div className="eyebrow">Advice for tick {rec.tick}</div>
          <ActionBadge action={d.action} />
        </div>
        <dl className="speed">
          <div><dt>advised speed</dt><dd className="big">{d.speed_mps.toFixed(2)}<small> m/s</small></dd></div>
          <div><dt>rule ceiling ({d.speed_mode})</dt><dd>{d.ceiling_mps.toFixed(2)}</dd></div>
          <div><dt>fuzzy proposal</dt><dd>{d.fuzzy_mps.toFixed(2)}</dd></div>
        </dl>
      </header>
      <p className="summary">{ex.summary}</p>
      <ol className="why">
        {ex.text.slice(1).filter((t) => !t.startsWith("Conflicts resolved")).map((t, i) => <li key={i}>{t}</li>)}
      </ol>
      {rec.override && (
        <p className={`override ${rec.prolog.override_accepted ? "ok" : "vetoed"}`}>
          Supervisor override <b>{rec.override}</b>: {rec.prolog.override_accepted ? "accepted (no safety rule contradicts it)" : "REJECTED by a hard safety rule"}
        </p>
      )}
      {d.info_needed.length > 0 && (
        <p className="info-needed">Information needed: {d.info_needed.join(", ")}</p>
      )}
      {d.conflicts.length > 0 && (
        <div className="conflicts">
          <h4>Conflicts detected and resolved</h4>
          {d.conflicts.map((c, i) => (
            <div key={i} className="conflict">
              <div className="conflict-id">{c.id} <span>{c.layers.join(" vs ")}</span></div>
              <div>{c.description}</div>
              <div className="resolution">→ {c.resolution}</div>
            </div>
          ))}
        </div>
      )}
      <p className="advisory-note">{ex.advisory_notice}</p>
    </section>
  );
}

export function ProofTree({ node, depth = 0 }: { node: ProofNode; depth?: number }) {
  const [open, setOpen] = useState(depth < 3);
  const kids = node.children ?? [];
  const label =
    node.kind === "rule" ? <><b className="rid">{node.rule}</b> <code>{node.goal}</code></> :
    node.kind === "naf" ? <><span className="tag naf">not provable</span> <code>{node.goal}</code></> :
    node.kind === "test" ? <><span className="tag test">test</span> <code>{node.goal}</code></> :
    <><span className="tag fact">fact</span> <code>{node.goal}</code></>;
  return (
    <li className={`proof ${node.kind}`}>
      <div className="proof-row">
        {kids.length > 0 ? (
          <button className="twisty" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "▾" : "▸"}</button>
        ) : <span className="twisty-space" />}
        <span>{label}</span>
      </div>
      {node.kind === "rule" && node.text && <div className="proof-text">{node.text}</div>}
      {open && kids.length > 0 && (
        <ul>{kids.map((k, i) => <ProofTree key={i} node={k} depth={depth + 1} />)}</ul>
      )}
    </li>
  );
}
