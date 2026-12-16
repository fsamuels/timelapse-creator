# Open questions

Decisions that shape the implementation, with the options discussed and current
recommendations. None of these are locked in yet.

## 1. Where does the capture job run? (decided)

**Decided:** a Raspberry Pi Zero W (`timelapse-pi`) is now the sole capture platform,
capturing all ten cams via a systemd timer (15 min for most, 60 min for unca-tower). The
Pi was ordered 2026-07-16.

### The Pi hand-off plan (decided; complete)

**Status:** the hand-off trial is over. The Pi (`timelapse-pi`) is deployed and live —
running the systemd capture timer against `capture/config.pi.yaml` (all ten cams) and
serving the status page at `http://timelapse-pi.local:8080/`. The git-committed Bluewood
frames have been migrated onto the Pi's local archive, `capture.yml`'s `schedule:` trigger
has been removed (`workflow_dispatch` stays as a manual emergency-capture fallback), and
`archive/` is no longer tracked in git (added to `.gitignore`; the historical commits stay
in git history, no rewrite done).

- **Scheduling:** a systemd timer on the Pi, not cron — better logging (`journalctl`) and
  restart semantics, and it's a natural place to also manage the bucket-sync job and the web
  interface as sibling units. Same 15-minute cadence as today.
- **GitHub Actions during the transition:** keep `capture.yml`'s schedule running in parallel
  for a ~1-2 week trial once the Pi is live, watching the two sources agree, then disable the
  `schedule:` trigger (leave `workflow_dispatch` in place as a manual emergency-capture
  fallback). Not kept indefinitely — two independent 15-minute capture loops is only worth
  the redundancy short-term, while trusting the Pi's power/wifi/SD-card reliability.
- **Existing git-committed frames:** migrating everything captured so far by GitHub Actions
  onto the Pi's storage (see question 5) is straightforward and worth doing, so the archive
  has one home going forward instead of being permanently split across two eras. Any frames
  GitHub Actions commits during the trial period get folded in too once the trial ends, and
  `archive/` then stops being tracked in git (added to `.gitignore`; the historical commits
  stay in git history, no rewrite needed).

Hardware notes from picking the Pi:
- **Zero W vs Zero 2 W:** the 2 W (quad-core Cortex-A53) is ~4-5x faster than the original
  W (single-core ARM11) for the same ~$15, but this workload (an HTTP fetch every 15 min,
  occasional ffmpeg frame-grab) doesn't need it — went with the plain **W** since the 2 W was
  out of stock.
- **W vs WH:** identical boards; WH just has pre-soldered GPIO header pins. Irrelevant here —
  nothing GPIO-based is planned.
- **Real cost:** ~$15 board + ~$7 SD card + power supply (reused an old micro-USB phone
  charger — the Zero W powers over micro-USB, not USB-C) — well under the $50-100 "starter
  kit" price, since a case and HDMI/keyboard peripherals aren't needed for a headless,
  shelf-sitting capture box (Raspberry Pi Imager preloads WiFi + SSH onto the SD card before
  first boot).
- A **dedicated** Pi was chosen deliberately over reusing the existing TiltPi (homebrew
  fermentation tracker) Pi, to avoid resource conflicts / risk to that setup when brewing.
- An ESP32 (Arduino-IDE-programmable, C/C++) was considered as a fun embedded alternative —
  genuinely capable (WiFi + TLS + SD card), but a real project in itself (watchdog timer,
  NTP time sync, WiFi reconnect logic, streaming HTTPS response to SD instead of buffering
  in RAM) rather than an afternoon's work. Not pursued for now; still on the table as a
  side/fun build if of interest later.

Original option comparison, for reference:

