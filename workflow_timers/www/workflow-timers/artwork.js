const paths = {
  grip: '<g fill="currentColor" stroke="none">'+[5,12,19].flatMap(y=>[8,16].map(x=>'<circle cx="'+x+'" cy="'+y+'" r="1.7"/>')).join('')+'</g>',
  power: '<path d="M12 2v10M6.5 5.5a9 9 0 1 0 11 0"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  logo: '<path d="M4 13a8 8 0 1 1 5 7.4M12 5V2m-3 0h6M2 17h6m-4 4h3m5-12v5l3 2" stroke-width="2.1"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  close: '<path d="M6 6l12 12M6 18 18 6"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  right: '<path d="m9 6 6 6-6 6"/>',
  left: '<path d="m15 6-6 6 6 6"/>',
  next: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  fish: '<path d="M2 12Q11-1 19 12 11 25 2 12Zm15 0 5-6v12l-5-6Z"/><circle cx="7" cy="11" r=".7"/><path d="M11 6q-3 6 0 12"/>',
  sprout: '<path d="M12 21v-7C12 5 17 4 22 4c0 6-3 10-10 10ZM12 17C6 17 2 13 2 8q10-1 10 9Z"/>',
  lamp: '<path d="M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9H9Zm0 3h6m-5 2h4M12 17v-6m-2-2 2 2 2-2"/>',
  air: '<circle cx="8" cy="15" r="5"/><circle cx="17.5" cy="7" r="3.5"/><circle cx="17" cy="17" r="2"/><path d="M4 6h.01M7 3h.01M6 14l1-1"/>',
  water: '<path d="M12 2C10 6 5 11 5 15a7 7 0 1 0 14 0c0-4-5-9-7-13Z"/><path d="M8 15q0 3 3 3"/>',
  filter:
    '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2" fill="var(--surface)"/><circle cx="16" cy="12" r="2" fill="var(--surface)"/><circle cx="9" cy="18" r="2" fill="var(--surface)"/>',
  home: '<path d="m2 11 10-8 10 8M5 9v12h5v-6h4v6h5V9"/>',
  plug: '<path d="M8 7V2m8 5V2M5 7h14v4a7 7 0 0 1-14 0ZM12 18v4"/>',
  fan: '<circle cx="12" cy="12" r="2"/><path d="M9 10C-2 7 12-4 13 6v3m2 2c10-5 8 13-1 6l-1-2m-2 0c1 11-15 1-6-3h4"/>',
  blind: '<rect x="3" y="3" width="18" height="17" rx="2"/><path d="M3 7h18M3 11h18M3 15h18M12 20v2"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  sun: '<circle cx="12" cy="12" r="4.3"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5M19 5l-1.5 1.5M5 19l1.5-1.5M19 19l-1.5-1.5"/>',
  sunrise: '<path d="M2 17h20M5 21h14M6 17a6 6 0 0 1 12 0M12 8V2m-3 3 3-3 3 3M2 9l2 2m18-2-2 2"/>',
  sunset: '<path d="M2 17h20M5 21h14M6 17a6 6 0 0 1 12 0M12 2v6m-3-3 3 3 3-3M2 9l2 2m18-2-2 2"/>',
  moon: '<path d="M20 14A9 9 0 0 1 10 3a9 9 0 1 0 10 11Z"/>',
  calendar:
    '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-14 4h2m3 0h1m3 0h1M7 17h1m4 0h1"/>',
  skip: '<path d="M5 5v14l11-7L5 5Zm14 0v14"/>',
  undo: '<path d="M4 10V4m0 6h6M4 10a8 8 0 1 1 1 7"/>',
  edit: '<path d="m4 16 13-13a2 2 0 0 1 3 3L7 19l-5 2 2-5ZM14 6l4 4m-7 11h10"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.8"/><path d="m16 16 5 5"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  pause: '<path d="M8 5v14m8-14v14" stroke-width="4"/>',
  play: '<path d="M6 4v16l13-8Z"/>',
  list: '<path d="M8 5h13M8 12h13M8 19h13M3 5h.01M3 12h.01M3 19h.01"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  leaf: '<path d="M5 18C0 7 10 5 21 3c-1 10-4 20-16 15Zm-2 3L15 9"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 10-12h-8Z"/>',
  bell: '<path d="M5 11q0-7 7-7t7 7q0 4 2 6H3q2-2 2-6Zm5 10h4M12 2v2"/>',
  link: '<path d="M9 15l6-6M7 10 4 13a5 5 0 0 0 7 7l3-3m3-3 3-3a5 5 0 0 0-7-7l-3 3"/>',
  reset: '<path d="M3 10V4m0 6h6M3 10a9 9 0 1 1 2 8"/>',
  dots: '<path d="M5 12h.1m6.9 0h.1m6.9 0h.1" stroke-width="3.5"/>',
  tree: '<path d="m12 2-7 9h3l-5 7h18l-5-7h3Zm0 16v4"/>',
  target:
    '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3"/>',
};
export function I(k, cls = '') {
  return (
    '<svg class="i ' +
    cls +
    '" viewBox="0 0 24 24" aria-hidden="true">' +
    (paths[k] || paths.clock) +
    '</svg>'
  );
}
export function sketch(idx) {
  const fish = `<g stroke="#22372f" stroke-linejoin="round" stroke-width="2.8"><path fill="#f2bc4c" d="M92 80Q98 32 148 41L139 73M95 108Q131 150 155 124L134 99"/><path fill="#fff5df" d="M64 89Q105 25 176 85Q201 59 211 59L205 91L215 120Q191 115 176 98Q114 157 64 89Z"/><path fill="#f7704c" d="M64 89Q85 61 107 62Q97 96 113 122Q83 118 64 89ZM126 62Q152 62 176 85V98Q162 111 139 117Q121 104 126 62Z"/><path fill="#ffc555" d="M110 91Q134 70 150 95Q133 106 110 91Z"/><circle cx="87" cy="85" r="5" fill="#22372f"/><circle cx="88" cy="83" r="1.5" fill="white" stroke="none"/><path d="M72 96Q79 97 82 93" fill="none" stroke-linecap="round"/></g>`;
  const art = [
    `<path d="M0 112q45-18 83 0t89 0t108 4v68H0Z" fill="#80c5b2"/><path d="M0 151q55-23 125 0t155-10v45H0Z" fill="#55a995"/><g fill="#285949"><path d="M18 167Q-5 75 29 62Q42 85 18 167M22 168Q16 101 59 97Q61 116 22 168M249 172Q212 122 225 100Q247 99 249 172M251 172Q242 70 276 78Q277 115 251 172"/></g><g stroke="#24594e" stroke-width="2" fill="none"><circle cx="53" cy="69" r="6"/><circle cx="40" cy="47" r="10"/><circle cx="66" cy="26" r="4"/></g>${fish}<g transform="translate(255 3) scale(-.36 .36)">${fish}</g>`,
    `<circle cx="191" cy="57" r="35" fill="#ffd266"/><path d="M0 133q66-86 143-24t137-2v79H0Z" fill="#af9bc6"/><g stroke="#302a41" stroke-linejoin="round" stroke-width="2.8"><path fill="#fef0da" d="M54 98L112 44l55 50v66H54Z"/><path fill="#e1d3fd" d="M166 93h52v67h-52Z"/><path fill="#564582" d="M112 44h68l47 53h-69Z"/><path fill="none" stroke-width="7" d="m43 101 69-57 52 54"/><path fill="#ee7959" d="M102 160v-34a14 14 0 0 1 28 0v34"/><path fill="#fabb6c" d="M68 105h22v24H68zm112 4h24v22h-24z"/><circle cx="112" cy="84" r="9" fill="#e2cdf1"/></g><path fill="#4a6962" d="M0 166q18-37 44-16t26 9q28-16 43 23H0Zm184 16q17-61 56-23 14-50 40-28v51Z"/>`,
    `<circle cx="192" cy="56" r="36" fill="#fff0bd"/><path d="M0 142Q78 69 151 130Q238 69 280 97v86H0Z" fill="#b9bb73"/><path d="M0 136q90 54 143 7t137-2v42H0Z" fill="#638e66"/><g stroke="#273d32" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path fill="#2f7459" d="M91 141C31 132 34 85 32 74Q83 64 91 141ZM102 116Q78 38 116 26Q145 55 102 116ZM126 143Q128 61 183 75Q183 120 126 143Z"/><path d="M100 160 110 51M98 149 53 94M101 155l62-63" fill="none"/><path fill="#e37451" d="M70 133h83l-12 44H83Z"/><path fill="#f7946a" d="M65 129h93v14H65Z"/><path d="M209 168v-44" fill="none"/><path fill="#fdf1dd" d="M210 114c-30-35-41 4-13 9-27 21 9 30 13 9 22 28 35-6 13-9 23-25-10-33-13-9Z"/><circle cx="210" cy="121" r="8" fill="#f5ba56"/></g>`,
    `<path fill="#d77658" d="M0 149l280-51v88H0Z"/><g stroke="#343631" stroke-width="3" stroke-linejoin="round"><path fill="#ffcf67" d="M96 124 185 32l18 17-92 94Z"/><path fill="#f5e4bd" d="m166 32 27-20 35 33-20 28Z"/><path fill="#375d56" d="m92 83 38-41L67 25 47 44Z"/><path fill="#faf2db" d="M33 87h211v74H33Z"/><path d="M33 116h211M107 86V66h64v20" fill="none" stroke-width="9"/><rect x="123" y="106" width="31" height="22" rx="4" fill="#ffb448"/></g>`,
  ];
  if (idx >= 4) {
    const item = ['lamp', 'home', 'leaf', 'clock'][idx % 4];
    return `<div class="art abstract" aria-hidden="true">${I(item)}</div>`;
  }
  const scene = art[idx % 4],
    cut = scene.indexOf('<g ');
  return `<svg class="art" aria-hidden="true"><svg width="100%" height="100%" viewBox="0 0 280 182" preserveAspectRatio="none">${scene.slice(0, cut)}</svg><svg width="100%" height="100%" viewBox="0 0 280 182" preserveAspectRatio="xMidYMax meet">${scene.slice(cut)}</svg></svg>`;
}
