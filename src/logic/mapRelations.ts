export interface RelationPoint {
  id: string
  title: string
  status: string
  page_no: number
  material_id?: string
  material_filename?: string
}
export interface RelationEdge {
  from_node_id: string
  to_node_id: string
  confirmed?: boolean
}
export interface RelationLink {
  id: string
  title: string
  status: string
  page_no: number
  material_id: string
  material_filename: string
  confirmed: boolean
}
export interface RelationNeighborhood { before: RelationLink[]; after: RelationLink[] }

// Direct relations only. Filtering never creates inferred/transitive prerequisite edges.
// Duplicate pairs collapse for presentation; a confirmed pair takes precedence.
export function relationNeighborhood(nodes: RelationPoint[], edges: RelationEdge[], focus: string, suggestions: boolean): RelationNeighborhood {
  const points = new Map<string, RelationPoint>()
  for (const n of nodes) points.set(n.id, n)
  const before = new Map<string, RelationLink>()
  const after = new Map<string, RelationLink>()
  for (const e of edges) {
    if (e.from_node_id === e.to_node_id || (!e.confirmed && !suggestions)) continue
    if (!points.has(e.from_node_id) || !points.has(e.to_node_id)) continue
    const incoming = e.to_node_id === focus
    const outgoing = e.from_node_id === focus
    if (!incoming && !outgoing) continue
    const n = points.get(incoming ? e.from_node_id : e.to_node_id)!
    const target = incoming ? before : after
    const old = target.get(n.id)
    if (old && (old.confirmed || !e.confirmed)) continue
    target.set(n.id, { id: n.id, title: n.title, status: n.status, page_no: n.page_no,
      material_id: n.material_id || '', material_filename: n.material_filename || '当前材料', confirmed: Boolean(e.confirmed) })
  }
  const sort = (a: RelationLink, b: RelationLink): number => Number(b.confirmed) - Number(a.confirmed) || a.page_no - b.page_no || a.title.localeCompare(b.title) || a.id.localeCompare(b.id)
  return { before: Array.from(before.values()).sort(sort), after: Array.from(after.values()).sort(sort) }
}
