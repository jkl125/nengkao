<script setup lang="ts">
defineProps<{ mood?: string }>()
</script>
<template>
<svg class="whale-avatar" :class="mood" viewBox="0 0 240 200" aria-hidden="true">
 <ellipse cx="114" cy="181" rx="62" ry="9" fill="#c5dbd0" opacity=".6" />
 <g v-if="mood==='fed'" class="biscuit"><circle cx="205" cy="42" r="13" fill="#e4b46a" stroke="#b78445" stroke-width="2"/><circle cx="200" cy="38" r="2" fill="#91693d"/><circle cx="209" cy="43" r="2" fill="#91693d"/><circle cx="202" cy="48" r="2" fill="#91693d"/></g>
 <g v-if="mood==='thinking'" fill="#83b6b0" class="thought-dots"><circle cx="181" cy="53" r="4"/><circle cx="192" cy="41" r="6"/><circle cx="209" cy="26" r="9"/></g>
 <g class="whale-body">
  <path class="tail" d="M173 106 Q207 107 211 77 Q225 92 218 116 Q236 119 236 136 Q205 150 179 132" fill="#75b8bc" stroke="#29566a" stroke-width="3" stroke-linejoin="round"/>
  <path d="M37 116 C30 62 61 37 111 38 C165 38 190 66 187 112 C185 157 145 174 99 170 C58 167 34 151 37 116Z" fill="#92cbd0" stroke="#29566a" stroke-width="3"/>
  <path d="M58 72 Q70 52 96 49" fill="none" stroke="#d2f3ef" stroke-width="7" stroke-linecap="round"/>
  <path d="M42 125 Q109 146 183 121 Q174 170 108 170 Q55 169 42 143Z" fill="#e7f3e8"/>
  <path d="M64 129 Q61 151 81 153 Q95 144 89 130" fill="#75b8bc" stroke="#29566a" stroke-width="2.5"/>
  <g class="whale-eyes" stroke="#26495b" stroke-width="4" stroke-linecap="round">
   <path v-if="mood === 'sleep'" d="M70 100l12 0 M130 100l12 0"/>
   <path v-else-if="mood==='happy'||mood==='fed'" fill="none" d="M69 100q7-11 14 0 M129 100q7-11 14 0"/>
   <template v-else><path d="M76 94v9 M136 94v9"/></template>
  </g>
  <ellipse cx="62" cy="113" rx="12" ry="5" fill="#eab7ac" opacity=".85"/><ellipse cx="149" cy="113" rx="12" ry="5" fill="#eab7ac" opacity=".85"/>
  <path d="M101 111 Q109 119 117 111" fill="none" stroke="#29566a" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M81 43 L113 26 L146 42 L114 54 Z" fill="#355e54"/><path d="M138 43v21" stroke="#d7a94e" stroke-width="3"/><circle cx="138" cy="65" r="4" fill="#f1c678"/>
  <path d="M94 157l18-3 18 3v15l-18-3-18 3Z" fill="#fff7dd" stroke="#c2a46b" stroke-width="1.5"/><path d="M112 155v14" stroke="#c2a46b"/>
 </g>
 <g v-if="mood === 'happy' || mood === 'fed'" fill="#e6b75e"><path d="M32 48l3 8 8 3-8 3-3 8-3-8-8-3 8-3Z"/><path d="M175 30l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z"/></g>
 <text v-if="mood === 'sleep'" x="177" y="48" fill="#557f79" font-size="22">z z</text>
</svg>
</template>
<style scoped>
.whale-avatar{width:100%;height:100%;overflow:visible}.whale-body{transform-origin:110px 150px;animation:breathe 4s ease-in-out infinite}.whale-eyes{animation:blink 6s infinite;transform-origin:105px 100px}.happy .whale-body,.fed .whale-body{animation:hop .5s ease-in-out 2}.sleep .whale-eyes{animation:none}
.biscuit{transform-origin:205px 42px;animation:snack 1.5s ease-in forwards}.thinking .whale-body{animation:breathe 1.8s ease-in-out infinite}.thought-dots{animation:ponder 1.5s ease-in-out infinite}.fed .whale-eyes{transform:scaleY(.5)}
@keyframes snack{0%{transform:translate(0,0) rotate(0);opacity:0}20%{opacity:1}85%,100%{transform:translate(-90px,75px) rotate(130deg) scale(.2);opacity:0}}
@keyframes ponder{50%{opacity:.35;transform:translateY(-3px)}}
@keyframes breathe{50%{transform:translateY(-4px) rotate(-1deg)}}@keyframes blink{0%,43%,47%,100%{transform:scaleY(1)}45%{transform:scaleY(.08)}}@keyframes hop{50%{transform:translateY(-12px) rotate(-4deg)}}
@keyframes paddle{from{transform:rotate(-9deg)}to{transform:rotate(11deg)}}
.tail{transform-origin:178px 117px;animation:paddle 1.15s ease-in-out infinite alternate}
.sleep .tail{animation:none}
.thinking .tail,.happy .tail{animation-duration:.36s}
@media(prefers-reduced-motion:reduce){.tail,.whale-body,.whale-eyes{animation:none!important}}
</style>
