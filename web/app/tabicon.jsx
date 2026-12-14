const shapes = [
  "M4 4h16v16H4z M8 8h8 M8 12h3v4H8z M14 12h2 M14 16h2",
  "M4 5h16v15H4z M8 3v4 M16 3v4 M4 10h16 M8 15l3 2 5-4",
  "M4 4h16v16H4z M4 9h16 M9 9v11 M15 9v11 M4 14h16",
  "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  "M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4z"
];
export default function TabIcon({mode}) {
  return <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinejoin="round" strokeLinecap="round"><path d={shapes[mode]}/></svg>;
}