| Option | Pros | Cons |
| --- | --- | --- |
| **Home server / Raspberry Pi** ✅ chosen (live) | Free to run, local storage, any interval, full control | Requires an always-on box at home |
| **GitHub Actions scheduled workflow** ✅ chosen (running now) | Free, zero hardware to own | Practical floor of ~10–15 min with scheduling jitter; runs occasionally skipped under load; frames must be pushed somewhere (repo or external storage) |
| **Cloud scheduler + function** (Cloud Run job / Lambda + EventBridge, writing to a bucket) | Most reliable timing, runs forever unattended, pennies per month | Most setup: cloud account, IAM, deployment |
| **Everyday computer (cron/launchd)** | Simplest possible | Only captures while the machine is awake — adds our downtime on top of Bluewood's |

## 2. Capture cadence (decided)

**Decided: every 15 minutes.** Live since 2026-07-16.

| Option | Frames/day/cam (daylight) | Storage/season (2 cams) | Notes |
| --- | --- | --- | --- |
| **Every 15 min** ✅ decided | ~50 | ~1–2 GB | Works on every platform incl. GitHub Actions; plenty for both daily and season videos. Confirmed free — this repo is public, so GitHub Actions minutes are unlimited. |
| Every 5 min | ~150 | ~3–6 GB | Smoother daily clips (clouds, lifts, parking lot); pushing the limits of GitHub Actions scheduling |
| Every 30–60 min | ~12–25 | < 1 GB | Fine for a season-long video; too choppy for interesting daily clips |

The "storage/season" column above was estimated for the original 2 Bluewood cams. The Pi
now captures 6 cams (2 Bluewood, 2 Seattle, 2 North Carolina); the two North Carolina cams
were the heaviest contributors to disk growth and now run on a 60-min `interval_minutes`
(everything else stays at 15) — see question 11 for the revised estimate and why it drove
an SD card upgrade regardless.

**Temporary exception (2026-12-16/17):** Bluewood summit and base run every **1 minute** for
opening day and likely the day after — crowd/lift-line motion that 15-minute frames can't
show, and finer-grained frames can always be thinned at build time but never recovered
later. At ~575 KB/frame that's roughly 0.5–0.8 GB/day per cam while the generator is on,
against ~18 GB free at the time. Runs on its own every-minute timer (see `docs/design.md`,
Component 1); revert both cams to `interval_minutes: 15` afterwards.

## 3. What video output do we actually want? (mostly decided)

Not mutually exclusive — the first two are presets of the third.

- **On-demand date ranges** ✅ built — `python -m video.main <dir> --from ... --to ... -o out.mp4`.
  Both a fixed-cadence webcam archive directory and a normalize/align.py output directory
  work as `<dir>`; see `docs/design.md` Component 2.
- **Daily clips** ✅ built — `python -m video.daily_clip <cam-dir> -o <output-dir> [--date
  YYYY-MM-DD]`. Defaults to yesterday (Pacific) with dark/night frames dropped, so it's
  runnable unattended each night with no arguments — see `docs/design.md` Component 2.
- **Season-long video** ✅ built — `python -m video.season_video <cam-dir> -o out.mp4
  [--fps N | --proportional --duration N]`. Subsamples to one frame/day (closest to
  `--at-hour`, default noon) via the new `frames.subsample_daily`, so snow accumulating and
  melting over the whole winter plays back at a watchable length.

**Decided and built:** the on-demand CLI is the core, and the daily-clip/season-video presets
are now built on top of it.

A second, new capability landed alongside the on-demand CLI, not originally scoped by this
question: **proportional (time-accurate) duration** — `--proportional --duration N` holds
each frame for a time proportional to the real gap before the next frame (capped by
`--min-hold`/`--max-hold`), instead of fixed fps. This is for irregularly-spaced batches —
namely drone photos, where some weeks have several flights and others have one — so the
video's pacing reflects actual coverage density rather than flattening every frame to equal
screen time. See `docs/design.md` Component 2 for the algorithm and its tradeoffs (mainly:
clamping means `--duration` is a target, not a guarantee).

## 4. How should outages look in the finished video? (decided)

**Decided: skip gaps silently, no overlay.** This reverses the earlier lean toward a
timestamp overlay below — the overlay wasn't wanted, not a case of the idea being
technically unworkable. `video/main.py`'s default (and only, in this pass) behavior for
gaps is exactly what plain concat already does: jump across them with no annotation.

