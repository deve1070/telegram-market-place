import { WEB_NODES, WEB_THREADS } from "@/lib/webmark";

/** The Dirmarket mark: threads in the current text colour, the nodes in yellow (shops and buyers on the web). */
export default function WebMark({ size = 26 }: { size?: number }) {
  return (
    <svg className="webmark" width={size} height={size} viewBox="0 0 32 32" aria-hidden focusable="false">
      <path d={WEB_THREADS} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <g fill="#ffd23f">
        {WEB_NODES.map(([x, y]) => (
          <circle key={`${x},${y}`} cx={x} cy={y} r="2.1" />
        ))}
      </g>
      <circle cx="16" cy="16" r="2.2" fill="currentColor" />
    </svg>
  );
}
