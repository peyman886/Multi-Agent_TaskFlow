// One outline icon set, 16px, 1.5px stroke, grey by inheritance.
const PATHS = {
  home: "M3 7.5 8 3.5l5 4V13H3z M6.5 13V9.5h3V13",
  runs: "M3 4h10M3 8h10M3 12h6",
  flask: "M6.5 2.5h3M7 2.5v4L3.5 12.5a1 1 0 0 0 .9 1.5h7.2a1 1 0 0 0 .9-1.5L9 6.5v-4M5 10h6",
  graph: "M4 4.5a1.5 1.5 0 1 0 0-.01M12 4.5a1.5 1.5 0 1 0 0-.01M8 12.5a1.5 1.5 0 1 0 0-.01M5.3 5.2l2 5.6M10.7 5.2l-2 5.6M5.5 4.5h5",
  book: "M3 3.5h4a1.5 1.5 0 0 1 1.5 1.5v8.5A1.5 1.5 0 0 0 7 12H3zM13 3.5H9A1.5 1.5 0 0 0 7.5 5v8.5A1.5 1.5 0 0 1 9 12h4z",
  menu: "M3 5h10M3 8h10M3 11h10",
  external: "M9 3h4v4M13 3 7.5 8.5M11 9.5V13H3V5h3.5",
  github: "M6 13c-3 1-3-1.5-4-2m8 3v-2.2c0-.7.1-1-.3-1.4 1.6-.2 3.3-.8 3.3-3.6a2.8 2.8 0 0 0-.8-2 2.6 2.6 0 0 0-.1-2s-.6-.2-2 .8a7 7 0 0 0-3.6 0C4.1 2.6 3.5 2.8 3.5 2.8a2.6 2.6 0 0 0-.1 2 2.8 2.8 0 0 0-.8 2c0 2.8 1.7 3.4 3.3 3.6-.4.4-.4.8-.3 1.4V14",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" width="16" height="16">
      <path d={PATHS[name]} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