| Option | Watchability | Effort | Status |
| --- | --- | --- | --- |
| **Skip gaps silently** ✅ decided, built | Smoothest; outages invisible | Zero | Default and only behavior |
| Timestamp overlay + skip | Smooth, but the burned-in clock shows time jumping across outages | Low (ffmpeg `drawtext`) | Considered, not wanted |
| "Power out" placeholder cards | Outages become explicit events in the video | Medium (synthesize card frames from the capture log) | Not built |

## 5. Storage and final destination (mostly decided)

Where do archived frames live, and where do finished videos go?

**Decided: frames live on the Pi's local disk, synced periodically to a cloud bucket** via
`rclone` (same sync command regardless of provider — it backs S3, B2, and Google Drive
alike, so the provider choice below doesn't change the mechanism). Local disk is the
capture-time write target (SD card wear isn't a concern at this write volume); the bucket
sync is the off-device backup.

**Still open: which bucket provider.**

| Option | Notes |
| --- | --- |
| **AWS S3** | Already have an AWS account — least new setup. |
| **Backblaze B2** | Cheaper at this volume; wanted to explore pricing/fit before deciding. |
| **Google Drive** | Considered as an alternative to a "bucket" proper — see below. |

At the season estimate of ~1-2 GB (both cams, 15-min cadence, per Component 1), cost is a
rounding error on any of the three — the real decision driver is ecosystem fit, not price.

**Google Photos vs. Google Drive, for raw frame storage specifically:** Drive is the better
fit if the Google ecosystem is preferred — arbitrary folder structure, exact-byte file
storage, which the stale-detection hash comparison in `archive.py` depends on. Google Photos
was considered and set aside for this purpose: its API was locked down in 2025 to mostly
app-created content, there's no more free unlimited-storage tier, and it's an album/browsing
model rather than a raw-file store — an awkward fit for reading back the previous frame's
exact bytes. Both would need an OAuth device-code flow with a refresh token persisted on the
headless Pi (more moving parts than a long-lived S3/B2 access key).

**Finished videos:** local disk, cloud bucket, and/or **auto-upload to Google Photos** — the
original idea behind the `gphotos-uploader` repo name. Unlike raw frames, a finished mp4 *is*
a photo-library-shaped artifact, so Photos remains a good fit here specifically — a natural
place for a nightly daily-clip to land. Worthwhile follow-on once the video builder exists.

## 6. How are the cams actually served? (resolved)

Both cams are hosted on **CameraFTP** (DriveHQ), a third-party webcam-hosting service, via
a "last image" REST endpoint — a plain JPEG, no scraping or stream-grabbing needed:

- Summit: `https://cameraftpapi.drivehq.com/api/Camera/LastImageaspx/shareID17403860/bwdsummit.jpg?`
- Base: `https://cameraftpapi.drivehq.com/api/Camera/LastImageaspx/shareID17403629/bwdbase.jpg?`

These are wired into `capture/config.yaml` as `type: image`. Not yet checked: whether the
endpoint sends useful `Last-Modified`/`ETag` headers (stale detection currently relies on
content hashing alone, which works regardless).

Bonus find: the cams are live *now*, in the off-season, because the resort is doing
maintenance and — notably — **replacing the old 3-person lift with a high-speed quad**.
That's a second, time-sensitive timelapse subject worth capturing alongside the season-long
snow one.

## 7. Where do frames land during the pre-Pi stopgap? (resolved — see question 1)

`.github/workflows/capture.yml` runs the `capture/` code every 15 minutes and commits new
frames straight to `main`'s `archive/` directory — confirmed working end-to-end against the
real CameraFTP URLs (manual test run succeeded, then the recurring schedule was turned on).

This was a deliberate short-term tradeoff, not the long-term storage answer from question 5:
committing a growing set of binary images to git works fine for a couple of weeks at this
volume, but isn't what we'd want for a full season. The hand-off question this section used
to leave open — does the Pi push to this same repo, to a bucket, or does GitHub Actions keep
running as a redundant source — is now decided; see "The Pi hand-off plan" under question 1.

Known caveat either way: GitHub auto-disables a scheduled workflow after 60 days with no
commits to the repo. Since commits only happen when a frame actually changes, a long enough
stretch of both cams being fully dark (e.g. a deep off-season closure) would eventually
silently turn the schedule off, needing a manual re-enable. Relevant again during the trial
period in question 1, less so afterward once the schedule is disabled deliberately.

**Branch protection (done):** `main` is now protected — PRs required for everyone including
admins (no bypass), the `lint-and-test` status check from `ci.yml` must pass before merging,
and force-pushes/branch deletion are disabled. This was left open earlier because
`capture.yml`'s direct commits would otherwise have been blocked by a "PRs only" rule; now
that GitHub Actions capture is disabled and `archive/` is no longer tracked in git,
`capture.yml`'s `workflow_dispatch` fallback never has anything to push (there's nothing
staged once `archive/` is gitignored), so the protection rule has nothing left to conflict
with.

## 8. The web interface (implemented)

Two goals: confirm the capture pipeline is still working, and show a GitHub-style activity
graph of images downloaded per day.

**Implemented and deployed** as `web/generate.py`, matching the decided stack below: it reuses
`capture/archive.py`'s `parse_frame_time` and regenerates one self-contained static HTML
page (inline CSS, a Dark/Light/System theme dropdown defaulting to dark, no persistence),
run as an `ExecStartPost` on the capture service and served by
`deploy/pi/timelapse-web.service` (`python -m http.server`). See `docs/design.md`
Component 3. It's live on the Pi at `http://timelapse-pi.local:8080/` (home network only).

**Stack — decided:** a small Python script (reusing `capture/archive.py`'s filename/timestamp
helpers directly) regenerates a static HTML page after each capture run, served by nginx or
even `python -m http.server` under systemd — no persistent app server. Matches the data's
actual cadence (it only changes every 15 minutes regardless) and the project's existing
"batch job, not a service" shape, and is the lightest option for the Pi Zero W's single core
and 512MB RAM.

Options considered and set aside for now:

| Option | Why not (yet) |
| --- | --- |
| Flask/FastAPI app | Natural upgrade path once something interactive is wanted (manual capture trigger, date-range filters) — overkill for a pure status page today. |
| PHP | Genuinely capable on this hardware, but would be the only non-Python code in an otherwise all-Python codebase — no reuse of `archive.py`'s parsing logic. Fine to revisit if wanted for its own sake, not because it's the leaner choice here. |
| Node/Express | Second runtime + npm dependency tree, no reuse benefit, more weight on a memory-constrained board. |

**Two views:**
- **Activity heatmap** — derived directly from archive filenames (the timestamp is already
  in the path); no new data source needed. **Decided: Pi-era only** — the generator reads
  `archive_dir` from the config, so on the Pi it shows only Pi-captured frames. This needs
  no explicit era-filtering code: it's just a consequence of pointing at the Pi's local
  archive rather than the repo's git-committed GitHub Actions history. **Tap-friendly
  tooltips (implemented):** the day cells' `title` tooltip only shows on hover, which isn't
  reachable on a touchscreen, so each cell also has an inline `onclick` (no `<script>` tag —
  stays self-contained) that copies its text into a visible line below the grid, giving touch
  users the same "N images on YYYY-MM-DD" detail a tap gives on desktop.
- **Health/status** — last successful frame per cam, last-run outcome, a "stale — no update
  in over N hours" flag, and now per-cam + total disk usage (`shutil.disk_usage` on
  `archive_dir`), plus a projected daily burn rate (implemented) at the top of the page —
  today's captured bytes across all cams extrapolated to a full day from the elapsed hours
  since midnight, hidden for the first 15 minutes of the day to avoid a wild early spike.
  This *does* need new data: see question 9.

