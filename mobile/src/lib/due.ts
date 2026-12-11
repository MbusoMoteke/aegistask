/** One-tap due-date presets, so setting a deadline doesn't need the full picker. */
export interface DuePreset {
  label: string;
  date: Date;
}

const at = (base: Date, days: number, hour: number) => {
  const d = new Date(base);
  d.setDate(d.getDate() + days);
  d.setHours(hour, 0, 0, 0);
  return d;
};

export function duePresets(now = new Date()): DuePreset[] {
  const presets: DuePreset[] = [];
  const tonight = at(now, 0, 20);
  if (tonight > now) presets.push({ label: "Tonight 20:00", date: tonight });
  presets.push({ label: "Tomorrow 09:00", date: at(now, 1, 9) });
  presets.push({ label: "In 3 days", date: at(now, 3, 17) });
  // Coming Friday 17:00 (or next week's if today is Friday or later).
  const daysToFriday = ((5 - now.getDay() + 7) % 7) || 7;
  presets.push({ label: daysToFriday === 7 ? "Next Friday" : "Friday 17:00", date: at(now, daysToFriday, 17) });
  presets.push({ label: "Next week", date: at(now, 7, 17) });
  return presets;
}

export const sameMinute = (a: Date | null, b: Date | null) =>
  !!a && !!b && Math.abs(a.getTime() - b.getTime()) < 60_000;
