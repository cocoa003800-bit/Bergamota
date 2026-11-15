> **SUPERSEDED 2026-11-15** — the target is now Galaxy Note 10 / Exynos 9825. Kept for the
> record: this is the Xiaomi Community quota procedure that the current target does not
> need. See `docs/NOTE10_EXYNOS_TARGET.md`.

# Unlock procedure — garnet / 2312DRA50G (Global), HyperOS 2.0.206.0.VNRMIXM

Policy verified by web research 2026-10-25×27 (c.mi.com / XDA garnet threads) against
HyperOS 2 builds. Re-check each numbered step's applicability at unlock day — Xiaomi
adjusts quotas and waiting times between firmware releases, and the source threads move
fast. What follows is the procedure AS OF that research date for a Global-region device
running HyperOS 2.

## Preconditions

- Host: Windows (Mi Unlock Tool is Windows-only — our host is Windows/Linux; run the
  tool on Windows, Linux is not supported by the official tool).
- Mi account signed in on the phone AND in the Mi Unlock Tool (same account).
- USB debugging enabled on the phone (already verified live over adb 2026-10-27).
- Phone on the Global firmware it ships (`VNRMIXM`) — cross-flashing before unlock
  changes Community-app device matching. We do not cross-flash.

## Steps (Global region, HyperOS 2)

1. **Mi Community (Global) app, v5.3.31 or newer**, sign in with the same Mi account.
   Community unlock permission applies per-account: apply for unlock permission inside
   the app (profile → settings → MIUI/HyperOS unlock, wording varies by build).
2. **Daily quota.** Applications are quota-limited per day (GMT+8 00:00 reset). If the
   app reports "quota limit reached", retry the next day — this is expected, not a
   failure.
3. **Binding + validity window.** Once granted, the Mi account binds to the specific
   device (one device per account under this policy) and the grant is valid **14 days**.
   The unlock must be completed inside that window or re-apply.
4. **168-hour cool-down.** After the grant, the Mi Unlock Tool enforces a 168-hour (7
   day) wait measured on Xiaomi's server clock. Power-cycling the device and signing
   out/in does NOT pause or reset the counter; the clock runs on the server.
5. **Mi Unlock Tool.** Run it on Windows with the device in fastboot
   (`adb reboot bootloader`), USB debugging + OEM unlocking enabled in Developer
   options. It signs the unlock request with the granted permission.
6. **Result.** Unlock erases userdata completely (verified against global policy and
   matches expected Qualcomm fastboot behavior on unlocked state change). The phone
   returns through factory setup. `ro.boot.flash.locked` flips to `0`,
   `verifiedbootstate` turns orange (`getprop ro.boot.verifiedbootstate`).

## After unlock — IMMEDIATELY, before anything else

1. `docs/GARNET_RECOVERY.md` §2 baseline captures (fastboot getvar set).
2. This work is the point where a custom recovery is bootable as a RAM image
   (`fastboot boot recovery.img` — boots without touching the boot partition; the
   unlocked state allows `fastboot boot`).
3. `tools/backup-garnet.sh` (this repo) — persist/modemst1/modemst2/fsg/fsc/boot/dtbo/
   vbmeta dumps into `backup/` (git-ignored), sha256 manifest included. Verified files
   before something is flashed.

## Live procedure cross-checked 2026-10-27 (HyperOS-era non-CN flow)

Source: realdtn2/xiaomi-unlocking-rooting-guide (GitHub, 2026 revision) cross-checked
against the earlier c.mi.com/XDA findings. Refinements that the 2025/26 web research
above does NOT mention:

1. Mi account itself must be **older than 30 days**.
2. Enable **Find Device** in Mi Cloud before applying (reported necessary for
   reliability).
3. OEM Unlocking must be ON under Developer Options (separate from the Mi Unlock
   binding).
4. Community app: uninstall before reinstalling the latest Play-Store build, then in
   the app "Me tab → Set up → Change region → Global" (account region must match the
   global device).
5. Apply in the app exactly at **00:00 GMT+8 daily** (quota window);
   KST = 01:00. Hitting it late returns "application quota limit reached".
   An "Account Error" is reported to clear only after ~10 days of retries — different
   failure class from quota.
6. After the grant: log out of the Mi account on the phone, reboot, log back in
   (account-device binding refresh).
7. On mobile data (Wi-Fi OFF): Developer Options → "Mi Unlock status" →
   "Add account and device".
8. Host: run **miflash_unlock.exe** from the official Mi Unlock Tool
   (http://en.miui.com/unlock/download_en.html), sign in with the same account,
   `adb reboot fastboot`, press Unlock. The tool displays the real remaining
   countdown for THIS account/device (sources still disagree 72h vs 168h on
   different HyperOS builds — treat the tool's number as authoritative, not either
   source). During the countdown: DO NOT log out of the Mi account on the phone or
   in the Community app, or the countdown restarts.
9. When the countdown reaches zero, repeat step 8; the unlock erases userdata
   (backup via tools/backup-garnet.sh only AFTER this wipe — the device must be
   unlocked for the recovery RAM-boot to run).

## Facts to re-verify at unlock day (source threads move)

- Whether the Mi Community Global app ask flow has changed version numbers / wording.
- Whether the 168-hour window and 14-day grant validity still hold on current HyperOS 2
  builds (the 2025/26 revision changed both relative to MIUI 14 era).
