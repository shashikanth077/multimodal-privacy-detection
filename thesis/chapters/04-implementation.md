<!-- Drafted W16–W18 and W29–W33. Sources: phase pages 0, 3, 6; decisions D-042, D-049, D-050,
D-059, D-061, D-065, D-072, D-073. -->

# Implementation

## Architecture

## Privacy by design

<!-- Uploads in memory only (D-042), no-store (D-063), metadata-only opt-in history (D-065);
claim data minimisation and storage limitation, never "GDPR-compliant".
Answer six points explicitly (D-065, D-095): (1) stored: time, model, policy version, detector,
policy on/off, action, per category score / threshold / action / rule id; (2) the image and caption
are never stored, nor any hash of them, spans or regions; (3) limitation: a category score and rule
id show the post was flagged for that category, and a caption rule id (`C…`, interim keyword
baseline only) shows the caption contained a listed word of that category (e.g. health);
(4) access: per-browser random key, only its SHA-256 stored - separation, not authentication;
(5) retention: 30 days (PPC_HISTORY_DAYS), purged on every read and write; on Azure the file is on
the replica's ephemeral disk; (6) deletion: one entry or all, by the user; history is opt-in and
off unless PPC_HISTORY_DB is set. -->

## The demonstration application

<!-- User check + report keeping predictions apart from the policy recommendation (D-073),
image/caption/combined comparison (D-072). -->

## Deployment and operations

<!-- Azure Container Apps, OIDC, release rules (D-059), privacy check and load test (D-061). -->
