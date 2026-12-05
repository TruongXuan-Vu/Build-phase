const P: Record<string, string> = {
  check: 'M5 12.5l4.5 4.5L19 7.5',
  warn: 'M12 4l9 16H3L12 4zM12 10v4M12 17.5v.01',
  spark: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16z',
  swap: 'M7 7h12l-3-3M17 17H5l3 3',
  book: 'M5 4h11a3 3 0 013 3v13H8a3 3 0 01-3-3V4zM5 17a3 3 0 013-3h11',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0',
  clock: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2',
  bell: 'M6 16V11a6 6 0 1112 0v5l2 2H4l2-2zM10 21h4',
  upload: 'M12 16V4M7 9l5-5 5 5M5 20h14',
  file: 'M7 3h7l5 5v13H7V3zM14 3v5h5',
  chat: 'M4 5h16v11H9l-5 4V5z',
  calendar: 'M4 6h16v14H4V6zM4 10h16M8 3v4M16 3v4',
  inbox: 'M4 13l3-8h10l3 8v6H4v-6zM4 13h5l1 2h4l1-2h5',
  chart: 'M5 20V10M12 20V4M19 20v-7',
  send: 'M4 12l16-8-6 16-3-7-7-1z',
  x: 'M6 6l12 12M18 6L6 18',
  left: 'M15 5l-7 7 7 7',
  right: 'M9 5l7 7-7 7',
  home: 'M4 11l8-7 8 7v9h-5v-6H9v6H4v-9z',
  down: 'M6 9l6 6 6-6',
  edit: 'M4 20l4-1 11-11-3-3L5 16l-1 4zM14 6l3 3',
  users: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2 20a7 7 0 0114 0M16 4.5a3.5 3.5 0 010 6.5M18 14a6 6 0 013 6',
  download: 'M12 4v12M7 11l5 5 5-5M5 20h14',
  hand: 'M8 11V5a1.5 1.5 0 013 0v5M11 10V4a1.5 1.5 0 013 0v6M14 10V6a1.5 1.5 0 013 0v8c0 4-2 7-6 7s-6-3-6-6v-3a1.5 1.5 0 013 0',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z',
  grid: 'M4 4h7v7H4V4zM13 4h7v7h-7V4zM4 13h7v7H4v-7zM13 13h7v7h-7v-7z',
  lock: 'M6 11h12v9H6v-9zM8 11V8a4 4 0 118 0v3',
  sun: 'M12 4v2M12 18v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M4 12h2M18 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41M12 16a4 4 0 100-8 4 4 0 000 8z',
  moon: 'M20 14.5A8 8 0 019.5 4a7 7 0 1010.5 10.5z',
}
export function Icon({ n, size = 18, className = '' }: { n: keyof typeof P | string; size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={`shrink-0 ${className}`}>
      <path d={P[n]} />
    </svg>
  )
}