**Browsing the raw archive (implemented):** each cam's name in the status table links out
to its live CameraFTP image, and `web/generate.py` symlinks `www/archive` to `archive_dir`
on every regeneration, so `python -m http.server` serves the whole frame archive as a
plain directory listing at `/archive/` next to the status page — no copying, no new code
in the web server. Deliberately full exposure, not just a thumbnail: same "home network
only, no auth" trust model as the rest of the page (see Access below), and it's the
groundwork for a proper gallery view later (paginated by day/cam instead of a raw file
tree) without having to revisit what's exposed.

**Thumbnail (implemented):** each cam's per-cam block shows its newest frame to the right of
its heatmap — an `<img>` pointed straight at the file under the `archive/` symlink above, so
there's no separate copy step to keep in sync, wrapped in a link to that same file so it
opens at full resolution instead of the thumbnail's cropped 108px-tall preview. Placed in
the per-cam block rather than the status table (already the busiest part of the page), and
beside the heatmap grid is safe because that grid stays a fixed 13-week width regardless of
archive size — it wasn't actually the growth risk it first looked like. Wraps below the
heatmap on narrow viewports.

**Access — decided:** home network only for now, and that now covers the raw archive too
(the `/archive/` symlink above), not just the generated page — the archive was fine to
expose since the trust boundary (home network, no auth) doesn't change. Tailscale (private
VPN mesh, no port forwarding) is noted as a documented future improvement rather than built
now — and would also solve remote SSH access to the Pi for maintenance, not just web UI
access, so it may be worth revisiting sooner than the web interface itself if remote
maintenance access is wanted in the meantime.

