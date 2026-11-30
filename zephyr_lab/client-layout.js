// Runs in the editor page before code-server reads its workbench options.
{
  let viewport = window;
  try {
    // Home Assistant can reserve part of a tablet's width for its own sidebar.
    if (window.top.location.origin === window.location.origin) viewport = window.top;
  } catch {
    // A cross-origin embed can measure only its own viewport.
  }
  const phone = viewport.matchMedia(
    '(max-width: 639px), (pointer: coarse) and (max-height: 500px) and (max-width: 1000px)'
  ).matches;
  const element = document.getElementById('vscode-workbench-web-configuration');
  const options = JSON.parse(element.getAttribute('data-settings'));
  options.configurationDefaults = { ...options.configurationDefaults, 'zephyrLab.compactExplorer': phone };
  element.setAttribute('data-settings', JSON.stringify(options));
}
