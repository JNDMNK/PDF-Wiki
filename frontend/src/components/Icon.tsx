const paths = {
  start: "M3 11.5 12 4l9 7.5M5.5 10v10h13V10",
  library: "M4 4h5v16H4zM9 4h5v16H9zM15.5 5l4.5-1 2.5 15.5-4.5 1z",
  articles: "M5 3h10l4 4v14H5zM8 11h8M8 15h8M8 7h4",
  settings: "M4 7h16M4 17h16M9 4v6M15 14v6",
  menu: "M4 6h16M4 12h16M4 18h16",
};

export type IconName = keyof typeof paths;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
}
