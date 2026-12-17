// Subsets and licenses ship with the dashboard module.
const fonts = [
  [
    'DM Sans Variable',
    'dm-sans-latin-ext-wght-normal.woff2',
    {
      weight: '100 1000',
      unicodeRange:
        'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF',
      display: 'swap',
    },
  ],
  [
    'DM Sans Variable',
    'dm-sans-latin-wght-normal.woff2',
    {
      weight: '100 1000',
      unicodeRange:
        'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
      display: 'swap',
    },
  ],
  [
    'Space Grotesk Variable',
    'space-grotesk-latin-ext-wght-normal.woff2',
    {
      weight: '300 700',
      unicodeRange:
        'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF',
      display: 'swap',
    },
  ],
  [
    'Space Grotesk Variable',
    'space-grotesk-latin-wght-normal.woff2',
    {
      weight: '300 700',
      unicodeRange:
        'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
      display: 'swap',
    },
  ],
  [
    'IBM Plex Sans Variable',
    'ibm-plex-sans-latin-ext-wght-normal.woff2',
    {
      weight: '100 700',
      unicodeRange:
        'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF',
      display: 'swap',
    },
  ],
  [
    'IBM Plex Sans Variable',
    'ibm-plex-sans-latin-wght-normal.woff2',
    {
      weight: '100 700',
      unicodeRange:
        'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
      display: 'swap',
    },
  ],
  [
    'Fraunces Variable',
    'fraunces-latin-ext-wght-normal.woff2',
    {
      weight: '100 900',
      unicodeRange:
        'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF',
      display: 'swap',
    },
  ],
  [
    'Fraunces Variable',
    'fraunces-latin-wght-normal.woff2',
    {
      weight: '100 900',
      unicodeRange:
        'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
      display: 'swap',
    },
  ],
  [
    'JetBrains Mono Variable',
    'jetbrains-mono-latin-ext-wght-normal.woff2',
    {
      weight: '100 800',
      unicodeRange:
        'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF',
      display: 'swap',
    },
  ],
  [
    'JetBrains Mono Variable',
    'jetbrains-mono-latin-wght-normal.woff2',
    {
      weight: '100 800',
      unicodeRange:
        'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD',
      display: 'swap',
    },
  ],
];
export function registerFonts() {
  if (!document.fonts || !window.FontFace) return;
  for (const [family, file, options] of fonts) {
    const url = new URL('./fonts/' + file, import.meta.url);
    document.fonts.add(new FontFace(family, 'url(' + url.href + ')', options));
  }
}
