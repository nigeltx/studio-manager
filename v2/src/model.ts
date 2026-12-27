export const sections = ["Songs", "Patterns", "Presets", "Kits", "Samples", "Effects"] as const;
export type Section = typeof sections[number];
export type Entry = {
  id: string; name: string; category: string; instrument: string; detail: string;
  status: string; rating: number; notes: string; links: string[];
};
export type Snapshot = {schemaVersion: 1; sections: Record<Section, Entry[]>};
export type Item = Entry & {section: Section};

export function allEntries(snapshot: Snapshot): Item[] {
  return sections.flatMap(section => snapshot.sections[section].map(entry => ({...entry, section})));
}
export function validateSnapshot(value: unknown): Snapshot {
  if (!value || typeof value !== "object") throw new Error("Invalid snapshot");
  const s = value as Snapshot;
  if (s.schemaVersion !== 1 || !s.sections) throw new Error("Unsupported snapshot schema");
  const ids = new Set<string>();
  for (const section of sections) {
    if (!Array.isArray(s.sections[section])) throw new Error("Missing section: " + section);
    for (const r of s.sections[section]) {
      if (!r || ["id", "name", "category", "instrument", "detail", "status", "notes"]
          .some(key => typeof r[key as keyof Entry] !== "string") ||
          !Number.isInteger(r.rating) || r.rating < 0 || r.rating > 5 ||
          !Array.isArray(r.links) || r.links.some(id => typeof id !== "string") ||
          ids.has(r.id)) throw new Error("Invalid or duplicate entry");
      ids.add(r.id);
    }
  }
  for (const entry of allEntries(s)) {
    if (entry.links.some(id => !ids.has(id))) throw new Error("Broken reference at " + entry.id);
  }
  return s;
}

export function filtered(entries: Entry[], query: string, instrument: string, status: string, sort: "name" | "rating" | "id"): Entry[] {
  const q = query.trim().toLowerCase();
  return entries.filter(e => (!q || [e.id,e.name,e.category,e.instrument,e.detail,e.status,e.notes].some(t => t.toLowerCase().includes(q))) &&
    (!instrument || e.instrument === instrument) && (!status || e.status === status))
    .sort((a,b) => sort === "rating" ? b.rating-a.rating || a.name.localeCompare(b.name) : a[sort].localeCompare(b[sort]));
}
