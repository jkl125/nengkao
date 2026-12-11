<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  night?: boolean
  motion?: 'standard' | 'reduce' | 'off'
  paused?: boolean
}>()

const staticMode = computed(() => props.motion === 'reduce' || props.motion === 'off')

const farCrest = 'M0 218 C130 188 250 246 380 220 S620 188 740 218 S980 248 1100 220 S1320 190 1440 218'
const midCrest = 'M0 308 C150 280 280 334 430 312 S690 278 840 308 S1100 338 1250 314 S1410 286 1440 308'
const nearCrest = 'M0 414 C160 382 300 438 460 412 S720 378 870 410 S1120 440 1280 414 S1420 390 1440 414'
const farFill = `${farCrest} L1440 560 L0 560 Z`
const midFill = `${midCrest} L1440 560 L0 560 Z`
const nearFill = `${nearCrest} L1440 560 L0 560 Z`
</script>

<template>
  <div
    class="ocean-waves"
    :class="{ night, static: staticMode, paused }"
    data-testid="ocean-waves"
    aria-hidden="true"
  >
    <svg class="waves-svg" viewBox="0 0 1440 560" preserveAspectRatio="none">
      <defs>
        <linearGradient id="ow-water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="var(--sea-top)" />
          <stop offset=".46" stop-color="var(--sea-mid)" />
          <stop offset="1" stop-color="var(--sea-deep)" />
        </linearGradient>
        <linearGradient id="ow-ray" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="var(--ray)" stop-opacity=".9" />
          <stop offset="1" stop-color="var(--ray)" stop-opacity="0" />
        </linearGradient>
      </defs>

      <rect width="1440" height="560" fill="url(#ow-water)" />

      <g class="light-shafts">
        <path d="M286 0 L438 0 L352 336 L244 336 Z" fill="url(#ow-ray)" opacity=".15" />
        <path d="M520 0 L620 0 L560 292 L476 292 Z" fill="url(#ow-ray)" opacity=".1" />
        <path d="M1210 0 L1340 0 L1280 300 L1192 300 Z" fill="url(#ow-ray)" opacity=".08" />
      </g>

      <path
        class="surface-line"
        d="M0 26 C240 8 380 38 620 22 S1000 8 1200 28 S1360 18 1440 24"
        fill="none"
        stroke="var(--foam)"
        stroke-width="2"
        opacity=".22"
        vector-effect="non-scaling-stroke"
      />

      <g class="wave-track far">
        <path :d="farFill" fill="var(--wave-far)" opacity=".62" />
        <path :d="farFill" transform="translate(1440 0)" fill="var(--wave-far)" opacity=".62" />
        <path :d="farCrest" fill="none" stroke="var(--foam)" stroke-width="2" opacity=".36" vector-effect="non-scaling-stroke" />
        <path :d="farCrest" transform="translate(1440 0)" fill="none" stroke="var(--foam)" stroke-width="2" opacity=".36" vector-effect="non-scaling-stroke" />
      </g>

      <g class="wave-track mid">
        <path :d="midFill" fill="var(--wave-mid)" opacity=".8" />
        <path :d="midFill" transform="translate(1440 0)" fill="var(--wave-mid)" opacity=".8" />
        <path :d="midCrest" fill="none" stroke="var(--foam)" stroke-width="2.5" opacity=".46" vector-effect="non-scaling-stroke" />
        <path :d="midCrest" transform="translate(1440 0)" fill="none" stroke="var(--foam)" stroke-width="2.5" opacity=".46" vector-effect="non-scaling-stroke" />
      </g>

      <g class="wave-track near">
        <path :d="nearFill" fill="var(--wave-near)" opacity=".96" />
        <path :d="nearFill" transform="translate(1440 0)" fill="var(--wave-near)" opacity=".96" />
        <path :d="nearCrest" fill="none" stroke="var(--foam)" stroke-width="3" opacity=".56" vector-effect="non-scaling-stroke" />
        <path :d="nearCrest" transform="translate(1440 0)" fill="none" stroke="var(--foam)" stroke-width="3" opacity=".56" vector-effect="non-scaling-stroke" />
      </g>

      <g class="seabed">
        <path
          d="M0 560 L0 532 C90 508 150 536 240 526 C330 516 380 540 470 534 C560 528 610 548 700 540 C800 530 860 552 960 542 C1060 532 1120 552 1220 542 C1320 532 1380 548 1440 536 L1440 560 Z"
          fill="var(--seabed)"
        />
        <ellipse cx="116" cy="550" rx="86" ry="24" fill="var(--rock)" opacity=".8" />
        <ellipse cx="1312" cy="552" rx="104" ry="22" fill="var(--rock)" opacity=".65" />
        <g class="kelp kelp-a" fill="none" stroke="var(--kelp)" stroke-linecap="round">
          <path d="M148 558 C136 526 160 506 146 478 C136 456 152 440 148 420" stroke-width="9" />
          <path d="M168 558 C160 534 180 518 170 496" stroke-width="6" opacity=".75" />
        </g>
        <g class="kelp kelp-b" fill="none" stroke="var(--kelp)" stroke-linecap="round" opacity=".8">
          <path d="M1284 558 C1298 528 1276 508 1288 482 C1298 460 1286 446 1290 430" stroke-width="8" />
          <path d="M1262 558 C1252 536 1268 520 1260 502" stroke-width="5" />
        </g>
        <g class="coral" fill="none" stroke="var(--coral)" stroke-linecap="round">
          <path d="M96 556 C94 536 84 522 72 514 M94 538 C104 528 108 514 108 502 M94 544 C84 534 76 532 66 530" stroke-width="7" />
        </g>
        <g class="coral coral-b" fill="none" stroke="var(--coral-2)" stroke-linecap="round" opacity=".9">
          <path d="M1352 556 C1350 538 1360 524 1372 516 M1352 540 C1342 530 1338 518 1338 506" stroke-width="6" />
        </g>
      </g>
    </svg>
    <span class="celestial" :class="{ moon: night }"></span>
  </div>