**Still open:** whether the LAN-only page needs any auth at all, or explicitly trusts the
home network (leaning the latter, but worth a conscious decision rather than an accidental
one).

## 9. Persisted capture log (implemented)

`docs/design.md` already flagged the lack of a persistent `capture.log` as worth revisiting.
The web interface's health/status view is the thing that makes it necessary: a fetch failure
currently only goes to stdout / the GitHub Actions run log, which doesn't survive on the Pi
and isn't queryable by a status page. **Implemented:** `capture/capture_log.py` appends one
JSONL line per cam per run (`ts`, `cam`, `outcome`: saved / stale / fetch_failed, `detail`),
wired into `capture/main.py` behind a `capture_log` config key — set in
`capture/config.pi.yaml`, absent from `capture/config.yaml` so GitHub Actions' behavior is
unchanged. Log rotation policy is still open, though low-stakes given the line is tiny and
only written every 15 minutes per cam.

## 10. North Carolina cams (resolved)

Two new cams were added to `capture/config.pi.yaml` under a new `north-carolina` site,
Pi-only (no `config.yaml` / GitHub Actions equivalent — unrelated to the Bluewood hand-off
trial):

- **UNCA tower cam:** `https://wlos.com/resources/ftptransfer/wlos/maps/Cam%20UNCA%20EcoNet.png`
- **Nantahala Outdoor Center cam:** `https://wlos.com/resources/ftptransfer/wlos/maps/Cam%20Nantahala%20Outdoor%20Center.png`

Both are hosted directly by WLOS (an Asheville TV station) as plain PNG snapshots — `type:
image` in the config, same `fetch_image` path as every other image cam. Content hashing for
stale-frame detection doesn't care that these are PNGs rather than JPEGs; it compares raw
bytes either way. Not yet verified from this environment: the outbound network policy here
blocks `wlos.com`, so the URLs are wired in unverified from the sandbox — the Pi's own
network isn't subject to that restriction, so first-run behavior should be checked via
`journalctl -u timelapse-capture.service` after deploying, same as any new cam.

The status page picks these up with no code changes — `web/generate.py` derives its site/cam
list from whatever's actually in `archive_dir`, and cam URLs from the config, so a new site
just appears once the Pi captures its first frame.

