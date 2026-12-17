type PolicyPilotLogoProps = {
  className?: string;
};

/**
 * PolicyPilot brand mark: a blue gradient shield with a white inner shield
 * and a blue check mark, matching the brand poster.
 */
export function PolicyPilotLogo({ className = 'h-10 w-10' }: PolicyPilotLogoProps) {
  return (
    <svg
      viewBox="0 0 48 48"
      className={className}
      role="img"
      aria-label="PolicyPilot logo"
    >
      <defs>
        <linearGradient id="ppLogoBlue" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#60A5FA" />
          <stop offset="45%" stopColor="#2563EB" />
          <stop offset="100%" stopColor="#1E3A8A" />
        </linearGradient>
        <linearGradient id="ppLogoInner" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#EAF1FF" />
        </linearGradient>
        <linearGradient id="ppLogoCheck" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#1D4ED8" />
          <stop offset="100%" stopColor="#3B82F6" />
        </linearGradient>
      </defs>
      {/* Outer blue shield */}
      <path
        d="M24 2.8C17.4 5.9 11.9 7.4 7 8.2c-.5.1-.8.5-.8 1v14.2c0 8.5 5.4 15.5 17.2 20.6.4.2.8.2 1.2 0 11.8-5.1 17.2-12.1 17.2-20.6V9.2c0-.5-.3-.9-.8-1-4.9-.8-10.4-2.3-17-5.4-.1 0-.2 0 0 0z"
        fill="url(#ppLogoBlue)"
      />
      {/* Inner white shield */}
      <path
        d="M24 9.4c-4.2 2-8 3.1-11.7 3.8v10.2c0 6.2 4 11.4 11.7 15.2 7.7-3.8 11.7-9 11.7-15.2V13.2c-3.7-.7-7.5-1.8-11.7-3.8z"
        fill="url(#ppLogoInner)"
      />
      {/* Blue check mark */}
      <path
        d="M16.6 24.7l5.2 5.2 10-11"
        fill="none"
        stroke="url(#ppLogoCheck)"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
