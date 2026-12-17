import "./Logo.css";
export default function Logo({ size = 22 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="cairn-metal" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#353535" />
          <stop offset="50%" stopColor="#171717" />
          <stop offset="100%" stopColor="#050505" />
        </linearGradient>

        <linearGradient id="cairn-silver" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#aeb2ba" />
        </linearGradient>
      </defs>

      <rect
        width="32"
        height="32"
        rx="8"
        fill="url(#cairn-metal)"
        stroke="#55585e"
        strokeWidth=".7"
      />

      <ellipse
        cx="16"
        cy="23"
        rx="9"
        ry="3.6"
        fill="url(#cairn-silver)"
      />

      <ellipse
        cx="16"
        cy="15.5"
        rx="6.4"
        ry="3"
        fill="url(#cairn-silver)"
        opacity=".95"
      />

      <ellipse
        cx="16"
        cy="9.2"
        rx="3.6"
        ry="2.4"
        fill="#ffffff"
        opacity=".9"
      />
    </svg>
  );
}