**Update, 2026-07-25:** both cams' entries in `capture/config.pi.yaml` are commented out
(not deleted) until the SD card migration (question 11) actually happens — no time yet to
do the migration, and these two were the heaviest contributors to disk pressure. Their
archived frames stay in `archive/north-carolina/` and the status page still shows them
(now flagged stale, since nothing configured means no interval to judge freshness against —
see `stale_after_for` in `web/generate.py`). Re-enable by uncommenting once question 11 is
done.

**Update, 2026-07-30:** now that question 11's migration is done, the UNCA tower cam is
re-enabled (uncommented, still 60-min `interval_minutes`). The Nantahala Outdoor Center cam
stays commented out for now.

## 11. SD card capacity migration (done, 2026-07-30)

The Pi currently boots from a **4GB** microSD card. Two things are now squeezing it:

- The OS + venv + dependencies already use a meaningful chunk of a 4GB card before any
  frames are captured.
- The archive just grew from 4 cams to 6 (see question 10) — using question 2's ~1–2 GB/
  season estimate for 2 cams as a baseline, 6 cams at the same 15-min cadence would have
  projected to roughly **~3–6 GB/season**, likely more: the North Carolina cams are PNG
  snapshots, which tend to be larger per frame than the Bluewood/Seattle cams' JPEGs — they
  turned out to be the two heaviest cams of the six by a wide margin. Moving them to a
  60-min `interval_minutes` (see question 2) cuts their combined contribution to roughly a
  quarter of that, but the card was already tight enough that the migration below is still
  warranted.

**Recommendation:** move to a 64GB card before the archive fills the current one. The
process is documented as a runbook in **`docs/sd-card-migration.md`** — a fresh-OS-install +
`rsync`-the-archive-over approach (recommended over a full-disk `dd` clone, since it doubles
as a from-scratch verification that `deploy/pi/README.md`'s bring-up steps still work, and
sidesteps partition-resize fuss).

**Update, 2026-07-30:** migration executed — the Pi is now on the 64GB card. With headroom
back, the UNCA tower cam was re-enabled, SeaTac was added under `seattle`, and a new
`washington` site was created for Washington-state cams that aren't Seattle-specific: Mount
Rainier (moved out of `seattle`) and Kalaloch Lodge (Olympic coast). All new cams run at the
standard 15-min cadence (question 10, question 12). These are speculative additions while
there's headroom — expect some to get trimmed later. Keep watching actual growth via the
status page's per-cam and total disk-usage figures (`web/generate.py`).

## 12. Next concrete steps

- [x] Add the persisted capture log (question 9) — `capture/capture_log.py`, wired into
      `capture/main.py` via `capture/config.pi.yaml`'s `capture_log` key
- [x] Pi systemd scaffolding written as code — `deploy/pi/timelapse-capture.service`,
      `deploy/pi/timelapse-capture.timer`, `deploy/pi/timelapse-web.service`, and a bring-up
      doc (`deploy/pi/README.md`)
- [x] Pi Zero W deployed (`timelapse-pi`) and brought up per "The Pi hand-off plan"
      (question 1) using the `deploy/pi/` units; capture runs on the systemd timer against
      `capture/config.pi.yaml` (all six cams)
- [x] Confirm the Pi writes to real local disk (`/var/lib/timelapse/archive`) end-to-end on
      hardware, in the `<site>/<cam>/` layout
- [x] Add the two North Carolina cams (question 10) — `capture/config.pi.yaml`, Pi-only
- [x] Execute the SD card migration (question 11) — Pi is now on the 64GB card
- [x] Re-enable the UNCA tower cam and add SeaTac (question 10) now that the card migration
      freed up headroom — `capture/config.pi.yaml`
- [x] Add a new `washington` site for cams that aren't Seattle-specific — Mount Rainier
      (moved out of `seattle`) and Kalaloch Lodge — `capture/config.pi.yaml`
- [x] Migrate the existing git-committed Bluewood frames onto the Pi's storage so the archive
      has one home (question 1, question 5)
