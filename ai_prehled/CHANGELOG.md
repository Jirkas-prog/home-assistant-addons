# Changelog

## 1.4.1

- Added English and Czech labels for app settings in Home Assistant.
- Keep the selected language across the dashboard and task results when the browser blocks storage. Preserve the current folder.

## 1.4.0

- Open directly on a searchable list of models. See the remaining percentage, the limiting window and the next known reset. Expand a model to inspect the accounts and limits behind its result.
- Identify shared account quotas, provider readings and estimates calculated from OmniRoute traffic. Unreported, expired and ceiling-only figures have distinct states.
- Estimate Gemini project usage from configured limits and locally recorded requests. Estimate the shared Workers AI daily allowance when local token accounting and model prices cover the current UTC day.
- Use separate Models, Usage and Accounts views on mobile and desktop. The Usage view retains the historical token charts and period totals.

## 1.3.2

- Show the published daily Workers AI free allocation and its next reset in Prague time, with links to Cloudflare pricing and account statistics. Neuron usage appears when the provider reports it.

## 1.3.1

- Show the chat and code completion counts reported for each GitHub Copilot account, alongside usage percentages and reset times.
- Label unreported quota percentages explicitly, including for AI credits. Remove retired quota windows when a provider stops reporting them.

## 1.3.0

- Browse project folders and saved Paseo chat replies under **Task results**. Search a folder, preview Markdown or plain text and download the original file from Home Assistant Ingress.

## 1.2.0

- Display per-model Gemini project ceilings verified in Google AI Studio, with their observation dates and the next Pacific-midnight daily reset. Administrators can enter these in the app configuration when OmniRoute lacks live quota telemetry.

## 1.1.0

- First release in the shared Home Assistant repository, with a custom app icon.
- Show provider accounts, the latest reported quotas and reset times, and token history by model and account.
- Switch between English and Czech. The browser remembers the selected language.
