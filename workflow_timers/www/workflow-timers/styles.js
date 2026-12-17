export default `
* {
  box-sizing: border-box;
}
.app {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 500 15px/1.45 var(--sans);
  -webkit-font-smoothing: antialiased;
  font-variant-numeric: tabular-nums;
}
.app {
  --sans: "DM Sans Variable", "Segoe UI", sans-serif;
  --mono: "JetBrains Mono Variable", Consolas, monospace;
  --display: var(--sans);
  --r: 12px;
  --btn: 9px;
  --soft: color-mix(in srgb, var(--accent) 11%, var(--surface));
  --hover: color-mix(in srgb, var(--ink) 5%, var(--surface));
  --shadow: 0 12px 38px #10101b13;
  --on: #30bc8b;
  --warn: #edb369;
  --bad: #ed8e81;
}
button,
input,
select,
textarea {
  font: inherit;
  color: inherit;
}
button {
  background: none;
  border: 0;
  padding: 0;
  cursor: pointer;
  line-height: 1.2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  transition:
    background 0.16s,
    color 0.16s,
    opacity 0.16s,
    box-shadow 0.16s;
  touch-action: manipulation;
}
button:disabled {
  opacity: 0.42;
  cursor: default;
}
button:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible,
summary:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}
button:hover:not(:disabled) {
  filter: brightness(1.09);
}
button:active:not(:disabled) {
  transform: translateY(1px);
}
h1,
h2,
h3,
p {
  margin: 0;
}
h1,
h2,
h3 {
  font-family: var(--display);
  line-height: 1.1;
}
h1 {
  font-size: clamp(38px, 4.2cqw, 64px);
  letter-spacing: -0.055em;
  font-weight: 720;
}
h2 {
  font-size: 24px;
  letter-spacing: -0.03em;
}
strong,
b {
  font-weight: 710;
}
svg {
  display: block;
  flex: none;
}
svg.i {
  width: 20px;
  height: 20px;
  stroke: currentColor;
  fill: none;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
small,
.sub {
  font-size: 13px;
  color: var(--muted);
  font-weight: 500;
  line-height: 1.45;
}
small {
  display: block;
}
button span {
  min-width: 0;
}
input,
select,
textarea {
  min-width: 0;
  max-width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--btn);
  background: var(--surface);
  padding: 11px 13px;
  width: 100%;
  outline-offset: 1px;
}
textarea {
  resize: vertical;
  font: 13px/1.5 var(--mono);
}
input::placeholder {
  color: var(--muted);
  opacity: 0.85;
}
input[type="checkbox"],
input[type="range"] {
  accent-color: var(--accent);
  width: auto;
}
input[type="checkbox"] {
  width: 19px;
  height: 19px;
  flex-shrink: 0;
  margin: 0;
}
select {
  appearance: none;
  padding-right: 37px;
  background-image:
    linear-gradient(45deg, transparent 50%, var(--muted) 50%),
    linear-gradient(135deg, var(--muted) 50%, transparent 50%);
  background-position:
    calc(100% - 18px) 50%,
    calc(100% - 13px) 50%;
  background-size: 5px 5px;
  background-repeat: no-repeat;
}
option {
  color: var(--ink);
  background: var(--surface);
  padding: 10px;
}
label,
summary {
  cursor: pointer;
}
[hidden] {
  display: none !important;
}
.flex,
.brand,
.tools,
.top,
.caption,
.control,
.state,
.line,
.between,
.pair,
.heading,
.tags,
.group-name,
.profile,
.titlebar,
.search {
  display: flex;
  align-items: center;
  gap: 12px;
}
.between,
.top,
.heading,
.titlebar {
  justify-content: space-between;
}
.top {
  min-height: 84px;
  gap: 16px;
}
.page {
  max-width: 1480px;
  padding: 0 clamp(26px, 5cqw, 86px) 36px;
  margin: 0 auto;
}
.brand {
  font-family: var(--display);
  font-weight: 740;
  letter-spacing: -0.05em;
  font-size: 23px;
  gap: 10px;
  white-space: nowrap;
}
.brand svg {
  color: var(--accent);
  width: 36px;
  height: 36px;
}
.brand em {
  font-weight: 500;
  font-style: normal;
  color: var(--muted);
}
.chip,
.primary,
.secondary,
.skip,
.square,
.tab {
  border-radius: var(--btn);
  padding: 0 16px;
  min-height: 42px;
  font-weight: 650;
  font-size: 14px;
  white-space: nowrap;
}
.primary {
  background: var(--accent);
  color: var(--against);
  font-weight: 750;
  min-height: 47px;
  font-size: 15px;
  padding: 0 21px;
}
.primary svg {
  stroke-width: 2.3;
}
.secondary,
.skip,
.square {
  border: 1px solid var(--line);
  background: var(--surface);
}
.square {
  width: 42px;
  padding: 0;
  flex-shrink: 0;
}
.skip {
  min-height: 37px;
  font-size: 13px;
  padding: 0 13px;
  color: var(--muted);
  background: transparent;
}
.skip.undo {
  color: var(--warn);
  border-color: color-mix(in srgb, var(--warn) 45%, transparent);
}
.skip .i {
  height: 16px;
  width: 16px;
}
.quiet {
  color: var(--muted);
  border: 0;
  background: transparent;
}
.quiet:hover:not(:disabled),
.square:hover:not(:disabled),
.skip:hover:not(:disabled),
.secondary:hover:not(:disabled),
.tab:hover:not(:disabled) {
  color: var(--ink);
  background: var(--hover);
}
.tag,
.eyebrow {
  letter-spacing: 0.115em;
  text-transform: uppercase;
  font-size: 12px;
  font-weight: 760;
}
.tag {
  border: 1px solid var(--line);
  color: var(--muted);
  padding: 5px 10px;
  border-radius: 6px;
  line-height: 1.2;
  font-size: 11px;
}
.eyebrow {
  color: var(--muted);
}
.status {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  line-height: 1.35;
  font-size: 13px;
  white-space: nowrap;
  color: var(--muted);
}
.status:before,
.dot {
  content: "";
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 100%;
  background: currentColor;
  flex: none;
}
.status.live {
  color: var(--on);
}
.status.skipped {
  color: var(--warn);
}
.status.missing {
  color: var(--bad);
}
.control {
  gap: 16px;
  justify-content: flex-end;
}
.switch {
  padding: 0;
  width: 46px;
  height: 26px;
  flex-shrink: 0;
  background: var(--line);
  border-radius: 20px;
  position: relative;
  display: inline-block;
}
.switch:after {
  content: "";
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--muted);
  position: absolute;
  left: 3px;
  top: 3px;
  transition: transform 0.18s;
}
.switch[aria-checked="true"] {
  background: var(--accent);
}
.switch[aria-checked="true"]:after {
  background: var(--against);
  transform: translateX(20px);
}
.tabs {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}
.tab {
  padding: 0 14px;
  min-height: 39px;
  color: var(--muted);
}
.tab b {
  font-size: 12px;
  opacity: 0.8;
}
.tab.active,
.secondary.active,
.square.active {
  color: var(--accent);
  background: var(--soft);
}
.search {
  position: relative;
  gap: 0;
  min-width: 0;
}
.search > .i {
  position: absolute;
  left: 13px;
  width: 18px;
  color: var(--muted);
}
.search input {
  padding: 10px 12px 10px 40px;
  font-size: 14px;
}
.search input[type="search"]::-webkit-search-cancel-button {
  cursor: pointer;
}
.search input:focus {
  border-color: var(--accent);
}
.toolbar {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  margin: 26px 0 18px;
}
.toolbar .search {
  width: 245px;
}
.name {
  display: block;
  text-align: left;
  color: inherit;
  width: 100%;
  overflow-wrap: anywhere;
  line-height: 1.28;
  font-size: 16px;
  font-weight: 720;
  letter-spacing: -0.018em;
}
.name:hover {
  text-decoration: underline;
  text-underline-offset: 4px;
}
.truncate {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.name-block {
  min-width: 0;
}
.name-block small {
  margin-top: 5px;
  overflow-wrap: anywhere;
}
.pic {
  display: grid;
  place-items: center;
  flex: none;
  width: 42px;
  height: 42px;
  border-radius: var(--btn);
  color: var(--tone);
  background: color-mix(in srgb, var(--tone) 12%, transparent);
}
.pic svg.i {
  width: 23px;
  height: 23px;
}
.group-name {
  gap: 9px;
  font-weight: 730;
  font-size: 18px;
  letter-spacing: -0.025em;
  min-width: 0;
  overflow-wrap: anywhere;
  text-align: left;
}
.group-name > .i {
  width: 19px;
}
.group-name small {
  font-size: 13px;
  white-space: nowrap;
}
.group-name .arrow {
  transform: rotate(0);
  transition: transform 0.18s;
}
.group-name[aria-expanded="false"] .arrow {
  transform: rotate(-90deg);
}
.clock {
  font-weight: 650;
  font-size: 16px;
  letter-spacing: -0.02em;
}
.clock .i {
  width: 17px;
}
.empty {
  padding: 46px 18px;
  text-align: center;
  border: 1px dashed var(--line);
  border-radius: var(--r);
  color: var(--muted);
  grid-column: 1/-1;
}
.empty .i {
  width: 32px;
  height: 32px;
  margin: 0 auto 15px;
}
.empty p {
  font-size: 17px;
  color: var(--ink);
}
.empty button {
  margin-top: 15px;
}
.when {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}
.when .i {
  width: 17px;
  height: 17px;
}
.when.solar {
  color: var(--sun);
  font-size: 14px;
  font-weight: 650;
}
.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 15px;
  margin-top: 30px;
  font-size: 13px;
  color: var(--muted);
}
.foot button {
  font-weight: 600;
  white-space: nowrap;
}
.foot .i {
  width: 15px;
  height: 15px;
}
.foot span {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.pencil {
  width: 32px;
  min-height: 36px;
}
.pencil .i {
  width: 17px;
}
.shade {
  color: var(--muted);
}
.off .name,
.off .when,
.off .pic {
  color: var(--muted);
}
.vsep {
  height: 22px;
  border-right: 1px solid var(--line);
}
.explain {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.hint {
  color: var(--muted);
  font-size: 14px;
}
.sun {
  color: var(--sun);
}
.count {
  font-size: 13px;
  font-weight: 580;
  color: var(--muted);
}

@container timers (min-width:1000px) {
  .only-mobile {
    display: none !important;
  }
}
@container timers (max-width:850px) {
  .page {
    padding: 0 24px 24px;
  }
  .top {
    min-height: 73px;
  }
  .toolbar {
    margin: 20px 0 14px;
  }
  .toolbar .search {
    flex: 1;
    min-width: 195px;
  }
  .brand {
    font-size: 21px;
  }
  .tag {
    font-size: 10px;
  }
  .tab {
    font-size: 14px;
  }
  .group-name {
    font-size: 17px;
  }
  .profile {
    gap: 10px;
  }
  .control {
    gap: 12px;
  }
  .pic {
    width: 38px;
    height: 38px;
  }
  .tools {
    gap: 10px;
  }
  .no-tablet {
    display: none !important;
  }
}
@container timers (max-width:620px) {
  .page {
    padding: 0 16px 22px;
  }
  .top {
    min-height: 64px;
    gap: 9px;
  }
  .brand {
    font-size: 20px;
    gap: 7px;
  }
  .brand svg {
    width: 30px;
    height: 30px;
  }
  .tools {
    gap: 8px;
  }
  .clock {
    font-size: 14px;
    gap: 5px;
  }
  .clock .i {
    width: 16px;
    height: 16px;
  }
  .primary {
    min-height: 43px;
    font-size: 14px;
    padding: 0 14px;
  }
  .square {
    width: 39px;
    min-height: 39px;
  }
  .skip {
    padding: 0 12px;
    min-height: 36px;
    font-size: 13px;
  }
  .tabs {
    gap: 3px;
    justify-content: space-between;
    width: 100%;
    flex-wrap: nowrap;
  }
  .tab {
    min-height: 38px;
    font-size: 13px;
    gap: 5px;
    padding: 0 9px;
  }
  .tab b {
    font-size: 11px;
  }
  .toolbar {
    gap: 12px;
  }
  .toolbar .search {
    width: 100%;
  }
  .foot {
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 22px;
  }
  .foot,
  .foot button,
  .sub,
  small {
    font-size: 13px;
  }
  .eyebrow {
    font-size: 11px;
  }
  .control {
    gap: 12px;
  }
  .pencil {
    width: 34px;
  }
  .when.solar {
    font-size: 13px;
  }
  .switch {
    width: 45px;
    height: 27px;
  }
  .switch:after {
    top: 3.5px;
  }
  .switch[aria-checked="true"]:after {
    transform: translateX(19px);
  }
  .heading {
    align-items: flex-start;
  }
  .group-name {
    gap: 7px;
  }
  .name {
    font-size: 16px;
  }
}
@container timers (max-width:390px) {
  .tab {
    font-size: 12px;
    padding: 0 6px;
  }
  .control {
    gap: 9px;
  }
  .page {
    padding-inline: 13px;
  }
}
@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    transition: none !important;
    animation: none !important;
    scroll-behavior: auto !important;
  }
}
.app[data-v="1"] {
  color-scheme: light;
  --bg: #f4f3ec;
  --surface: #fffef9;
  --ink: #172b30;
  --muted: #607071;
  --line: #cbd2c9;
  --accent: #0e655c;
  --against: white;
  --warn: #b34e0c;
  --sun: #a3441b;
  --on: #126457;
  --bad: #9d2b18;
  --c0: #48b7a0;
  --c1: #859fe9;
  --c2: #e8a447;
  --c3: #cd87a6;
  --c4: #bc99dc;
  --sans: "IBM Plex Sans Variable", sans-serif;
  --display: "Space Grotesk Variable", sans-serif;
  --btn: 6px;
  --r: 6px;
}
.sheet .top {
  padding: 0 max(calc((100cqw - 1480px) / 2 + 5cqw), 5cqw);
  min-height: 70px;
  border-bottom: 1px solid #c8d0c8;
  background: #fffef9;
}
.sheet .brand svg {
  background: var(--accent);
  border-radius: 8px;
  color: #fff;
  padding: 6px;
}
.sheet .top .tag {
  background: #eeeee6;
}
.sheet .clock {
  font-family: var(--mono);
}
.sheet .tools {
  gap: 20px;
}
.score {
  --l: 258px;
  --rcol: 130px;
}
.score .titlebar {
  margin: 34px 0 29px;
  align-items: flex-end;
}
.score h1 {
  font-size: clamp(44px, 4.6cqw, 67px);
  font-weight: 620;
  letter-spacing: -0.07em;
}
.score .eyebrow {
  display: flex;
  align-items: center;
  gap: 8px;
  font: 550 12px var(--mono);
  letter-spacing: 0.065em;
}
.score .titlebar .eyebrow {
  margin-bottom: 9px;
  color: var(--accent);
}
.score .titlebar .eyebrow .i {
  width: 16px;
  height: 16px;
}
.score .primary {
  background: #172b30;
  color: white;
  padding: 0 24px;
  min-height: 48px;
}
.score .primary svg {
  color: #8be3c8;
}
.paper-tools,
.range,
.legend,
.legend span,
.score-label,
.sctl,
.note {
  display: flex;
  align-items: center;
}
.paper-tools,
.legend {
  justify-content: space-between;
  gap: 12px;
}
.paper-tools {
  margin: 0 0 19px;
}
.paper-tools .tools {
  gap: 12px;
}
.paper-tools select {
  width: auto;
  max-width: 215px;
  font-size: 14px;
}
.paper-tools input,
.paper-tools select {
  height: 42px;
  background-color: transparent;
  border-color: #bbc6c0;
}
.paper-tools .search {
  width: 245px;
}
.range {
  background: #e6e9df;
  border-radius: 8px;
  padding: 4px;
  gap: 3px;
}
.range .tab {
  min-height: 34px;
  font-weight: 600;
}
.range .tab.active {
  background: #fffef9;
  color: #142c2a;
  box-shadow: 0 1px 5px #18312a15;
}
.tracks {
  border: 1px solid #bfc9bf;
  overflow: auto;
  background: var(--surface);
  border-radius: 9px;
  box-shadow: 0 6px 12px #20352f06;
}
.matrix {
  min-width: 880px;
}
.col-head,
.srow,
.score-group header {
  display: grid;
  grid-template-columns: var(--l) 1fr var(--rcol);
  min-height: 62px;
  align-items: stretch;
}
.col-head {
  min-height: 51px;
  background: #fafaf4;
  border-bottom: 1px solid #dfe4da;
}
.col-head > div:first-child,
.score-label {
  padding-left: 22px;
}
.col-head > div:last-child {
  justify-content: center;
}
.times {
  position: relative;
  font: 500 12px var(--mono);
  color: #516364;
}
.times span {
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
}
.times span:first-child {
  transform: translate(0, -50%);
}
.times span:last-child {
  transform: translate(-100%, -50%);
}
.matrix-body,
.lanes,
.score-group {
  position: relative;
}
.score-group header {
  background: color-mix(in srgb, var(--tone) 9%, #f8f9f2);
  min-height: 40px;
}
.score-group .group-name {
  font-family: var(--display);
  font-size: 16px;
  gap: 7px;
}
.score-group .group-name small {
  font-size: 12px;
}
.score-group .group-name > .arrow {
  order: 3;
  width: 15px;
}
.score-group header .score-label {
  gap: 10px;
}
.score-label > b {
  width: 10px;
  height: 10px;
  background: var(--tone);
  border-radius: 2px;
}
.score-label {
  gap: 13px;
  border-right: 1px solid #d6ddd4;
  min-width: 0;
  padding: 10px 12px 10px 21px;
}
.score-label .i {
  color: var(--muted);
  stroke-width: 1.75;
  width: 19px;
  height: 19px;
}
.score-label .name {
  font-weight: 620;
  font-size: 15px;
}
.score-label small {
  margin-top: 3px;
  font: 450 12px var(--mono);
  color: #5a696a;
}
.srow {
  border-top: 1px solid #e6e9e1;
}
.srow:hover {
  background: #f9f9f1;
}
.sctl {
  justify-content: center;
  gap: 12px;
  border-left: 1px solid #d6ddd4;
}
.sctl .square {
  width: 32px;
  min-height: 34px;
}
.sctl .i {
  width: 17px;
}
.sctl .undo {
  color: var(--warn);
  background: #fff1df;
}
.sctl .switch {
  width: 41px;
  height: 24px;
}
.sctl .switch:after {
  width: 18px;
  height: 18px;
  top: 3px;
}
.sctl .switch[aria-checked="true"]:after {
  transform: translateX(17px);
}
.sctl .switch:not([aria-checked="true"]):after {
  background: white;
}
.grid-hours {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
}
.grid-hours i {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 1px;
  background: #dde3dc;
}
.grid-hours i:first-child,
.grid-hours i:last-child {
  display: none;
}
.bar {
  position: absolute;
  top: 50%;
  margin-top: -15px;
  min-width: 5px;
  height: 30px;
  background: color-mix(in srgb, var(--tone) 62%, white);
  border: 1px solid color-mix(in srgb, var(--tone) 93%, #172b30);
  border-radius: 5px;
  overflow: hidden;
  color: #163536;
  font: 550 12px var(--mono);
  white-space: nowrap;
  box-shadow: inset 4px 0 0 color-mix(in srgb, var(--tone) 77%, #173230);
}
.bar:hover {
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--tone) 30%, transparent);
}
.bar.omitted,
.legend span:nth-child(2) i {
  background: repeating-linear-gradient(130deg, #f9dfb9 0 4px, #fff8eb 4px 8px);
  border: 1px solid #d6a86a;
  box-shadow: none;
}
.bar.mutedbar,
.legend span:nth-child(3) i {
  border: 1px dashed #9ba8a2;
  background: #e8ece8;
  color: #60716c;
  box-shadow: none;
}
.now-guide {
  position: absolute;
  z-index: 2;
  inset: 0 var(--rcol) 0 var(--l);
  pointer-events: none;
}
.now-guide > div {
  position: absolute;
  top: -7px;
  bottom: 0;
  background: #f04d2c;
  width: 2px;
}
.now-guide span {
  font: 650 12px var(--mono);
  line-height: 24px;
  white-space: nowrap;
  background: #eb4f2e;
  color: white;
  position: absolute;
  top: 0;
  left: 1px;
  transform: translateX(-50%);
  border-radius: 5px;
  padding: 0 8px;
  box-shadow: 0 2px 6px #ec572926;
}
.legend {
  margin-top: 19px;
  font-size: 13px;
  color: var(--muted);
}
.legend .flex {
  gap: 20px;
}
.legend span {
  gap: 8px;
}
.legend i {
  width: 20px;
  height: 11px;
  border-radius: 3px;
  background: #8dd3c0;
  border: 1px solid #59b59f;
}
.legend .sunpair {
  font: 13px var(--mono);
  gap: 7px;
}
.sunpair .i {
  color: #b25e2a;
}
.sunpair .i:nth-child(2) {
  margin-left: 10px;
}
.note {
  gap: 10px;
  margin-top: 24px;
  color: var(--accent);
}
.note b {
  margin-left: 7px;
}
@container timers (max-width:1100px) {
  .score {
    padding-inline: 26px;
    --l: 211px;
    --rcol: 108px;
  }
  .sheet .top {
    padding-inline: 26px;
  }
  .matrix {
    min-width: 819px;
  }
  .score-label {
    padding-left: 15px;
    gap: 8px;
  }
  .paper-tools .search {
    width: 205px;
  }
  .paper-tools .tab {
    padding-inline: 10px;
  }
  .score .sctl {
    gap: 5px;
  }
}
@container timers (max-width:820px) {
  .score .paper-tools {
    flex-wrap: wrap;
  }
  .score .paper-tools > .tools {
    width: 100%;
  }
  .score .range {
    width: 100%;
    justify-content: space-evenly;
  }
  .score .range .tab {
    flex: 1;
  }
  .score .paper-tools .search {
    flex: 1;
  }
  .score-label,
  .col-head > div:first-child {
    position: sticky;
    left: 0;
    z-index: 3;
    background: var(--surface);
  }
  .score-group header .score-label {
    background: color-mix(in srgb, var(--tone) 9%, #f8f9f2);
  }
  .score .sctl,
  .col-head > div:last-child {
    position: sticky;
    right: 0;
    background: var(--surface);
    z-index: 3;
  }
  .score-group header > div:last-child {
    position: sticky;
    right: 0;
    background: color-mix(in srgb, var(--tone) 9%, #f8f9f2);
    z-index: 3;
  }
  .score .col-head > div.eyebrow {
    background: #fafaf4;
  }
  .score .legend {
    flex-wrap: wrap;
  }
  .score .legend .flex {
    gap: 13px;
  }
  .score .legend span {
    font-size: 12px;
  }
  .score .legend .sunpair {
    gap: 8px;
  }
  .score .titlebar {
    margin: 24px 0 21px;
  }
  .score .titlebar h1 {
    font-size: 42px;
  }
  .sheet .top,
  .score {
    padding-inline: 16px;
  }
}
@container timers (max-width:620px) {
  .sheet .top {
    min-height: 65px;
  }
  .sheet .top .tools {
    gap: 10px;
  }
  .sheet .brand {
    font-size: 18px;
  }
  .sheet .clock {
    font-size: 13px;
  }
  .score {
    --l: 143px;
    --rcol: 82px;
  }
  .score .eyebrow {
    font-size: 10px;
    letter-spacing: 0.02em;
  }
  .score .titlebar h1 {
    font-size: 34px;
  }
  .score .titlebar .eyebrow .i {
    display: none;
  }
  .score .primary {
    padding: 0 12px;
    min-height: 42px;
    font-size: 13px;
    gap: 5px;
  }
  .score .primary svg {
    width: 17px;
  }
  .paper-tools .tools {
    gap: 7px;
  }
  .score .paper-tools select {
    max-width: 43%;
    font-size: 13px;
    padding-left: 9px;
  }
  .paper-tools .search input {
    font-size: 13px;
  }
  .score .range .tab {
    padding: 0 6px;
  }
  .matrix {
    min-width: 830px;
  }
  .score-label {
    padding: 10px 8px;
  }
  .score-label > .i {
    display: none;
  }
  .score .sctl {
    gap: 1px;
  }
  .score .sctl .square {
    width: 28px;
  }
  .score-label .name {
    font-size: 14px;
  }
  .score-label small {
    font-size: 11px;
  }
  .score .col-head > div:first-child {
    padding-left: 9px;
  }
  .score .group-name {
    font-size: 14px;
    gap: 5px;
  }
  .score .legend .flex {
    gap: 9px;
  }
  .score .legend i {
    width: 13px;
  }
  .legend span {
    gap: 4px;
  }
  .score .legend span {
    font-size: 11px;
  }
  .score .note {
    font-size: 14px;
  }
  .sheet .brand svg {
    padding: 4px;
  }
  .score .titlebar .eyebrow {
    font-size: 10px;
  }
  .score .titlebar {
    gap: 6px;
  }
  .score .titlebar h1 {
    font-size: clamp(27px, 8.7cqw, 36px);
  }
}
.app[data-v="2"] {
  color-scheme: dark;
  --bg: #11101a;
  --surface: #201f2e;
  --ink: #f6f5ff;
  --muted: #b0aec6;
  --line: #39374c;
  --accent: #c0a3ff;
  --against: #211838;
  --on: #8ce3c2;
  --warn: #ffd18d;
  --sun: #ffca91;
  --c0: #bb9bff;
  --c1: #75dfc8;
  --c2: #ffa981;
  --c3: #e78fc6;
  --c4: #81b8fa;
  --sans: "DM Sans Variable", sans-serif;
  --display: "Space Grotesk Variable", sans-serif;
  --r: 20px;
  --btn: 12px;
  background: radial-gradient(ellipse at 18% 0%, #28233c 0, transparent 45%), #11101a;
}
.orb {
  padding-inline: clamp(28px, 4.6cqw, 78px);
}
.orb .top {
  border-bottom: 1px solid #ffffff20;
  min-height: 86px;
}
.orb .brand svg {
  border-radius: 50%;
  border: 1.5px solid var(--accent);
  padding: 4px;
}
.orb .tools {
  gap: 20px;
}
.orb .tag {
  border-radius: 30px;
  font-weight: 650;
}
.orb .primary {
  border-radius: 28px;
  min-height: 44px;
}
.orbit-layout {
  display: grid;
  grid-template-columns: minmax(390px, 0.87fr) minmax(500px, 1.15fr);
  align-items: start;
  gap: clamp(32px, 5cqw, 81px);
  margin-top: 33px;
}
.orbit-left {
  position: sticky;
  top: 24px;
  min-width: 0;
}
.orb h1 {
  font-size: clamp(34px, 3.35cqw, 52px);
  font-weight: 550;
  letter-spacing: -0.055em;
}
.orb .eyebrow {
  display: flex;
  align-items: center;
  gap: 8px;
  font: 550 13px var(--sans);
  text-transform: none;
  letter-spacing: 0.01em;
  color: var(--sun);
  margin-bottom: 7px;
}
.orb .eyebrow .i {
  width: 19px;
  height: 19px;
}
.orbit-live {
  align-self: flex-end;
  padding: 10px 15px;
  border-radius: 22px;
  border: 1px solid #5b5578;
  color: #d4c0ff;
  background: #312849;
  font-size: 14px;
  white-space: nowrap;
  margin-bottom: 4px;
}
.orbit-live .i {
  height: 13px;
  width: 13px;
  fill: currentColor;
}
.orbit-live.active {
  background: var(--accent);
  color: var(--against);
}
.dial {
  position: relative;
  max-width: 486px;
  width: min(100%, 54vh);
  margin: 7px auto 10px;
}
.dial > svg {
  width: 100%;
  height: auto;
}
.dial-now {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  pointer-events: none;
  gap: 1px;
}
.dial-now .i {
  width: 24px;
  height: 24px;
  color: var(--sun);
  margin-bottom: 3px;
}
.dial-now strong {
  font: 500 clamp(32px, 3.4cqw, 47px)/1.1 var(--display);
  letter-spacing: -0.07em;
}
.dial-now small {
  font-size: 14px;
}
.focus-card {
  border: 1px solid #ffffff1f;
  border-radius: 22px;
  padding: 20px 24px;
  background: linear-gradient(115deg, #ffffff06, transparent), #1c1b2a;
  box-shadow: 0 12px 26px #0606121f;
}
.focus-card .pic {
  border-radius: 45%;
  width: 44px;
  height: 44px;
}
.focus-card .name {
  font-size: 19px;
  font-weight: 650;
}
.focus-card .between > .flex {
  min-width: 0;
}
.focus-card small {
  margin-top: 1px;
  font-size: 14px;
}
.focus-card .pencil {
  background: #ffffff08;
  width: 38px;
  min-height: 38px;
}
.focus-time {
  display: flex;
  align-items: center;
  gap: 20px;
  margin-top: 18px;
  font-size: 24px;
  font-family: var(--display);
  font-weight: 540;
  letter-spacing: -0.03em;
}
.focus-time small {
  font: 500 13px var(--sans);
  letter-spacing: 0;
  margin-bottom: 3px;
}
.focus-time > .i {
  color: var(--muted);
  margin-top: 20px;
}
.fc-state {
  margin-left: auto;
  text-align: right;
}
.focus-time .status {
  font: 600 14px var(--sans);
  letter-spacing: 0;
}
.focus-time .solar {
  font-size: 16px;
}
.fc-bottom {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.fc-bottom .skip {
  border-radius: 28px;
  color: var(--ink);
}
.orb-next {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 17px 4px;
  color: var(--muted);
  font-size: 14px;
}
.orb-next svg {
  color: var(--accent);
  width: 17px;
}
.orbit-right {
  min-width: 0;
}
.orbit-right h2 {
  font-size: 29px;
  font-weight: 540;
  display: flex;
  align-items: center;
  gap: 12px;
}
.orbit-right h2 small {
  background: #ffffff0b;
  border-radius: 8px;
  font-size: 14px;
  padding: 3px 9px;
}
.orb .search input {
  background: #ffffff05;
  border-radius: 23px;
  border: 1px solid #ffffff22;
}
.orb .search {
  width: 224px;
}
.orb-filters {
  margin-top: 22px;
}
.orb .tabs {
  gap: 7px;
}
.orb .tab {
  border-radius: 24px;
  min-height: 36px;
  font-size: 14px;
  padding-inline: 14px;
  font-weight: 560;
}
.orb .tab.active {
  background: #352c4c;
  color: #e3d6ff;
}
.og header {
  margin: 22px 4px 10px;
}
.og .group-name {
  font-size: 17px;
  font-weight: 650;
}
.og .group-name .arrow {
  order: 3;
  opacity: 0.7;
  width: 16px;
}
.og .dot {
  color: var(--tone);
  width: 9px;
  height: 9px;
  box-shadow: 0 0 10px color-mix(in srgb, var(--tone) 30%, transparent);
}
.orbit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  border-radius: 15px;
  min-height: 71px;
  margin: 7px 0;
  background: #1c1a28;
  border: 1px solid transparent;
  padding: 8px 13px 8px 19px;
}
.orbit-row.current {
  background: color-mix(in srgb, var(--tone) 12%, #1d1b2a);
  border-color: color-mix(in srgb, var(--tone) 60%, transparent);
}
.orbit-row .pick {
  display: grid;
  grid-template-columns: 24px 1fr auto;
  align-items: center;
  gap: 14px;
  flex: 1;
  min-width: 0;
  text-align: left;
  padding-block: 6px;
}
.orbit-row .pick > .i {
  color: var(--tone);
  width: 21px;
  height: 21px;
}
.orbit-row .pick b {
  font-size: 16px;
  font-weight: 600;
  overflow-wrap: anywhere;
  letter-spacing: -0.015em;
}
.orbit-row .pick small {
  font-size: 13px;
  margin-top: 3px;
}
.orbit-row .o-hours {
  font: 500 15px var(--display);
  display: flex;
  align-items: center;
  gap: 8px;
  letter-spacing: -0.025em;
  margin-right: 8px;
}
.o-hours i {
  font-style: normal;
  color: var(--muted);
}
.o-hours .solar {
  font-size: 13px;
}
.o-hours .solar svg {
  display: none;
}
.orbit-row .switch {
  width: 39px;
  height: 23px;
}
.orbit-row .switch:after {
  width: 17px;
  height: 17px;
}
.orbit-row .switch[aria-checked="true"] {
  background: var(--tone);
}
.orbit-row .switch[aria-checked="true"]:after {
  transform: translateX(16px);
}
.orbit-row.off .pick {
  color: var(--muted);
}
.orbit-row .pencil {
  width: 27px;
}
.orbit-row .pencil .i {
  width: 16px;
}
@container timers (max-width:1150px) {
  .orb {
    padding-inline: 25px;
  }
  .orbit-layout {
    grid-template-columns: minmax(335px, 0.85fr) minmax(440px, 1.2fr);
    gap: 28px;
  }
  .orb .tab {
    font-size: 13px;
    padding: 0 11px;
  }
  .orbit-row .pick {
    gap: 8px;
  }
  .orbit-row .pick b {
    font-size: 15px;
  }
  .orbit-row .o-hours {
    font-size: 14px;
    gap: 6px;
    margin-right: 0;
  }
  .orbit-row {
    gap: 10px;
    padding: 8px 10px 8px 13px;
  }
  .orbit-right h2 {
    font-size: 26px;
  }
  .orb .search {
    width: 205px;
  }
  .focus-card {
    padding: 18px;
  }
  .focus-time {
    gap: 13px;
  }
  .focus-time .solar {
    font-size: 14px;
  }
  .dial-now strong {
    font-size: 32px;
  }
  .dial-now small {
    font-size: 12px;
  }
  .dial-now .i {
    width: 19px;
    height: 19px;
  }
}
@container timers (max-width:870px) {
  .orbit-layout {
    display: block;
    margin-top: 24px;
  }
  .orbit-left {
    position: relative;
    top: auto;
  }
  .dial {
    max-width: 440px;
  }
  .orbit-right {
    margin-top: 36px;
  }
  .orb {
    max-width: 680px;
  }
  .orb .top {
    min-height: 74px;
  }
  .orb .tools {
    gap: 10px;
  }
  .orb .tag {
    display: none;
  }
  .orb .titlebar {
    margin-top: 18px;
  }
  .orbit-row .pick {
    gap: 12px;
  }
  .orb .brand {
    font-size: 20px;
  }
  .orb .top .hint {
    display: none;
  }
}
@container timers (max-width:580px) {
  .orb {
    padding-inline: 16px;
  }
  .orb .primary {
    padding: 0 14px;
    font-size: 13px;
    min-height: 40px;
  }
  .orb .brand {
    font-size: 18px;
  }
  .orb .top {
    min-height: 65px;
  }
  .orb .dial {
    width: 100%;
    margin-block: 5px;
  }
  .orbit-row .pick {
    grid-template-columns: 22px 1fr;
    gap: 4px 11px;
  }
  .orbit-row .pick > .i {
    grid-row: 1/3;
  }
  .orbit-row .o-hours {
    grid-column: 2;
  }
  .orbit-row .pick small {
    display: none;
  }
  .orbit-row .pick b {
    font-size: 15px;
  }
  .orbit-row .pick .o-hours {
    font-size: 14px;
  }
  .orb .search {
    width: 100%;
  }
  .orbit-right > .between {
    align-items: flex-start;
    flex-direction: column;
  }
  .orb .tabs {
    gap: 1px;
  }
  .orb .tab {
    padding-inline: 8px;
    font-size: 13px;
  }
  .orb-filters {
    margin-top: 13px;
  }
  .focus-card {
    padding: 16px;
  }
  .focus-card .name {
    font-size: 17px;
  }
  .focus-card small {
    font-size: 13px;
  }
  .focus-time {
    font-size: 21px;
    gap: 11px;
    flex-wrap: wrap;
  }
  .focus-time .solar .i {
    display: none;
  }
  .focus-time .status {
    font-size: 13px;
  }
  .fc-bottom small {
    font-size: 13px;
  }
  .focus-card .skip {
    padding-inline: 11px;
    font-size: 12px;
  }
  .dial-now strong {
    font-size: 30px;
  }
  .dial-now small {
    font-size: 12px;
  }
  .orb .control {
    gap: 9px;
  }
  .orb-next {
    font-size: 13px;
  }
  .orbit-right {
    margin-top: 24px;
  }
}
.app[data-v="3"] {
  color-scheme: light;
  --bg: #f8f5ed;
  --surface: #fffefa;
  --ink: #24382e;
  --muted: #607067;
  --line: #d6dcd1;
  --accent: #245b46;
  --against: white;
  --on: #187049;
  --sun: #a05422;
  --warn: #a95314;
  --bad: #9d3420;
  --c0: #ace0cd;
  --c1: #d7c8ec;
  --c2: #f7d280;
  --c3: #f5ae90;
  --c4: #bfdaef;
  --sans: "DM Sans Variable", sans-serif;
  --display: "Fraunces Variable", Georgia, serif;
  --btn: 14px;
  --r: 24px;
}
.islands {
  max-width: 1450px;
  padding-inline: clamp(28px, 6.6cqw, 104px);
}
.islands .brand {
  font-family: var(--sans);
  font-weight: 770;
}
.islands .brand svg {
  background: #245b46;
  color: #fffbef;
  padding: 6px;
  border-radius: 33% 50% 50% 50%;
  width: 38px;
  height: 38px;
}
.islands .top {
  min-height: 84px;
  border-bottom: 1px solid var(--line);
}
.islands .top .tag {
  border-radius: 20px;
  letter-spacing: 0.07em;
  padding: 6px 12px;
}
.islands .titlebar {
  margin: 33px 0 27px;
  align-items: center;
}
.islands h1 {
  font-size: clamp(42px, 4.6cqw, 67px);
  font-weight: 500;
  letter-spacing: -0.055em;
}
.islands .titlebar .hint {
  font-size: 16px;
  margin-top: 8px;
}
.islands .primary {
  border-radius: 28px;
  padding: 0 23px;
  min-height: 50px;
}
.isles {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}
.isle {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  align-items: flex-start;
  gap: 4px;
  padding: 21px 23px 0;
  overflow: hidden;
  border-radius: 23px;
  background: var(--tone);
  min-height: 201px;
  color: #21382f;
  text-align: left;
  isolation: isolate;
  border: 0;
  outline-offset: 3px;
}
.isle[aria-pressed="true"] {
  outline: 2.5px solid var(--ink);
}
.isle .go {
  position: absolute;
  top: 17px;
  right: 17px;
  width: 33px;
  height: 33px;
  display: grid;
  place-items: center;
  background: #fff9;
  border-radius: 50%;
}
.isle .go .i {
  width: 17px;
  height: 17px;
  stroke-width: 2.3;
}
.isle[aria-pressed="true"] .go {
  background: #21392f;
  color: #fff;
}
.isle-name {
  font: 550 27px/1.1 var(--display);
  letter-spacing: -0.045em;
  max-width: calc(100% - 32px);
  overflow-wrap: anywhere;
  z-index: 1;
}
.isle-count {
  font-size: 14px;
  font-weight: 550;
  opacity: 0.84;
  z-index: 1;
}
.isle .art {
  position: absolute;
  width: 100%;
  height: 72%;
  inset: auto 0 0;
  z-index: -1;
  transition: transform 0.32s;
  transform-origin: 50% 100%;
}
.isle:hover .art {
  transform: scale(1.05);
}
.isle-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 37px 0 19px;
}
.isle-title h2 {
  font-size: clamp(30px, 2.7cqw, 40px);
  font-weight: 520;
  letter-spacing: -0.045em;
  overflow-wrap: anywhere;
}
.isle-title .count {
  background: #e6e9df;
  border-radius: 50%;
  height: 28px;
  min-width: 28px;
  display: grid;
  place-items: center;
  padding: 0 5px;
  color: #395343;
  font-weight: 700;
}
.isle-title .search input,
.isle-title .square {
  border-radius: 25px;
  border-color: #cdd3c8;
  background: transparent;
}
.isle-title .search {
  width: 250px;
}
.isle-title .tools {
  gap: 9px;
}
.isle-board {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
}
.isle-plan {
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 22px;
  padding: 21px 23px 18px;
  position: relative;
  min-width: 0;
}
.isle-plan.hot {
  background: color-mix(in srgb, var(--tone) 23%, #fffefa);
  border-color: #9bbfae;
}
.isle-plan .pic {
  width: 43px;
  height: 43px;
  border-radius: 50%;
  color: #214238;
  background: color-mix(in srgb, var(--tone) 58%, white);
}
.iptop,
.ipdays,
.ipbottom,
.iptime,
.ipdays > span {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.iptop .flex {
  min-width: 0;
  gap: 12px;
}
.iptop .name {
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.028em;
}
.iptop small {
  margin-top: 3px;
}
.iptop .pencil {
  width: 31px;
  min-height: 32px;
}
.iptime {
  font-size: clamp(25px, 2.35cqw, 37px);
  letter-spacing: -0.05em;
  line-height: 1.1;
  font-weight: 600;
  justify-content: space-between;
  margin: 22px 0 17px;
}
.iptime small {
  font-size: 13px;
  font-weight: 500;
  letter-spacing: 0;
  margin-top: 5px;
}
.iptime > div:last-child {
  text-align: right;
}
.iptime > .i {
  width: 26px;
  height: 26px;
  stroke-width: 1.4;
  margin-bottom: 17px;
  color: #8f9d90;
}
.iptime .solar {
  font-size: 17px;
  letter-spacing: -0.03em;
}
.ipdays {
  color: #57665e;
  margin-top: auto;
  font-size: 13px;
  flex-wrap: wrap;
}
.ipdays span {
  gap: 7px;
}
.ipdays .i {
  width: 16px;
  height: 16px;
}
.ipbottom {
  border-top: 1px solid #25483924;
  padding-top: 15px;
  margin-top: 16px;
}
.ipbottom .skip {
  border-radius: 21px;
  color: #42594d;
  border-color: #bdcbbf;
  font-size: 13px;
  min-height: 36px;
}
.ipbottom .skip.undo {
  color: var(--warn);
}
.isle-plan .switch:not([aria-checked="true"]):after {
  background: white;
}
.ipbottom .flex {
  gap: 8px;
}
.ipbottom small {
  font-size: 13px;
  font-weight: 650;
}
.hot .ipbottom small {
  color: #176442;
}
.addtile {
  font-size: 16px;
  font-weight: 650;
  min-height: 128px;
  border: 1.5px dashed #acbcaf;
  border-radius: 22px;
  color: var(--accent);
  gap: 10px;
  background: #ffffff25;
}
.addtile:hover {
  background: #edf0e7;
}
.addtile .i {
  width: 31px;
  height: 31px;
  border-radius: 50%;
  background: #dfebdd;
  padding: 5px;
}
.isle-board.compact {
  grid-template-columns: 1fr;
  gap: 10px;
}
.compact .isle-plan {
  display: grid;
  grid-template-columns: 1.2fr 1fr 0.8fr 1fr;
  align-items: center;
  gap: 22px;
  padding-block: 16px;
}
.compact .iptime {
  margin: 0;
  font-size: 22px;
  gap: 15px;
  justify-content: center;
}
.compact .iptime small {
  display: none;
}
.compact .iptime .i {
  margin: 0;
  width: 19px;
}
.compact .ipdays {
  margin: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}
.compact .ipbottom {
  border: 0;
  margin: 0;
  padding: 0;
}
.compact .ipbottom small {
  display: none;
}
.compact .addtile {
  min-height: 65px;
}
.compact .iptop .pencil {
  display: none;
}
.islands .foot {
  margin-top: 26px;
}
@container timers (max-width:1190px) {
  .islands {
    padding-inline: 4cqw;
  }
  .isles,
  .isle-board {
    gap: 15px;
  }
  .isle {
    min-height: 179px;
    padding: 18px 17px;
  }
  .isle .go {
    top: 14px;
    right: 14px;
    width: 28px;
    height: 28px;
  }
  .isle-name {
    font-size: 23px;
  }
  .isle-plan {
    padding: 18px;
  }
  .ipbottom .skip {
    padding: 0 11px;
  }
  .ipbottom small {
    display: none;
  }
  .iptop .name {
    font-size: 16px;
  }
  .iptime .solar {
    font-size: 15px;
  }
  .iptime .solar .i {
    display: none;
  }
  .iptime {
    font-size: 28px;
  }
  .compact .iptop .pic {
    display: none;
  }
}
@container timers (max-width:960px) {
  .isle-board {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .isles {
    gap: 12px;
  }
  .isle {
    min-height: 162px;
    padding: 14px;
  }
  .isle-name {
    font-size: 21px;
  }
  .isle .go {
    right: 11px;
    width: 23px;
    height: 23px;
  }
  .isle-count {
    font-size: 13px;
  }
  .isle .art {
    height: 68%;
  }
  .isle-title {
    margin: 31px 0 17px;
  }
  .iptime {
    font-size: 32px;
  }
  .compact .isle-plan {
    grid-template-columns: 1fr 1fr;
  }
  .compact .ipdays {
    flex-direction: row;
    justify-content: flex-start;
    gap: 12px;
  }
  .compact .iptime {
    justify-content: flex-end;
  }
  .compact .ipbottom {
    justify-content: flex-end;
    gap: 15px;
  }
  .islands .top {
    min-height: 73px;
  }
}
@container timers (max-width:750px) {
  .islands {
    padding-inline: 19px;
  }
  .isles {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 15px;
  }
  .isle {
    min-height: 162px;
  }
  .islands .primary {
    font-size: 14px;
    padding: 0 16px;
    min-height: 44px;
  }
  .islands .titlebar {
    margin: 24px 0;
  }
  .islands .titlebar .hint {
    font-size: 14px;
  }
  .isle-title {
    flex-wrap: wrap;
  }
  .isle-title .tools {
    flex: 1;
    min-width: 210px;
    justify-content: flex-end;
  }
  .isle-title .search {
    max-width: 250px;
    width: 100%;
  }
  .isle .art {
    height: 74%;
  }
  .iptop .pic {
    width: 35px;
    height: 35px;
  }
  .iptime {
    font-size: 27px;
  }
  .iptop .flex {
    gap: 9px;
  }
  .isle-plan {
    padding: 16px;
  }
  .isle-plan .name {
    font-size: 16px;
  }
  .compact .isle-plan {
    gap: 15px;
  }
}
@container timers (max-width:590px) {
  .islands .top {
    min-height: 64px;
  }
  .islands .brand {
    font-size: 18px;
  }
  .islands .brand svg {
    height: 32px;
    width: 32px;
  }
  .islands .primary {
    font-size: 13px;
    padding: 0 13px;
    gap: 5px;
    min-height: 40px;
  }
  .islands .primary svg {
    width: 17px;
  }
  .islands .titlebar {
    gap: 8px;
    align-items: flex-start;
    position: relative;
    margin: 25px 0 19px;
  }
  .islands h1 {
    font-size: clamp(26px, 6.7cqw, 35px);
    line-height: 40px;
  }
  .islands .titlebar .hint {
    font-size: 13px;
    margin-top: 3px;
    white-space: nowrap;
  }
  .islands .titlebar .primary {
    position: absolute;
    right: 0;
    top: 0;
  }
  .isles {
    gap: 12px;
  }
  .isle {
    min-height: 139px;
    padding: 13px;
    border-radius: 17px;
    gap: 3px;
  }
  .isle .art {
    height: 64%;
  }
  .isle .go {
    top: 11px;
    right: 10px;
    width: 22px;
    height: 22px;
  }
  .isle .go .i {
    width: 13px;
    height: 13px;
  }
  .isle-count {
    font-size: 12px;
  }
  .isle-name {
    font-size: 20px;
  }
  .isle-board {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .isle-title {
    margin: 27px 0 14px;
    gap: 11px;
  }
  .isle-title .tools {
    min-width: 100%;
  }
  .isle-title .search {
    max-width: none;
  }
  .isle-title h2 {
    font-size: 29px;
  }
  .isle-plan {
    padding: 17px 19px;
  }
  .isle-plan .name {
    font-size: 17px;
  }
  .iptime {
    margin: 17px 0 13px;
    font-size: 30px;
  }
  .iptime .solar {
    font-size: 17px;
  }
  .ipbottom small {
    display: block;
    font-size: 12px;
  }
  .compact .isle-plan {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .compact .iptime {
    justify-content: flex-start;
  }
  .compact .ipbottom {
    justify-content: space-between;
  }
  .compact .iptop .pencil {
    display: flex;
  }
  .compact .iptime small {
    display: none;
  }
  .islands .foot {
    margin-top: 22px;
  }
  .islands .tag {
    font-size: 10px;
    padding: 3px 7px;
  }
  .islands .tools {
    gap: 6px;
  }
  .islands .top .tag {
    padding: 4px 8px;
  }
}
@container timers (max-width:385px) {
  .islands {
    padding-inline: 14px;
  }
  .islands .primary {
    padding: 0 9px;
    font-size: 12px;
  }
  .islands h1 {
    font-size: 24px;
  }
  .islands .top .tag {
    display: none;
  }
  .isle {
    min-height: 131px;
  }
}
/* Velké náhledy i malé displeje */
.isle {
  padding: 20px 0 0;
  gap: 3px;
  min-height: 0;
}
.isle-name,
.isle-count {
  margin-left: 21px;
  max-width: calc(100% - 77px);
}
.isle-count {
  max-width: calc(100% - 35px);
}
.isle .art {
  position: relative;
  width: 100%;
  height: clamp(125px, 9.3cqw, 148px);
  margin-top: auto;
  overflow: visible;
}
.isle .go {
  z-index: 2;
}
.isle-plan .iptime .solar {
  white-space: normal;
}
.isle-plan .iptime > div {
  min-width: 0;
}
.ipbottom {
  flex-wrap: wrap;
}
.dial > svg > path,
.dial > svg > circle,
.dial > svg > text {
  pointer-events: none;
}
.dial g:hover path:first-of-type {
  stroke-width: 9px;
}
.score-label .name-block {
  flex: 1;
}
.score-label .name {
  display: inline-block;
  width: auto;
}
.score-label .state-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin: 0 0 2px 6px;
  border-radius: 50%;
  background: #c9ceca;
}
.score-label .state-dot.live {
  background: #138862;
}
.score .legend span:last-child .state-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  background: #138862;
  border-radius: 50%;
}
.score-label small {
  font-size: 12px;
  letter-spacing: -0.03em;
}
.score-label .pair-time {
  white-space: nowrap;
}
.slim-time {
  display: none;
}
.paper-tools select {
  white-space: nowrap;
}
@container timers (min-width:961px) and (max-width:1190px) {
  .isle .art {
    height: 117px;
  }
  .isle-name,
  .isle-count {
    margin-left: 15px;
  }
  .isle-name {
    max-width: calc(100% - 60px);
  }
  .isle {
    padding-top: 16px;
  }
}
@container timers (max-width:960px) {
  .isle {
    padding: 13px 0 0;
  }
  .isle .art {
    height: 100px;
  }
  .isle-name,
  .isle-count {
    margin-left: 14px;
  }
  .isle-name {
    max-width: calc(100% - 53px);
  }
  .isle .go {
    top: 12px;
  }
}
@container timers (max-width:750px) {
  .isle .art {
    height: clamp(105px, 19cqw, 131px);
  }
  .isle-name {
    max-width: calc(100% - 56px);
  }
}
@container timers (max-width:590px) {
  .isle {
    padding: 12px 0 0;
    gap: 2px;
  }
  .isle .art {
    height: clamp(78px, 21cqw, 107px);
  }
  .isle-name,
  .isle-count {
    margin-left: 12px;
  }
  .isle-name {
    max-width: calc(100% - 48px);
  }
  .isle .go {
    top: 10px;
  }
  .isle-title .flex {
    min-width: 0;
  }
}
@container timers (max-width:370px) {
  .sheet .tag,
  .orb .brand svg,
  .orb .tag {
    display: none;
  }
  .orb .primary {
    padding: 0 10px;
    gap: 5px;
  }
  .orb .primary .i {
    width: 16px;
  }
  .orb .top {
    gap: 4px;
  }
  .orb .brand {
    font-size: 16px;
  }
  .orb .tab {
    font-size: 12px;
    padding: 0 5px;
  }
  .orb h1 {
    font-size: 30px;
  }
  .orbit-row .o-hours {
    flex-wrap: wrap;
  }
  .isle-name {
    font-size: 17px;
  }
  .isle-count {
    font-size: 11px;
    max-width: calc(100% - 18px);
  }
  .isle .go {
    width: 20px;
    height: 20px;
    right: 8px;
  }
  .islands .titlebar .primary {
    font-size: 12px;
  }
  .ipbottom .flex small {
    display: none;
  }
}
@container timers (max-width:620px) {
  .score .paper-tools .tools {
    gap: 9px;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
  }
  .score .paper-tools select {
    max-width: 145px;
    width: auto;
    padding-inline: 8px;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .score .search {
    min-width: 0;
  }
  .score .search input {
    padding-inline: 32px 3px;
  }
  .score .search .i {
    left: 9px;
  }
  .score .matrix {
    min-width: 0;
  }
  .score .tracks {
    overflow: visible;
  }
  .score .col-head {
    display: block;
    position: sticky;
    top: 0;
    z-index: 5;
    min-height: 38px;
    border-radius: 9px 9px 0 0;
  }
  .score .times {
    margin: 0 12px;
    height: 39px;
    font-size: 10px;
  }
  .score .times span:nth-child(even) {
    display: none;
  }
  .score .col-head .eyebrow,
  .score .now-guide,
  .score-group header .lanes {
    display: none;
  }
  .score .score-group header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-right: 13px;
  }
  .score-group header .score-label {
    background: transparent;
  }
  .score .score-label {
    padding: 9px 12px 6px;
    border: none;
    position: static;
    background: transparent;
    gap: 10px;
  }
  .score .score-label > .i {
    display: block;
    width: 17px;
    height: 17px;
  }
  .score .score-label .name {
    font-size: 15px;
  }
  .score .score-label small {
    margin-top: 2px;
    font: 500 12px var(--sans);
  }
  .score .srow {
    grid-template-columns: minmax(0, 1fr) 91px;
    grid-template-rows: auto 30px;
  }
  .score .sctl {
    position: static;
    border: 0;
    grid-column: 2;
    grid-row: 1;
    gap: 6px;
    justify-content: flex-start;
    background: transparent;
  }
  .score .srow .lanes {
    grid-column: 1/-1;
    grid-row: 2;
    margin: 0 12px 10px;
    background: #f4f4ef;
    border-radius: 4px;
  }
  .score .srow .bar {
    margin-top: -10px;
    height: 20px;
    font-size: 0;
  }
  .score .grid-hours i {
    background: #dadfd7;
  }
  .score .matrix-body:has(.now-guide) .srow .lanes:after {
    content: "";
    position: absolute;
    top: -2px;
    bottom: -2px;
    width: 2px;
    left: var(--cursor);
    background: #ed502e;
    pointer-events: none;
  }
  .score .score-group header > div:last-child {
    background: transparent;
  }
  .score .slim-time {
    display: block;
    font: 600 12px var(--mono);
    color: #bf411d;
  }
  .score .legend .flex {
    flex-wrap: wrap;
    row-gap: 6px;
  }
  .score .legend .flex span {
    flex-shrink: 0;
  }
  .score .legend {
    gap: 9px;
  }
  .paper-tools .range {
    padding: 3px;
  }
  .score .score-group .group-name {
    font-size: 16px;
  }
  .score .score-group header .score-label {
    padding-block: 8px;
  }
}
@container timers (max-width:360px) {
  .score .paper-tools .tools {
    grid-template-columns: 1fr;
  }
  .score .paper-tools select {
    width: 100%;
    max-width: none;
  }
  .score .titlebar .eyebrow {
    max-width: 134px;
  }
  .score .top {
    gap: 5px;
  }
  .score .titlebar .primary {
    padding-inline: 9px;
  }
}
@container timers (min-width:621px) and (max-width:960px) {
  .legend .flex {
    flex-wrap: wrap;
  }
}
@container timers (min-width:621px) and (max-width:850px) {
  .score .legend .sunpair {
    flex-wrap: nowrap;
  }
}
#editor .row2 select {
  min-width: 0;
}
.isle .go,
.isle-name,
.isle-count {
  pointer-events: none;
}

:host {
  display: block;
  min-width: 0;
  container: timers / inline-size;
}
.app {
  min-height: 100%;
  --mint: var(--accent);
  --amber: var(--sun);
  min-width: 0;
}
.app .page {
  padding-bottom: 30px;
}
.app .page > .top {
  min-height: 78px;
  border-bottom: 1px solid var(--line);
  padding: 11px 0;
  gap: 14px;
  flex-wrap: wrap;
  background: transparent;
}
.identity {
  gap: 8px;
}
.menu {
  display: none;
}
:host([panel]) .menu {
  display: inline-flex;
}
.app .brand {
  gap: 8px;
  font-size: 21px;
}
.app .brand .i {
  width: 33px;
  height: 33px;
}
.app .top .tools {
  gap: 13px;
  font-size: 13px;
}
.connection {
  display: inline-flex;
  gap: 7px;
  align-items: center;
  color: var(--muted);
}
.connection .dot {
  background: var(--on);
}
#language {
  width: auto;
  padding: 7px 10px;
  font-size: 14px;
}
#title {
  font-size: clamp(35px, 4.2cqw, 60px);
  overflow-wrap: anywhere;
}
.app .titlebar {
  margin: 29px 0 23px;
  align-items: center;
  gap: 14px;
}
.app .titlebar .eyebrow {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 0 8px;
  letter-spacing: 0.025em;
  font-size: 13px;
  text-transform: none;
  color: var(--muted);
}
.titlebar .eyebrow .i {
  width: 16px;
  height: 16px;
}
.hero-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.app #new,
.app #edit-mode {
  min-height: 45px;
  padding: 0 15px;
  font-size: 14px;
  position: static;
}
.app .toolbar {
  margin: 17px 0;
  gap: 12px;
}
.toolbar .tab span {
  opacity: 0.68;
  font-size: 12px;
}
.app .toolbar .tools {
  min-width: 0;
  gap: 10px;
}
.app .toolbar select {
  width: auto;
  max-width: 185px;
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.app .toolbar .search {
  width: 257px;
}
.app .search input {
  color: inherit;
}
.app .edit-note {
  font-size: 14px;
  color: var(--sun);
  margin-bottom: 15px;
}
.app .row-edit {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 9px;
  grid-column: 1/-1;
  border-top: 1px solid var(--line);
  padding: 9px 14px;
}
.app .row-edit .secondary {
  min-height: 36px;
  font-size: 13px;
  padding: 0 10px;
}
.row-edit small {
  margin-right: auto;
}
.app .row-edit .i {
  width: 15px;
}
.group-head {
  font-family: var(--sans);
  min-width: 0;
  line-height: 1;
}
.score-group .group-head {
  display: flex;
}
.score-group .targets {
  font: 500 12px/1.35 var(--sans);
  letter-spacing: 0;
}
.entity-state.live {
  color: var(--on);
}
.entity-state.missing {
  color: var(--sun);
}
.entity-state {
  overflow-wrap: anywhere;
}
.app .score-label .name {
  display: block;
  width: 100%;
}
.score-label .time {
  font-size: 12px;
}
.score-label .day {
  font: 500 12px var(--sans);
}
.score-label .when {
  white-space: normal;
  display: inline;
}
.score .paper-tools {
  margin: 0 0 15px;
}
.score .sctl .square {
  padding: 0;
}
.score .srow .bar {
  display: flex;
  align-items: center;
  justify-content: center;
}
.no-time {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 12px;
  color: var(--muted);
}
.stats {
  color: var(--accent);
  display: flex;
  gap: 10px;
  align-items: center;
  margin-top: 18px;
}
.stats:empty {
  display: none;
}
.solar-hint {
  margin-top: 13px;
}
.stats span,
.focus-card b,
.focus-card small {
  overflow-wrap: anywhere;
}
.app .foot {
  font-size: 13px;
  margin-top: 23px;
}
.app .orbit-layout {
  margin-top: 14px;
}
.app .orbit-left {
  position: sticky;
  top: 15px;
}
.orbit-right h2 {
  font-size: 23px;
}
.orbit-right .og .group-head h2 {
  display: flex;
}
.dial > svg {
  display: block;
}
.orb .orbit-row .pick {
  background: none;
}
.app .orb .top .tools {
  gap: 11px;
}
.orbit-row .pick .when {
  white-space: normal;
}
.orbit-row .pick .o-hours {
  min-width: 0;
}
.focus-card .name-block b {
  font-size: 19px;
}
.focus-time,
.fc-bottom {
  flex-wrap: wrap;
}
.app .compact .row-edit {
  grid-column: 1/-1;
}
.isle .abstract {
  background:
    radial-gradient(circle at 54% 60%, #ffffff65 0 23%, transparent 23.3%),
    linear-gradient(164deg, transparent 58%, #0001 58.2%);
  display: grid;
  place-items: center;
}
.abstract svg.i {
  width: 69px;
  height: 69px;
  stroke-width: 1.35;
}
.isle-plan .row-edit {
  padding: 9px 0;
  margin-top: 10px;
}
.islands .titlebar .eyebrow {
  font-family: var(--sans);
}
.app .iptime .solar {
  white-space: normal;
}
.app .group-name {
  overflow-wrap: anywhere;
}
.isle-board.compact .iptop {
  min-width: 0;
}
.view-control {
  display: flex;
  justify-content: center;
}
.switcher {
  display: flex;
  gap: 3px;
  background: color-mix(in srgb, var(--ink) 6%, var(--bg));
  border-radius: calc(var(--btn) + 4px);
  padding: 4px;
  align-items: center;
}
.switcher button,
.view-open,
.view-menu {
  color: var(--muted);
  padding: 0 14px;
  min-height: 39px;
  font-size: 14px;
  font-weight: 650;
  gap: 8px;
  white-space: nowrap;
  border-radius: var(--btn);
  display: inline-flex;
  align-items: center;
}
.view-control .i {
  width: 18px;
  height: 18px;
}
.switcher button[aria-pressed="true"],
.view-open,
.view-menu {
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 2px 6px #0001;
}
.switcher button[aria-pressed="true"] .i,
.view-menu > .i,
.view-open .i {
  color: var(--accent);
}
.switcher button:hover {
  background: var(--hover);
}
.view-menu,
.view-open {
  border: 1px solid var(--line);
}
.view-menu {
  padding: 0 0 0 12px;
}
.view-menu select {
  background-color: transparent;
  border: 0;
  width: auto;
  padding-left: 1px;
  cursor: pointer;
}
.view-open span {
  font-size: 19px;
  margin-left: 6px;
  line-height: 1;
  transform: translateY(-3px);
}
.app[data-switcher="dock"] .page {
  padding-bottom: 115px;
}
.switcher.dock {
  position: fixed;
  bottom: 22px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 10;
  box-shadow: 0 11px 42px #1114;
  border: 1px solid var(--line);
  border-radius: 38px;
  padding: 6px;
  background: var(--surface);
}
.switcher.dock button {
  border-radius: 38px;
  min-height: 49px;
  min-width: 124px;
  font-size: 14px;
  padding: 0 19px;
}
.switcher.dock button[aria-pressed="true"] {
  background: var(--accent);
  color: var(--against);
}
.switcher.dock button[aria-pressed="true"] .i {
  color: inherit;
}
.app[data-switcher="dock"] .toast {
  bottom: 105px;
}
dialog.view-gallery {
  width: min(690px, 94vw);
  padding: 23px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 20px;
  box-shadow: 0 14px 80px #0004;
}
.view-gallery > div {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 22px;
}
.view-gallery button[data-view] {
  display: grid;
  grid-template-columns: 22px 1fr;
  gap: 10px;
  border: 1px solid var(--line);
  border-radius: 13px;
  text-align: left;
  align-items: start;
  justify-items: start;
  background: var(--bg);
  color: var(--ink);
  padding: 11px;
  font-size: 16px;
  font-weight: 700;
}
.view-gallery button[aria-pressed="true"] {
  outline: 2px solid var(--accent);
  background: var(--soft);
}
.view-gallery .square {
  font-size: 24px;
}
.view-gallery small {
  margin-top: 5px;
}
.mini {
  position: relative;
  display: block;
  grid-column: 1/-1;
  width: 100%;
  height: 100px;
  border-radius: 8px;
  background: #fcfcf6;
  overflow: hidden;
}
.mini i {
  position: absolute;
  display: block;
}
.m0 {
  background: repeating-linear-gradient(90deg, #f9f8f2 0 16%, #ced7d0 16% 16.7%);
}
.m0 i {
  left: 10%;
  width: 35%;
  height: 14px;
  top: 20px;
  border-radius: 3px;
  background: #62c5af;
}
.m0 i:nth-child(2) {
  left: 54%;
  width: 27%;
  top: 43px;
  background: #a49ce4;
}
.m0 i:last-child {
  left: 24%;
  width: 54%;
  top: 66px;
  background: #edb75b;
}
.m1 {
  background: #1b192a;
  display: grid;
  place-items: center;
}
.m1 i {
  width: 77px;
  height: 77px;
  border: 4px solid #ba97ff;
  border-right-color: transparent;
  border-radius: 50%;
  transform: rotate(-35deg);
}
.m1 i:nth-child(2) {
  width: 56px;
  height: 56px;
  border-color: #76d8bf transparent transparent;
  transform: rotate(120deg);
}
.m1 i:last-child {
  width: 35px;
  height: 35px;
  border-color: #fca777 transparent transparent;
}
.m2 {
  background: #fcf7ed;
  display: flex;
  gap: 6px;
  align-items: center;
  padding: 9px;
}
.m2 i {
  position: relative;
  flex: 1;
  background: linear-gradient(155deg, #ace0cd 60%, #649d82 61%);
  border-radius: 10px;
  height: 72%;
}
.m2 i:nth-child(2) {
  background: linear-gradient(150deg, #d7c8ec 60%, #a590bb 61%);
}
.m2 i:last-child {
  background: linear-gradient(145deg, #f7d280 60%, #abb36b 61%);
}
@container timers (max-width:1030px) {
  .app .connection {
    display: none;
  }
  .app .page > .top {
    gap: 10px;
  }
  .app .top .brand {
    font-size: 19px;
  }
  .switcher button {
    padding-inline: 10px;
  }
  .app .toolbar > .tools {
    flex: 1;
    justify-content: flex-end;
  }
  .app .toolbar .search {
    min-width: 180px;
    flex: 1;
    max-width: 265px;
  }
  .app .toolbar {
    flex-wrap: wrap;
  }
  .app .toolbar .tabs {
    flex-wrap: wrap;
  }
}
@container timers (max-width:870px) {
  .app .orbit-left {
    position: relative;
    top: auto;
  }
  .app .orbit-layout {
    display: block;
  }
  .app .view-control:has(.switcher.tabs) {
    order: 3;
    flex: 0 0 100%;
  }
  .app .view-control .switcher.tabs {
    width: 100%;
    flex-wrap: nowrap;
    justify-content: space-between;
  }
  .switcher.tabs button {
    flex: 1;
  }
  .app .titlebar {
    margin: 23px 0;
  }
  .hero-actions {
    gap: 7px;
  }
  .app #edit-mode span {
    display: none;
  }
  .app #edit-mode {
    padding: 0;
    width: 42px;
  }
  .app .toolbar > .tools {
    width: 100%;
    flex: auto;
  }
  .app .toolbar .search {
    max-width: none;
  }
  .app .score .toolbar #group-select {
    max-width: 42%;
  }
}
@container timers (max-width:620px) {
  .app .page {
    padding-inline: 14px;
  }
  .app .page > .top {
    gap: 10px;
    min-height: 65px;
  }
  .app .top .brand {
    font-size: 18px;
  }
  .app .top .brand .i {
    width: 28px;
    height: 28px;
  }
  .app .identity {
    gap: 3px;
  }
  .app .menu {
    width: 29px;
  }
  .app .titlebar {
    gap: 9px;
    align-items: center;
    flex-wrap: wrap;
    margin: 18px 0 12px;
  }
  .app .titlebar .eyebrow {
    font-size: 12px;
  }
  .app #title {
    font-size: 29px;
    line-height: 1.17;
  }
  .app .hero-actions {
    flex-wrap: wrap;
  }
  .app #edit-mode,
  .app #new {
    min-height: 40px;
    font-size: 13px;
  }
  .app #new {
    padding: 0 12px;
  }
  .app .toolbar {
    margin: 14px 0;
    gap: 10px;
  }
  .app .toolbar .tabs {
    width: 100%;
    justify-content: space-between;
    gap: 2px;
  }
  .app .toolbar .tab {
    font-size: 13px;
    padding: 0 7px;
  }
  .app .toolbar .tab span {
    display: none;
  }
  .app .toolbar .tools {
    gap: 8px;
  }
  .app .toolbar .search {
    min-width: 0;
  }
  .app .toolbar input,
  .app .toolbar select {
    font-size: 13px;
  }
  .app .top .tools {
    gap: 7px;
  }
  .app .top .demo {
    display: none;
  }
  .app .view-control:has(.view-open, .view-menu) {
    order: 3;
    flex-basis: 100%;
  }
  .view-menu,
  .view-open {
    width: 100%;
    justify-content: space-between;
  }
  .view-menu select {
    flex: 1;
  }
  .switcher.tabs button {
    min-height: 42px;
    font-size: 13px;
    gap: 5px;
    padding: 0 5px;
  }
  .switcher .i {
    width: 16px;
    height: 16px;
  }
  .switcher.dock {
    max-width: 95vw;
    bottom: 12px;
  }
  .switcher.dock button {
    min-width: 0;
    flex-direction: column;
    gap: 5px;
    font-size: 12px;
    padding: 6px 14px;
  }
  .view-gallery > div {
    grid-template-columns: 1fr;
  }
  .view-gallery button[data-view] {
    display: flex;
    align-items: center;
    justify-content: flex-start;
  }
  .mini {
    width: 88px;
    height: 65px;
    flex-shrink: 0;
  }
  .m1 i {
    scale: 0.72;
  }
  .m0 i {
    margin-top: -11px;
    height: 9px;
  }
  .view-gallery button[data-view] > .i {
    display: none;
  }
  .view-gallery h2 {
    font-size: 20px;
  }
  dialog.view-gallery {
    padding: 16px;
  }
  .app .score .srow .lanes {
    grid-row: 2;
  }
  .app .score .row-edit {
    grid-row: 3;
  }
  .score-label .day,
  .score-label .targets,
  .score .score-label .time {
    font-size: 12px;
  }
  .app .isle-board .iptime {
    gap: 5px;
  }
  .app .isle-plan {
    padding: 16px;
  }
  .app .orbit-row .o-hours {
    flex-wrap: wrap;
  }
  .app .orbit-row .pick b {
    font-size: 15px;
  }
  .app .orbit-row .pick small {
    display: block;
    font-size: 12px;
  }
  .app .orbit-row .pick {
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .app .orbit-row .o-hours {
    grid-column: 1;
  }
  .app .orbit-row .pick > .i {
    display: none;
  }
  .app .fc-bottom {
    gap: 8px;
  }
  .app .focus-time {
    font-size: 21px;
  }
  .app .fc-bottom .control {
    gap: 9px;
  }
  .app .dial {
    max-width: 365px;
  }
  .app .isle .go {
    display: grid;
  }
  .app .isle-title {
    margin-top: 23px;
  }
  .app .isle-title .flex {
    max-width: 80%;
  }
}
@container timers (max-width:385px) {
  .app .switcher.tabs .i {
    display: none;
  }
  .switcher.dock button {
    padding-inline: 10px;
  }
  .app .toolbar .tab {
    font-size: 12px;
    padding: 0 5px;
  }
  .app .top .brand {
    font-size: 16px;
  }
  .app #language {
    min-width: 54px;
    padding-inline: 7px;
  }
  .app .score .toolbar .tools {
    flex-wrap: wrap;
  }
  .app .score .toolbar #group-select {
    max-width: 100%;
    width: 100%;
  }
  .app .score .toolbar .search {
    min-width: 100%;
  }
  .app .brand .i {
    display: none;
  }
  .app #title {
    font-size: 26px;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .app .page {
    animation: appear 0.24s ease-out;
  }
  @keyframes appear {
    from {
      opacity: 0.72;
    }
    to {
      opacity: 1;
    }
  }
}

.error {
  color: #ffb3a9;
  background: #402e31;
  border: 1px solid #785052;
  padding: 12px 16px;
  margin-bottom: 15px;
  line-height: 1.6;
  border-radius: 6px;
}
.error:empty {
  display: none;
}
.toast {
  position: fixed;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  background: #d7f9ee;
  color: #12382b;
  padding: 12px 20px;
  border-radius: 6px;
  z-index: 12;
  box-shadow: 0 8px 36px #0007;
  max-width: 85vw;
}
.toast:empty {
  display: none;
}
dialog {
  border: 1px solid #4d666e;
  border-radius: 2px 16px 2px 2px;
  background: #14242c;
  color: #edf3f4;
  padding: 0;
  width: min(800px, calc(100vw - 24px));
  max-height: calc(100dvh - 40px);
  box-shadow: 0 24px 90px #0008;
}
dialog::backdrop {
  background: #051016b8;
  backdrop-filter: blur(5px);
}
.dialog-head {
  padding: 24px 28px 18px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 1px solid var(--line);
}
.dialog-head h2 {
  font-size: 23px;
  letter-spacing: -0.6px;
  margin: 0;
}
.dialog-head .eyebrow {
  margin-bottom: 5px;
}
.form-body {
  padding: 22px 28px;
  max-height: 65dvh;
  overflow: auto;
}
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 18px;
}
.span2 {
  grid-column: 1/-1;
}
.section-label {
  font-size: 12px;
  letter-spacing: 1.8px;
  color: var(--mint);
  text-transform: uppercase;
  margin: 23px 0 12px;
}
.day-picker {
  display: flex;
  gap: 7px;
  flex-wrap: wrap;
  margin-top: 10px;
}
.day-picker button {
  padding: 8px 12px;
  background: transparent;
}
.day-picker button[aria-pressed="true"] {
  border-color: var(--mint);
  background: #264840;
  color: var(--mint);
}
.presets {
  display: flex;
  gap: 8px;
}
.presets button {
  font-size: 13px;
  min-height: 30px;
  padding: 5px 9px;
}
.timebox {
  background: #1b3038;
  padding: 17px;
  border: 1px solid var(--line);
}
.timebox strong {
  display: block;
  font-size: 12px;
  letter-spacing: 1.3px;
  margin-bottom: 13px;
  color: var(--mint);
}
.timebox.off strong {
  color: var(--amber);
}
.timebox .inputs {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 10px;
}
.timebox select {
  width: 100%;
}
.timebox input {
  width: 150px;
}
.hint {
  font-size: 13px;
  color: var(--muted);
  line-height: 1.6;
  margin-top: 10px;
}
.target-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 16px;
}
.target-summary strong {
  font-size: 15px;
  color: var(--mint);
  padding: 7px 10px;
  border: 1px solid #427c6d;
  background: #203d36;
}
.target-summary > span {
  color: var(--muted);
  font-size: 12px;
}
.target-list {
  max-height: 280px;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-color: #49646c #101f26;
  border: 1px solid #40565f;
  margin-top: 12px;
  overflow-anchor: none;
}
.target-group {
  padding: 9px 13px;
  color: var(--muted);
  background: #1c3039;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.4px;
}
.target-option {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 12px;
  padding: 11px 13px;
  border-bottom: 1px solid #283b43;
  cursor: pointer;
}
.target-option:hover {
  background: #203841;
}
.target-option.selected {
  background: #1d3734;
}
.target-option.selected:hover {
  background: #28463e;
}
.target-option:focus-within {
  outline: 2px solid var(--mint);
  outline-offset: -2px;
}
.target-option input {
  flex: none;
  width: 19px;
  height: 19px;
}
.target-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-wrap: anywhere;
}
.target-text strong {
  font-size: 14px;
  font-weight: 600;
  color: #edf3f4;
}
.target-text small {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.4;
}
.target-selected {
  color: var(--mint);
  font-size: 12px;
}
.target-empty {
  padding: 12px;
  font-size: 13px;
}
.action-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 20px;
  margin: 12px 0;
}
.action-picker label,
.condition-option {
  flex-direction: row;
  align-items: center;
  gap: 8px;
}
.plan-conditions {
  border: 1px solid var(--line);
  padding: 12px;
  margin-top: 16px;
}
.plan-conditions strong {
  display: block;
  margin-bottom: 8px;
  color: var(--mint);
}
.params {
  border: 1px solid var(--line);
  padding: 13px;
  margin-top: 12px;
}
.params-title {
  font-size: 14px;
  margin-bottom: 10px;
}
.params .form-grid {
  gap: 12px;
}
.params summary {
  font-size: 13px;
  color: var(--muted);
  cursor: pointer;
  margin: 12px 0;
}
.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 16px 28px;
  border-top: 1px solid var(--line);
  background: #192b33;
}
.form-actions small {
  margin-right: auto;
  align-self: center;
  color: var(--muted);
  font-size: 10px;
}
.form-error {
  color: #ffb3a9;
  font-size: 12px;
  margin: 12px 0 0;
}
.form-error:empty {
  display: none;
}
[hidden] {
  display: none !important;
}

select {
  cursor: pointer;
}
select:hover {
  border-color: #6ca698;
}
select option {
  background: #172b33;
  color: #edf3f4;
}
select option:disabled {
  color: #80979f;
}
@supports (appearance: base-select) {
  select,
  select::picker(select) {
    appearance: base-select;
  }
  select {
    display: flex;
    align-items: center;
    gap: 12px;
    border-radius: 2px 9px 2px 2px;
  }
  select:open {
    border-color: var(--mint);
    background: #203730;
  }
  select::picker-icon {
    color: var(--mint);
    margin-left: auto;
    transition: rotate 0.15s;
  }
  select:open::picker-icon {
    rotate: 180deg;
  }
  select::picker(select) {
    background: #172b33;
    color: #edf3f4;
    border: 1px solid #52786f;
    border-radius: 2px 10px 2px 2px;
    padding: 5px;
    margin-block: 5px;
    box-shadow: 0 14px 35px #0008;
    font: inherit;
  }
  select option {
    padding: 11px 12px;
    min-height: 42px;
    gap: 12px;
    border-radius: 3px;
  }
  select option:hover,
  select option:focus {
    background: #2c4747;
    outline: none;
  }
  select option:checked {
    color: var(--mint);
    background: #24443b;
  }
  select option::checkmark {
    color: var(--mint);
  }
}
.group-picker {
  margin-top: 18px;
}
.virtual-helper {
  padding: 15px;
  margin: 0 0 18px;
  border: 1px solid #47766d;
  background: #142c2b;
}
.virtual-helper summary {
  color: var(--mint);
  font-weight: 600;
  cursor: pointer;
}
.virtual-helper .hint {
  margin: 12px 0;
}
.helper-create {
  display: flex;
  gap: 12px;
  align-items: end;
  flex-wrap: wrap;
}
.helper-create label {
  flex: 1;
  min-width: 200px;
}
.helper-result {
  color: var(--mint);
  font-size: 13px;
  overflow-wrap: anywhere;
  margin-top: 10px;
}
@media (max-width: 760px) {
  .form-body {
    padding: 18px;
  }
  .dialog-head {
    padding: 18px;
  }
  .form-grid {
    grid-template-columns: 1fr;
  }
  .span2 {
    grid-column: 1;
  }
  .form-actions {
    padding: 15px;
  }
  .form-actions small {
    display: none;
  }
  .target-selected {
    display: none;
  }
  .target-summary {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .timebox .inputs input {
    width: 100%;
  }
}
#editor {
  --mint: var(--accent);
  --amber: var(--sun);
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  font-size: 15px;
}
#editor label {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
}
#editor .condition-option,
#editor .target-option,
#editor .action-picker label {
  flex-direction: row;
}
#editor label,
#editor .target-text strong {
  color: inherit;
}
#editor button {
  border: 1px solid var(--line);
  background: var(--surface);
  min-height: 39px;
  border-radius: var(--btn);
  padding: 7px 12px;
  font-size: 14px;
}
#editor button:hover {
  background: var(--hover);
}
#editor .danger,
.danger.secondary {
  color: var(--bad);
}
#editor .form-actions .primary,
#editor [data-day][aria-pressed="true"] {
  color: var(--against);
  background: var(--accent);
}
#editor small,
#editor p {
  color: var(--muted);
}
#editor input,
#editor select,
#editor textarea,
#editor .timebox,
#editor .form-actions,
#editor .target-group,
#editor .virtual-helper,
#editor .target-summary strong {
  border-color: var(--line);
  background: var(--bg);
}
#editor .timebox,
#editor .virtual-helper {
  border-radius: var(--btn);
}
#editor .target-list,
#editor .target-option {
  border-color: var(--line);
}
#editor .target-option.selected {
  background: var(--soft);
}
#editor .target-option:hover {
  background: var(--hover);
}
#editor .form-error {
  color: var(--bad);
  font-size: 14px;
}
.form-actions {
  flex-wrap: wrap;
}
#editor .presets {
  flex-wrap: wrap;
  gap: 6px;
}
#editor .form-body {
  max-height: min(65dvh, calc(100dvh - 200px));
}
#editor .params-title {
  overflow-wrap: anywhere;
}
#editor .dialog-head .icon {
  min-width: 40px;
  padding: 8px;
}
#editor .timebox strong,
#editor .section-label {
  font-size: 13px;
}
#editor .helper-create .primary {
  background: var(--accent);
}
#editor .form-actions small {
  max-width: 35%;
  font-size: 12px;
}
select option,
select:open,
select::picker(select) {
  background: var(--surface);
  color: var(--ink);
  border-color: var(--line);
}
select option:checked,
select option:hover,
select option:focus {
  background: var(--soft);
  color: var(--accent);
}
select:open::picker-icon,
select::picker-icon {
  color: var(--accent);
}
select option:disabled {
  color: var(--muted);
}
.app .view-menu select {
  width: auto;
}
.app .toolbar .tab.active {
  background: var(--soft);
}
.app .switcher.tabs {
  flex-wrap: nowrap;
}
.app .page .view-gallery .square {
  color: var(--ink);
}
.app .top .view-control .view-menu select {
  max-width: 100%;
}
.app .toolbar .tab:focus-visible,
.app .switcher button:focus-visible {
  outline-offset: 1px;
}
.focus-card .name-block {
  overflow-wrap: anywhere;
}
.app .iptime small {
  display: block;
}
.app .iptime .time {
  font-variant-numeric: tabular-nums;
}
.app .srow:has(.row-edit) {
  grid-template-rows: auto auto;
}
.app .view-control .view-menu {
  flex-direction: row;
}
.app .top .switcher.dock {
  flex-wrap: nowrap;
}
.app .row .when.solar {
  white-space: normal;
}
.app .score-label .name-block {
  min-width: 0;
}
.app .srow .name {
  display: block;
  width: 100%;
}
.app .name-block small {
  overflow-wrap: anywhere;
}
.app .device-title {
  overflow-wrap: anywhere;
}
.app .hero-actions .secondary svg {
  flex-shrink: 0;
}
.app .score .srow .bar {
  max-width: 100%;
}
@supports (appearance: base-select) {
  .app select {background-image:none;padding-right:10px}
}
.app .top .view-control .switcher button {min-width:0}
.app .top .view-control .switcher.dock button {min-width:98px}
@container timers (max-width:385px) { .app .top .view-control .switcher.dock button {min-width:0} }
#layout-pref {display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-weight:650;color:var(--ink);margin:14px 0}
#switcher-style {width:auto;max-width:100%;font-weight:500}
.app .page .hero-actions {flex-shrink:0}
.app .page .titlebar>div:first-child {min-width:0}
.app .page .titlebar .eyebrow {max-width:none}
.app .switcher.dock {bottom:calc(16px + env(safe-area-inset-bottom))}
@container timers (max-width:480px) {
  .app .page .titlebar {align-items:center}
  .app .page .titlebar .eyebrow {font-size:12px;letter-spacing:0}
  .app .page .titlebar #title {font-size:clamp(23px,6.6cqw,30px)}
  .app #edit-mode {width:36px}
  .app #new {padding:0 10px;gap:5px}
  .app .page .hero-actions {gap:6px}
}
`;
