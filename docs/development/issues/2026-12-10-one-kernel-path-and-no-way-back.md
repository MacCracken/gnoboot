# 2026-12-10 — gnoboot loads one kernel path, so a kernel that does not boot leaves no way back

**Status:** 🟡 **OPEN** — gnoboot's half is **0.10.0** and agnos's is **1.57.20**, both released and tested under OVMF.
What is left is `ark`, and a run on real hardware.
**2026-12-24:** cyrius 6.7.24 changes nothing gnoboot needs here, but it does give `ark` the call it was missing:
`sys_boot_kernel` (since 6.7.23) wraps agnos's `boot_kernel`#116. ark 1.5.4 does not call it yet. This waits for `ark` and
for the five points below on iron.
Filed from agnosticos (2026-12-10) at the operator's request.
**Checked against:** gnoboot **0.9.0**, agnos **1.57.19**.
**Severity:** medium. Nothing is broken today, because kernels are put on the boot partition from Linux. It blocks AGNOS
installing its own kernels.
**The other half:** agnos `docs/development/issues/archived/2026-12-10-the-boot-partition-is-read-only-so-ark-cannot-install-a-kernel.md`, closed there with 1.57.20.

## What was decided

The decision is [ADR 0002](../../adr/0002-trial-kernel-by-rename.md), and the contract is
[`handoff-protocol.md` § 9](../../standards/handoff-protocol.md). Where they differ from the proposal below, they win:

- **The old kernel is read into memory before the rename.** After a failed write, EDK2's FAT driver refuses every later
  read from that volume, so the order in the proposal could lose both kernels.
- **The new kernel is checked before the rename.** One that gnoboot refuses keeps the name `agnos.new`. Only one that is
  about to start becomes `agnos.try`.
- **There are two flags about the kernel.** The second says that `agnos` is missing or damaged and `agnos.old` is the
  good one. Without it two badly timed power cuts could leave nothing that boots. A third flag, always set, tells an
  installer that this gnoboot does trials at all.
- **`agnos.old` is also used when `agnos` is damaged**, not only when it is missing.
- **The installer writes under another name first**, and deletes `agnos.new` and `agnos.try` before it writes.

### What real hardware has to show

OVMF cannot answer these, because the FAT driver and the disk are the machine's own.

1. An ordinary boot still works. The kernel file is now read whole and copied into place.
2. The rename works at all, on the internal disk and on a USB stick. If the firmware refuses it, the screen says the
   trial could not be recorded and the old kernel starts.
3. **The rename is still there after a hard power-off.** Install a kernel that hangs at entry, pull the power while it
   hangs, and boot again. The old kernel must start. If the new one starts again, the firmware reported a write it did
   not make.
4. Linux and agnos can both read what the firmware's driver wrote: `fsck.fat -n` is clean, and agnos sees `agnos.try`.
5. The lines about the kernel choice can be read in the two seconds they are on screen.

## Why now

AGNOS is to build its own kernel, install it with `ark` and reboot into it (agnosticos `docs/development/roadmap.md`, "The
self-build loop"). On 2026-12-10 agnos compiled its own 1.57.19 kernel under QEMU, byte-identical to the published one.
The step after that replaces the only kernel gnoboot can load, with one that has never booted.

All ESP paths are compile-time constants, and the kernel's is `\boot\agnos` (`src/main.cyr`). If that kernel hangs or
faults early, every later boot does the same, and the repair needs another machine.

⚠ **This should be settled before 1.0.0.** That release freezes "the ESP paths it reads" (roadmap, 1.0.0), and this adds
some. The roadmap has two related ideas after v1.0: the multi-kernel menu and A/B selection. This is smaller than either.

## The ask

**Try a new kernel once. Go back to the last good one unless the new one says it came up.**

### Proposal (as filed)

Three more names beside `\boot\agnos`, all 8.3, because agnos renames only 8.3 names on FAT:

| Name | Meaning | Written by |
|---|---|---|
| `\boot\agnos` | the last kernel known to come up | agnos, when it confirms |
| `\boot\agnos.new` | a candidate that has not been tried | `ark`, on agnos |
| `\boot\agnos.try` | a candidate that has been tried and not confirmed | gnoboot |
| `\boot\agnos.old` | the good kernel before this one | agnos, when it confirms |

At boot, gnoboot:

1. finds `agnos.try` → the last trial never confirmed. Leave it, say so on screen, and load `agnos`;
2. else finds `agnos.new` → rename it to `agnos.try`, flush, **and only if that worked** load it, with a flag in
   `boot_info` that says this is a trial;
3. else loads `agnos`;
4. whenever `agnos` is missing, loads `agnos.old`. That covers a power cut between the two renames of a confirm.

A candidate that fails gnoboot's own checks (a bad ELF, a short read) falls through to `agnos` in the same boot.

With none of the three present, gnoboot behaves exactly as it does today.

### Points to settle

- **Files or UEFI variables.** The firmware's `BootNext` variable is a one-shot by specification. It needs a second boot
  entry and runtime services, and neither gnoboot nor agnos uses runtime services today. Files need only the FAT driver
  that gnoboot already reads through. Recommended: files.
- **gnoboot has never written to the ESP.** The rename (`EFI_FILE_PROTOCOL.SetInfo`) would be its first write. If the
  firmware refuses it, there must be no trial.
- **The trial flag.** `boot_info.flags` has room. Whether agnos needs the flag, or can look for `agnos.try` itself,
  is for both repos to agree.
- **A kernel that hangs** is not noticed until someone power-cycles the machine. The firmware watchdog ends at
  `ExitBootServices`. That is acceptable for a first version; say so in the spec.
- **Prior art to read before building:** FreeBSD `nextboot(8)` (one-shot, cleared by the loader), the UEFI
  specification's `BootNext`, ChromeOS's per-slot tries and success bits, and systemd-boot's boot counting (the loader
  renames the entry, the booted system confirms it).

## Done means

Under OVMF: a good candidate is tried, confirmed, and is the default on the next boot. A candidate that cannot boot is
tried once, and the next boot is the old kernel with no outside help. A power cut at each step still boots something. An
ESP with only `\boot\agnos` boots as today. Then the same on iron.
