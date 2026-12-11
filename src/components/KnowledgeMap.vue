<script setup lang="ts">
import { useNengkao } from '../composables/useNengkao'
import { POINT_META } from '../data/catalog'
import type { NodeState, PointId } from '../types'

const emit = defineEmits<{ (e: 'select', id: PointId): void }>()
const { state } = useNengkao()

const positions: Record<PointId, { left: string; top: string }> = {
  'read-coords': { left: '50%', top: '15%' },
  slope: { left: '24%', top: '47%' },
  intercept: { left: '76%', top: '47%' },
  'two-point-form': { left: '50%', top: '82%' }
}

function badgeOf(node: NodeState): string {
  if (node.status === 'mastered') return '独立做对'
  if (node.status === 'untested') return '未测'
  return node.errorPattern ? '答错待复习' : '借提示做对'
}

const nodes = [
  { id: 'read-coords' as PointId },
  { id: 'slope' as PointId },
  { id: 'intercept' as PointId },
  { id: 'two-point-form' as PointId }
]

function onClick(id: PointId) {
  emit('select', id)
}
</script>

<template>
  <div class="map-wrap">
    <svg class="map-lines" viewBox="0 0 100 100" preserveAspectRatio="none">
      <line x1="50" y1="19" x2="24" y2="43" stroke="#c8d2f0" stroke-width="2" vector-effect="non-scaling-stroke" />
      <line x1="50" y1="19" x2="76" y2="43" stroke="#c8d2f0" stroke-width="2" vector-effect="non-scaling-stroke" />
      <line x1="24" y1="51" x2="50" y2="78" stroke="#c8d2f0" stroke-width="2" vector-effect="non-scaling-stroke" />
      <line x1="76" y1="51" x2="50" y2="78" stroke="#c8d2f0" stroke-width="2" vector-effect="non-scaling-stroke" />
    </svg>

    <div
      v-for="n in nodes"
      :key="n.id"
      class="map-node"
      :class="`is-${state.nodes[n.id].status}`"
      :style="{ left: positions[n.id].left, top: positions[n.id].top }"
    >
      <button @click="onClick(n.id)">
        <span class="node-name">{{ POINT_META[n.id].name }}</span>
        <span class="status-badge" :class="`status-${state.nodes[n.id].status}`">
          {{ badgeOf(state.nodes[n.id]) }}
        </span>
      </button>
    </div>
  </div>
</template>