- [ ] Pick a bucket provider (question 5) — evaluate Backblaze B2 pricing/fit against the
      existing AWS account before deciding; wire up `rclone` sync either way
- [x] Disable the GitHub Actions capture schedule and stop tracking `archive/` in git
      (question 1) — `workflow_dispatch` kept as a manual emergency-capture fallback
- [x] Build and deploy the static-HTML web interface (question 8) — `web/generate.py`
      (health/status + per-cam activity heatmap), regenerated via the capture service's
      `ExecStartPost` and served by `deploy/pi/timelapse-web.service`; live on the Pi at
      `http://timelapse-pi.local:8080/`
- [x] Script the Pi redeploy step — `deploy/pi/update.sh` wraps `git pull --ff-only`,
      dependency reinstall, and an immediate page regeneration into one command; unit-file
      changes still need a manual `systemctl restart` (documented in `deploy/pi/README.md`).
      A self-updating Pi (pull on its own schedule, no manual step at all) was considered and
      set aside for now — code would go live unattended between capture ticks, a bigger trust
      call than a one-command manual redeploy.
- [x] Build the video builder (`docs/design.md` Component 2) — `video/` (`frames.py`,
      `encode.py`, `main.py`): on-demand CLI over either a webcam archive directory or a
      normalize/align.py output directory, uniform-fps and proportional-duration timing
      modes, optional dark-frame/dedupe filters, ffmpeg concat-demuxer H.264 encode.
- [x] Daily-clip / season-video presets (question 3) — `video/daily_clip.py` and
      `video/season_video.py`, plus a new `frames.subsample_daily` (one frame/day) for the
      season preset.
- [x] Decide output format (question 3) and gap-handling-in-video (question 4) — on-demand
      CLI is the core (presets deferred); gaps are skipped silently, no timestamp overlay.
- [x] Lock `main` down with branch protection requiring PRs for everyone, no bypass, plus
      the `lint-and-test` status check (see question 7 follow-up)
- [ ] Drop `capture/config.pi.yaml` and migrate everything onto `capture/config.yaml` — we're
      never going back to GitHub Actions for capture (question 1), so the split between a
      Pi-only config and a GitHub-Actions-era config no longer earns its keep. Fold the
      Pi-only cams/sites and the `capture_log`/`web_output`/`site_order` keys into
      `config.yaml`, update `deploy/pi/` units and docs to point at it, then delete
      `config.pi.yaml`.

## 13. Pi reliability: freezes/crashes (ongoing)

The Pi has gone fully unresponsive (needing a manual power cycle) more than once. Each
time this happened, we made an OS/network-level change directly on the Pi — these
aren't in git (nothing in the app enforces them), so the actionable runbook lives in
**`deploy/pi/README.md`**'s "Reliability hardening" section; this entry is the decision
record for *why*.

