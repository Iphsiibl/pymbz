<template>
  <svg viewBox="0 0 580 300" fill="none" aria-hidden="true" class="pass">
    <defs>
      <linearGradient id="foil" x1="0" y1="0" x2="1" y2=".65">
        <stop stop-color="#b66a32" />
        <stop offset=".25" stop-color="#ffdfac" />
        <stop offset=".47" stop-color="#fff1d3" />
        <stop offset=".7" stop-color="#f9bb78" />
        <stop offset="1" stop-color="#a45422" />
      </linearGradient>
      <linearGradient id="carbon" x1="0" y1="0" x2=".94" y2="1">
        <stop stop-color="#595052" />
        <stop offset=".34" stop-color="#24212a" />
        <stop offset=".67" stop-color="#18171e" />
        <stop offset="1" stop-color="#533829" />
      </linearGradient>
      <clipPath id="trim"><rect width="326" height="185" rx="20" /></clipPath>
      <path id="star" d="M0-14Q1-1 11 0Q1 1 0 14Q-1 1-11 0Q-1-1 0-14" fill="#ffe3b4" />
    </defs>
    <g transform="rotate(-14 303 151)" stroke="url(#foil)">
      <ellipse cx="303" cy="151" rx="278" ry="82" opacity=".45" />
      <ellipse cx="303" cy="151" rx="259" ry="69" opacity=".22" />
      <circle cx="46" cy="120" r="3" fill="#ffeecc" />
    </g>
    <g transform="translate(147 50) rotate(8 163 92)">
      <rect width="326" height="185" rx="20" fill="url(#foil)" />
      <rect x="6" y="6" width="314" height="173" rx="15" stroke="#8a461e" opacity=".5" />
    </g>
    <g transform="translate(118 61) rotate(-10 163 92)">
      <rect y="4" width="326" height="185" rx="20" fill="#120f12" stroke="#785336" />
      <rect
        width="326"
        height="185"
        rx="20"
        fill="url(#carbon)"
        stroke="url(#foil)"
        stroke-width="1.6"
      />
      <g clip-path="url(#trim)" stroke="url(#foil)" stroke-width=".65">
        <path
          v-for="i in 36"
          :key="i"
          :d="`M ${i * 5 - 70} 208 C 230 ${220 - i * 3} ${192 + i * 2} ${-40 + i * 5} 365 ${i * 4 - 30}`"
          opacity=".65"
        />
      </g>
      <g fill="url(#foil)" font-family="Arial,sans-serif">
        <path d="M25 23l9 6 7-11 7 11 9-6-4 17H29zM30 43h22v2H30z" />
        <text x="23" y="119" font-size="70" font-style="italic" font-weight="900">VIP</text>
        <text x="28" y="148" font-size="10" letter-spacing="3.5">ALL ACCESS</text>
        <text x="235" y="34" font-size="11" letter-spacing="2">CODE / 01</text>
      </g>
    </g>
    <use href="#star" x="113" y="79" />
    <use href="#star" x="475" y="47" />
    <use href="#star" x="385" y="234" />
    <circle cx="506" cy="145" r="3" fill="#ffe7bf" />
  </svg>
</template>
<style scoped>
.pass {
  width: 46%;
  filter: drop-shadow(0 20px 22px #0005);
  pointer-events: none;
}
@media (prefers-reduced-motion: no-preference) {
  .pass {
    animation: float 7s ease-in-out infinite;
  }
  @keyframes float {
    50% {
      transform: translateY(-6px);
    }
  }
}
</style>
