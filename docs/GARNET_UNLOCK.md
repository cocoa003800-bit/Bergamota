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

## Facts to re-verify at unlock day (source threads move)

- Whether the Mi Community Global app ask flow has changed version numbers / wording.
- Whether the 168-hour window and 14-day grant validity still hold on current HyperOS 2
  builds (the 2025/26 revision changed both relative to MIUI 14 era).
