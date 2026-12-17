export default `
/* Device activity and schedule enablement are independent. */
.order-tools-top {display:flex;gap:9px;align-items:center}
.app #organize {padding:0 14px;min-height:42px}
.app #timeline-style {border-color:var(--line);font-size:14px}
.app .score .srow {min-height:53px;align-items:stretch}
.app .srow .score-label {gap:12px;padding:8px 14px}
.app .srow .name {text-align:left;font-size:16px;line-height:1.26;letter-spacing:-.02em;color:var(--ink)}
.app .srow .score-label, .app .srow .sctl {background:transparent}
.app .srow .device-signal {position:relative;display:flex;align-items:center;gap:6px;flex-shrink:0;height:34px;width:34px;border-radius:9px;background:var(--hover);color:var(--muted);border:1px solid var(--line);font:700 12px var(--sans)}
.app .device-signal .i {color:inherit;width:20px;height:20px}
.device-signal span {display:none}
.app .srow .device-signal.lit {background:#0b7560;color:white;border-color:transparent}
.device-signal.idle:after {content:"";position:absolute;top:50%;left:5px;width:22px;border-top:2px solid currentColor;transform:rotate(-45deg);box-shadow:0 1px var(--surface)}
.app .srow .device-signal.mixed {background:linear-gradient(90deg,#0b7560 50%,#54736c 50%);color:white}
.app .srow .device-signal.lost {color:var(--warn);border:1px dashed currentColor}
.device-signal.lost .i {display:none}
.device-signal.lost span {display:block;font-size:16px}
.device-info {width:min(360px,calc(100vw - 24px));padding:20px;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:16px;box-shadow:0 20px 70px #0004}
.device-info::backdrop {background:#060d1840}
.device-info strong {font-size:19px;overflow-wrap:anywhere}
.device-info .info-time {margin:14px 0 4px;font-weight:650;font-size:17px}
.device-info .day {font-size:15px}
.device-info .device-states {border-top:1px solid var(--line);margin-top:16px;padding-top:12px;overflow-wrap:anywhere}
.device-states .live {color:var(--on)}
.device-states .missing {color:var(--warn)}
.score .cat-pic,.order-emblem {display:inline-grid;place-items:center;flex:none;width:30px;height:30px;border-radius:50%;color:color-mix(in srgb,var(--tone),var(--ink) 45%);background:color-mix(in srgb,var(--tone) 17%,transparent)}
.score .cat-pic .i {color:inherit}
.app .score .score-group header .score-label {padding:6px 14px}
.score .score-group .group-name small,.order-head>b {margin:0;border-radius:20px;background:color-mix(in srgb,var(--tone) 16%,transparent);font:650 12px var(--sans);padding:3px 8px;color:inherit}
.app .score .lane-time {position:absolute;top:50%;left:clamp(54px,var(--label),100% - 54px);transform:translate(-50%,-50%);font:600 12px/1.5 var(--mono);color:var(--ink);pointer-events:none;white-space:nowrap;z-index:3;letter-spacing:-.04em;text-shadow:0 1px 3px var(--surface),0 -1px 3px var(--surface)}
.app .lane-time.inside {color:#143031;text-shadow:none}
.app .srow.off .lane-time {color:var(--muted)}
.app .score .srow .lanes {container:lane/inline-size;min-width:0}
.app .score .srow .bar {height:28px;margin-top:-14px}
.app .score .srow .bar.current-period {outline:1.5px solid var(--ink);outline-offset:2px}
.app .score .matrix {min-width:0}
.app .score .srow.off .bar {background:transparent;border:1px dashed var(--muted);box-shadow:none}
.app .score .srow.off .name {color:var(--muted)}
.app .score-group header .group-name {overflow-wrap:anywhere;white-space:normal;text-align:left}
.app .score .group-head,.app .score .group-name>span {min-width:0}
.app .score .srow .name-block {flex:1}
.app .score .device-signal:focus-visible {outline-offset:2px}
.app .score .srow:has(.device-signal:hover) .device-signal {box-shadow:0 0 0 3px var(--soft)}
.app .score .lane-time:has(+.bar) {left:clamp(43px,var(--mid),100% - 43px)}
.app .score .lane-time:has(+.bar)~.lane-time {left:clamp(43px,var(--mid),100% - 43px)}
.app[data-v="1"][data-style=night] {
  color-scheme:dark;--bg:#090d13;--surface:#121821;--ink:#eef3fd;--muted:#a0afc6;--line:#283343;
  --accent:#a9cfff;--against:#0c243e;--sun:#ffbf7e;--warn:#ffd38b;--on:#64e2b4;--bad:#ff9999;
  --c0:#9bc4ff;--c1:#68dcbb;--c2:#c6a9ff;--c3:#ffc18c;--c4:#f79eb8;--r:16px;--btn:10px;
  --sans:"DM Sans Variable","Segoe UI",sans-serif;
}
[data-style=night] .score .brand svg {background:#1d3049;color:var(--accent);border-radius:10px}
[data-style=night] .score .top .tag {background:var(--surface);color:var(--muted)}
[data-style=night] .score .primary {background:var(--accent);color:var(--against)}
[data-style=night] .score .primary svg {color:inherit}
[data-style=night] .score .tracks {border:none;background:none;box-shadow:none;border-radius:0}
[data-style=night] .score .col-head {background:none;border:0;min-height:38px}
[data-style=night] .score .times,[data-style=night] .score .eyebrow {color:var(--muted)}
[data-style=night] .score .score-group {background:var(--surface);margin-bottom:15px;border-radius:18px;padding:0 0 9px;box-shadow:inset 0 0 0 1px var(--line)}
[data-style=night] .score .score-group header {background:transparent;min-height:54px}
[data-style=night] .score .score-group .group-name {font:680 18px var(--sans);color:var(--tone)}
[data-style=night] .score .score-group header .score-label {padding-left:17px;border:0;background:transparent}
[data-style=night] .score .cat-pic {color:var(--tone);height:34px;width:34px}
[data-style=night] .score .srow {position:relative;min-height:60px;margin-top:5px;border:0}
[data-style=night] .score .srow:before {content:"";position:absolute;inset:0 9px;background:#1a222e;border:1px solid #293445;border-radius:12px;pointer-events:none}
[data-style=night] .score .srow:hover {background:none}
[data-style=night] .score .srow:hover:before {background:#202b39;border-color:#485b72}
[data-style=night] .score .srow>div {position:relative;border:0}
[data-style=night] .score .srow .score-label {padding-left:20px}
[data-style=night] .score .srow .device-signal {width:64px;gap:4px;font-size:12px;background:#293344;color:#c3cee0;border:0}
[data-style=night] .score .srow .device-signal.lit {color:#76f6c4;background:#153e37}
[data-style=night] .score .srow .device-signal.mixed {background:#58452e;color:#ffe9b0}
[data-style=night] .score .srow .device-signal.lost {color:var(--warn);background:#493626}
[data-style=night] .score .srow .device-signal span {display:block}
[data-style=night] .score .device-signal.idle:after {width:17px;left:8px;box-shadow:0 2px #293344}
[data-style=night] .score .device-signal .i {width:17px}
[data-style=night] .score .grid-hours i {background:#2b3646}
[data-style=night] .score header .grid-hours {opacity:.55}
[data-style=night] .score .srow .bar {border:1px solid var(--tone);background:color-mix(in srgb,var(--tone) 34%,#141c27);box-shadow:inset 4px 0 var(--tone);border-radius:6px}
[data-style=night] .score .srow .bar.current-period {background:var(--tone);outline:0}
[data-style=night] .score .srow .lane-time {color:var(--ink);text-shadow:0 1px 4px #10141c}
[data-style=night] .score .current-period+.lane-time.inside {color:#112231;text-shadow:none}
[data-style=night] .score .srow .bar.omitted {background:repeating-linear-gradient(130deg,#564534 0 4px,#2e2a29 4px 8px);border-color:#f0b879;box-shadow:none}
[data-style=night] .score .srow .bar.mutedbar {background:transparent;border:1px dashed var(--muted);box-shadow:none}
[data-style=night] .score .sctl .undo {background:#433423}
[data-style=night] .score .sctl .switch:not([aria-checked=true]) {background:#495568}
[data-style=night] .score .now-guide > div,[data-style=night] .score .now-guide span {background:#ff8269;color:#190d0a}
[data-style=night] .score .sctl {padding-right:7px}
[data-style=bands] .score {--bg:#f4f3ec;--surface:#fffcf6;--accent:#294a42;--against:#fff;--ink:#173631;--btn:18px;--display:Georgia,serif}
[data-style=bands] .score .tracks {border:none;background:none;box-shadow:none}
[data-style=bands] .score .col-head {background:none}
[data-style=bands] .score .score-group {border-radius:14px;overflow:hidden;margin-bottom:16px;border:1px solid var(--line)}
[data-style=bands] .score .score-group header {background:color-mix(in srgb,var(--tone) 25%,var(--surface))}
[data-style=bands] .score .srow {background:var(--surface);min-height:62px}
[data-style=bands] .score .srow:has(.lit) {background:#e5f5ec}
[data-style=bands] .score .device-signal {border-radius:50%}
[data-style=bands] .score .srow .bar {height:7px;border-radius:9px;margin-top:6px;border:0;background:color-mix(in srgb,var(--tone) 72%,#142421);box-shadow:none;overflow:visible}
[data-style=bands] .score .srow .bar:before,[data-style=bands] .score .srow .bar:after {content:"";position:absolute;top:-3px;left:-3px;width:9px;height:9px;border-radius:50%;background:var(--surface);border:2px solid color-mix(in srgb,var(--tone) 66%,black)}
[data-style=bands] .score .srow .bar:after {left:auto;right:-3px;background:color-mix(in srgb,var(--tone) 66%,black)}
[data-style=bands] .score .srow .bar.omitted {background:repeating-linear-gradient(90deg,#e29335 0 4px,transparent 4px 8px)}
[data-style=bands] .score .srow .lane-time {top:calc(50% - 10px);left:clamp(55px,var(--mid),100% - 55px);font-size:13px;font-weight:680}
[data-style=bands] .score .score-group .group-name {font:700 19px var(--display)}
@container timers (min-width:621px) and (max-width:970px) {
  .app .score .tracks {--l:205px;--rcol:98px}
  .app .score .times span:nth-child(even) {display:none}
  .app .score .sctl {gap:4px}
  .app .score .srow .score-label {gap:7px;padding-right:6px}
  .app .score .srow .name {font-size:14px}
}
@container timers (max-width:620px) {
  .app .score .col-head {background:var(--bg)}
  .app .score .srow {grid-template-rows:auto 40px}
  .app .score .srow .lanes {margin:1px 16px 10px}
  .app .score .srow .score-label {padding:9px 5px 8px 15px;gap:8px}
  .app .score .srow .bar {height:22px;margin-top:-11px}
  .app .score .srow .name {font-size:15px}
  [data-style=night] .score .srow .lanes {background:transparent}
  [data-style=night] .score .srow .device-signal {width:43px}
  [data-style=night] .score .srow .device-signal .i,[data-style=night] .score .srow .device-signal:after {display:none}
  [data-style=bands] .score .srow {grid-template-rows:auto 55px}
  [data-style=bands] .score .srow .bar {height:6px;margin-top:5px}
  .app .score .srow .sctl {justify-content:flex-end;padding-right:15px}
  .app .score .srow .sctl .square {min-width:29px}
  .app .score .srow .lanes:after {pointer-events:none}
}
@container lane (max-width:425px) {
  .app .score .srow .lane-time {font-size:11px}
}
/* Keep a single draft mounted while the user changes tabs. */
#editor:has(.simple-form) {width:min(550px,calc(100vw - 18px));max-width:100%;max-height:calc(100dvh - 26px);border-radius:18px}
#editor .simple-form,#editor .order-box {display:flex;flex-direction:column;max-height:calc(100dvh - 30px)}
#editor .dialog-head {padding:15px 20px;gap:12px}
#editor .dialog-head h2,#editor .editor-targets h3,#editor .timebox strong {display:flex;align-items:center;gap:9px}
#editor .dialog-head h2 .i {color:var(--accent);height:26px;width:26px}
#editor .dialog-head .icon {border:none;background:none;min-width:36px}
#editor .simple-form .form-body {display:block;padding:0;min-height:0;overflow:auto;max-height:none;overscroll-behavior:contain}
#editor .editor-schedule,#editor .editor-targets {padding:20px;min-width:0;overflow:auto;overscroll-behavior:contain}
#editor .editor-targets {border-left:1px solid var(--line);background:color-mix(in srgb,var(--surface) 44%,var(--bg))}
#editor .editor-targets h3 {font-size:18px;margin:0 0 12px;color:var(--accent)}
#editor .simple-form .form-grid {grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
#editor .simple-form label {font-size:14px;font-weight:600;gap:6px;min-width:0}
#editor .simple-form input:not([type=checkbox]),#editor .simple-form select {font-size:15px;min-height:41px;width:100%;min-width:0;padding:8px 11px;font-weight:500;max-width:100%;margin:0;border-radius:9px}
#editor .simple-form input:focus-visible,#editor .simple-form select:focus-visible {outline-width:2px;outline-offset:1px}
#editor .simple-form .phase-grid {margin:19px 0 14px}
#editor .simple-form .timebox {background:color-mix(in srgb,var(--phase) 7%,var(--surface));border-radius:14px;border:1px solid color-mix(in srgb,var(--phase) 30%,var(--line));padding:14px;min-width:0;--phase:var(--on)}
#editor .simple-form .timebox.off {--phase:var(--sun)}
#editor .simple-form .timebox strong {font:700 16px var(--sans);color:var(--phase);letter-spacing:0;margin:0 0 10px}
#editor .simple-form .timebox strong .i {width:17px}
#editor .simple-form .timebox input[type=time] {font:650 clamp(21px,2.25vw,30px) var(--display);letter-spacing:-.03em;padding:6px 9px;min-height:50px}
#editor .timebox input[type=time]::-webkit-calendar-picker-indicator {font-size:16px;cursor:pointer}
#editor .simple-form .timebox .inputs label {width:100%}
#editor .simple-form .timebox select {font-size:14px}
#editor .simple-form .repeat-panel {border:1px solid var(--line);padding:14px;border-radius:14px}
#editor .simple-form .repeat-mode label {display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:14px}
#editor .simple-form .repeat-mode label+label {margin-top:10px}
#editor .simple-form .repeat-mode select {justify-self:end;width:auto}
#editor .simple-form .day-picker {display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px;margin:10px 0 2px}
#editor .simple-form .day-picker button {padding:3px;min-width:0}
#editor .presets {margin-top:12px}
#editor .simple-form .presets button {min-height:32px;padding:5px 12px;font-size:13px;border-radius:18px}
#editor .zone-info {margin-top:14px;font-size:14px;color:var(--muted)}
#editor .zone-info summary {display:flex;align-items:center;gap:7px;cursor:pointer}
#editor .zone-info summary:after {content:"+"}
#editor .zone-info[open] summary:after {content:"−"}
#editor .simple-form .target-summary {margin:12px 0 8px;gap:4px;flex-wrap:wrap}
#editor .simple-form .target-summary strong {background:none;border:0;color:var(--on);padding:0;font-size:14px}
#editor .simple-form .target-list {max-height:clamp(148px,26dvh,292px);margin-top:8px;border-radius:12px;scrollbar-color:var(--line) transparent;background:var(--surface)}
#editor .simple-form .target-option {gap:11px;padding:10px 12px}
#editor .simple-form .target-option small {font-size:12px;overflow-wrap:anywhere}
#editor .simple-form .target-group,#editor .simple-form .target-selected {display:none}
#editor .simple-form .params {margin-top:12px;padding:12px;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
#editor .simple-form .params-title {margin:0 0 7px;font-size:15px;color:var(--ink)}
#editor .simple-form .action-picker {gap:12px;margin:0 0 10px;display:flex;flex-wrap:wrap}
#editor .simple-form .params input[data-level] {min-height:32px;padding:5px 9px}
#editor .simple-form details summary {font-size:14px;color:var(--accent)}
#editor .simple-form .params details {margin:10px 0 0}
#editor .simple-form .virtual-helper {margin:12px 0 0;padding:10px 13px;background:transparent}
#editor .simple-form .form-error {margin:0;padding:10px 18px;font-size:15px;flex:none}
#editor .simple-form .form-error:empty {display:none}
#editor .form-actions {padding:13px 20px;gap:10px}
#editor .simple-form .form-actions .primary {min-width:135px}
#editor .simple-form .target-text strong {font-size:15px}
#editor .simple-form .editor-targets .form-grid {grid-template-columns:1fr}
#editor .simple-form .editor-targets .params textarea {width:100%;max-width:100%;font-size:14px}
#editor .simple-form .params input[type=checkbox],#editor .target-option input[type=checkbox] {accent-color:var(--accent)}
#editor .simple-form .plan-conditions {background:var(--soft);border:1px solid var(--line);border-radius:12px;padding:12px}
#editor:has(.order-box) {width:min(835px,calc(100vw - 22px));border-radius:18px;max-height:calc(100dvh - 24px)}
#editor .order-box {background:var(--bg)}
.order-tools {display:flex;align-items:center;gap:10px;padding:12px 18px}
#editor .order-tools input {background:var(--surface);min-width:0;flex:1}
#editor .order-tools button {flex:none;color:var(--accent)}
.order-body {min-height:0;overflow:auto;overscroll-behavior:contain;padding:2px 18px 4px;scrollbar-color:var(--line) transparent}
.order-group {padding:4px 10px 10px;border:1px solid var(--line);border-radius:17px;margin-bottom:12px;background:var(--surface)}
.order-head,.order-row,.order-actions {display:flex;align-items:center;gap:7px}
.order-head {min-height:52px;color:color-mix(in srgb,var(--tone) 65%,var(--ink));font-size:18px}
.order-emblem {color:inherit}
.order-row {padding:7px 10px 7px 2px;background:color-mix(in srgb,var(--tone) 7%,var(--surface));border:1px solid var(--line);border-radius:12px;min-height:56px;margin-top:5px}
.order-row .order-emblem {color:color-mix(in srgb,var(--tone) 65%,var(--ink));border-radius:8px}
.order-row strong,.order-spacer {flex:1;min-width:0}
.order-head strong,.order-row strong {overflow-wrap:anywhere}
.order-number {font-size:13px;min-width:18px;text-align:center;color:var(--muted)}
#editor .order-btn {font-size:14px;border:0;width:31px;min-height:35px;background:none;color:var(--muted);padding:0;flex:none}
#editor .order-btn.remove {color:var(--bad)}
#editor .order-btn:hover {background:var(--soft);color:var(--accent)}
#editor .grip {touch-action:none;cursor:grab}
#editor .grip:active {cursor:grabbing}
.order-box .up svg {transform:rotate(180deg)}
#editor .order-actions select {width:156px;min-height:36px;font-size:14px;color:var(--accent);background:var(--soft);border-radius:24px;padding:5px 11px;text-overflow:ellipsis}
#editor .order-msg {font-size:14px;color:var(--accent);padding:6px 18px 10px}
.order-msg:empty {display:none}
.order-box .form-actions button:first-child {margin-right:auto}
.order-group .drop-empty {padding:14px;border:1px dashed var(--line);border-radius:12px;text-align:center;color:var(--muted)}
.order-group.dragging,.order-row.dragging {opacity:.55}
.drop-before {box-shadow:0 -3px var(--accent)}
.drop-after {box-shadow:0 3px var(--accent)}
  #editor .simple-form .editor-tabs {display:grid;grid-template-columns:1fr 1fr;gap:5px;margin:10px 12px 0;padding:4px;border-radius:12px;background:var(--bg)}
  #editor .editor-tabs button {padding:6px;border:0;background:none;color:var(--muted)}
  #editor .editor-tabs [aria-pressed=true] {background:var(--surface);box-shadow:0 2px 4px #0001;color:var(--accent)}
  #editor .editor-tabs b {padding:1px 5px;color:var(--accent);border-radius:8px;background:var(--soft)}
  #editor [data-step=schedule] .editor-targets,#editor [data-step=targets] .editor-schedule,#editor .editor-targets h3 {display:none}
  #editor .editor-targets {border:0;background:none}
  #editor .editor-schedule,#editor .editor-targets {padding:14px}
  #editor .simple-form .target-list {max-height:33dvh}
@media(max-width:600px) {
  #editor .dialog-head {padding:10px 12px}
  #editor .dialog-head h2 {font-size:19px}
  #editor .simple-form .form-grid {gap:8px}
  #editor .simple-form .timebox {padding:10px 8px}
  #editor .simple-form .timebox input[type=time] {font-size:22px;padding:5px;min-height:42px}
  #editor .simple-form .phase-grid {margin:12px 0}
  #editor .simple-form .timebox select {font-size:13px;padding:6px;min-height:37px}
  #editor .simple-form .repeat-panel {padding:10px}
  #editor .simple-form .repeat-mode label {display:flex;align-items:stretch;gap:5px}
  #editor .simple-form .repeat-mode select {width:100%}
  #editor .simple-form .presets button {min-height:32px;padding:5px 8px}
  #editor .simple-form .day-picker {gap:4px}
  #editor .form-actions {padding:10px 12px;gap:6px}
  #editor .form-actions small {display:none}
  #editor .form-actions button {padding:6px 9px}
  .order-body {padding:0 7px}
  .order-tools {padding:9px;gap:5px}
  #editor .order-tools button {font-size:13px;padding:5px 7px}
  .order-tools input {width:0}
  .order-row,.order-head {gap:3px}
  .order-row {flex-wrap:wrap;padding:6px}
  .order-actions {width:100%;justify-content:flex-end}
  .order-group {padding:3px 6px 6px}
  .order-head {font-size:16px}
  .order-head .order-emblem {display:none}
  #editor .order-actions select {flex:1;min-width:0}
  #editor .order-btn {width:29px}
}
@media(max-width:380px) {
  #editor .simple-form .group-picker {grid-template-columns:1fr}
  #editor .simple-form .timebox strong {font-size:14px;gap:4px}
  #editor .simple-form .timebox input[type=time] {font-size:18px}
  #editor .dialog-head h2 .i,#editor .editor-tabs .i,#editor .order-tools .i,#editor .form-actions .i {display:none}
}
#editor .simple-form .group-picker {margin-top:0}
#editor .simple-form .group-picker #new-group-label {grid-column:1/-1}
.app[data-style=night] .score .col-head>div.eyebrow,.app[data-style=night] .score .score-group header>div:last-child {background:transparent}
.app[data-style=night] .score .switcher button[aria-pressed=true] {background:#283950;color:#d4e7ff}
.app[data-style=night] .score .srow .device-signal.mixed {border:1px dashed var(--warn)}
.app[data-style=night] .score .srow .device-signal.mixed span {font-size:17px}
.app[data-style=night] .score .srow .device-signal.lost span {font-size:16px}
.app .score .srow .device-signal.mixed .i {display:none}
.app .score .srow .device-signal.mixed span {display:block}
.app .score .srow .lane-time {font-size:13px;font-weight:600;letter-spacing:-.045em}
.app .score .score-group header .group-name .arrow {flex:none}
.app .score .score-group header .group-name {gap:6px}
.app .score .score-group header .score-label {gap:8px}
.app .score .titlebar {margin:20px 0 15px}
.app .score #title {font-size:clamp(34px,3.55cqw,50px)}
.app .score .srow .device-info .day,.app .score .srow .device-info .time {font-size:16px;font-family:var(--sans)}
.app .score .device-info .entity-state {display:inline;font-size:15px;line-height:1.75}
.app .score .srow .device-info .between {gap:10px}
.app .score .device-info .square {min-width:36px}
@container timers (min-width:621px) and (max-width:970px) {
  .app .score .score-group header .score-label {padding-inline:10px 4px;gap:7px}
  .app .score .score-group header .group-name {font-size:16px}
  .app .score .score-group header .score-label .cat-pic {width:27px;height:27px}
}
@container timers (max-width:620px) {
  .app .score .titlebar {margin:14px 0}
  .app .score #title {font-size:clamp(23px,6.6cqw,30px)}
}
@container lane (max-width:425px) {
  .app .score .srow .lane-time {font-size:11px}
}
@media(max-height:780px) and (min-width:851px) {
  #editor .simple-form .target-list {max-height:155px}
  #editor .editor-schedule,#editor .editor-targets {padding:14px 18px}
  #editor .simple-form .phase-grid {margin:13px 0}
  #editor .simple-form .timebox {padding:10px}
  #editor .simple-form .target-option {padding:7px 10px}
}
/* Repeatable on/off actions and immediate device controls. */
#editor .simple-form .interval-list.many {display:grid;gap:7px;margin-top:16px}
#editor .simple-form .interval-row {min-width:0}
#editor .simple-form .many .interval-row {display:flex;align-items:center;gap:7px;border:1px solid var(--line);background:var(--bg);border-radius:13px;padding:8px}
#editor .many .interval-index {flex:none;display:grid;place-items:center;width:22px;height:22px;border-radius:7px;font-size:13px;color:var(--accent);background:var(--soft)}
#editor .simple-form .many .phase-grid {flex:1;min-width:0;gap:7px;margin:0}
#editor .simple-form .many .timebox {border-radius:9px;padding:7px 8px;display:grid;grid-template-columns:1fr;gap:5px}
#editor .simple-form .many .timebox strong {font-size:14px;margin:0;gap:5px}
#editor .simple-form .many .timebox strong .i {height:13px;width:13px}
#editor .simple-form .many .timebox label {font-size:12px;gap:2px}
#editor .simple-form .many .timebox select {font-size:13px;min-height:28px;padding:2px 6px;border-radius:6px}
#editor .simple-form .many .timebox input {min-height:32px;padding:2px 6px;border-radius:6px;font-size:20px}
#editor .simple-form .many .timebox .inputs {margin:0;min-width:0}
#editor .simple-form .delete-interval {min-width:28px;min-height:34px;background:none;border:0;padding:4px;color:var(--muted)}
#editor .simple-form .delete-interval:hover {color:var(--bad);background:var(--hover)}
#editor .simple-form .add-interval {width:100%;margin:0 0 14px;background:none;color:var(--accent);border:1px dashed color-mix(in srgb,var(--accent) 45%,var(--line));border-radius:10px;min-height:38px}
#editor .simple-form .many+.add-interval {margin-top:9px}
#editor .simple-form .add-interval:hover {background:var(--soft)}
#editor .simple-form .target-item {display:flex;align-items:center;gap:4px;border-bottom:1px solid var(--line)}
#editor .simple-form .target-item.selected {background:var(--soft)}
#editor .simple-form .target-item .target-option {flex:1;min-width:0;background:transparent;border:0}
#editor .simple-form .target-item:hover {background:var(--hover)}
#editor .simple-form .target-text strong {overflow-wrap:anywhere}
#editor .simple-form .manual {display:flex;align-items:center;gap:8px;padding-right:11px;flex-shrink:0;color:var(--muted);font-size:13px;font-weight:650}
#editor .simple-form .manual:has([aria-checked=true]) {color:var(--on)}
#editor .simple-form [data-manual] {min-height:25px;height:25px;width:44px;background:var(--muted);position:relative;padding:0;border:none;border-radius:16px}
#editor [data-manual]:after {content:"";width:19px;height:19px;background:var(--surface);position:absolute;left:3px;top:3px;border-radius:50%;transition:transform .15s}
#editor .simple-form [data-manual][aria-checked=true] {background:var(--on)}
#editor [data-manual][aria-checked=true]:after {transform:translateX(19px)}
#editor .manual-note {font-size:13px;line-height:1.35;color:var(--muted);margin:8px 0}
#editor .editor-targets:not(:has(.manual)) .manual-note {display:none}
.app .score .srow.several {min-height:71px}
.app .score .srow.several .bar {height:20px;top:61%;margin:0}
.app .score .srow.several .lane-time {top:32%;left:clamp(54px,var(--mid),100% - 54px);color:var(--ink)}
.app .score .srow.several .lanes {overflow:hidden}
.app .stack-hours {flex-direction:column;align-items:flex-end;gap:3px}
.app .isle-plan .iptime:has(br) {font-size:20px;line-height:1.5}
.app .focus-time:has(br) {line-height:1.5}
@container lane (max-width:570px) {
  .app .score .srow.several .lane-time {display:none}
  .app .score .srow.several .bar {top:50%;margin-top:-10px}
  .app .score .srow.several:has(.bar:focus-visible) .bar {top:68%}
  .app .score .srow.several .bar:focus-visible+.lane-time {display:inline;top:20%}
}
@media(max-width:600px) {
  #editor .simple-form .manual {flex-direction:column-reverse;font-size:11px;gap:2px}
  #editor .simple-form .many .interval-row {position:relative;gap:3px;padding:5px 3px}
  #editor .simple-form .many .interval-index {display:none}
  #editor .simple-form .many .phase-grid {gap:4px}
  #editor .simple-form .many .timebox {padding:6px 4px;gap:5px}
  #editor .simple-form .many .timebox select {font-size:12px;padding:4px 3px}
  #editor .simple-form .many .timebox input {font-size:17px;padding:1px 3px}
  #editor .simple-form .delete-interval {min-width:24px;padding:1px}
  #editor .simple-form .many .timebox strong {font-size:13px}
}
#editor .interval-heading {display:flex;align-items:center;justify-content:space-between;margin:16px 0 9px;gap:8px}
#editor .interval-heading>strong {font-size:16px}
#editor .interval-heading>div {display:flex;align-items:center;gap:4px;padding:3px;border-radius:10px;background:var(--bg);border:1px solid var(--line)}
#editor .interval-heading [data-pairs] {display:inline-flex;align-items:center;gap:6px;min-height:29px;font-size:13px;border:0;padding:5px 11px;background:transparent;color:var(--muted);border-radius:7px}
#editor .interval-heading [aria-pressed=true] {background:var(--soft);color:var(--accent)}
#editor .interval-heading .i {width:15px;height:15px}
#editor .simple-form .interval-list.many,#editor .simple-form .phase-grid {margin-top:0}
#editor .simple-form .as-rows .phase-grid {grid-template-columns:1fr;gap:4px}
#editor .simple-form .interval-list.as-rows .timebox {display:grid;grid-template-columns:minmax(83px,1fr) minmax(0,1.65fr) minmax(105px,1.2fr);gap:8px;align-items:center;border:0;background:color-mix(in srgb,var(--phase) 5%,var(--surface));padding:5px 8px;border-radius:8px}
#editor .simple-form .as-rows .timebox strong {margin:0;gap:5px;font-size:14px;letter-spacing:-.02em}
#editor .simple-form .as-rows .timebox strong .i {height:15px;width:15px}
#editor .simple-form .as-rows .timebox .inputs {min-width:0;margin:0}
#editor .simple-form .as-rows .timebox .inputs label {gap:2px;line-height:1.15;font-size:11px}
#editor .simple-form .as-rows .timebox .inputs input {font-size:17px;font-family:var(--sans);min-height:34px;padding:2px 6px}
#editor .simple-form .as-rows .timebox select {min-height:34px;padding:4px 7px;font-size:13px}
#editor .simple-form .as-rows .timebox .inputs input::-webkit-calendar-picker-indicator {font-size:13px}
#editor .simple-form .interval-list.as-rows .interval-row {padding:6px;gap:5px}
#editor .simple-form .interval-list.as-rows .interval-index {font-weight:700;width:20px}
@media(max-width:520px) {
  #editor .simple-form .interval-list.as-rows .timebox {grid-template-columns:minmax(0,1fr) minmax(90px,1fr);gap:3px 6px;padding:5px}
  #editor .simple-form .as-rows .timebox strong {grid-column:1/-1;font-size:13px}
  #editor .simple-form .as-rows .timebox select {font-size:12px;padding:3px;min-height:32px}
  #editor .simple-form .as-rows .timebox .inputs input {font-size:16px;padding:3px}
  #editor .simple-form .interval-list.as-rows .interval-row {padding:4px;gap:3px}
  #editor .interval-heading [data-pairs] {padding-inline:7px}
}
.app .score .srow.several .lane-time.tight {display:none}
.app .score .srow.several .bar:hover+.lane-time.multi,.app .score .srow.several .bar:focus-visible+.lane-time.multi {
  display:block;z-index:5;top:25%;background:var(--surface);color:var(--ink);border-radius:4px;padding:1px 5px;text-shadow:none;
}
.app .score .srow.several:has(.lane-time.tight) .bar {top:50%;margin-top:-10px}
.app .score .srow.several:has(.lane-time.tight):has(.bar:is(:hover,:focus-visible)) .bar {top:68%}
@container lane (max-width:570px) {
  .app .score .srow.several:has(.bar:hover) .bar {top:68%}
}
@media(max-width:520px) {
  #editor .simple-form .interval-list.as-rows .timebox {position:relative;grid-template-columns:minmax(0,1.3fr) minmax(88px,1fr);padding:4px 5px}
  #editor .simple-form .as-rows .timebox strong {font-size:13px;grid-column:1;grid-row:1}
  #editor .simple-form .as-rows .timebox>label {grid-column:1;grid-row:2}
  #editor .simple-form .as-rows .timebox .inputs {grid-column:2;grid-row:1/3;align-self:center}
  #editor .simple-form .as-rows .timebox select {min-height:26px;padding:1px 4px;grid-column:1}
  #editor .simple-form .as-rows .timebox .inputs input {font-size:17px}
}
/* Quick device control is independent from edit mode and the plan switch. */
.app .page span.name:hover {text-decoration:none}
.app .score .device-info {max-height:calc(100dvh - 28px);overflow:auto;overscroll-behavior:contain}
.device-info .quick-device {display:flex;align-items:center;justify-content:space-between;gap:14px;min-height:42px}
.device-info .quick-device+.quick-device {border-top:1px solid var(--line);margin-top:5px;padding-top:5px}
.device-info .quick-device .entity-state {min-width:0;overflow-wrap:anywhere;white-space:normal}
.app .score .device-info .quick-switch {position:relative;display:inline-block;width:46px;height:26px;flex:none;padding:0;border:0;border-radius:20px;background:var(--muted)}
.device-info .quick-switch:after {content:"";position:absolute;left:3px;top:3px;width:20px;height:20px;background:var(--surface);border-radius:50%;transition:transform .15s}
.app .score .device-info .quick-switch[aria-checked=true] {background:var(--on)}
.device-info .quick-switch[aria-checked=true]:after {transform:translateX(20px)}
.device-info .quick-switch[aria-busy=true] {cursor:wait}
.device-info .quick-note {font-size:13px;font-weight:500;line-height:1.4;margin:8px 0 0;color:var(--muted)}
#editor .editor-tabs {flex:none}
#editor .simple-form .editor-schedule,#editor .simple-form .editor-targets {overflow:visible}
#editor .simple-form .editor-targets .target-list {max-height:clamp(150px,34dvh,350px)}
#editor .simple-form .form-body {scrollbar-color:var(--line) transparent}
#editor .simple-form .interval-list.as-rows:not(.many) .interval-row {padding:0}
/* Editing stays visible along both edges, including below the heading. */
.app[data-editing] {
  --edit-bg:#fff0d4;
  --edit-ink:#804000;
  --edit-line:#d18a24;
  --edit-fill:#ffbf56;
  background:var(--edit-bg);
}
.app[data-editing][data-v="1"][data-style=night], .app[data-editing][data-v="2"] {
  --edit-bg:#211e1b;
  --edit-ink:#ffcb7c;
  --edit-line:#edae50;
}
.app[data-editing] .page {
  --bg:var(--edit-bg);
  background:linear-gradient(150deg,color-mix(in srgb,var(--edit-line) 12%,transparent),transparent 460px),var(--edit-bg);
  box-shadow:inset 3px 0 var(--edit-line),inset -3px 0 var(--edit-line);
}
.app[data-editing] #edit-mode {
  background:var(--edit-fill);
  color:#342006;
  border-color:transparent;
}
.app[data-editing] #edit-mode:hover {background:#ffd28b}
.app[data-editing] #edit-mode .i {color:inherit}
.app .edit-note {
  display:flex;
  align-items:center;
  gap:10px;
  flex-wrap:wrap;
  padding:8px 10px 8px 16px;
  border:1px solid color-mix(in srgb,var(--edit-line) 55%,transparent);
  border-radius:var(--btn);
  background:color-mix(in srgb,var(--edit-line) 10%,var(--edit-bg));
  color:var(--edit-ink);
}
.app .mode-label {display:flex;align-items:center;gap:9px;font-size:16px;font-weight:750;min-height:32px}
.app .mode-label::after {
  content:"";
  margin-left:6px;
  width:44px;
  height:16px;
  opacity:.45;
  background:repeating-linear-gradient(120deg,transparent 0 5px,currentColor 5px 8px);
}
.app .order-tools-top {margin-left:auto;max-width:100%}
.app .edit-note #timeline-style {width:auto;min-width:0;min-height:42px}
.app .edit-note #organize {flex:none}
@container timers (max-width:620px) {
  .app .edit-note {padding:7px 10px;gap:5px}
  .app .mode-label {font-size:15px}
  .app .edit-note #organize {padding:0 10px;font-size:13px}
  .app .edit-note #timeline-style {font-size:13px;flex:1}
  .app .order-tools-top {flex:1 1 270px;gap:7px}
}
.app .order-tools-top {flex-wrap:wrap;justify-content:flex-end}
.app #manage-devices {min-height:42px}
.app #editor .device-book {--bg:var(--surface);background:var(--surface)}
.device-book .dialog-head h2 {display:flex;align-items:center;gap:10px}
.book-count {font-size:14px;color:var(--accent);border-radius:16px;background:var(--soft);padding:3px 9px}
.book-columns,.book-row {display:grid;grid-template-columns:minmax(0,1fr) 92px 126px 42px;align-items:center;gap:8px}
.book-columns {padding:8px 18px;font-size:13px;font-weight:650;color:var(--muted);text-align:center}
.book-columns span:first-child {text-align:left}
.book-row {padding:10px 0;border-top:1px solid var(--line)}
.book-name {display:grid;gap:3px;overflow-wrap:anywhere;line-height:1.35}
.book-name strong {font-size:15px}
.book-name small {font:12px var(--mono);color:var(--muted)}
.book-total {justify-self:center;min-width:32px;text-align:center;padding:4px 7px;border-radius:8px;font-size:15px;font-weight:700;color:var(--accent);background:var(--soft)}
.book-total.automations {color:var(--ink);background:var(--hover)}
.app #editor .device-book .square {width:40px;height:40px;border-radius:var(--btn);background:var(--hover);color:var(--ink)}
.app #editor .device-book .square:hover {color:var(--accent);background:var(--soft)}
.book-foot {display:flex;align-items:center;gap:15px;justify-content:space-between;padding:14px 18px;color:var(--muted);font-size:13px;border-top:1px solid var(--line)}
.app #editor .device-book .book-foot button.primary {flex:none;background:var(--accent);color:var(--against);border-color:transparent}
.device-book .order-msg {overflow-wrap:anywhere}
.device-book .order-body {scrollbar-gutter:stable;min-height:76px}
@media (max-width:620px) {
  .book-columns,.book-row {grid-template-columns:minmax(0,1fr) 61px 77px 40px;gap:4px}
  .book-columns {padding:7px 8px;font-size:12px}
  .book-row {grid-template-columns:minmax(0,1fr) 61px 77px 40px;align-items:start}
  .book-name {grid-column:1/-1;grid-row:1/3;display:flex;flex-direction:column;align-items:flex-start;gap:9px}
  .book-name strong {max-width:calc(100% - 190px);min-height:36px;display:flex;align-items:center}
  .book-row .timers {grid-column:2;grid-row:1}
  .book-row .automations {grid-column:3;grid-row:1}
  .book-row button {grid-column:4;grid-row:1}
  .book-total {margin-top:4px}
  .book-foot {padding:10px;gap:8px;font-size:12px}
  .device-book .order-tools {flex-wrap:wrap}
  #editor .device-book .order-tools input {flex:1 1 152px;font-size:14px}
  .device-book .order-body {scrollbar-gutter:auto}
}
@container timers (max-width:620px) {
  .app .edit-note #manage-devices {font-size:13px;padding:0 10px}
  .app .edit-note .order-tools-top {flex:1 1 100%;justify-content:flex-start}
  .app .edit-note #timeline-style {min-width:108px}
  .app .edit-note #manage-devices {flex:1 0 100%}
  .app .edit-note .order-tools-top:has(#timeline-style[hidden]) #manage-devices {flex:1 1 auto}
}
`;
