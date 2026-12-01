type TagIndex = Record<string, Set<number>>;
interface Entry { style: string; w: number; h: number; title: string; tags: string; type: string }
export function buildTagMap(index: Entry[]): TagIndex;
export function searchShapesWithMeta(
  index: Entry[], tags: TagIndex, query: string, limit: number,
): { results: Pick<Entry, 'style'>[]; strong: boolean };
