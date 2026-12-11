import { ref } from 'vue'
export type Workspace = 'today' | 'records' | 'materials' | 'courses' | 'practice' | 'mock' | 'focus' | 'account' | 'map' | 'study' | 'companion'
const valid: Workspace[] = ['today','records','materials','courses','practice','mock','focus','account','map','study','companion']
function read(): Workspace { const x = window.location.hash.replace(/^#\/?/,'').split('?')[0] as Workspace; return valid.includes(x) ? x : 'today' }
const workspace = ref<Workspace>(read())
window.addEventListener('hashchange', () => { workspace.value = read(); window.scrollTo({top:0}) })
export function useWorkspace() {
  return { workspace, navigate: (value: Workspace) => { workspace.value = value; window.location.hash = '/' + value; window.scrollTo({top:0}) } }
}
