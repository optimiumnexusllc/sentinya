const P: Record<string, string> = {
  dashboard: "M4 13h6V4H4v9Zm0 7h6v-5H4v5Zm10 0h6v-9h-6v9Zm0-16v5h6V4h-6Z",
  agent: "M12 3a4 4 0 0 1 4 4v1h1a3 3 0 0 1 3 3v5a3 3 0 0 1-3 3h-2l-3 2-3-2H7a3 3 0 0 1-3-3v-5a3 3 0 0 1 3-3h1V7a4 4 0 0 1 4-4Zm-3 9.5h.01M15 12.5h.01",
  samples: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4A2 2 0 0 0 19 18l-5-9V3M7.5 14h9",
  analyses: "M3 3v18h18M7 15l4-5 3 3 5-7",
  surveillance: "M12 21s-7-5.5-7-11a7 7 0 1 1 14 0c0 5.5-7 11-7 11Zm0-8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z",
  declarations: "M7 3h7l5 5v13H7V3Zm7 0v5h5M10 13h6M10 17h6",
  onehealth: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm-9 9h18M12 3c2.5 2.5 3.8 5.5 3.8 9S14.5 18.5 12 21c-2.5-2.5-3.8-5.5-3.8-9S9.5 5.5 12 3Z",
  edge: "M4 5h16v10H4V5Zm-2 14h20M9 9l2 2-2 2m4 0h3",
  messaging: "M4 5h16v11H8l-4 4V5Zm4 5h8M8 13h5",
  breeding: "M8 3v4a4 4 0 0 0 8 0V3M6 21a6 6 0 0 1 12 0M12 11v4",
  data: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Zm0 0v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  insurance: "M12 3 4 6v6c0 5 3.5 8.5 8 9 4.5-.5 8-4 8-9V6l-8-3Zm-3 9 2 2 4-4",
  marketplace: "M4 7h16l-1.5 11a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2L4 7Zm4 0a4 4 0 0 1 8 0",
  federation: "M12 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM5 16a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm14 0a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM12 8v4m0 0-5.5 4.5M12 12l5.5 4.5",
  mobile: "M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm3 17h2",
  wall: "M3 4h18v12H3V4Zm5 16h8m-4-4v4M7 12l3-3 2 2 4-4",
  portal: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Zm0 0v6c0 1.7 3.6 3 8 3M20 6v4M15 17a3 3 0 1 0 6 0 3 3 0 0 0-6 0Zm3-3v-1m0 7v1",
  partner: "M3 11l4-4 3 1 3-3 4 1 4 4-4 4-2-1-3 3-3-1-3 3-3-3 2-2-2-2Zm6 1 3 3m0-5 3 3",
  admin: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm8.5 4a8.4 8.4 0 0 0-.2-1.8l2-1.6-2-3.4-2.4 1a8.6 8.6 0 0 0-3-1.8L14.5 2h-5l-.4 2.4a8.6 8.6 0 0 0-3 1.8l-2.4-1-2 3.4 2 1.6a8.4 8.4 0 0 0 0 3.6l-2 1.6 2 3.4 2.4-1c.9.8 1.9 1.4 3 1.8l.4 2.4h5l.4-2.4c1.1-.4 2.1-1 3-1.8l2.4 1 2-3.4-2-1.6c.1-.6.2-1.2.2-1.8Z",
};

export function Icon({ name, className = "h-4 w-4" }: { name: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d={P[name] || P.dashboard} />
    </svg>
  );
}

export function Logo({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className}>
      <defs>
        <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#2cf2c0" /><stop offset="1" stopColor="#8b5cf6" /></linearGradient>
      </defs>
      <circle cx="20" cy="20" r="17" fill="none" stroke="url(#lg)" strokeWidth="2" opacity=".5" />
      <circle cx="20" cy="20" r="11" fill="none" stroke="url(#lg)" strokeWidth="2" />
      <path d="M14 26c4-2 8-10 12-12M14 14c4 2 8 10 12 12" stroke="url(#lg)" strokeWidth="2.2" strokeLinecap="round" fill="none" />
      <circle cx="20" cy="20" r="2.5" fill="#2cf2c0" />
    </svg>
  );
}