</template>

<style scoped>
.ocean-waves {
  --sea-top: #45a7c5;
  --sea-mid: #117a9b;
  --sea-deep: #06455f;
  --wave-far: #86d6df;
  --wave-mid: #2a9fba;
  --wave-near: #0b7595;
  --foam: #eaffff;
  --seabed: #093d51;
  --rock: #0c4b5c;
  --kelp: #0d6b6d;
  --coral: #ef9d7f;
  --coral-2: #e0869a;
  --sun: #ffe8a8;
  --sun-halo: rgba(255, 232, 168, 0.28);
  --ray: #fff3cf;
  --sky-glow: #9be6e9;
  position: absolute;
  inset: 0;
  overflow: hidden;
  background: var(--sea-deep);
  pointer-events: none;
}

.ocean-waves.night {
  --sea-top: #214a75;
  --sea-mid: #0d2c4f;
  --sea-deep: #05192e;
  --wave-far: #3f7099;
  --wave-mid: #28547d;
  --wave-near: #163e64;
  --foam: #c4dcf3;
  --seabed: #061b2a;
  --rock: #0a2639;
  --kelp: #0c3a4a;
  --coral: #8a6b83;
  --coral-2: #765b78;
  --sun: #dbe9ff;
  --sun-halo: rgba(190, 216, 255, 0.24);
  --ray: #cfe2ff;
  --sky-glow: #3d6b9b;
}

.ocean-waves::after {
  content: '';
  position: absolute;
  inset: 0;
  background: radial-gradient(ellipse at 50% 42%, transparent 42%, rgba(2, 24, 40, 0.32) 100%);
  pointer-events: none;
}

.waves-svg {
  display: block;
  width: 100%;
  height: 100%;
}

.celestial {
  position: absolute;
  z-index: 0;
  top: 15%;
  right: 22%;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  background-color: var(--sun);
  opacity: 0.94;
  box-shadow: 0 0 68px 30px var(--sun-halo);
  pointer-events: none;
}

.celestial.moon {
  background-image:
    radial-gradient(circle at 34% 30%, rgba(82, 110, 150, 0.28) 0 8%, transparent 9%),
    radial-gradient(circle at 66% 62%, rgba(82, 110, 150, 0.22) 0 6%, transparent 7%),
    radial-gradient(circle at 58% 22%, rgba(82, 110, 150, 0.18) 0 4.5%, transparent 5.5%);
}

.wave-track {
  transform-origin: 0 0;
  will-change: transform;
  animation: ow-drift 22s linear infinite;
}

.wave-track.far {
  animation-duration: 30s;
}

.wave-track.mid {
  animation-duration: 21s;
  animation-direction: reverse;
}

.wave-track.near {
  animation-duration: 14s;
}

.kelp {
  transform-box: fill-box;
  transform-origin: 50% 100%;
  animation: ow-kelp 7s ease-in-out infinite alternate;
}

.kelp-b {
  animation-duration: 9s;
  animation-delay: -2.4s;
}

.static .wave-track,
.static .kelp {
  animation: none !important;
}

.paused .wave-track,
.paused .kelp {
  animation-play-state: paused;
}

@keyframes ow-drift {
  from {
    transform: translateX(0);
  }
  to {
    transform: translateX(-1440px);
  }
}

@keyframes ow-kelp {
  from {
    transform: rotate(-2.4deg);
  }
  to {
    transform: rotate(2.8deg);
  }
}

@media (max-width: 760px) {
  .celestial {
    width: 54px;
    height: 54px;
    top: 16%;
    right: 20%;
    box-shadow: 0 0 48px 22px var(--sun-halo);
  }
}

@media (prefers-reduced-motion: reduce) {
  .wave-track,
  .kelp {
    animation: none !important;
  }
}
</style>
