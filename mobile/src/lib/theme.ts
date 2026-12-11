// Same palette as the web UI (app/static/ui.html) so both feel like one product.
export const colors = {
  bg: "#F6F5F2",
  panel: "#FFFFFF",
  ink: "#1D1D1F",
  muted: "#6B6B70",
  line: "#E4E2DC",
  accent: "#2F5D50",
  accentSoft: "#E3EEE9",
  ok: "#2F6F3E",
  okBg: "#E4F2E7",
  warn: "#8A5A00",
  warnBg: "#FBF0D9",
  bad: "#9B2C2C",
  badBg: "#FBE5E5",
  info: "#2D4F8A",
  infoBg: "#E5EDFB",
  chip: "#EFEDE8",
} as const;

export const radius = 10;
export const space = (n: number) => n * 4;
