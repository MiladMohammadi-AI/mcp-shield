export const words = (value: string) => value.replaceAll(/[_.]/g, " ");
export const sentence = (value: string) => {
  const text = words(value);
  return text.charAt(0).toUpperCase() + text.slice(1);
};
export const time = (seconds: number) =>
  new Date(seconds * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
export const dateTime = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "medium" });
export const ms = (value: number | null) =>
  value === null ? "–" : value < 0.1 ? "< 0.1 ms" : `${value.toFixed(1)} ms`;
export const percent = (value: number | null) => (value === null ? "–" : `${(value * 100).toFixed(1)}%`);
export const duration = (seconds: number) => {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total} s`;
  if (total < 3600) return `${Math.floor(total / 60)} min ${total % 60} s`;
  return `${Math.floor(total / 3600)} h ${Math.floor((total % 3600) / 60)} min`;
};
export const pretty = (value: unknown) => JSON.stringify(value, null, 2);