**Round 1 (before persistent logging existed, so no log evidence survived):** wifi
power-saving was suspected as a cause of the Broadcom wifi chip going into a bad state,
and persistent journal logging (`Storage=persistent`, previously the default in-memory
ring buffer that's lost on an unclean reboot) was enabled specifically so a *next*
freeze would leave evidence to diagnose. Both changes documented in
`deploy/pi/README.md`.

**Round 2 (2026-09-11, with persistent logging now in place):** froze again. With
`journalctl -b -1` available this time, the previous boot's log showed:

- ~11.75 hours of normal operation, then from ~07:17 onward NetworkManager repeatedly
  failed to associate/reassociate to the `ReignCloudRanch` SSID (83 failures logged
  over the boot) — the site's router broadcasts that SSID from **four different
  BSSIDs** (multi-radio/mesh), and the client appeared to be churning against them.
- The log simply stops mid-line at 07:20:04, right after a scheduled `git pull`
  failed on DNS resolution (wifi was already degraded) — no shutdown sequence, no
  kernel panic, no OOM, no thermal/undervoltage flag (`vcgencmd get_throttled` reads
  `0x0`), no filesystem errors. This pattern (silent stop, no panic) plus the
  concurrent wifi churn points at the wifi driver (`brcmfmac`/SDIO, Broadcom
  BCM43430) wedging the kernel outright, a known failure mode for this chip under
  heavy reassociation churn — not memory, power, or heat.
- The Pi rebooted on its own ~47 seconds later. Raspberry Pi OS's default hardware
  watchdog (armed automatically, not something we configured — see
  `deploy/pi/README.md`) is one explanation, though a manual power-cycle by whoever
  first noticed the outage can't be ruled out for this particular instance.

**Mitigation applied:** pinned the wifi connection to the single strongest BSSID
(`98:03:8E:33:4A:A6`, ~83% signal / 270 Mbit/s vs. the other three at 62%/130Mbit,
49%/270Mbit, 20%/270Mbit) via `bssid:` in the netplan config, so NetworkManager can no
longer scan/roam across the other three. Caveat: the actual failed-association log
lines were already targeting this same BSSID (not one of the weaker ones), so this may
reduce overall driver churn without fully addressing the root cause if it turns out to
be a firmware/driver bug independent of which BSSID is targeted.

**Status: monitoring.** The status page's longest-uptime-streak feature
(`feat: track and show longest recorded uptime streak`) is the way to tell whether this
actually helped — watch it over the next few days. If it freezes again on this same
pinned BSSID, next things to try: tune down or disable wpa_supplicant's `bgscan`
(currently `simple:30:-65:300`, inherited from NetworkManager/wpa_supplicant defaults —
frequent background scanning is itself a plausible churn source even with roaming
disabled), or treat it as a driver/firmware issue and consider a USB wifi dongle with a
different chipset as a swap-in test.

**Follow-up (2026-10-09, ahead of a 2-week absence):** the Pi hit a 25-day uptime streak
after the BSSID pin, so the freeze looks mitigated, but the layers that would recover or
report a recurrence unattended were thin. Added (details and verification steps in
`deploy/pi/README.md`, "Unattended-operation safeguards"): `TimeoutStartSec=10min` on the
capture service (a hung fetch would otherwise silently stall capture forever), a
gateway-reachability watchdog that reboots after ~30 min offline with a 6-hour loop guard
(covers wifi dying without wedging the kernel, which the hardware watchdog can't see), and
a healthchecks.io ping after each capture run so a stoppage emails the owner. Still
unverified at time of writing: that the hardware watchdog is actually armed — the Sept 11
recovery may have been a manual power-cycle, so it was never proven. The README has the
check and a crash test.

## 14. Keeping Pi dependencies current (open)

Found 2026-12-15 while adding the Mt. Spokane cam: `yt-dlp` on the Pi was 2026.07.04
(>90 days old) and failed with "This video is not available" on a live stream that a
current `yt-dlp` (2026.12.12) resolved fine. The older version still worked for the Hawaii
cams, so the breakage was per-video and silent apart from a `fetch_failed` capture-log
entry. The cam was also absent from the status page rather than shown as failing, because
cams with no frames yet aren't listed. Fixed by hand (`pip install --upgrade yt-dlp` in
`/opt/timelapse-creator/.venv`).

Why it will recur: `requirements.txt` is unpinned, and `deploy/pi/update.sh` runs
`pip install -r requirements.txt` without `--upgrade`, and only when a pull brings new
commits — so a package is never upgraded after the first install. YouTube changes break old
`yt-dlp` releases regularly. Other packages (`requests`, etc.) drift the same way, so this
is likely wider than `yt-dlp`.

Options to weigh later:
- `pip install --upgrade yt-dlp` in `update.sh` (cheap, targeted; the update timer runs every
  10 min but exits early when there's nothing new, so this would only upgrade on deploys).
- A separate weekly timer that upgrades `yt-dlp` regardless of commits.
- Pinning everything (reproducible, but then upgrades are manual and `yt-dlp` goes stale).
- Surfacing "no frames yet / repeated fetch_failed" cams on the status page so a silent
  failure is visible.
