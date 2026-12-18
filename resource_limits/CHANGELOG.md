# Changelog

## 1.5.0

- See host RAM and swap usage in percent alongside swap reads and writes. Choose 10 minutes, 1 hour or 6 hours for each chart and inspect individual readings with a pointer, touch or the keyboard.
- Keep up to six hours of samples in memory, even with the panel closed. Restarting the manager clears the charts. Saved rules and limits are unaffected.
- Find the four largest RAM users on the overview, filter applications by limit and open the limit editor directly from a row.
- Access rules and system swap from their own sidebar entries in English and Czech.

## 1.4.1

- Added a new RAM module icon to the app header, Home Assistant app directory and store listing.

## 1.4.0

- Check applied and pending limits alongside available RAM, used swap and the ten-minute activity chart in Overview.
- Find apps and settings from the top bar. Use the sidebar on larger screens or the menu on smaller screens.
- Switch between English, Czech and the browser language from the top bar or App settings. Existing language preferences carry over.
- Open Help for setup, safe limits, chart interpretation and troubleshooting in either language.

## 1.3.1

- Added English and Czech labels for app settings in Home Assistant.
- Keep language, sorting and navigation usable when the browser blocks saved preferences.

## 1.3.0

- Open on a dedicated host dashboard with RAM, swap and a ten-minute swap activity chart.
- Navigate between all applications, saved rules and individual application pages using the section tree. Application details have their own usage and limit sections.
- Group language, editing permissions and system swap under App settings. Narrow screens retain the same navigation and show the full limits on the detail page.

## 1.2.0

- Rank running apps by measured RAM or by the percentage of their memory limit. Show remaining headroom and the last batch time.
- Share on-demand readings between viewers and display inactive file cache in app details.

## 1.1.0

- Show system-wide swap-in and swap-out rates and the last ten minutes of activity, sampled every fifteen seconds.
- Identify pending host swap changes and add a remembered filter for apps with saved rules.
- Refresh the open app's live usage without disturbing edits and show its installed identifier.

## 1.0.0

- Manage RAM and swap limits by installed app identifier and reconcile them after container replacement.
- Configure Home Assistant OS swap size and compare active and configured capacity.
- Add an English and Czech ingress interface with an editor allowlist.
